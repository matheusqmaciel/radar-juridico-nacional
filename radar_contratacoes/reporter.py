"""Gerador de relatorio Markdown sem travessao, meia-risca ou ponto e virgula."""
from __future__ import annotations

from typing import Any

TABLE_HEADER = (
    "| # | Data do ato | Orgao/Empresa | Natureza | UF | Municipio | Objeto | Areas | "
    "Modalidade/numero | Prazo e fuso | Valor | Aderencia | Urgencia | Link oficial |"
)
TABLE_SEP = "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |"


def _clean_cell(value: Any, limit: int = 90) -> str:
    txt = str(value if value is not None else "Nao informado")
    txt = txt.replace("|", "/").replace("\n", " ").replace("\r", " ")
    txt = txt.replace("—", ",").replace("–", ",").replace(";", ",")
    txt = " ".join(txt.split())
    if len(txt) > limit:
        txt = txt[: limit - 3].rstrip() + "..."
    return txt


def render_markdown_report(
    *,
    run_timestamp_brt: str,
    interval_label: str,
    opportunities_db: dict[str, dict[str, Any]],
    rotation_state: dict[str, Any],
    source_state: dict[str, Any],
    budget_ledger: dict[str, Any],
    blind_spots: list[tuple[str, str]],
    execution_notes: list[str],
) -> str:
    records = list(opportunities_db.values())
    order_urg = {"critica": 0, "alta": 1, "media": 2, "baixa": 3}
    records.sort(key=lambda r: (order_urg.get(r.get("urgencia", "baixa"), 9), r.get("prazo_e_fuso", "")))

    open_recs = [r for r in records if r.get("categoria") == "oportunidade_aberta"]
    future_recs = [r for r in records if r.get("categoria") == "demanda_futura"]
    suspended_recs = [r for r in records if r.get("categoria") == "acompanhamento_suspenso_adiado"]
    lead_recs = [r for r in records if r.get("categoria") == "pista_nao_validada"]
    intel_recs = [r for r in records if r.get("categoria") == "inteligencia_de_mercado"]

    lines: list[str] = [
        f"# Radar de Contratacoes Juridicas (PJ), Relatorio de {run_timestamp_brt}",
        "",
        f"Janela consultada: {interval_label}. "
        f"Ciclo {rotation_state.get('active_calendar_cycle')}, Semana {rotation_state.get('active_calendar_week')} "
        f"(UFs alvo: {', '.join(rotation_state.get('target_ufs', []))}, mais Uniao, ES excluido). "
        "Escopo restrito a contratacao de pessoa juridica prestadora de servicos juridicos ou consultoria especializada, "
        "totalmente isolado do monitoramento de concursos.",
        "",
        "## 1. Tabela diaria de contratacoes (abertas e acompanhamentos ativos)",
        "",
        TABLE_HEADER,
        TABLE_SEP,
    ]

    table_items = open_recs + future_recs + suspended_recs
    if not table_items:
        lines.append("| 0 | N/A | Nenhuma oportunidade dentro do alcance pesquisado | N/A | N/A | N/A | Verificar limites de cobertura abaixo | N/A | N/A | N/A | N/A | N/A | N/A | N/A |")
    else:
        for idx, r in enumerate(table_items, 1):
            link = f"[Link oficial]({r['link_oficial']})" if r.get("link_oficial") else "Nao disponivel"
            areas = ", ".join(r.get("areas") or [])
            lines.append(
                f"| {idx} | {_clean_cell(r.get('data_ato'), 12)} | {_clean_cell(r.get('contratante'), 42)} | "
                f"{_clean_cell(r.get('natureza'), 16)} | {_clean_cell(r.get('uf'), 4)} | {_clean_cell(r.get('municipio'), 22)} | "
                f"{_clean_cell(r.get('objeto'), 72)} | {_clean_cell(areas, 30)} | {_clean_cell(r.get('modalidade_numero'), 28)} | "
                f"{_clean_cell(r.get('prazo_e_fuso'), 26)} | {_clean_cell(r.get('valor_exibicao'), 20)} | "
                f"{_clean_cell(r.get('aderencia'), 10)} | {_clean_cell(r.get('urgencia'), 10)} | {link} |"
            )

    lines.extend(["", "## 2. Destaques compactos (ate 5 itens)", ""])
    for r in (open_recs + future_recs)[:5]:
        confirm = ", ".join(r.get("pontos_a_confirmar") or ["a confirmar com Matheus"])
        lines.extend(
            [
                f"### {_clean_cell(r.get('contratante'), 60)} ({_clean_cell(r.get('modalidade_numero'), 40)})",
                f"- Vantagem concreta: {_clean_cell(r.get('vantagem_concreta') or r.get('justificativa_aderencia'), 260)}",
                f"- Obstaculo objetivo: {_clean_cell(r.get('obstaculo_objetivo') or 'Verificar clausulas tecnicas e operacionais no edital', 260)}",
                f"- Condicao presencial: {_clean_cell(r.get('status_presenca'), 50)} ({_clean_cell(r.get('justificativa_presenca'), 220)})",
                f"- Exigencia documental decisiva: {_clean_cell(r.get('exigencia_documental_decisiva') or r.get('habilitacao_documental'), 260)}",
                f"- Pontos a confirmar com Matheus: {_clean_cell(confirm, 260)}",
                f"- Proxima acao recomendada: {_clean_cell(r.get('proxima_acao') or 'Revisar edital e TR integrais antes de qualquer decisao', 220)}",
                "",
            ]
        )

    def _section_list(title: str, items: list[dict[str, Any]], empty_msg: str) -> None:
        lines.extend([f"## {title}", ""])
        if not items:
            lines.append(empty_msg)
        else:
            for it in items:
                link = f" ([fonte oficial]({it['link_oficial']}))" if it.get("link_oficial") else ""
                lines.append(
                    f"- **{_clean_cell(it.get('contratante'), 55)}** ({_clean_cell(it.get('uf'), 4)}, "
                    f"{_clean_cell(it.get('modalidade_numero'), 36)}): {_clean_cell(it.get('objeto'), 150)}. "
                    f"Prazo/status: {_clean_cell(it.get('prazo_e_fuso'), 40)}. Valor: {_clean_cell(it.get('valor_exibicao'), 24)}.{link}"
                )
        lines.append("")

    _section_list("3. Demandas futuras e preparatorias", future_recs, "Nenhuma demanda futura registrada nesta execucao.")
    _section_list("4. Acompanhamentos suspensos ou adiados", suspended_recs, "Nenhum processo adiado ou suspenso em acompanhamento.")
    _section_list("5. Pistas ainda nao validadas", lead_recs, "Nenhuma pista nao validada pendente nesta execucao.")
    _section_list("6. Inteligencia de mercado (contratos assinados e inexigibilidades)", intel_recs, "Nenhum item de inteligencia de mercado registrado nesta execucao.")

    lines.extend(["## 7. Auditoria de cobertura, orcamento e falhas", ""])
    for note in execution_notes:
        lines.append(f"- {_clean_cell(note, 320)}")
    lines.append("")
    for svc, st in sorted(budget_ledger.get("services", {}).items()):
        lines.append(
            f"- Consumo **{svc}**: execucao atual = {st.get('current_run_used', 0)}, "
            f"acumulado mensal modulo = {st.get('monthly_module_used', 0)}, bytes = {st.get('total_bytes', 0)}."
        )
    lines.append("")
    lines.extend(["## 8. Nove pontos cegos", ""])
    for i, (label, answer) in enumerate(blind_spots, 1):
        lines.append(f"{i}. **{label}:** {_clean_cell(answer, 320)}")
    lines.append("")
    return "\n".join(lines)
