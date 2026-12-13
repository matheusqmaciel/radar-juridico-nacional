"""Identificacao canonica, deduplicacao e deteccao de mudanca de conteudo vs layout."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Optional

from .exclusions import normalize_text

CONTENT_FIELDS = (
    "objeto",
    "modalidade_numero",
    "prazo_e_fuso",
    "valor_estimado",
    "situacao_fonte",
    "data_atualizacao_fonte",
    "regime_legal",
    "document_hashes",
)


def build_canonical_id(
    *,
    numero_controle_pncp: Optional[str] = None,
    contratante: str = "",
    processo: str = "",
    modalidade_numero: str = "",
    ano: str = "",
) -> str:
    if numero_controle_pncp and numero_controle_pncp.strip():
        return f"pncp:{numero_controle_pncp.strip()}"
    parts = [
        normalize_text(contratante),
        normalize_text(processo),
        normalize_text(modalidade_numero),
        normalize_text(str(ano)),
    ]
    digest = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]
    return f"alt:{digest}"


def compute_semantic_content_hash(record_dict: dict[str, Any]) -> str:
    """Ignora campos volateis ou de layout/HTML para detectar mudancas materiais."""
    canonical_payload = {}
    for key in CONTENT_FIELDS:
        val = record_dict.get(key)
        if isinstance(val, str):
            canonical_payload[key] = normalize_text(val)
        elif isinstance(val, dict):
            canonical_payload[key] = {str(k): str(v) for k, v in sorted(val.items())}
        else:
            canonical_payload[key] = val
    encoded = json.dumps(canonical_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def strip_html_layout(html: str) -> str:
    """Remove tags, scripts, estilos, nonces e timestamps triviais para hash de pagina."""
    cleaned = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    cleaned = re.sub(r"<!--.*?-->", " ", cleaned, flags=re.S)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return normalize_text(cleaned)


def upsert_opportunity(
    db: dict[str, dict[str, Any]],
    incoming: dict[str, Any],
    now_iso: str,
) -> tuple[str, dict[str, Any], list[str]]:
    """Insere ou atualiza registro preservando historico e detectando alteracoes materiais.

    Retorna (status: 'new' | 'updated' | 'unchanged', registro_salvo, campos_alterados).
    """
    cid = incoming["canonical_id"]
    new_hash = compute_semantic_content_hash(incoming)
    incoming["content_hash"] = new_hash
    incoming["last_checked_at"] = now_iso

    existing = db.get(cid)
    if not existing:
        incoming.setdefault("first_seen_at", now_iso)
        incoming["version"] = 1
        db[cid] = incoming
        return "new", incoming, []

    old_hash = existing.get("content_hash") or compute_semantic_content_hash(existing)
    if old_hash == new_hash:
        existing["last_checked_at"] = now_iso
        return "unchanged", existing, []

    changed = [f for f in CONTENT_FIELDS if existing.get(f) != incoming.get(f)]
    incoming["first_seen_at"] = existing.get("first_seen_at") or now_iso
    incoming["version"] = int(existing.get("version", 1)) + 1
    history = list(existing.get("change_history", []))
    history.append(
        {
            "at": now_iso,
            "from_version": int(existing.get("version", 1)),
            "to_version": incoming["version"],
            "changed_fields": changed,
        }
    )
    incoming["change_history"] = history[-20:]
    db[cid] = incoming
    return "updated", incoming, changed
