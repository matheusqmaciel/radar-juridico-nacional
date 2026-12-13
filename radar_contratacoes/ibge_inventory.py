"""Construcao e leitura do inventario oficial IBGE (Censo 2022, Tabela 4714)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

STATE_CAPITALS_IBGE = {
    "1100205", "1200401", "1302603", "1400100", "1501402", "1600303", "1721000",
    "2111300", "2211001", "2304400", "2408102", "2507507", "2611606", "2704302",
    "2800308", "2927408", "3106200", "3205309", "3304557", "3550308", "4106902",
    "4205407", "4314902", "5002704", "5103403", "5208707", "5300108",
}


def build_inventory_from_ibge_4714(raw_payload: list[dict[str, Any]], excluded_ufs: set[str] | None = None) -> dict[str, Any]:
    """Classifica todos os municipios oficiais em Tier 1, Tier 2 (A/B) e Tier 3 (13 blocos)."""
    excl = {u.upper() for u in (excluded_ufs or {"ES"})}
    series = raw_payload[0]["resultados"][0]["series"]
    rows: list[dict[str, Any]] = []

    for item in series:
        loc = item["localidade"]
        code = str(loc["id"]).zfill(7)
        full_name = loc["nome"]
        m = re.match(r"^(.*)\s*-\s*([A-Z]{2})$", full_name)
        name, uf = (m.group(1).strip(), m.group(2).strip()) if m else (full_name, "")
        pop_raw = item["serie"].get("2022", "0")
        pop = int(pop_raw) if str(pop_raw).isdigit() else 0
        is_capital = code in STATE_CAPITALS_IBGE
        rows.append(
            {
                "ibge": code,
                "nome": name,
                "uf": uf,
                "populacao_2022": pop,
                "capital": is_capital,
                "excluded_by_uf": uf in excl,
                "tier": None,
                "block": None,
            }
        )

    rows.sort(key=lambda r: r["ibge"])

    tier1 = []
    tier2 = []
    tier3 = []
    excluded_count = 0

    for r in rows:
        if r["excluded_by_uf"]:
            r["tier"] = "EXCLUIDO_UF"
            r["block"] = "EXCLUIDO"
            excluded_count += 1
            continue
        if r["capital"] or r["populacao_2022"] > 500_000:
            r["tier"] = "Tier1"
            r["block"] = f"UF_{r['uf']}"
            tier1.append(r)
        elif r["populacao_2022"] >= 100_000:
            r["tier"] = "Tier2"
            tier2.append(r)
        else:
            r["tier"] = "Tier3"
            tier3.append(r)

    # Tier 2 dividido em blocos A/B alternados por UF e ordenados por codigo IBGE
    tier2_sorted = sorted(tier2, key=lambda r: (r["uf"], r["ibge"]))
    for idx, r in enumerate(tier2_sorted):
        r["block"] = "A" if idx % 2 == 0 else "B"

    # Tier 3 ordenado por codigo IBGE e dividido em 13 blocos nacionais balanceados
    tier3_sorted = sorted(tier3, key=lambda r: r["ibge"])
    n3 = len(tier3_sorted)
    base, rem = divmod(n3, 13)
    pos = 0
    block_counts: dict[str, int] = {}
    for b in range(1, 14):
        size = base + (1 if b <= rem else 0)
        label = f"B{b:02d}"
        for r in tier3_sorted[pos : pos + size]:
            r["block"] = label
        block_counts[label] = size
        pos += size

    return {
        "inventory_version": "ibge_censo2022_tabela4714_v1",
        "source_name": "IBGE API de Servico de Dados, Agregado 4714, Variavel 93 (Populacao Residente)",
        "source_url": "https://servicodados.ibge.gov.br/api/v3/agregados/4714/periodos/2022/variaveis/93?localidades=N6[all]",
        "reference_year": 2022,
        "excluded_ufs": sorted(excl),
        "note": "Inventario criado nao equivale a municipio pesquisado.",
        "summary": {
            "total_brazil_municipalities": len(rows),
            "excluded_uf_municipalities": excluded_count,
            "active_municipalities": len(tier1) + len(tier2) + len(tier3),
            "tier1_count": len(tier1),
            "tier2_total": len(tier2),
            "tier2_block_a": sum(1 for r in tier2 if r["block"] == "A"),
            "tier2_block_b": sum(1 for r in tier2 if r["block"] == "B"),
            "tier3_total": len(tier3),
            "tier3_blocks_count": 13,
            "tier3_block_sizes": block_counts,
        },
        "municipalities": rows,
    }


def save_inventory(data: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
