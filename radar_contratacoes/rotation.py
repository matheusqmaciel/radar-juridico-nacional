"""Controle de rodizio das 3 camadas (UF semanal ancora 25/11/2026 + IBGE Tiers 1-3).

Nao avanca artificialmente o registro de cobertura apenas porque a semana terminou.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

ANCHOR_DATE = date(2026, 11, 25)

WEEK_UFS = {
    1: ["SP", "RJ", "MG", "PR", "SC", "RS"],
    2: ["BA", "PE", "CE", "MA", "PB", "RN", "PI"],
    3: ["AL", "SE", "DF", "GO", "MT", "MS"],
    4: ["AC", "AM", "AP", "PA", "RO", "RR", "TO"],
}


def get_calendar_cycle_position(ref_date: date, anchor: date = ANCHOR_DATE) -> dict[str, Any]:
    delta_days = (ref_date - anchor).days
    if delta_days < 0:
        cycle = 1
        week = 1
        week_start = anchor
    else:
        total_weeks = delta_days // 7
        cycle = (total_weeks // 4) + 1
        week = (total_weeks % 4) + 1
        week_start = anchor + timedelta(days=total_weeks * 7)
    week_end = week_start + timedelta(days=6)
    return {
        "anchor_date": anchor.isoformat(),
        "reference_date": ref_date.isoformat(),
        "calendar_cycle": cycle,
        "calendar_week": week,
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "target_ufs": list(WEEK_UFS[week]),
        "always_included": ["UNIAO"],
        "excluded_ufs": ["ES"],
        "tier2_block": "A" if cycle % 2 == 1 else "B",
    }


def can_mark_week_complete(uf_statuses: dict[str, str], target_ufs: list[str]) -> tuple[bool, list[str]]:
    """So autoriza encerrar a semana quando TODAS as UFs-alvo estiverem concluidas sem pendencia."""
    done_values = {"consulta_concluida_com_resultados", "consulta_concluida_sem_resultados"}
    pending = [uf for uf in target_ufs if uf_statuses.get(uf) not in done_values]
    return len(pending) == 0, pending


def carry_over_pending(rotation_state: dict[str, Any], ref_date: date) -> dict[str, Any]:
    """Atualiza a semana de calendario preservando integralmente lacunas de semanas anteriores."""
    pos = get_calendar_cycle_position(ref_date)
    prev_cycle = rotation_state.get("active_calendar_cycle")
    prev_week = rotation_state.get("active_calendar_week")
    pending_backlog = list(rotation_state.get("pending_backlog", []))

    if prev_cycle is not None and (prev_cycle != pos["calendar_cycle"] or prev_week != pos["calendar_week"]):
        prev_ufs = rotation_state.get("current_week_uf_status", {})
        target = WEEK_UFS.get(int(prev_week), [])
        complete, missing = can_mark_week_complete(prev_ufs, target)
        if not complete:
            pending_backlog.append(
                {
                    "cycle": prev_cycle,
                    "week": prev_week,
                    "pending_ufs": missing,
                    "reason": "Virada de calendario sem conclusao integral da cobertura.",
                }
            )
        rotation_state["current_week_uf_status"] = {uf: "analise_pendente" for uf in pos["target_ufs"]}

    rotation_state["active_calendar_cycle"] = pos["calendar_cycle"]
    rotation_state["active_calendar_week"] = pos["calendar_week"]
    rotation_state["week_start"] = pos["week_start"]
    rotation_state["week_end"] = pos["week_end"]
    rotation_state["target_ufs"] = pos["target_ufs"]
    rotation_state["tier2_active_block"] = pos["tier2_block"]
    rotation_state["pending_backlog"] = pending_backlog
    return rotation_state
