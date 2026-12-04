from typing import Any, Dict, List
from database.db import RadarDatabase, now_bahia_iso


def sync_monitored_contests(db: RadarDatabase, contests: List[Dict[str, Any]]) -> None:
    ts = now_bahia_iso()
    with db.conn:
        for c in contests:
            db.conn.execute(
                """INSERT INTO monitored_contests (
                    contest_id, institution, unit, role, banca, edital_number,
                    candidate_status, official_url, edital_url, registration_start,
                    registration_end, exam_date, salary_initial_brl, fee_brl,
                    last_verified_at, auth_portal_note, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(contest_id) DO UPDATE SET
                    official_url=excluded.official_url,
                    edital_url=excluded.edital_url,
                    registration_end=excluded.registration_end,
                    exam_date=excluded.exam_date,
                    salary_initial_brl=excluded.salary_initial_brl,
                    last_verified_at=excluded.last_verified_at,
                    auth_portal_note=excluded.auth_portal_note,
                    active=excluded.active""",
                (
                    c["contest_id"], c["institution"], c.get("unit"), c["role"], c["banca"],
                    c.get("edital_number"), c["candidate_status"], c.get("official_url"),
                    c.get("edital_url"), c.get("registration_start"), c.get("registration_end"),
                    c.get("exam_date"), c.get("salary_initial_brl"), c.get("fee_brl"),
                    ts, c.get("auth_portal_note"), int(c.get("active", True)),
                ),
            )
