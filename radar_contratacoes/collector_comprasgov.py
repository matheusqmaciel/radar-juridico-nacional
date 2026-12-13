"""Coletor incremental da API Dados Abertos Compras.gov.br (Lei 14.133/2021)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .budget import SharedBudgetGuard
from .http_client import SafeHttpClient
from .models import FetchStatus

BRT = timezone(timedelta(hours=-3))
BASE_URL = "https://dadosabertos.compras.gov.br/modulo-contratacoes/1_consultarContratacoes_PNCP_14133"


def fetch_comprasgov_slice(
    *,
    client: SafeHttpClient,
    budget: SharedBudgetGuard,
    source_state: dict[str, Any],
    codigo_modalidade: int,
    data_inicial: str,
    data_final: str,
    pagina: int = 1,
    tamanho_pagina: int = 20,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    ref = now or datetime.now(BRT)
    now_iso = ref.isoformat()
    key = f"comprasgov_14133:{codigo_modalidade}"
    cp = source_state.setdefault(
        key,
        {
            "source_id": key,
            "last_attempt_at": None,
            "last_success_at": None,
            "covered_interval": None,
            "last_status": FetchStatus.ANALYSIS_PENDING.value,
            "cursor": {"pagina": 1},
            "requests_consumed": 0,
            "bytes_consumed": 0,
        },
    )
    decision = budget.check_before_batch("comprasgov_api", estimated_units=1.0)
    if not decision.allowed:
        cp["last_status"] = FetchStatus.INSUFFICIENT_BUDGET.value
        cp["last_error"] = decision.reason
        return {"key": key, "status": FetchStatus.INSUFFICIENT_BUDGET.value, "items": [], "error": decision.reason}

    url = (
        f"{BASE_URL}?pagina={pagina}&tamanhoPagina={tamanho_pagina}"
        f"&dataPublicacaoPncpInicial={data_inicial}&dataPublicacaoPncpFinal={data_final}"
        f"&codigoModalidade={codigo_modalidade}"
    )
    cp["last_attempt_at"] = now_iso
    outcome = client.get(url, expected_type="json")
    budget.record_usage("comprasgov_api", 1.0, len(outcome.raw_bytes))
    cp["requests_consumed"] = int(cp.get("requests_consumed", 0)) + 1
    cp["bytes_consumed"] = int(cp.get("bytes_consumed", 0)) + len(outcome.raw_bytes)

    if not outcome.ok:
        cp["last_status"] = outcome.fetch_status.value
        cp["last_error"] = outcome.error_detail
        cp["cursor"] = {"pagina": pagina, "completed": False}
        return {"key": key, "status": outcome.fetch_status.value, "items": [], "error": outcome.error_detail}

    data = outcome.json_data if isinstance(outcome.json_data, dict) else {}
    items = data.get("resultado") or []
    total_pages = int(data.get("totalPaginas", 0))
    total_regs = int(data.get("totalRegistros", len(items)))
    complete = pagina >= total_pages
    status = (
        (FetchStatus.OK_WITH_RESULTS if total_regs > 0 else FetchStatus.OK_NO_RESULTS)
        if complete
        else FetchStatus.PARTIAL_COVERAGE
    )
    cp["last_status"] = status.value
    cp["total_pages"] = total_pages
    cp["total_records"] = total_regs
    cp["pages_fetched"] = pagina
    cp["pages_pending"] = max(0, total_pages - pagina)
    cp["last_error"] = None
    if complete:
        cp["last_success_at"] = now_iso
        cp["covered_interval"] = f"{data_inicial}..{data_final}"
        cp["cursor"] = {"pagina": 1, "completed": True}
    else:
        cp["cursor"] = {"pagina": pagina + 1, "completed": False}

    return {
        "key": key,
        "status": status.value,
        "items": items,
        "total_records": total_regs,
        "total_pages": total_pages,
        "error": None,
    }
