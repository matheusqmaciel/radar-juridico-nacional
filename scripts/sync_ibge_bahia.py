"""Sincroniza oficialmente todos os 417 municipios da Bahia via API oficial do IBGE."""
import sys
from pathlib import Path
import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from database.db import RadarDatabase, now_bahia_iso

IBGE_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/29/municipios"


def sync_all_417_bahia_municipalities(db_path: Path = ROOT / "data/radar.db") -> int:
    resp = requests.get(IBGE_URL, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    db = RadarDatabase(db_path)
    db.init_schema()
    ts = now_bahia_iso()
    with db.conn:
        for item in data:
            ibge_code = str(item["id"])
            name = item["nome"]
            region = (item.get("microrregiao") or {}).get("nome", "Bahia")
            db.conn.execute(
                """INSERT INTO bahia_territories (
                    ibge_code, municipality, region, official_portal_url, gazette_source,
                    monitoring_mechanism, frequency, last_success_at, coverage_status, gaps
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ibge_code) DO UPDATE SET
                    municipality=excluded.municipality,
                    region=excluded.region,
                    last_success_at=excluded.last_success_at""",
                (
                    ibge_code, name, region, None, "Diario Oficial dos Municipios BA / Querido Diario / PNCP",
                    "agregador_oficial_e_pncp", "semanal_sabado", ts, "cobertura_parcial",
                    "Monitorado via agregadores oficiais (coletor municipal direto pendente)",
                ),
            )
    db.close()
    return len(data)


if __name__ == "__main__":
    total = sync_all_417_bahia_municipalities()
    print(f"Sincronizados {total} municipios oficiais da Bahia via IBGE.")
