"""Avaliacao de aderencia, urgencia e controle anti-repeticao de alertas.

Regra obrigatoria: desconhecimento de qualificacao ou atestado pessoal nunca
autoriza reduzir aderencia nem declarar inelegibilidade; registrar 'a confirmar com Matheus'.
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any, Optional

from .exclusions import normalize_text

BRT = timezone(timedelta(hours=-3))

HIGH_AFFINITY_AREAS = {
    "administrativo",
    "publico",
    "municipal",
    "eleitoral",
    "reurb",
    "regularizacao fundiaria",
    "direito digital",
    "lgpd",
    "licitacoes e contratos",
}

MEDIUM_AFFINITY_AREAS = {
    "tributario",
    "trabalhista",
    "consumidor",
    "civil",
    "processual civil",
    "treinamento juridico",
    "compliance",
    "siga/tcm-ba",
}


def compute_urgency(deadline_iso: Optional[str], now: Optional[datetime] = None) -> str:
    """Critica <= 72h, alta 4 a 7 dias, media 8 a 15 dias, baixa > 15 dias ou sem prazo."""
    if not deadline_iso:
        return "baixa"
    ref = now or datetime.now(BRT)
    try:
        clean = deadline_iso.strip()
        if len(clean) == 10:
            dt = datetime.fromisoformat(f"{clean}T23:59:00").replace(tzinfo=BRT)
        else:
            dt = datetime.fromisoformat(clean)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=BRT)
    except ValueError:
        return "baixa"

    hours = (dt - ref).total_seconds() / 3600.0
    if hours <= 72.0:
        return "critica"
    days = hours / 24.0
    if days <= 7.0:
        return "alta"
    if days <= 15.0:
        return "media"
    return "baixa"


def assess_affinity(objeto: str, areas: list[str], unknown_attestations: Optional[list[str]] = None) -> tuple[str, str, str]:
    """Classifica aderencia exclusivamente pelo objeto e experiencia conhecida.

    Retorna (aderencia: alta|media|baixa, justificativa, status_habilitacao).
    """
    area_set = {normalize_text(a) for a in areas}
    text = normalize_text(objeto)

    high_hits = [a for a in HIGH_AFFINITY_AREAS if a in area_set or a in text]
    med_hits = [a for a in MEDIUM_AFFINITY_AREAS if a in area_set or a in text]

    if "siga" in text and "tcm" in text:
        level = "media"
        reason = "Objeto predominantemente operacional de alimentacao/transmissao ao SIGA/TCM-BA, afim a gestao publica municipal."
    elif high_hits:
        level = "alta"
        reason = f"Alinhamento direto com experiencia conhecida: {', '.join(sorted(high_hits))}."
    elif med_hits:
        level = "media"
        reason = f"Alinhamento com areas de atuacao conhecidas: {', '.join(sorted(med_hits))}."
    else:
        level = "baixa"
        reason = "Tema fora das areas de experiencia principal informadas, mantido por interesse nacional geral."

    if unknown_attestations:
        hab = f"a confirmar com Matheus ({', '.join(unknown_attestations)}). Desconhecimento nao implica inelegibilidade."
    else:
        hab = "a confirmar com Matheus mediante conferencia documental integral."
    return level, reason, hab


def should_emit_alert(
    alert_history: dict[str, Any],
    *,
    canonical_id: str,
    version: int,
    urgency: str,
    is_new: bool,
    material_change: bool,
    viability_changed: bool = False,
) -> tuple[bool, str]:
    """Evita repetir diariamente o mesmo alerta critico sem mudanca ou mudanca de faixa."""
    prev = alert_history.get(canonical_id)
    if prev is None:
        if is_new or urgency == "critica":
            return True, "Oportunidade nova ou ingresso inicial em faixa critica."
        return False, "Sem gatilho inicial de notificacao."

    if int(prev.get("version", 0)) != int(version) and material_change:
        return True, "Alteracao material detectada (nova versao)."
    if viability_changed:
        return True, "Mudanca relevante de viabilidade."
    if urgency == "critica" and prev.get("urgency") != "critica":
        return True, "Prazo ingressou em faixa critica (ate 72h)."
    return False, "Alerta ja enviado para esta versao e faixa de urgencia."


def mark_alert_sent(alert_history: dict[str, Any], canonical_id: str, version: int, urgency: str, reason: str, now_iso: str) -> None:
    alert_history[canonical_id] = {
        "version": version,
        "urgency": urgency,
        "reason": reason,
        "sent_at": now_iso,
    }
