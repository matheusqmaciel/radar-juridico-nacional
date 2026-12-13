"""Aplicacao estrita das exclusoes expressas da Secao 8.

Exclusoes de processos especificos nunca sao ampliadas automaticamente para
outros certames do mesmo municipio. A restricao a Germano Construcao Ltda
impede apenas parceria/consorcio/subcontratacao com essa empresa, nao o certame.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Optional


def normalize_text(value: str) -> str:
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_like = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", ascii_like.lower()).strip()


class ExclusionChecker:
    def __init__(self, config: dict[str, Any]) -> None:
        self.excluded_ufs = {u.upper() for u in config.get("excluded_ufs", [])}
        self.excluded_pncp_ids = {p.strip() for p in config.get("excluded_pncp_ids", [])}
        self.excluded_entities = [
            {
                "label": item["label"],
                "uf": (item.get("uf") or "").upper(),
                "tokens": [normalize_text(t) for t in item["match_tokens"]],
                "scope_keywords": [normalize_text(k) for k in item.get("scope_keywords", [])],
            }
            for item in config.get("excluded_entities", [])
        ]
        self.excluded_specific_processes = config.get("excluded_specific_processes", [])
        self.blocked_partners = [
            {
                "name": p["name"],
                "tokens": [normalize_text(t) for t in p["match_tokens"]],
                "reason": p["reason"],
            }
            for p in config.get("blocked_partners", [])
        ]

    def check_opportunity(
        self,
        *,
        pncp_id: Optional[str] = None,
        uf: str = "",
        municipio: str = "",
        contratante: str = "",
        objeto: str = "",
        modalidade_numero: str = "",
        processo: str = "",
    ) -> Optional[str]:
        uf_up = (uf or "").strip().upper()
        if uf_up in self.excluded_ufs:
            return f"UF excluida expressamente: {uf_up}"

        pncp_clean = (pncp_id or "").strip()
        if pncp_clean and pncp_clean in self.excluded_pncp_ids:
            return f"Processo PNCP excluido expressamente: {pncp_clean}"

        org_norm = normalize_text(contratante)
        mun_norm = normalize_text(municipio)
        obj_norm = normalize_text(objeto)
        mod_norm = normalize_text(modalidade_numero)
        proc_norm = normalize_text(processo)
        combined_ref = f"{org_norm} {mun_norm}"

        for ent in self.excluded_entities:
            if ent["uf"] and uf_up and ent["uf"] != uf_up:
                continue
            if any(tok in combined_ref for tok in ent["tokens"]):
                if not ent["scope_keywords"] or any(sk in obj_norm for sk in ent["scope_keywords"]):
                    return f"Entidade/escopo excluido expressamente: {ent['label']}"

        for spec in self.excluded_specific_processes:
            spec_uf = (spec.get("uf") or "").upper()
            if spec_uf and uf_up and spec_uf != uf_up:
                continue
            ent_tokens = [normalize_text(t) for t in spec.get("entity_tokens", [])]
            if not any(tok in combined_ref for tok in ent_tokens):
                continue
            for p_id in spec.get("pncp_ids", []):
                if pncp_clean and pncp_clean == p_id.strip():
                    return f"Processo especifico excluido: {spec['label']}"
            proc_tokens = [normalize_text(t) for t in spec.get("process_tokens", [])]
            mod_tokens = [normalize_text(t) for t in spec.get("modality_tokens", [])]
            hay = f"{mod_norm} {proc_norm} {obj_norm}"
            has_proc = any(pt in hay for pt in proc_tokens) if proc_tokens else False
            has_mod = any(mt in hay for mt in mod_tokens) if mod_tokens else False
            if has_proc or (has_mod and not proc_tokens):
                return f"Processo especifico excluido: {spec['label']}"

        return None

    def is_blocked_partner(self, candidate_name: str) -> Optional[str]:
        norm_name = normalize_text(candidate_name)
        for partner in self.blocked_partners:
            if any(tok in norm_name for tok in partner["tokens"]):
                return f"Parceiro vedado ({partner['name']}): {partner['reason']}"
        return None
