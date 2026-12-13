"""Coletor incremental do PNCP com paginacao controlada, checkpoint e protecao 429."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .budget import SharedBudgetGuard
from .deduplicator import build_canonical_id, upsert_opportunity
from .evaluator import assess_affinity, compute_urgency
from .exclusions import ExclusionChecker
from .filters import classify_lifecycle_category, classify_pj_scope, evaluate_physical_presence, match_legal_terms
from .http_client import SafeHttpClient
from .models import FetchStatus

BRT = timezone(timedelta(hours=-3))
BASE_CONSULTA = "https://pncp.gov.br/api/consulta/v1"

# Codigos oficiais de modalidade no PNCP (verificados via API em 13/12/2026)
MODALITIES = {
    4: "Concorrencia Eletronica",
    6: "Pregao Eletronico",
    8: "Dispensa",
    9: "Inexigibilidade",
    12: "Credenciamento",
}


def pncp_web_url(cnpj: str, ano: Any, seq: Any) -> str:
    return f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}"


def parse_pncp_record(
    raw: dict[str, Any],
    *,
    exclusions: ExclusionChecker,
    now: datetime,
) -> tuple[str, dict[str, Any]]:
    """Retorna ('keep' | 'excluded' | 'out_of_scope', payload)."""
    org = raw.get("orgaoEntidade") or {}
    unit = raw.get("unidadeOrgao") or {}
    pncp_id = (raw.get("numeroControlePNCP") or "").strip() or None
    cnpj = str(org.get("cnpj") or "").strip()
    ano = raw.get("anoCompra") or ""
    seq = raw.get("sequencialCompra") or ""
    contratante = (org.get("razaoSocial") or "Orgao nao informado").strip()
    uf = (unit.get("ufSigla") or "").strip().upper()
    municipio = (unit.get("municipioNome") or "Nao informado").strip()
    objeto = (raw.get("objetoCompra") or "").strip()
    info = (raw.get("informacaoComplementar") or "").strip()
    modalidade = (raw.get("modalidadeNome") or "Nao informada").strip()
    numero = str(raw.get("numeroCompra") or "")
    processo = str(raw.get("processo") or "")
    mod_num = f"{modalidade} {numero}/{ano}".strip()

    excl_reason = exclusions.check_opportunity(
        pncp_id=pncp_id,
        uf=uf,
        municipio=municipio,
        contratante=contratante,
        objeto=objeto,
        modalidade_numero=mod_num,
        processo=processo,
    )
    if excl_reason:
        return "excluded", {"id": pncp_id or mod_num, "contratante": contratante, "uf": uf, "reason": excl_reason}

    in_scope, admite_pj, pj_reason = classify_pj_scope(objeto, info)
    if not in_scope:
        return "out_of_scope", {"id": pncp_id or mod_num, "reason": pj_reason}

    terms = match_legal_terms(objeto, info)
    situacao = (raw.get("situacaoCompraNome") or "").strip()
    categoria = classify_lifecycle_category(modalidade=modalidade, situacao=situacao, context_text=info)
    presence_status, recomendada, presence_reason = evaluate_physical_presence(f"{objeto} {info}")
    encerr = raw.get("dataEncerramentoProposta")
    urgency = compute_urgency(encerr, now=now)
    aderencia, just_aderencia, hab = assess_affinity(objeto, terms, ["atestados especificos e certidoes no edital"])

    val = raw.get("valorTotalEstimado")
    if val is None or float(val) == 0.0:
        val_txt = "Nao divulgado / sigiloso"
    else:
        val_txt = f"R$ {float(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    esfera_map = {"F": "Federal", "E": "Estadual", "M": "Municipal", "D": "Distrital", "N": "Estatal/Nao informada"}
    natureza = esfera_map.get(str(org.get("esferaId") or "N").upper(), "Publica")
    amparo = (raw.get("amparoLegal") or {}).get("nome") or "Verificar edital"
    cid = build_canonical_id(
        numero_controle_pncp=pncp_id,
        contratante=contratante,
        processo=processo,
        modalidade_numero=mod_num,
        ano=str(ano),
    )
    link_oficial = pncp_web_url(cnpj, ano, seq) if (cnpj and ano and seq) else (raw.get("linkSistemaOrigem") or "")
    prazo_fmt = f"{encerr} (BRT)" if encerr else "Sem prazo informado no PNCP"
    data_ato = (raw.get("dataPublicacaoPncp") or "")[:10] or None

    return "keep", {
        "canonical_id": cid,
        "numero_controle_pncp": pncp_id,
        "data_ato": data_ato,
        "contratante": contratante,
        "natureza": natureza,
        "uf": uf,
        "municipio": municipio,
        "objeto": objeto,
        "areas": terms or ["juridico_geral"],
        "modalidade_numero": mod_num,
        "prazo_e_fuso": prazo_fmt,
        "valor_exibicao": val_txt,
        "valor_estimado": float(val) if val is not None else None,
        "regime_legal": amparo,
        "categoria": categoria.value,
        "status_presenca": presence_status.value,
        "justificativa_presenca": presence_reason,
        "recomendada": recomendada and categoria.value == "oportunidade_aberta",
        "aderencia": aderencia,
        "justificativa_aderencia": just_aderencia,
        "urgencia": urgency,
        "link_oficial": link_oficial,
        "plataforma": raw.get("linkSistemaOrigem") or "PNCP",
        "processo": processo,
        "situacao_fonte": situacao,
        "data_atualizacao_fonte": raw.get("dataAtualizacaoGlobal") or raw.get("dataAtualizacao"),
        "admite_pj": admite_pj,
        "justificativa_pj": pj_reason,
        "habilitacao_documental": hab,
        "pontuacao_tecnica": "a confirmar com Matheus",
        "viabilidade_economico_operacional": "a confirmar com Matheus",
        "pontos_a_confirmar": ["Ler edital e Termo de Referencia integrais antes de decidir"],
        "fontes_urls": [u for u in [link_oficial, raw.get("linkSistemaOrigem")] if u],
        "matched_terms": terms,
    }


def fetch_pncp_open_slice(
    *,
    client: SafeHttpClient,
    budget: SharedBudgetGuard,
    exclusions: ExclusionChecker,
    source_state: dict[str, Any],
    opportunities_db: dict[str, dict[str, Any]],
    modalidade_id: int,
    uf: str,
    closing_until_yyyymmdd: str,
    max_pages_this_run: int = 2,
    page_size: int = 50,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Consulta paginada e retomavel de propostas abertas no PNCP (/v1/contratacoes/proposta).

    Sempre verifica o orcamento antes de cada pagina e salva cursor em caso de 429,
    falha temporaria ou limite de paginas.
    """
    ref = now or datetime.now(BRT)
    now_iso = ref.isoformat()
    slice_key = f"pncp_proposta:{modalidade_id}:{uf}"
    cp = source_state.setdefault(
        slice_key,
        {
            "source_id": slice_key,
            "last_attempt_at": None,
            "last_success_at": None,
            "covered_interval": None,
            "last_status": FetchStatus.ANALYSIS_PENDING.value,
            "pages_fetched": 0,
            "pages_pending": 0,
            "total_pages": None,
            "total_records": None,
            "cursor": {"next_page": 1, "closing_until": closing_until_yyyymmdd},
            "consecutive_failures": 0,
            "last_error": None,
            "requests_consumed": 0,
            "bytes_consumed": 0,
        },
    )
    start_page = int((cp.get("cursor") or {}).get("next_page", 1))
    if (cp.get("cursor") or {}).get("closing_until") != closing_until_yyyymmdd:
        start_page = 1

    new_ids: list[str] = []
    updated_ids: list[str] = []
    excluded_log: list[dict[str, Any]] = []
    scanned = 0
    pages_done = 0
    total_pages = cp.get("total_pages")
    total_records = cp.get("total_records")
    final_status = FetchStatus.OK_NO_RESULTS
    last_error = None
    next_page: Optional[int] = start_page

    for page in range(start_page, start_page + max_pages_this_run):
        decision = budget.check_before_batch("pncp_api", estimated_units=1.0)
        if not decision.allowed:
            final_status = FetchStatus.INSUFFICIENT_BUDGET
            last_error = decision.reason
            next_page = page
            break

        url = (
            f"{BASE_CONSULTA}/contratacoes/proposta"
            f"?dataFinal={closing_until_yyyymmdd}&codigoModalidadeContratacao={modalidade_id}"
            f"&uf={uf}&pagina={page}&tamanhoPagina={page_size}"
        )
        cp["last_attempt_at"] = now_iso
        outcome = client.get(url, expected_type="json")
        budget.record_usage("pncp_api", 1.0, len(outcome.raw_bytes))
        cp["requests_consumed"] = int(cp.get("requests_consumed", 0)) + 1
        cp["bytes_consumed"] = int(cp.get("bytes_consumed", 0)) + len(outcome.raw_bytes)

        if not outcome.ok:
            final_status = outcome.fetch_status
            last_error = outcome.error_detail
            cp["consecutive_failures"] = int(cp.get("consecutive_failures", 0)) + 1
            next_page = page
            break

        payload = outcome.json_data if isinstance(outcome.json_data, dict) else {}
        items = payload.get("data") or []
        total_pages = int(payload.get("totalPaginas", 0))
        total_records = int(payload.get("totalRegistros", 0))
        pages_done += 1
        scanned += len(items)
        cp["consecutive_failures"] = 0

        for raw in items:
            action, parsed = parse_pncp_record(raw, exclusions=exclusions, now=ref)
            if action == "excluded":
                excluded_log.append(parsed)
            elif action == "keep":
                state_change, saved, _ = upsert_opportunity(opportunities_db, parsed, now_iso)
                if state_change == "new":
                    new_ids.append(saved["canonical_id"])
                elif state_change == "updated":
                    updated_ids.append(saved["canonical_id"])

        # Pagina inicial vazia NAO autoriza concluir base inteira vazia se totalPaginas > page
        if page >= total_pages:
            next_page = None
            final_status = FetchStatus.OK_WITH_RESULTS if total_records > 0 else FetchStatus.OK_NO_RESULTS
            break
        next_page = page + 1
        final_status = FetchStatus.PARTIAL_COVERAGE

    cp["pages_fetched"] = (0 if start_page == 1 else start_page - 1) + pages_done
    cp["total_pages"] = total_pages
    cp["total_records"] = total_records
    cp["pages_pending"] = max(0, (int(total_pages) - cp["pages_fetched"])) if total_pages is not None else 0
    cp["last_status"] = final_status.value
    cp["last_error"] = last_error

    if next_page is None and final_status in (FetchStatus.OK_WITH_RESULTS, FetchStatus.OK_NO_RESULTS):
        cp["last_success_at"] = now_iso
        cp["covered_interval"] = f"{ref.date().isoformat()}..{closing_until_yyyymmdd}"
        cp["cursor"] = {"next_page": 1, "closing_until": closing_until_yyyymmdd, "completed": True}
    else:
        # So avanca o marco de cobertura depois de concluir todo o intervalo
        cp["cursor"] = {"next_page": next_page or start_page, "closing_until": closing_until_yyyymmdd, "completed": False}

    return {
        "slice_key": slice_key,
        "status": final_status.value,
        "records_scanned": scanned,
        "pages_done_this_run": pages_done,
        "total_pages": total_pages,
        "total_records": total_records,
        "next_page": next_page,
        "new_ids": new_ids,
        "updated_ids": updated_ids,
        "excluded": excluded_log,
        "error": last_error,
    }


def revalidate_pncp_record(
    *,
    client: SafeHttpClient,
    budget: SharedBudgetGuard,
    cnpj: str,
    ano: int,
    sequencial: int,
) -> dict[str, Any]:
    decision = budget.check_before_batch("pncp_api", estimated_units=1.0)
    if not decision.allowed:
        return {"ok": False, "fetch_status": FetchStatus.INSUFFICIENT_BUDGET.value, "error": decision.reason}
    url = f"{BASE_CONSULTA}/orgaos/{cnpj}/compras/{ano}/{sequencial}"
    outcome = client.get(url, expected_type="json")
    budget.record_usage("pncp_api", 1.0, len(outcome.raw_bytes))
    return {
        "ok": outcome.ok,
        "fetch_status": outcome.fetch_status.value,
        "status_code": outcome.status_code,
        "data": outcome.json_data,
        "error": outcome.error_detail,
    }
