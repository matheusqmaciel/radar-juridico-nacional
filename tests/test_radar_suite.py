import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from database.db import RadarDatabase
from parsers.text_normalizer import normalize_text, extract_edital_number, extract_currency_values
from parsers.html_parser import validate_html_response, extract_links_and_items, extract_next_page_url
from parsers.pdf_parser import scan_edital_for_legal_vacancies
from classifiers.salary_classifier import classify_salary
from classifiers.opportunity_classifier import classify_opportunity
from eligibility.evaluator import evaluate_eligibility
from monitoring.exclusions import check_exclusion
from monitoring.deadlines import evaluate_deadline_alerts
from monitoring.recovery import compute_recovery_window
from reports.generator import generate_all_outputs

TZ_BAHIA = ZoneInfo("America/Bahia")


class TestRadarJuridicoBrasil(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_radar.db"
        self.db = RadarDatabase(self.db_path)
        self.db.init_schema()

    def tearDown(self):
        self.db.close()
        self.tmpdir.cleanup()

    def test_01_edital_varias_areas_uma_vaga_juridica(self):
        texto_edital = (
            "EDITAL GERAL N 04/2026 PREFEITURA DE EXEMPLO. "
            "Cargos: Engenheiro Civil (5 vagas), Enfermeiro (10 vagas), "
            "Nutricionista (2 vagas), Procurador Municipal (1 vaga, Bacharel em Direito, OAB, R$ 4.800,00)."
        )
        scan = scan_edital_for_legal_vacancies(texto_edital)
        self.assertTrue(scan["has_relevant_vacancy"])
        self.assertIn("procurador municipal", scan["legal_roles_found"])
        self.assertTrue(scan["mentions_law_degree"])
        self.assertTrue(scan["mentions_oab"])
        self.assertIn(4800.0, scan["salaries_found_brl"])

    def test_02_edital_docente_interdisciplinar(self):
        opp = {
            "institution": "UFBA",
            "role": "Professor Substituto de Direito e Politicas Publicas",
            "uf": "BA",
            "is_teaching": True,
            "requirements": "Graduacao em Direito e Mestrado em Direito ou area correlata interdisciplinar.",
        }
        status, reason = evaluate_eligibility(opp)
        self.assertEqual(status, "Provavelmente elegivel")
        self.assertIn("correlata", reason.lower())

    def test_03_procuradoria_municipal_baixa_remuneracao_grupo_a(self):
        for salary, vacancies in [(3500.00, 1), (10000.00, 6), (12000.00, 5), (12000.00, None)]:
            group, ok, _ = classify_salary("Procurador Municipal", "SP", salary, immediate_vacancies=vacancies, is_enrolled=False)
            self.assertEqual(group, "Grupo A")
            self.assertFalse(ok)

    def test_03b_procuradoria_municipal_fora_ba_aceita_com_vagas_e_salario(self):
        group, ok, _ = classify_salary("Procurador Municipal", "SP", 10500.00, immediate_vacancies=6, is_enrolled=False)
        self.assertEqual(group, "Grupo A")
        self.assertTrue(ok)

    def test_03c_procuradoria_municipal_bahia_aceita_sem_restricao(self):
        group, ok, _ = classify_salary("Procurador Municipal", "BA", 3500.00, immediate_vacancies=None, is_enrolled=False)
        self.assertEqual(group, "Grupo A")
        self.assertTrue(ok)

    def test_03d_concurso_municipal_fora_ba_inscrito_permanece_aceito(self):
        group, ok, _ = classify_salary("Procurador Municipal", "SP", 3500.00, immediate_vacancies=1, is_enrolled=True)
        self.assertEqual(group, "Grupo A")
        self.assertTrue(ok)

    def test_03e_cargos_juridicos_nao_municipais_sem_restricao(self):
        for scope in ("regional", "estadual", "distrital", "federal"):
            group, ok, _ = classify_salary("Procurador", "SP", 5000.00, scope=scope, immediate_vacancies=1)
            self.assertEqual(group, "Grupo A")
            self.assertTrue(ok)

    def test_04_concurso_residual_abaixo_do_piso_grupo_b(self):
        group, ok, _ = classify_salary("Analista Administrativo Geral", "RJ", 9500.00)
        self.assertEqual(group, "Grupo B")
        self.assertFalse(ok)

    def test_05_concurso_residual_fim_de_carreira_rejeitado(self):
        group, ok, _ = classify_salary("Analista de Gestao", "MG", 25000.00, is_end_of_career_only=True)
        self.assertEqual(group, "Grupo B")
        self.assertFalse(ok)

    def test_06_concurso_bahia_abaixo_do_piso_grupo_c(self):
        group, ok, _ = classify_salary("Analista Tecnico Administrativo", "BA", 6200.00)
        self.assertEqual(group, "Grupo C")
        self.assertTrue(ok)

    def test_07_deduplicacao_varias_fontes(self):
        opp = classify_opportunity({
            "institution": "TRF1",
            "role": "Juiz Federal Substituto",
            "uf": "DF",
            "edital_number": "01/2026",
            "edital_year": 2026,
            "temporal_status": "Inscricoes abertas",
            "source_type": "oficial_primaria",
            "requirements": "Bacharel em Direito com 3 anos de atividade juridica",
        })
        id1, ev1, _ = self.db.upsert_opportunity(opp, "run_1")
        id2, ev2, _ = self.db.upsert_opportunity(opp, "run_2")
        self.assertEqual(id1, id2)
        self.assertEqual(ev1, "nova_oportunidade")
        self.assertEqual(ev2, "documento_duplicado")

    def test_08_retificacao_prazo_preserva_historico(self):
        opp = classify_opportunity({
            "institution": "TJBA",
            "role": "Juiz de Direito Substituto",
            "uf": "BA",
            "edital_number": "02/2026",
            "edital_year": 2026,
            "registration_end": "2026-12-20",
            "temporal_status": "Inscricoes abertas",
            "source_type": "oficial_primaria",
            "requirements": "Bacharel em Direito com 3 anos de atividade juridica",
        })
        opp_id, _, _ = self.db.upsert_opportunity(opp, "run_1")
        opp_retif = dict(opp, registration_end="2026-12-30")
        _, ev, changed = self.db.upsert_opportunity(opp_retif, "run_2")
        self.assertEqual(ev, "atualizacao_de_prazo")
        self.assertIn("registration_end", changed)
        hist = self.db.get_history(opp_id)
        self.assertEqual(len(hist), 2)
        self.assertIn("2026-12-20", hist[1]["previous_snapshot_json"])

    def test_09_suspensao_e_reabertura(self):
        opp = classify_opportunity({
            "institution": "PCSE",
            "role": "Delegado de Policia",
            "uf": "SE",
            "edital_number": "01/2026",
            "edital_year": 2026,
            "temporal_status": "Suspenso",
            "source_type": "oficial_primaria",
            "requirements": "Bacharel em Direito",
        })
        opp_id, _, _ = self.db.upsert_opportunity(opp, "run_1")
        opp_reab = dict(opp, temporal_status="Inscricoes abertas")
        _, ev, _ = self.db.upsert_opportunity(opp_reab, "run_2")
        self.assertEqual(ev, "reabertura")
        self.assertEqual(len(self.db.get_history(opp_id)), 2)

    def test_10_exclusoes_cacd_e_especificas_sem_banir_instituicao(self):
        exclusions = [
            {"scope": "career", "career": "CACD", "reason": "CACD desativado", "active": True},
            {"scope": "specific_contest", "institution": "PCAC", "career": "Delegado de Policia", "edital_number": "001/2026", "edital_year": 2026, "reason": "Edital 001/2026 excluido", "active": True},
        ]
        exc_cacd, _ = check_exclusion({"institution": "Instituto Rio Branco", "role": "Diplomata CACD"}, exclusions)
        self.assertTrue(exc_cacd)
        exc_pcac_old, _ = check_exclusion({"institution": "PCAC", "role": "Delegado de Policia", "edital_number": "001/2026", "edital_year": 2026}, exclusions)
        self.assertTrue(exc_pcac_old)
        exc_pcac_new, _ = check_exclusion({"institution": "PCAC", "role": "Delegado de Policia", "edital_number": "002/2027", "edital_year": 2027}, exclusions)
        self.assertFalse(exc_pcac_new)

    def test_11_validacao_html_vazio_captcha_e_estrutura_alterada(self):
        ok_empty, reason_empty = validate_html_response("<html><body></body></html>")
        self.assertFalse(ok_empty)
        ok_captcha, reason_cap = validate_html_response("<html><body>Please verify reCAPTCHA to continue accessing this page. Access Denied by Cloudflare security check.</body></html>")
        self.assertFalse(ok_captcha)
        self.assertIn("bloqueio", reason_cap)
        ok_struct, reason_struct = validate_html_response("<html><body><p>Portal institucional de noticias gerais sobre eventos culturais e esportivos da cidade.</p></body></html>", expected_keywords=["edital", "concurso"])
        self.assertFalse(ok_struct)
        self.assertEqual(reason_struct, "estrutura_alterada_sem_elementos_esperados")

    def test_12_paginacao_real(self):
        html = '<html><body><a href="/concursos?page=1">1</a><a href="/concursos?page=2" rel="next">Proxima</a></body></html>'
        nxt = extract_next_page_url(html, "https://exemplo.gov.br")
        self.assertEqual(nxt, "https://exemplo.gov.br/concursos?page=2")

    def test_13_recuperacao_retroativa_apos_dias_sem_coleta(self):
        old_dt = (datetime(2026, 12, 3, 8, 0, tzinfo=TZ_BAHIA) - timedelta(days=20)).isoformat()
        with self.db.conn:
            self.db.conn.execute(
                "INSERT INTO execution_runs (run_id, run_type, started_at, finished_at, status) VALUES ('r0', 'online', ?, ?, 'completed')",
                (old_dt, old_dt),
            )
        start, end, is_rec = compute_recovery_window(self.db, default_rolling_days=14, reference_dt=datetime(2026, 12, 3, 8, 0, tzinfo=TZ_BAHIA))
        self.assertTrue(is_rec)
        self.assertEqual(end, "2026-12-03")
        # 20 dias de lacuna + 2 de margem = 22 dias -> 2026-11-11
        self.assertEqual(start, "2026-11-11")

    def test_14_prazos_d15_d7_d3_d1_d0_sem_redundancia(self):
        ref = date(2026, 12, 3)
        deadlines = [
            {"deadline_id": "d1", "description": "Prazo critico 1 dia", "deadline_type": "inscricao", "due_at": "2026-12-04", "active": 1, "reminded_d1": 0},
            {"deadline_id": "d2", "description": "Prazo ja lembrado", "deadline_type": "inscricao", "due_at": "2026-12-10", "active": 1, "reminded_d7": 1},
        ]
        res = evaluate_deadline_alerts(deadlines, reference_date=ref)
        self.assertEqual(res[0]["severity"], "critico")
        self.assertEqual(res[0]["trigger_mark"], "D-1")
        self.assertIsNone(res[1]["trigger_mark"])

    def test_15_integridade_db_e_consistencia_9_arquivos_json_md(self):
        ok, msg = self.db.check_integrity()
        self.assertTrue(ok, msg)
        out_dir = Path(self.tmpdir.name) / "reports"
        stats = {"status": "completed", "sources_planned": 25, "sources_attempted": 25, "sources_succeeded": 20, "sources_partial": 5, "sources_failed": 0}
        written = generate_all_outputs(self.db, "run_test", out_dir, stats)
        expected_files = [
            "latest_report.json", "latest_report.md", "new_opportunities.json",
            "monitored_contests.json", "upcoming_deadlines.json", "coverage_status.json",
            "failed_sources.json", "weekly_audit.json", "execution_status.json",
        ]
        for fname in expected_files:
            self.assertIn(fname, written)
            self.assertTrue((out_dir / fname).exists())
            if fname.endswith(".json"):
                parsed = json.loads((out_dir / fname).read_text(encoding="utf-8"))
                self.assertEqual(parsed["schema_version"], "1.0.0")



    def test_16_pncp_api_parser_detecta_contratacao_banca(self):
        from collectors.api_collectors import parse_pncp_items
        payload = {
            "data": [
                {
                    "objetoCompra": "Contratacao de banca organizadora para realizacao de concurso publico para Procurador Municipal",
                    "orgaoEntidade": {"cnpj": "12345678000199", "razaoSocial": "Prefeitura Municipal de Ilheus"},
                    "unidadeOrgao": {"ufSigla": "BA", "municipioNome": "Ilheus"},
                    "anoCompra": 2026,
                    "sequencialCompra": 42,
                    "dataPublicacaoPncp": "2026-12-04T10:00:00",
                },
                {
                    "objetoCompra": "Aquisicao de papel A4 para escritorio",
                    "orgaoEntidade": {"cnpj": "99999999000100", "razaoSocial": "Orgao Exemplo"},
                    "unidadeOrgao": {"ufSigla": "SP", "municipioNome": "Campinas"},
                },
            ]
        }
        items = parse_pncp_items(payload, "src_pncp_api")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["uf"], "BA")
        self.assertTrue(items[0]["is_bahia"])
        self.assertIn("pncp.gov.br/app/editais/12345678000199/2026/42", items[0]["official_url"])

    def test_17_querido_diario_parser_detecta_procurador_bahia(self):
        from collectors.api_collectors import parse_querido_diario_items
        payload = {
            "gazettes": [
                {
                    "territory_id": "2927408",
                    "territory_name": "Salvador",
                    "state_code": "BA",
                    "date": "2026-12-04",
                    "url": "https://queridodiario.ok.org.br/diario/salvador-2026-12-04.pdf",
                    "excerpts": ["Abre inscricoes para concurso publico de Procurador Municipal de Salvador."],
                }
            ]
        }
        items = parse_querido_diario_items(payload, "src_querido_diario_bahia")
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["is_bahia"])
        self.assertIn("Procurador Municipal", items[0]["role"])

    def test_18_rodizio_semanal_seleciona_bancas_do_dia_sem_cortar_diarias(self):
        from main import select_sources_for_day
        sources = [
            {"source_id": "s_daily", "frequency": "diaria"},
            {"source_id": "s_mon", "frequency": "rodizio_semanal", "rotation_day": "monday"},
            {"source_id": "s_tue", "frequency": "rodizio_semanal", "rotation_day": "tuesday"},
        ]
        mon = select_sources_for_day(sources, "monday")
        self.assertEqual([s["source_id"] for s in mon], ["s_daily", "s_mon"])
        sun = select_sources_for_day(sources, "sunday")
        self.assertEqual(len(sun), 3)



    def test_19_cobertura_completa_rodizio_6_dias_e_11_instituicoes_bahia(self):
        import yaml
        cfg_path = Path(__file__).resolve().parent.parent / "config/sources.yaml"
        doc = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
        sources = doc["sources"]
        self.assertGreaterEqual(len(sources), 115)
        rot_days = {s.get("rotation_day") for s in sources if s.get("frequency") == "rodizio_semanal"}
        self.assertEqual(rot_days, {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday"})
        ba_teaching_ids = {s["source_id"] for s in sources if s.get("category") == "docencia_juridica" and s.get("uf") == "BA"}
        self.assertGreaterEqual(len(ba_teaching_ids), 11)

    def test_20_enriquecedor_pdf_ignora_url_sem_pdf_com_seguranca(self):
        from collectors.pdf_enricher import enrich_opportunity_from_pdf
        opp = {"institution": "UFBA", "role": "Professor", "official_url": "https://concursos.ufba.br/"}
        res = enrich_opportunity_from_pdf(opp, client=None, pdf_dir=Path(self.tmpdir.name))
        self.assertEqual(res["institution"], "UFBA")



    def test_21_cobertura_100_por_cento_27_ufs(self):
        import yaml
        cfg_path = Path(__file__).resolve().parent.parent / "config/sources.yaml"
        sources = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))["sources"]
        ufs_covered = {s.get("uf") for s in sources if s.get("uf") and len(s.get("uf")) == 2 and s.get("uf") != "BR"}
        self.assertEqual(len(ufs_covered), 27)
        self.assertGreaterEqual(len(sources), 250)

    def test_22_diarios_interior_bahia_cadastrados(self):
        import yaml
        cfg_path = Path(__file__).resolve().parent.parent / "config/sources.yaml"
        ids = {s["source_id"] for s in yaml.safe_load(cfg_path.read_text(encoding="utf-8"))["sources"]}
        for required in ("src_ba_doem", "src_ba_procede", "src_ba_indap_upb", "src_querido_diario_bahia"):
            self.assertIn(required, ids)

    def test_23_config_playwright_seletivo_e_filtro_p0_p1(self):
        import yaml
        from main import select_sources_for_day
        js_path = Path(__file__).resolve().parent.parent / "config/js_sources.yaml"
        js_doc = yaml.safe_load(js_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(js_doc["sources"]), 3)
        p0_p1 = select_sources_for_day(
            [{"source_id": "a", "priority_tier": "P0"}, {"source_id": "b", "priority_tier": "P4"}],
            "monday",
            p0_p1_only=True,
        )
        self.assertEqual([s["source_id"] for s in p0_p1], ["a"])



    def test_24_ppgd_ufba_doutorado_regular_e_especial(self):
        from main import extract_candidate_opportunities_from_links
        links = [
            {"title": "Edital PPGD/UFBA 01/2027 Selecao Doutorado em Direito Aluno Regular", "url": "https://ppgd.ufba.br/pt-br/edital-regular"},
            {"title": "Inscricoes abertas para Aluno Especial PPGD/UFBA 2027.1", "url": "https://ppgd.ufba.br/pt-br/aluno-especial"},
            {"title": "Contato", "url": "https://ppgd.ufba.br/pt-br/contato"},
        ]
        src = {"source_id": "src_ppgd_ufba_doutorado", "institution": "UFBA (PPGD Doutorado em Direito)", "uf": "BA", "category": "pos_graduacao_doutorado", "source_type": "oficial_primaria"}
        cands = extract_candidate_opportunities_from_links(links, src)
        self.assertEqual(len(cands), 2)
        self.assertTrue(all(c["is_bahia"] for c in cands))
        self.assertTrue(any("Regular" in c["role"] for c in cands))



    def test_25_drive_sync_sem_segredos_nao_quebra_pipeline(self):
        import os
        from scripts.sync_to_drive import sync_reports_to_drive
        prev = os.environ.pop("GDRIVE_SERVICE_ACCOUNT_JSON", None)
        try:
            res = sync_reports_to_drive()
            self.assertTrue(res["skipped"])
            self.assertEqual(res["synced"], 0)
        finally:
            if prev is not None:
                os.environ["GDRIVE_SERVICE_ACCOUNT_JSON"] = prev


if __name__ == "__main__":
    unittest.main()
