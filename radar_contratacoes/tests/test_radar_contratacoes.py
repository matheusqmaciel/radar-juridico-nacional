"""Suite de testes obrigatorios do modulo radar_contratacoes (Secao 18)."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
import urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from radar_contratacoes.budget import SharedBudgetGuard
from radar_contratacoes.collector_pncp import fetch_pncp_open_slice
from radar_contratacoes.deduplicator import build_canonical_id, strip_html_layout, upsert_opportunity
from radar_contratacoes.evaluator import assess_affinity, compute_urgency, should_emit_alert, mark_alert_sent
from radar_contratacoes.exclusions import ExclusionChecker
from radar_contratacoes.filters import classify_lifecycle_category, classify_pj_scope, evaluate_physical_presence
from radar_contratacoes.http_client import SafeHttpClient
from radar_contratacoes.models import BudgetTier, FetchStatus, OpportunityCategory, PresenceStatus
from radar_contratacoes.rotation import can_mark_week_complete, carry_over_pending, get_calendar_cycle_position
from radar_contratacoes.runner import run_cli

BRT = timezone(timedelta(hours=-3))
PKG_DIR = Path(__file__).resolve().parent.parent


class TestMandatoryEdgeCases(unittest.TestCase):
    def setUp(self) -> None:
        self.excl_cfg = json.loads((PKG_DIR / "config" / "exclusions.json").read_text(encoding="utf-8"))
        self.excl = ExclusionChecker(self.excl_cfg)
        self.budget_cfg = {
            "services": {
                "github_actions_usd": {
                    "quota_type": "monthly_shared",
                    "monthly_free_quota": 12.0,
                    "module_max_share": 0.05,       # 0.60 USD
                    "global_reserve_share": 0.30,   # 3.60 USD
                    "other_routines_used": 2.0,
                    "other_routines_projected_until_reset": 3.0,
                    "variation_safety_margin": 0.5,
                    "user_other_reserve": 0.5,
                    "requires_quota_verification": True,
                    "shared_quota_verified": False,
                    "recurring_enabled": False,
                },
                "pncp_api": {"quota_type": "per_run_cap", "max_units_per_run": 10},
            }
        }

    # Caso 1: pagina inicial vazia nao significa base inteira vazia
    def test_01_empty_first_page_with_more_pages_is_partial_not_empty(self) -> None:
        def fake_transport(req, timeout):
            body = json.dumps({"data": [], "totalPaginas": 3, "totalRegistros": 42}).encode("utf-8")
            return 200, req.full_url, {"content-type": "application/json"}, body, 0

        client = SafeHttpClient(min_domain_interval_seconds=0, transport_fn=fake_transport, sleep_fn=lambda _: None)
        budget = SharedBudgetGuard(self.budget_cfg, {"services": {}})
        source_state = {}
        opps = {}
        res = fetch_pncp_open_slice(
            client=client, budget=budget, exclusions=self.excl, source_state=source_state,
            opportunities_db=opps, modalidade_id=12, uf="GO", closing_until_yyyymmdd="20270331", max_pages_this_run=1
        )
        self.assertEqual(res["status"], FetchStatus.PARTIAL_COVERAGE.value)
        self.assertEqual(res["next_page"], 2)
        self.assertIsNone(source_state["pncp_proposta:12:GO"]["last_success_at"])

    # Caso 2: HTTP 403 ou 429 nao pode virar "zero oportunidades"
    def test_02_http_403_and_429_never_become_zero_results(self) -> None:
        for code, expected in [(403, FetchStatus.ACCESS_BLOCKED), (429, FetchStatus.TEMP_UNAVAILABLE)]:
            def fake_err(req, timeout, _code=code):
                raise urllib.error.HTTPError(req.full_url, _code, "Blocked/Limit", {"Retry-After": "120"}, None)

            client = SafeHttpClient(min_domain_interval_seconds=0, max_retries=1, max_retry_wait_seconds=2.0, transport_fn=fake_err, sleep_fn=lambda _: None)
            out = client.get("https://pncp.gov.br/api/consulta/v1/contratacoes/proposta", expected_type="json")
            self.assertFalse(out.ok)
            self.assertEqual(out.fetch_status, expected)
            self.assertNotEqual(out.fetch_status, FetchStatus.OK_NO_RESULTS)

    # Extra HTTP: HTML recebido no lugar de JSON ou PDF
    def test_02b_html_instead_of_json_or_pdf_rejected(self) -> None:
        def fake_html(req, timeout):
            return 200, req.full_url, {"content-type": "text/html"}, b"<html><body>Manutencao</body></html>", 0

        client = SafeHttpClient(min_domain_interval_seconds=0, transport_fn=fake_html, sleep_fn=lambda _: None)
        out_json = client.get("https://pncp.gov.br/api/test", expected_type="json")
        out_pdf = client.get("https://pncp.gov.br/api/doc.pdf", expected_type="pdf")
        self.assertFalse(out_json.ok)
        self.assertFalse(out_pdf.ok)
        self.assertEqual(out_pdf.fetch_status, FetchStatus.DOC_NOT_RETRIEVED)

    # Caso 3: contrato assinado nao pode virar oportunidade aberta
    def test_03_signed_contract_never_becomes_open_opportunity(self) -> None:
        cat = classify_lifecycle_category(modalidade="Concorrencia", situacao="ABERTA", has_signed_contract=True)
        self.assertEqual(cat, OpportunityCategory.MARKET_INTELLIGENCE)

    # Caso 4: vencimento de contrato nao pode virar nova selecao presumida
    def test_04_expiring_contract_never_becomes_open_opportunity(self) -> None:
        cat = classify_lifecycle_category(modalidade="Pregao Eletronico", situacao="Vigente", is_expiring_contract=True)
        self.assertEqual(cat, OpportunityCategory.MARKET_INTELLIGENCE)

    # Caso 5: atualizacao de edital antigo deve ser detectavel (e layout puro ignorado)
    def test_05_old_notice_update_detected_and_layout_ignored(self) -> None:
        db = {}
        rec = {
            "canonical_id": "pncp:12345678000199-1-000001/2026",
            "objeto": "Consultoria juridica tributaria",
            "modalidade_numero": "Pregao 10/2026",
            "prazo_e_fuso": "2026-12-20T10:00:00 (BRT)",
            "valor_estimado": 100000.0,
            "situacao_fonte": "Divulgada no PNCP",
            "data_atualizacao_fonte": "2026-12-01",
            "regime_legal": "Lei 14.133/2021",
            "document_hashes": {"edital.pdf": "aaa"},
        }
        st1, _, _ = upsert_opportunity(db, copy.deepcopy(rec), "2026-12-10T08:00:00-03:00")
        self.assertEqual(st1, "new")
        rec_same = copy.deepcopy(rec)
        rec_same["objeto"] = "  Consultoria   jurídica tributária "
        st2, _, _ = upsert_opportunity(db, rec_same, "2026-12-11T08:00:00-03:00")
        self.assertEqual(st2, "unchanged")
        rec_upd = copy.deepcopy(rec)
        rec_upd["prazo_e_fuso"] = "2026-12-28T10:00:00 (BRT)"
        st3, saved, changed = upsert_opportunity(db, rec_upd, "2026-12-12T08:00:00-03:00")
        self.assertEqual(st3, "updated")
        self.assertEqual(saved["version"], 2)
        self.assertIn("prazo_e_fuso", changed)
        # Layout HTML sem mudanca de texto
        self.assertEqual(
            strip_html_layout("<div class='a'><script>var x=1;</script>Edital 01/2026</div>"),
            strip_html_layout("<section id='b'>Edital   01/2026<!-- ts --></section>"),
        )

    # Caso 6: presenca periodica obrigatoria impede recomendacao; teto eventual anual e diferenciado; criterio adm e pendente
    def test_06_physical_presence_rules(self) -> None:
        st_block, rec_block, _ = evaluate_physical_presence("Exige 1 visita presencial obrigatoria por mes e plantao presencial.")
        self.assertEqual(st_block, PresenceStatus.BLOCKED_PERIODIC_PRESENCE)
        self.assertFalse(rec_block)

        st_cap, rec_cap, _ = evaluate_physical_presence("Servicos remotos com visitas em quantidade nao superior a 12 por ano de vigencia.")
        self.assertEqual(st_cap, PresenceStatus.REMOTE_WITH_EVENTUAL_CAP)
        self.assertTrue(rec_cap)

        st_pend, rec_pend, _ = evaluate_physical_presence("Reunioes periodicas com frequencia minima quinzenal, podendo ser realizadas presencialmente ou por videoconferencia, conforme a conveniencia da Administracao.")
        self.assertEqual(st_pend, PresenceStatus.PENDING_CONFIRMATION)
        self.assertFalse(rec_pend)

    # Caso 7: desconhecimento de atestado nao gera declaracao de inelegibilidade nem reduz aderencia
    def test_07_unknown_attestation_never_marks_ineligible_or_lowers_affinity(self) -> None:
        ad1, _, _ = assess_affinity("Assessoria juridica municipal em licitacoes e contratos", ["municipal"], None)
        ad2, _, hab2 = assess_affinity("Assessoria juridica municipal em licitacoes e contratos", ["municipal"], ["atestado especifico 360h"])
        self.assertEqual(ad1, "alta")
        self.assertEqual(ad2, ad1)
        self.assertIn("a confirmar com Matheus", hab2)
        self.assertNotIn("inelegivel", hab2.lower())

    # Caso 8: execucao interrompida preserva o cursor
    def test_08_interrupted_run_preserves_cursor(self) -> None:
        calls = {"n": 0}

        def fake_transport(req, timeout):
            calls["n"] += 1
            if calls["n"] == 1:
                body = json.dumps({"data": [], "totalPaginas": 4, "totalRegistros": 180}).encode("utf-8")
                return 200, req.full_url, {"content-type": "application/json"}, body, 0
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "90"}, None)

        client = SafeHttpClient(min_domain_interval_seconds=0, max_retries=0, transport_fn=fake_transport, sleep_fn=lambda _: None)
        budget = SharedBudgetGuard(self.budget_cfg, {"services": {}})
        source_state = {}
        res = fetch_pncp_open_slice(
            client=client, budget=budget, exclusions=self.excl, source_state=source_state,
            opportunities_db={}, modalidade_id=4, uf="DF", closing_until_yyyymmdd="20270331", max_pages_this_run=3
        )
        self.assertEqual(res["status"], FetchStatus.TEMP_UNAVAILABLE.value)
        self.assertEqual(source_state["pncp_proposta:4:DF"]["cursor"]["next_page"], 2)
        self.assertFalse(source_state["pncp_proposta:4:DF"]["cursor"]["completed"])

    # Caso 9: orcamento esgotado afeta somente o modulo e servico envolvidos (70% / 85% / 100%)
    def test_09_budget_tiers_and_isolation(self) -> None:
        ledger = {"services": {"github_actions_usd": {"monthly_module_used": 0.43, "current_run_used": 0.0, "total_bytes": 0}}}
        guard = SharedBudgetGuard(self.budget_cfg, ledger)
        d70 = guard.check_before_batch("github_actions_usd", 0.05)
        self.assertTrue(d70.allowed)
        self.assertEqual(d70.tier, BudgetTier.REDUCE_LOW_PRIO)

        ledger["services"]["github_actions_usd"]["monthly_module_used"] = 0.52
        d85 = guard.check_before_batch("github_actions_usd", 0.05)
        self.assertTrue(d85.allowed)
        self.assertEqual(d85.tier, BudgetTier.CRITICAL_ONLY)

        ledger["services"]["github_actions_usd"]["monthly_module_used"] = 0.60
        d100 = guard.check_before_batch("github_actions_usd", 0.01)
        self.assertFalse(d100.allowed)
        self.assertEqual(d100.tier, BudgetTier.STOP_MODULE)

        # Outro servico continua independente
        d_pncp = guard.check_before_batch("pncp_api", 1.0)
        self.assertTrue(d_pncp.allowed)

    # Caso 10: novo modulo nao pode cancelar ou consumir reserva dos concursos (workflow + scheduled gate)
    def test_10_recurring_blocked_without_verification_and_workflow_isolated(self) -> None:
        wf_text = (PKG_DIR.parent / ".github" / "workflows" / "radar_contratacoes.yml").read_text(encoding="utf-8")
        self.assertIn("group: radar-contratacoes-pj-only", wf_text)
        self.assertIn("cancel-in-progress: false", wf_text)
        self.assertNotIn("\n  schedule:\n", wf_text)

        # Se reserva comprometida pelos concursos deixar 0 disponivel, teto efetivo e 0
        tight = copy.deepcopy(self.budget_cfg)
        tight["services"]["github_actions_usd"]["other_routines_projected_until_reset"] = 7.0
        guard = SharedBudgetGuard(tight, {"services": {}})
        cap, _ = guard.compute_effective_module_cap("github_actions_usd")
        self.assertEqual(cap, 0.0)

        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp) / "radar_contratacoes"
            for sub in ["config", "state", "reports"]:
                (tpath / sub).mkdir(parents=True)
            (tpath / "config" / "budget_config.json").write_text((PKG_DIR / "config" / "budget_config.json").read_text(encoding="utf-8"), encoding="utf-8")
            (tpath / "config" / "exclusions.json").write_text((PKG_DIR / "config" / "exclusions.json").read_text(encoding="utf-8"), encoding="utf-8")
            rc = run_cli(["--base-dir", str(tpath), "--mode", "limited-run", "--scheduled"])
            self.assertEqual(rc, 0)  # Sai limpo sem falhar workflow nem consumir API

    # Extras: exclusoes especificas nao ampliam para municipio, Germano nao exclui certame, 'concurso' sem negativa cega
    def test_11_exclusions_and_scope_precision(self) -> None:
        self.assertIsNotNone(self.excl.check_opportunity(uf="ES", contratante="Municipio de Vitoria"))
        self.assertIsNotNone(self.excl.check_opportunity(uf="SE", contratante="Banco do Estado de Sergipe S.A."))
        self.assertIsNotNone(self.excl.check_opportunity(uf="MG", contratante="Municipio de Franciscopolis", pncp_id="01613394000116-1-000031/2026"))
        # Outro processo no mesmo municipio NAO deve ser bloqueado
        self.assertIsNone(self.excl.check_opportunity(uf="MG", contratante="Municipio de Franciscopolis", pncp_id="01613394000116-1-000999/2026", modalidade_numero="Credenciamento 05/2026"))
        # Exclusoes especificas adicionadas em 13/12/2026 (Madre de Deus/BA e ADRMBH/MG) sem ampliar para o ente
        self.assertIsNotNone(self.excl.check_opportunity(uf="BA", contratante="Municipio de Madre de Deus", pncp_id="33919960000109-1-000053/2026"))
        self.assertIsNone(self.excl.check_opportunity(uf="BA", contratante="Municipio de Madre de Deus", pncp_id="33919960000109-1-000999/2026", modalidade_numero="Concorrencia 09/2026"))
        self.assertIsNotNone(self.excl.check_opportunity(uf="MG", contratante="Agencia de Desenvolvimento da Regiao Metropolitana de Belo Horizonte (ADRMBH)", pncp_id="10745790000198-1-000008/2026"))
        self.assertIsNone(self.excl.check_opportunity(uf="MG", contratante="Agencia de Desenvolvimento da Regiao Metropolitana de Belo Horizonte (ADRMBH)", pncp_id="10745790000198-1-000999/2026", modalidade_numero="Credenciamento 99/2026"))
        # Exclusao especifica Smart Campo Mourao/PR e manutencao CRM-SC (13/12/2026)
        self.assertIsNotNone(self.excl.check_opportunity(uf="PR", contratante="Municipio de Campo Mourao", pncp_id="75904524000106-1-000494/2026"))
        self.assertIsNone(self.excl.check_opportunity(uf="PR", contratante="Municipio de Campo Mourao", pncp_id="75904524000106-1-000999/2026", modalidade_numero="Pregao 99/2026"))
        self.assertIsNone(self.excl.check_opportunity(uf="SC", contratante="Conselho Regional de Medicina do Estado de Santa Catarina (CRM-SC)", pncp_id="79831566000115-1-000027/2026"))
        # Germano bloqueada como parceira
        self.assertIsNotNone(self.excl.is_blocked_partner("Germano Construcao Ltda"))
        # 'concurso' com consultoria juridica entra; provimento de cargo sai; sociedade de advogados entra
        ok_cc, _, _ = classify_pj_scope("Contratacao de sociedade de advogados para consultoria juridica para planejamento de concurso publico")
        ok_role, _, _ = classify_pj_scope("Edital de abertura de concurso publico para provimento de cargos efetivos de procurador")
        ok_pf, _, _ = classify_pj_scope("Credenciamento de advogado dativo exclusivamente pessoa fisica")
        self.assertTrue(ok_cc)
        self.assertFalse(ok_role)
        self.assertFalse(ok_pf)
        # Falso positivo real observado na rodada PNCP/DF (STJ PRO-SER saude com 'notoria especializacao')
        ok_med, _, _ = classify_pj_scope("Credenciamento de pessoas juridicas para intermediacao de honorarios de instituicoes de saude de notoria especializacao")
        self.assertFalse(ok_med)

    # Extras: rotacao ancora 25/11/2026 e controle anti-repeticao de alertas
    def test_12_rotation_and_alert_dedup(self) -> None:
        pos = get_calendar_cycle_position(date(2026, 12, 13))
        self.assertEqual(pos["calendar_cycle"], 1)
        self.assertEqual(pos["calendar_week"], 3)
        self.assertEqual(pos["target_ufs"], ["AL", "SE", "DF", "GO", "MT", "MS"])
        self.assertNotIn("ES", pos["target_ufs"])

        complete, missing = can_mark_week_complete({"AL": "cobertura_parcial"}, ["AL", "SE"])
        self.assertFalse(complete)
        self.assertEqual(missing, ["AL", "SE"])

        st = {"active_calendar_cycle": 1, "active_calendar_week": 3, "current_week_uf_status": {"AL": "cobertura_parcial"}, "pending_backlog": []}
        st2 = carry_over_pending(st, date(2026, 12, 16))
        self.assertEqual(st2["active_calendar_week"], 4)
        self.assertEqual(len(st2["pending_backlog"]), 1)

        ah = {}
        fire1, _ = should_emit_alert(ah, canonical_id="pncp:1", version=1, urgency="critica", is_new=True, material_change=False)
        self.assertTrue(fire1)
        mark_alert_sent(ah, "pncp:1", 1, "critica", "novo", "2026-12-13T08:00:00-03:00")
        fire2, _ = should_emit_alert(ah, canonical_id="pncp:1", version=1, urgency="critica", is_new=False, material_change=False)
        self.assertFalse(fire2)
        fire3, _ = should_emit_alert(ah, canonical_id="pncp:1", version=2, urgency="critica", is_new=False, material_change=True)
        self.assertTrue(fire3)

        self.assertEqual(build_canonical_id(numero_controle_pncp="1-1-1/2026"), "pncp:1-1-1/2026")
        self.assertEqual(compute_urgency("2026-12-15T07:00:00-03:00", now=datetime(2026, 12, 13, 11, 0, tzinfo=BRT)), "critica")
        self.assertEqual(compute_urgency("2026-12-17T10:00:00-03:00", now=datetime(2026, 12, 13, 11, 0, tzinfo=BRT)), "alta")


if __name__ == "__main__":
    unittest.main()
