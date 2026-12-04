import hashlib
import json
from typing import Any, Dict
from database.db import RadarDatabase, now_bahia_iso


def record_report_delivery_state(db: RadarDatabase, run_id: str, report_payload: Dict[str, Any], channel: str = "structured_json_interface") -> bool:
    serialized = json.dumps(report_payload, sort_keys=True, ensure_ascii=False)
    rhash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    prev = db.conn.execute(
        "SELECT report_hash FROM notification_log WHERE channel = ? ORDER BY notification_id DESC LIMIT 1",
        (channel,),
    ).fetchone()
    if prev and prev["report_hash"] == rhash:
        return False
    with db.conn:
        db.conn.execute(
            """INSERT INTO notification_log (run_id, channel, report_hash, sent_at, status, details)
            VALUES (?, ?, ?, ?, 'ready_for_ai_read', ?)""",
            (run_id, channel, rhash, now_bahia_iso(), "Interface JSON/Markdown atualizada para leitura pela tarefa agendada"),
        )
    return True
