import json
from pathlib import Path
from typing import Any, Dict, List
from database.db import RadarDatabase, now_bahia_iso
from monitoring.deadlines import evaluate_deadline_alerts

SCHEMA_VERSION = "1.0.0"


def generate_all_outputs(db: RadarDatabase, run_id: str, output_dir: Path, run_stats: Dict[str, Any]) -> Dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = now_bahia_iso()

    opportunities = [dict(r) for r in db.conn.execute("SELECT * FROM opportunities WHERE is_excluded = 0 ORDER BY last_changed_at DESC").fetchall()]
    monitored = [dict(r) for r in db.conn.execute("SELECT * FROM monitored_contests WHERE active = 1").fetchall()]
    sources = [dict(r) for r in db.conn.execute("SELECT * FROM sources_registry ORDER BY priority_tier, source_id").fetchall()]
    failures = [dict(r) for r in db.conn.execute("SELECT * FROM source_failures WHERE recovered = 0 ORDER BY occurred_at DESC").fetchall()]
    deadlines_raw = [dict(r) for r in db.conn.execute("SELECT * FROM deadlines WHERE active = 1").fetchall()]
    deadlines_eval = evaluate_deadline_alerts(deadlines_raw)
    bahia_terr = [dict(r) for r in db.conn.execute("SELECT * FROM bahia_territories").fetchall()]

    new_opps = [
        o for o in opportunities
        if db.conn.execute(
            "SELECT 1 FROM opportunity_history WHERE opportunity_id = ? AND run_id = ? AND event_type = 'nova_oportunidade'",
            (o["opportunity_id"], run_id),
        ).fetchone()
    ]
    moved_opps = [
        o for o in opportunities
        if db.conn.execute(
            "SELECT 1 FROM opportunity_history WHERE opportunity_id = ? AND run_id = ? AND event_type != 'nova_oportunidade'",
            (o["opportunity_id"], run_id),
        ).fetchone()
    ]

    critical_alerts = [d for d in deadlines_eval if d["severity"] == "critico"]
    teaching_opps = [o for o in opportunities if o["is_teaching"]]
    bahia_opps = [o for o in opportunities if o["is_bahia"]]
    open_opps = [o for o in opportunities if o["temporal_status"] in ("Inscricoes abertas", "Inscricoes encerrando", "Inscricoes futuras")]
    prep_opps = [o for o in opportunities if o["temporal_status"] in ("Preparacao", "Autorizado", "Comissao constituida", "Banca definida", "Regulamento publicado", "Em andamento")]

    coverage_summary = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "generated_at": ts,
        "total_sources_registered": len(sources),
        "by_status": {},
        "bahia_municipalities_registered": len(bahia_terr),
        "bahia_municipalities_total_ibge": 417,
        "sources": sources,
    }
    for s in sources:
        st = s["status"]
        coverage_summary["by_status"][st] = coverage_summary["by_status"].get(st, 0) + 1

    files_data = {
        "execution_status.json": {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "generated_at": ts,
            "status": run_stats.get("status", "completed"),
            "stats": run_stats,
        },
        "new_opportunities.json": {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "generated_at": ts,
            "count": len(new_opps),
            "items": new_opps,
        },
        "monitored_contests.json": {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "generated_at": ts,
            "count": len(monitored),
            "items": monitored,
        },
        "upcoming_deadlines.json": {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "generated_at": ts,
            "count": len(deadlines_eval),
            "items": deadlines_eval,
        },
        "coverage_status.json": coverage_summary,
        "failed_sources.json": {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "generated_at": ts,
            "unrecovered_count": len(failures),
            "items": failures,
        },
        "weekly_audit.json": {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "generated_at": ts,
            "sources_total": len(sources),
            "unrecovered_failures": len(failures),
            "opportunities_active": len(opportunities),
            "bahia_municipalities_synced": len(bahia_terr),
            "trf_audit_targets": ["TRF1", "TRF2", "TRF3", "TRF4", "TRF5", "TRF6"],
        },
        "latest_report.json": {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "generated_at": ts,
            "status": run_stats.get("status", "completed"),
            "sections": {
                "A_alertas_criticos": critical_alerts,
                "B_concursos_inscritos": monitored,
                "C_novas_oportunidades": new_opps,
                "D_movimentacoes": moved_opps,
                "E_inscricoes_e_prazos": open_opps,
                "F_docencia_juridica": teaching_opps,
                "G_bahia": bahia_opps,
                "H_em_preparacao": prep_opps,
                "I_auditoria_cobertura": {
                    "previstas": run_stats.get("sources_planned", 0),
                    "consultadas": run_stats.get("sources_attempted", 0),
                    "sucesso": run_stats.get("sources_succeeded", 0),
                    "parciais": run_stats.get("sources_partial", 0),
                    "falhas": run_stats.get("sources_failed", 0),
                    "falhas_nao_recuperadas": len(failures),
                },
            },
        },
    }

    written: Dict[str, Path] = {}
    for fname, payload in files_data.items():
        p = output_dir / fname
        p.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        written[fname] = p

    # latest_report.md (sem travessao nem ponto e virgula)
    md_lines = [
        f"# Radar Juridico Brasil (Relatorio Diario)",
        f"Execucao: `{run_id}` | Atualizado em: {ts} (America/Bahia)",
        "",
        "## A. Alertas Criticos",
    ]
    if critical_alerts:
        for a in critical_alerts:
            md_lines.append(f"- {a['description']} (vence em {a['due_at']}, faltam {a['days_remaining']} dias)")
    else:
        md_lines.append("Nenhum alerta critico de prazo nas proximas 48 horas nas fontes verificadas.")

    md_lines += ["", "## B. Concursos nos Quais Estou Inscrito"]
    for m in monitored:
        md_lines.append(
            f"- **{m['institution']} ({m['role']})**, Banca {m['banca']}, Edital {m['edital_number']}. "
            f"Inscricoes: {m['registration_start']} a {m['registration_end']}. Prova prevista: {m['exam_date']}. "
            f"Remuneracao inicial: R$ {m['salary_initial_brl']:,.2f}. Link oficial: {m['official_url']}. "
            f"Observacao: {m['auth_portal_note']}."
        )

    md_lines += ["", "## C. Novas Oportunidades Confirmadas"]
    if new_opps:
        for o in new_opps:
            md_lines.append(
                f"- **{o['institution']} ({o['role']})** [{o['priority_level']} | {o['eligibility_status']} | {o['temporal_status']} | {o['reliability_status']}]. "
                f"Link: {o['official_url'] or 'Pendente'}"
            )
    else:
        md_lines.append("Nenhuma nova oportunidade identificada desde a ultima execucao nas fontes efetivamente consultadas.")

    md_lines += ["", "## D. Movimentacoes de Concursos Ja Conhecidos"]
    if moved_opps:
        for o in moved_opps:
            md_lines.append(f"- **{o['institution']} ({o['role']})**: situacao atual {o['temporal_status']}. Link: {o['official_url']}")
    else:
        md_lines.append("Nenhuma alteracao detectada em concursos ja registrados nesta execucao.")

    md_lines += ["", "## E. Inscricoes Abertas e Prazos Proximos"]
    if deadlines_eval:
        for d in deadlines_eval:
            md_lines.append(f"- {d['description']} (prazo: {d['due_at']}, faltam {d['days_remaining']} dias)")
    else:
        md_lines.append("Nenhum prazo ativo cadastrado.")

    md_lines += ["", "## F. Docencia Juridica"]
    if teaching_opps:
        for o in teaching_opps:
            md_lines.append(f"- **{o['institution']} ({o['role']})**, {o['municipality'] or ''}/{o['uf'] or ''}, situacao: {o['temporal_status']}. Link: {o['official_url']}")
    else:
        md_lines.append("Nenhuma oportunidade docente ativa identificada nesta rodada.")

    md_lines += ["", "## G. Bahia"]
    if bahia_opps:
        for o in bahia_opps:
            md_lines.append(f"- **{o['institution']} ({o['role']})**, situacao: {o['temporal_status']}, confiabilidade: {o['reliability_status']}. Link: {o['official_url']}")
    else:
        md_lines.append("Nenhuma novidade adicional para a Bahia nesta rodada.")

    md_lines += ["", "## H. Concursos em Preparacao"]
    if prep_opps:
        for o in prep_opps:
            md_lines.append(f"- **{o['institution']} ({o['role']})**: {o['temporal_status']} ({o['reliability_status']}). Link: {o['official_url']}")
    else:
        md_lines.append("Nenhum concurso em preparacao registrado.")

    md_lines += [
        "",
        "## I. Auditoria de Cobertura",
        f"- Fontes previstas: {run_stats.get('sources_planned', 0)}",
        f"- Fontes efetivamente consultadas: {run_stats.get('sources_attempted', 0)}",
        f"- Fontes com sucesso: {run_stats.get('sources_succeeded', 0)}",
        f"- Fontes parcialmente verificadas: {run_stats.get('sources_partial', 0)}",
        f"- Fontes com falha: {run_stats.get('sources_failed', 0)}",
        f"- Municipios da Bahia cadastrados no banco: {len(bahia_terr)} de 417 (sincronizacao completa via scripts/sync_ibge_bahia.py na primeira execucao online)",
    ]

    md_path = output_dir / "latest_report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    written["latest_report.md"] = md_path
    return written
