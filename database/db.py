import hashlib
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

TZ_BAHIA = ZoneInfo("America/Bahia")


def now_bahia_iso() -> str:
    return datetime.now(TZ_BAHIA).isoformat(timespec="seconds")


class RadarDatabase:
    def __init__(self, db_path: Path, schema_path: Optional[Path] = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.schema_path = schema_path or Path(__file__).parent / "schema.sql"
        self.conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.execute("PRAGMA busy_timeout = 10000;")

    def close(self) -> None:
        self.conn.close()

    def init_schema(self) -> None:
        sql = self.schema_path.read_text(encoding="utf-8")
        with self.conn:
            self.conn.executescript(sql)
            self.conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
                ("1.0.0", now_bahia_iso(), "Esquema inicial completo do Radar Juridico Brasil"),
            )

    def check_integrity(self) -> Tuple[bool, str]:
        row = self.conn.execute("PRAGMA integrity_check;").fetchone()
        res = row[0] if row else "unknown"
        return (res == "ok", res)

    def backup(self, backup_dir: Path) -> Path:
        backup_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(TZ_BAHIA).strftime("%Y%m%d_%H%M%S")
        dest = backup_dir / f"radar_backup_{ts}.db"
        self.conn.commit()
        shutil.copy2(self.db_path, dest)
        return dest

    def compact(self) -> None:
        self.conn.execute("VACUUM;")

    def start_run(self, run_id: str, run_type: str, day_of_week: str, sources_planned: int) -> None:
        with self.conn:
            self.conn.execute(
                """INSERT INTO execution_runs
                (run_id, run_type, started_at, status, day_of_week, sources_planned)
                VALUES (?, ?, ?, 'running', ?, ?)""",
                (run_id, run_type, now_bahia_iso(), day_of_week, sources_planned),
            )

    def finish_run(self, run_id: str, stats: Dict[str, Any]) -> None:
        with self.conn:
            self.conn.execute(
                """UPDATE execution_runs SET
                    finished_at = ?,
                    status = ?,
                    sources_attempted = ?,
                    sources_succeeded = ?,
                    sources_partial = ?,
                    sources_failed = ?,
                    new_opportunities = ?,
                    updated_opportunities = ?,
                    alerts_critical = ?,
                    alerts_high = ?,
                    alerts_ordinary = ?,
                    recovery_window_start = ?,
                    recovery_window_end = ?,
                    notes = ?
                WHERE run_id = ?""",
                (
                    now_bahia_iso(),
                    stats.get("status", "completed"),
                    stats.get("sources_attempted", 0),
                    stats.get("sources_succeeded", 0),
                    stats.get("sources_partial", 0),
                    stats.get("sources_failed", 0),
                    stats.get("new_opportunities", 0),
                    stats.get("updated_opportunities", 0),
                    stats.get("alerts_critical", 0),
                    stats.get("alerts_high", 0),
                    stats.get("alerts_ordinary", 0),
                    stats.get("recovery_window_start"),
                    stats.get("recovery_window_end"),
                    stats.get("notes"),
                    run_id,
                ),
            )

    def upsert_source(self, src: Dict[str, Any]) -> None:
        with self.conn:
            self.conn.execute(
                """INSERT INTO sources_registry (
                    source_id, institution, uf, municipality, category, career_group,
                    source_type, url, method, frequency, priority_tier, fallback_source_id, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    institution=excluded.institution,
                    uf=excluded.uf,
                    url=excluded.url,
                    method=excluded.method,
                    frequency=excluded.frequency,
                    priority_tier=excluded.priority_tier,
                    fallback_source_id=excluded.fallback_source_id""",
                (
                    src["source_id"], src["institution"], src.get("uf"), src.get("municipality"),
                    src["category"], src.get("career_group"), src["source_type"], src["url"],
                    src["method"], src["frequency"], src["priority_tier"], src.get("fallback_source_id"),
                    src.get("status", "nao_implementada"),
                ),
            )

    def record_source_result(
        self,
        source_id: str,
        run_id: str,
        status: str,
        etag: Optional[str] = None,
        last_modified: Optional[str] = None,
        content_hash: Optional[str] = None,
        documents_count: int = 0,
        http_status: Optional[int] = None,
        error_type: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        ts = now_bahia_iso()
        with self.conn:
            if status in ("cobertura_confirmada", "cobertura_parcial"):
                self.conn.execute(
                    """UPDATE sources_registry SET
                        last_attempt_at = ?, last_success_at = ?, status = ?,
                        etag = COALESCE(?, etag), last_modified = COALESCE(?, last_modified),
                        last_content_hash = COALESCE(?, last_content_hash),
                        consecutive_failures = 0, documents_count = ?, last_error = NULL
                    WHERE source_id = ?""",
                    (ts, ts, status, etag, last_modified, content_hash, documents_count, source_id),
                )
                self.conn.execute(
                    """UPDATE source_failures SET recovered = 1, recovered_at = ?, recovery_run_id = ?
                    WHERE source_id = ? AND recovered = 0""",
                    (ts, run_id, source_id),
                )
            else:
                self.conn.execute(
                    """UPDATE sources_registry SET
                        last_attempt_at = ?, status = ?,
                        consecutive_failures = consecutive_failures + 1,
                        last_error = ?
                    WHERE source_id = ?""",
                    (ts, status, error_message, source_id),
                )
                self.conn.execute(
                    """INSERT INTO source_failures
                    (run_id, source_id, occurred_at, http_status, error_type, error_message, recovered)
                    VALUES (?, ?, ?, ?, ?, ?, 0)""",
                    (run_id, source_id, ts, http_status, error_type or status, error_message or "Falha de coleta"),
                )

    @staticmethod
    def build_stable_key(opp: Dict[str, Any]) -> str:
        parts = [
            str(opp.get("institution", "")).strip().lower(),
            str(opp.get("edital_number", "")).strip().lower(),
            str(opp.get("edital_year", "")).strip().lower(),
            str(opp.get("role", "")).strip().lower(),
            str(opp.get("specialty", "")).strip().lower(),
            str(opp.get("uf", "")).strip().lower(),
            str(opp.get("municipality", "")).strip().lower(),
        ]
        raw = "|".join(parts)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    @staticmethod
    def build_content_hash(opp: Dict[str, Any]) -> str:
        tracked = {
            k: opp.get(k)
            for k in [
                "vacancies", "reserve_list", "salary_initial_brl", "requirements",
                "registration_start", "registration_end", "exam_date", "temporal_status",
                "eligibility_status", "reliability_status", "official_url", "edital_url",
            ]
        }
        return hashlib.sha256(json.dumps(tracked, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

    def upsert_opportunity(self, opp: Dict[str, Any], run_id: str) -> Tuple[str, str, List[str]]:
        stable_key = opp.get("stable_key") or self.build_stable_key(opp)
        content_hash = self.build_content_hash(opp)
        ts = now_bahia_iso()

        existing = self.conn.execute(
            "SELECT * FROM opportunities WHERE stable_key = ?", (stable_key,)
        ).fetchone()

        if not existing:
            opp_id = f"opp_{stable_key[:16]}"
            with self.conn:
                self.conn.execute(
                    """INSERT INTO opportunities (
                        opportunity_id, stable_key, institution, role, specialty, uf, municipality,
                        banca, edital_number, edital_year, vacancies, reserve_list,
                        salary_initial_brl, salary_base_brl, salary_notes, salary_group,
                        requirements, workload, fee_brl, registration_start, registration_end,
                        exam_date, priority_level, eligibility_status, eligibility_reason,
                        temporal_status, reliability_status, is_teaching, is_bahia, is_monitored,
                        is_excluded, exclusion_reason, official_url, edital_url, published_at,
                        first_seen_at, last_verified_at, last_changed_at, content_hash,
                        recommended_action, source_ids_json, raw_metadata_json
                    ) VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )""",
                    (
                        opp_id, stable_key, opp["institution"], opp["role"], opp.get("specialty"),
                        opp.get("uf"), opp.get("municipality"), opp.get("banca"), opp.get("edital_number"),
                        opp.get("edital_year"), opp.get("vacancies"), opp.get("reserve_list"),
                        opp.get("salary_initial_brl"), opp.get("salary_base_brl"), opp.get("salary_notes"),
                        opp.get("salary_group", "Grupo A"), opp.get("requirements"), opp.get("workload"),
                        opp.get("fee_brl"), opp.get("registration_start"), opp.get("registration_end"),
                        opp.get("exam_date"), opp.get("priority_level", "Prioridade intermediaria"),
                        opp.get("eligibility_status", "Elegibilidade nao confirmada"),
                        opp.get("eligibility_reason", "Pendente de verificacao literal do edital"),
                        opp.get("temporal_status", "Preparacao"),
                        opp.get("reliability_status", "Informacao secundaria aguardando confirmacao"),
                        int(opp.get("is_teaching", False)), int(opp.get("is_bahia", False)),
                        int(opp.get("is_monitored", False)), int(opp.get("is_excluded", False)),
                        opp.get("exclusion_reason"), opp.get("official_url"), opp.get("edital_url"),
                        opp.get("published_at"), ts, ts, ts, content_hash,
                        opp.get("recommended_action"),
                        json.dumps(opp.get("source_ids", []), ensure_ascii=False),
                        json.dumps(opp.get("raw_metadata", {}), ensure_ascii=False),
                    ),
                )
                self.conn.execute(
                    """INSERT INTO opportunity_history
                    (opportunity_id, run_id, event_type, changed_fields_json, previous_snapshot_json, new_snapshot_json, document_hash, detected_at)
                    VALUES (?, ?, 'nova_oportunidade', ?, ?, ?, ?, ?)""",
                    (opp_id, run_id, "[]", None, json.dumps(opp, ensure_ascii=False), content_hash, ts),
                )
            return (opp_id, "nova_oportunidade", [])

        prev = dict(existing)
        opp_id = prev["opportunity_id"]
        if prev["content_hash"] == content_hash:
            with self.conn:
                self.conn.execute(
                    "UPDATE opportunities SET last_verified_at = ? WHERE opportunity_id = ?",
                    (ts, opp_id),
                )
            return (opp_id, "documento_duplicado", [])

        watched = [
            "vacancies", "salary_initial_brl", "registration_start", "registration_end",
            "exam_date", "temporal_status", "eligibility_status", "reliability_status", "edital_url",
        ]
        changed = [f for f in watched if prev.get(f) != opp.get(f)]
        event_type = "nova_movimentacao"
        if "registration_end" in changed or "exam_date" in changed:
            event_type = "atualizacao_de_prazo"
        elif opp.get("temporal_status") == "Reaberto" or (prev.get("temporal_status") == "Suspenso" and opp.get("temporal_status") == "Inscricoes abertas"):
            event_type = "reabertura"
        elif "salary_initial_brl" in changed:
            event_type = "alteracao_de_remuneracao"
        elif "eligibility_status" in changed:
            event_type = "alteracao_de_elegibilidade"

        with self.conn:
            self.conn.execute(
                """UPDATE opportunities SET
                    vacancies = COALESCE(?, vacancies),
                    salary_initial_brl = COALESCE(?, salary_initial_brl),
                    registration_start = COALESCE(?, registration_start),
                    registration_end = COALESCE(?, registration_end),
                    exam_date = COALESCE(?, exam_date),
                    temporal_status = ?,
                    eligibility_status = ?,
                    eligibility_reason = ?,
                    reliability_status = ?,
                    edital_url = COALESCE(?, edital_url),
                    official_url = COALESCE(?, official_url),
                    last_verified_at = ?,
                    last_changed_at = ?,
                    content_hash = ?,
                    recommended_action = COALESCE(?, recommended_action)
                WHERE opportunity_id = ?""",
                (
                    opp.get("vacancies"), opp.get("salary_initial_brl"), opp.get("registration_start"),
                    opp.get("registration_end"), opp.get("exam_date"),
                    opp.get("temporal_status", prev["temporal_status"]),
                    opp.get("eligibility_status", prev["eligibility_status"]),
                    opp.get("eligibility_reason", prev["eligibility_reason"]),
                    opp.get("reliability_status", prev["reliability_status"]),
                    opp.get("edital_url"), opp.get("official_url"), ts, ts, content_hash,
                    opp.get("recommended_action"), opp_id,
                ),
            )
            self.conn.execute(
                """INSERT INTO opportunity_history
                (opportunity_id, run_id, event_type, changed_fields_json, previous_snapshot_json, new_snapshot_json, document_hash, detected_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    opp_id, run_id, event_type,
                    json.dumps(changed, ensure_ascii=False),
                    json.dumps(prev, ensure_ascii=False),
                    json.dumps(opp, ensure_ascii=False),
                    content_hash, ts,
                ),
            )
        return (opp_id, event_type, changed)

    def get_history(self, opportunity_id: str) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM opportunity_history WHERE opportunity_id = ? ORDER BY history_id ASC",
            (opportunity_id,),
        ).fetchall()
        return [dict(r) for r in rows]
