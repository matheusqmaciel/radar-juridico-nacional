import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from database.db import RadarDatabase

if __name__ == "__main__":
    db = RadarDatabase(ROOT / "data/radar.db")
    ok, msg = db.check_integrity()
    if not ok:
        raise SystemExit(f"Falha de integridade SQLite: {msg}")
    dest = db.backup(ROOT / "data/backups")
    db.compact()
    db.close()
    print(f"Backup verificado criado em {dest}")
