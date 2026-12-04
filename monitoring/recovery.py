from datetime import datetime, timedelta
from typing import Optional, Tuple
from zoneinfo import ZoneInfo
from database.db import RadarDatabase

TZ_BAHIA = ZoneInfo("America/Bahia")


def compute_recovery_window(
    db: RadarDatabase,
    default_rolling_days: int = 14,
    initial_start: str = "2026-11-15",
    reference_dt: Optional[datetime] = None,
) -> Tuple[str, str, bool]:
    now = reference_dt or datetime.now(TZ_BAHIA)
    row = db.conn.execute(
        "SELECT finished_at FROM execution_runs WHERE status = 'completed' ORDER BY finished_at DESC LIMIT 1"
    ).fetchone()

    if not row or not row["finished_at"]:
        return (initial_start, now.date().isoformat(), True)

    last_ok = datetime.fromisoformat(row["finished_at"])
    gap_days = (now.date() - last_ok.date()).days
    window_days = max(default_rolling_days, gap_days + 2)
    start_date = (now.date() - timedelta(days=window_days)).isoformat()
    is_recovery = gap_days > 1
    return (start_date, now.date().isoformat(), is_recovery)
