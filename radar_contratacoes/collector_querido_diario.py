"""Coletor incremental da API publica Querido Diario (queridodiario.ok.org.br/api)."""
from __future__ import annotations

import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .budget import SharedBudgetGuard
from .http_client import SafeHttpClient
from .models import FetchStatus

BRT = timezone(timedelta(hours=-3))
BASE_URL = "https://queridodiario.ok.org.br/api/gazettes"


def fetch_gazettes_for_city(
    *,
    client: SafeHttpClient,
    budget: SharedBudgetGuard,
    source_state: dict[str, Any],
    territory_id: str,
    querystring: str,
    since: str,
    until: str,
    size: int = 5,
    offset: int = 0,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    ref = now or datetime.now(BRT)
    now_iso = ref.isoformat()
    key = f"querido_diario:{territory_id}"
    cp = source_state.setdefault(
        key,
        {
            "source_id": key,
            "last_attempt_at": None,
            "last_success_at": None,
            "covered_interval": None,
            "last_status": FetchStatus.ANALYSIS_PENDING.value,
            "cursor": {"offset": 0},
            "requests_consumed": 0,
            "bytes_consumed": 0,
        },
    )
    decision = budget.check_before_batch("querido_diario_api", estimated_units=1.0)
    if not decision.allowed:
        cp["last_status"] = FetchStatus.INSUFFICIENT_BUDGET.value
        cp["last_error"] = decision.reason
        return {"key": key, "status": FetchStatus.INSUFFICIENT_BUDGET.value, "gazettes": [], "error": decision.reason}

    params = urllib.parse.urlencode(
        {
            "territory_ids": territory_id,
            "published_since": since,
            "published_until": until,
            "querystring": querystring,
            "excerpt_size": 260,
            "number_of_excerpts": 1,
            "size": size,
            "offset": offset,
        }
    )
    cp["last_attempt_at"] = now_iso
    outcome = client.get(f"{BASE_URL}?{params}", expected_type="json")
    budget.record_usage("querido_diario_api", 1.0, len(outcome.raw_bytes))
    cp["requests_consumed"] = int(cp.get("requests_consumed", 0)) + 1
    cp["bytes_consumed"] = int(cp.get("bytes_consumed", 0)) + len(outcome.raw_bytes)

    if not outcome.ok:
        cp["last_status"] = outcome.fetch_status.value
        cp["last_error"] = outcome.error_detail
        cp["cursor"] = {"offset": offset, "completed": False}
        return {"key": key, "status": outcome.fetch_status.value, "gazettes": [], "error": outcome.error_detail}

    data = outcome.json_data if isinstance(outcome.json_data, dict) else {}
    total = int(data.get("total_gazettes", 0))
    gazettes = data.get("gazettes") or []
    complete = (offset + len(gazettes)) >= total
    status = (
        (FetchStatus.OK_WITH_RESULTS if total > 0 else FetchStatus.OK_NO_RESULTS)
        if complete
        else FetchStatus.PARTIAL_COVERAGE
    )
    cp["last_status"] = status.value
    cp["total_records"] = total
    cp["last_error"] = None
    if complete:
        cp["last_success_at"] = now_iso
        cp["covered_interval"] = f"{since}..{until}"
        cp["cursor"] = {"offset": 0, "completed": True}
    else:
        cp["cursor"] = {"offset": offset + size, "completed": False}

    return {"key": key, "status": status.value, "total_gazettes": total, "gazettes": gazettes, "error": None}
