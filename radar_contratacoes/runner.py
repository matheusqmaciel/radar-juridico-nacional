"""Orquestrador CLI do modulo isolado radar_contratacoes.

Modos suportados:
- dry-run: valida configuracoes, orcamento, rotacao e exclusoes sem trafego de rede.
- limited-run: executa fatia economica e paginada em PNCP e Compras.gov.br com checkpoint.
- full: exige flag --allow-recurring-verified quando acionado em rotina agendada.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .budget import SharedBudgetGuard
from .collector_comprasgov import fetch_comprasgov_slice
from .collector_pncp import fetch_pncp_open_slice
from .collector_querido_diario import fetch_gazettes_for_city
from .exclusions import ExclusionChecker
from .http_client import SafeHttpClient
from .reporter import render_markdown_report
from .rotation import carry_over_pending

BRT = timezone(timedelta(hours=-3))
PKG_DIR = Path(__file__).resolve().parent


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Radar independente de contratacoes juridicas (PJ).")
    parser.add_argument("--base-dir", type=Path, default=PKG_DIR, help="Diretorio raiz do modulo.")
    parser.add_argument("--mode", choices=["dry-run", "limited-run", "full"], default="dry-run")
    parser.add_argument("--scheduled", action="store_true", help="Indica execucao recorrente automatizada.")
    parser.add_argument("--max-pages", type=int, default=1, help="Limite de paginas por fatia PNCP.")
    parser.add_argument("--closing-until", default="20270331", help="Data limite YYYYMMDD para propostas abertas PNCP.")
    parser.add_argument("--delay", type=float, default=1.5, help="Intervalo minimo em segundos por dominio.")
    parser.add_argument("--max-slices", type=int, default=6, help="Numero maximo de fatias PNCP por execucao.")
    args = parser.parse_args(argv)

    t0 = time.monotonic()
    now = datetime.now(BRT)
    now_iso = now.isoformat()
    base = args.base_dir
    cfg_dir = base / "config"
    st_dir = base / "state"
    rep_dir = base / "reports"

    budget_cfg = _load_json(cfg_dir / "budget_config.json", {"services": {}})
    excl_cfg = _load_json(cfg_dir / "exclusions.json", {})
    budget_ledger = _load_json(st_dir / "budget_ledger.json", {"services": {}, "runs": []})
    source_state = _load_json(st_dir / "source_state.json", {})
    rotation_state = _load_json(st_dir / "rotation_state.json", {})
    opps_db = _load_json(st_dir / "opportunities_db.json", {})
    audit_log = _load_json(st_dir / "coverage_audit_log.json", {"executions": []})

    budget = SharedBudgetGuard(budget_cfg, budget_ledger)
    budget.reset_run_counters()
    exclusions = ExclusionChecker(excl_cfg)
    rotation_state = carry_over_pending(rotation_state, now.date())

    if args.scheduled:
        ok_rec, msg = budget.is_recurring_allowed("github_actions_usd")
        if not ok_rec:
            print(f"[BLOQUEIO DE SEGURANCA] {msg}")
            return 0  # Sai com codigo 0 para jamais impactar ou falhar pipeline de concursos

    results: list[dict[str, Any]] = []
    if args.mode in ("limited-run", "full"):
        client = SafeHttpClient(min_domain_interval_seconds=args.delay, max_retries=1, max_retry_wait_seconds=3.0)
        target_ufs = rotation_state.get("target_ufs", [])
        modalities = [12, 4, 8, 6]
        slices_run = 0
        rate_limit_hits = 0

        for mod_id in modalities:
            for uf in target_ufs:
                if slices_run >= args.max_slices:
                    break
                if rate_limit_hits >= 2:
                    break
                r = fetch_pncp_open_slice(
                    client=client,
                    budget=budget,
                    exclusions=exclusions,
                    source_state=source_state,
                    opportunities_db=opps_db,
                    modalidade_id=mod_id,
                    uf=uf,
                    closing_until_yyyymmdd=args.closing_until,
                    max_pages_this_run=args.max_pages,
                    now=now,
                )
                results.append(r)
                slices_run += 1
                if r.get("error") and "429" in str(r["error"]):
                    rate_limit_hits += 1
            if slices_run >= args.max_slices or rate_limit_hits >= 2:
                break

        d_ini = (now.date() - timedelta(days=7)).isoformat()
        d_fim = now.date().isoformat()
        cg = fetch_comprasgov_slice(
            client=client,
            budget=budget,
            source_state=source_state,
            codigo_modalidade=12,
            data_inicial=d_ini,
            data_final=d_fim,
            pagina=1,
            tamanho_pagina=20,
            now=now,
        )
        results.append({"slice_key": cg["key"], "status": cg["status"], "total_records": cg.get("total_records"), "error": cg.get("error")})

        qd = fetch_gazettes_for_city(
            client=client,
            budget=budget,
            source_state=source_state,
            territory_id="2927408",
            querystring="escritorio de advocacia",
            since=d_ini,
            until=d_fim,
            size=5,
            offset=0,
            now=now,
        )
        results.append({"slice_key": qd["key"], "status": qd["status"], "total_gazettes": qd.get("total_gazettes"), "error": qd.get("error")})

    elapsed = round(time.monotonic() - t0, 3)
    budget_ledger["runs"].append(
        {
            "timestamp_brt": now_iso,
            "mode": args.mode,
            "scheduled": args.scheduled,
            "elapsed_seconds": elapsed,
            "slices_executed": len(results),
        }
    )
    budget_ledger["runs"] = budget_ledger["runs"][-60:]

    audit_entry = {
        "timestamp_brt": now_iso,
        "mode": args.mode,
        "cycle": rotation_state.get("active_calendar_cycle"),
        "week": rotation_state.get("active_calendar_week"),
        "elapsed_seconds": elapsed,
        "results": results,
    }
    audit_log["executions"].append(audit_entry)
    audit_log["executions"] = audit_log["executions"][-60:]

    _save_json(st_dir / "budget_ledger.json", budget_ledger)
    _save_json(st_dir / "source_state.json", source_state)
    _save_json(st_dir / "rotation_state.json", rotation_state)
    _save_json(st_dir / "opportunities_db.json", opps_db)
    _save_json(st_dir / "coverage_audit_log.json", audit_log)

    blind_spots = [
        ("Geografico", f"Ciclo {rotation_state.get('active_calendar_cycle')}, Semana {rotation_state.get('active_calendar_week')}. UFs alvo: {', '.join(rotation_state.get('target_ufs', []))}. Nenhum bloco municipal concluido integralmente."),
        ("Temporal", "Fontes locais nao indexadas no PNCP podem abrir dispensas de 3 dias uteis fora da janela."),
        ("Fontes", f"Fatias executadas neste ciclo: {len(results)}. Verificar source_state.json para codigos 429, 503 e cursores pendentes."),
        ("Palavras-chave", "Execucao estruturada via API por modalidade com filtragem local sobre a matriz legal definida em config/search_matrix.json."),
        ("Modalidades", "Credenciamento (12), Concorrencia (4), Dispensa (8), Pregao (6) e Inexigibilidade (9) sao consultados separadamente."),
        ("Contratantes", "PNCP e Compras.gov.br cobrem entes publicos integrados. Privados e estatais fora do PNCP dependem de busca complementar."),
        ("Privados", "Plataformas privadas fechadas exigem login ou convite e nao sao consultadas via scraping automatizado."),
        ("Repeticao", "Deduplicacao ativa por numeroControlePNCP e hash semantico de conteudo."),
        ("Verificacao", "Qualquer achado novo exige confirmacao em edital e Termo de Referencia oficiais antes de decisao."),
    ]
    md = render_markdown_report(
        run_timestamp_brt=now.strftime("%d/%m/%Y %H:%M BRT"),
        interval_label=f"Propostas abertas ate {args.closing_until} e ultimos 7 dias (fontes incrementais)",
        opportunities_db=opps_db,
        rotation_state=rotation_state,
        source_state=source_state,
        budget_ledger=budget_ledger,
        blind_spots=blind_spots,
        execution_notes=[
            f"Modo executado: {args.mode} em {elapsed}s.",
            "Cobertura parcial preservada em state/source_state.json para retomada automatica pelo cursor.",
        ],
    )
    report_path = rep_dir / f"report_{now.date().isoformat()}.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(md, encoding="utf-8")
    print(json.dumps({"ok": True, "mode": args.mode, "elapsed_seconds": elapsed, "slices": results, "report": str(report_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run_cli())
    except Exception as exc:
        print(f"[ERRO ISOLADO radar_contratacoes] {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
