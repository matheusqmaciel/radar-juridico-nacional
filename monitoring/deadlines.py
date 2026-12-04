from datetime import datetime, date
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

TZ_BAHIA = ZoneInfo("America/Bahia")
REMINDER_MARKS = [15, 7, 3, 1, 0]


def compute_days_remaining(due_iso: str, reference_date: date | None = None) -> int:
    ref = reference_date or datetime.now(TZ_BAHIA).date()
    due_d = date.fromisoformat(due_iso[:10])
    return (due_d - ref).days


def evaluate_deadline_alerts(deadlines: List[Dict[str, Any]], reference_date: date | None = None) -> List[Dict[str, Any]]:
    alerts = []
    for d in deadlines:
        if not d.get("active", True):
            continue
        days = compute_days_remaining(d["due_at"], reference_date)
        if days < 0:
            continue
        severity = "ordinario"
        if days <= 2:
            severity = "critico"
        elif days <= 7:
            severity = "alta"

        trigger_mark = None
        for m in REMINDER_MARKS:
            flag = f"reminded_d{m}"
            if days == m and not d.get(flag):
                trigger_mark = f"D-{m}"
                break

        alerts.append({
            "deadline_id": d["deadline_id"],
            "description": d["description"],
            "deadline_type": d["deadline_type"],
            "due_at": d["due_at"],
            "days_remaining": days,
            "severity": severity,
            "trigger_mark": trigger_mark,
        })
    alerts.sort(key=lambda x: x["days_remaining"])
    return alerts
