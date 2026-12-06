import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo
import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from database.db import RadarDatabase, now_bahia_iso
from collectors.http_client import ResilientHTTPClient
from collectors.api_collectors import fetch_pncp_contracts, fetch_querido_diario
from collectors.pdf_enricher import enrich_opportunity_from_pdf
from parsers.html_parser import validate_html_response, extract_links_and_items
from parsers.text_normalizer import normalize_text, extract_edital_number, extract_currency_values
from classifiers.opportunity_classifier import classify_opportunity
from monitoring.exclusions import check_exclusion
from monitoring.individual_monitor import sync_monitored_contests
from monitoring.recovery import compute_recovery_window
from notifications.dispatcher import record_report_delivery_state
from reports.generator import generate_all_outputs

TZ_BAHIA = ZoneInfo("America/Bahia")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("radar")

UF_LIST = [
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS",
    "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC",
    "SE", "SP", "TO",
]

DISCOVERY_KEYWORDS = [
    "juiz", "magistrat", "procurador", "promotor", "defensor publico",
    "advogado da uniao", "advogado publico", "delegado", "oficial de justica",
    "analista judiciario", "tecnico judiciario", "assessor juridico",
    "consultor juridico", "auditor", "tribunal", "ministerio publico",
    "defensoria", "procuradoria", "enam", "agu", "trf", "trt", "tre", "tj",
    "mpf", "mpe", "pge", "pgm", "dpe", "dpu", "prf", "policia civil",
    "policia federal", "professor", "docente", "direito", "concurso", "edital",
]

DOUTORADO_KEYWORDS = [
    "doutorado", "aluno regular", "aluno especial", "selecao", "edital",
    "pos-graduacao", "ppgd", "mestrado e doutorado", "matricula especial",
]

NOISE_TITLES = [
    "pagina inicial", "fale conosco", "contato", "sobre", "login", "entrar",
    "cadastre-se", "politica de privacidade", "termos de uso", "cookies",
    "mapa do site", "acessibilidade", "facebook", "instagram", "twitter",
    "youtube", "linkedin", "whatsapp", "telegram", "ir para o conteudo",
    "buscar", "pesquisar", "menu", "voltar", "inicio", "ver todos",
]


def load_yaml(name: str) -> Dict[str, Any]:
    with open(ROOT / "config" / name, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def select_sources_for_day(
    sources: List[Dict[str, Any]],
    day_name: str,
    full_rotation: bool = False,
    p0_p1_only: bool = False,
) -> List[Dict[str, Any]]:
    selected = []
    for s in sources:
        if p0_p1_only:
            if s.get("priority_tier") in ("P0", "P1"):
                selected.append(s)
            continue
        freq = s.get("frequency", "diaria")
        if freq == "diaria":
            selected.append(s)
        elif freq == "rodizio_semanal":
            if full_rotation or day_name == "sunday" or s.get("rotation_day") == day_name:
                selected.append(s)
    return selected


def infer_uf(text: str, default_uf: Optional[str] = None) -> Optional[str]:
    if default_uf and default_uf.upper() in UF_LIST:
        return default_uf.upper()
    upper = f" {text.upper()} "
    for uf in UF_LIST:
        if re.search(rf"(?:[-/\(\s]){uf}(?:[-/\)\s,.]|$)", upper):
            return uf
    if "BAHIA" in upper or "SALVADOR" in upper:
        return "BA"
    return default_uf if default_uf != "BR" else None


def extract_candidate_opportunities_from_links(
    links: List[Dict[str, str]],
    source: Dict[str, Any],
    max_items: int = 40,
) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()
    src_cat = source.get("category", "")
    is_teaching_src = src_cat == "docencia_juridica"
    is_phd_src = src_cat == "pos_graduacao_doutorado"

    for item in links:
        title = (item.get("title") or "").strip()
        url = (item.get("url") or "").strip()
        if not title or len(title) < 12 or not url.startswith("http"):
            continue
        if url in seen_urls:
            continue

        norm_title = normalize_text(title)
        if any(noise == norm_title or norm_title.startswith(noise + " ") for noise in NOISE_TITLES):
            continue

        if is_phd_src:
            if not any(k in norm_title for k in DOUTORADO_KEYWORDS):
                continue
        elif is_teaching_src:
            if not any(k in norm_title for k in ["professor", "docente", "magisterio", "edital", "selecao", "concurso"]):
                continue
        else:
            if not any(k in norm_title for k in DISCOVERY_KEYWORDS):
                continue
            if norm_title in ("concursos", "editais", "concurso", "edital", "concursos abertos", "concursos previstos"):
                continue

        seen_urls.add(url)
        edital_num = extract_edital_number(title) or None
        salaries = extract_currency_values(title)
        uf = infer_uf(title, source.get("uf"))
        is_teaching = is_teaching_src or is_phd_src or any(k in norm_title for k in ["professor", "docente", "magisterio"])
        temporal = "Inscricoes abertas" if "aberto" in norm_title or "aberta" in norm_title else "Edital publicado"
        if any(k in norm_title for k in ["comissao", "autorizad", "previsto", "banca", "dispensa"]):
            temporal = "Preparacao"
        elif any(k in norm_title for k in ["retific", "prorrog"]):
            temporal = "Em andamento"

        candidates.append({
            "institution": source["institution"] if source.get("uf") != "BR" else title[:70],
            "role": f"PPGD/UFBA Doutorado (Regular/Especial): {title[:110]}" if is_phd_src else title[:140],
            "uf": uf,
            "banca": source["institution"] if source.get("source_type") == "banca_oficial" else None,
            "edital_number": edital_num or f"LINK_{abs(hash(url)) % 1000000}",
            "edital_year": datetime.now(TZ_BAHIA).year,
            "salary_initial_brl": salaries[0] if salaries else None,
            "temporal_status": temporal,
            "is_teaching": is_teaching,
            "is_bahia": uf == "BA" or source.get("uf") == "BA",
            "source_type": source.get("source_type", "secundaria_descoberta"),
            "official_url": url,
            "edital_url": url if url.lower().endswith(".pdf") else None,
            "published_at": datetime.now(TZ_BAHIA).date().isoformat(),
            "requirements": "Selecao PPGD/UFBA Doutorado em Direito (aluno regular ou especial)" if is_phd_src else "",
            "recommended_action": "Conferir edital no PPGD/UFBA (aluno regular ou especial)" if is_phd_src else "Abrir link oficial e confirmar requisitos literais do edital",
            "source_ids": [source["source_id"]],
        })
        if len(candidates) >= max_items:
            break

    return candidates


def ingest_candidates(
    db: RadarDatabase,
    candidates: List[Dict[str, Any]],
    exclusions_cfg: List[Dict[str, Any]],
    run_id: str,
    client: Any = None,
    pdf_budget: Optional[List[int]] = None,
) -> Tuple[int, int]:
    new_cnt = upd_cnt = 0
    for cand in candidates:
        if client is not None and pdf_budget is not None and pdf_budget[0] > 0 and cand.get("edital_url"):
            cand = enrich_opportunity_from_pdf(cand, client, ROOT / "data/pdfs")
            pdf_budget[0] -= 1
        excluded, exc_reason = check_exclusion(cand, exclusions_cfg)
        classified = classify_opportunity(cand)
        if not classified.get("passes_salary_filter", True):
            continue
        classified["is_excluded"] = excluded
        classified["exclusion_reason"] = exc_reason
        _, ev, _ = db.upsert_opportunity(classified, run_id)
        if ev == "nova_oportunidade":
            new_cnt += 1
        elif ev != "documento_duplicado":
            upd_cnt += 1
    return (new_cnt, upd_cnt)


def _fetch_single_source(
    source: Dict[str, Any],
    etag: Optional[str],
    last_modified: Optional[str],
    win_start: str,
    win_end: str,
    timeout: int,
    retry_backoff: List[int],
) -> Dict[str, Any]:
    client = ResilientHTTPClient(timeout=timeout, retry_backoff=retry_backoff)
    method = source.get("method", "http_html")

    if method == "api_pncp":
        api_res = fetch_pncp_contracts(client, win_start, win_end, source["source_id"])
        return {"source": source, "kind": "api", "api_res": api_res, "error_type": "pncp_api_error"}

    if method in ("api_querido_diario_ba", "api_querido_diario_nacional"):
        api_res = fetch_querido_diario(
            client, win_start, win_end, source["source_id"], bahia_only=(method == "api_querido_diario_ba")
        )
        return {"source": source, "kind": "api", "api_res": api_res, "error_type": "querido_diario_error"}

    res = client.fetch(source["url"], etag=etag, last_modified=last_modified)
    return {"source": source, "kind": "html", "res": res}


def run_pipeline(
    mode: str = "online",
    db_path: Path = ROOT / "data/radar.db",
    full_rotation: bool = False,
    p0_p1_only: bool = False,
) -> Dict[str, Any]:
    db = RadarDatabase(db_path)
    db.init_schema()
    ok_int, int_msg = db.check_integrity()
    if not ok_int:
        raise RuntimeError(f"Integridade do banco comprometida: {int_msg}")

    all_sources = load_yaml("sources.yaml")["sources"]
    monitored_cfg = load_yaml("monitored_contests.yaml")["contests"]
    exclusions_cfg = load_yaml("exclusions.yaml")["exclusions"]
    limits_cfg = load_yaml("operational_limits.yaml")

    for s in all_sources:
        db.upsert_source(s)

    sync_monitored_contests(db, monitored_cfg)

    now = datetime.now(TZ_BAHIA)
    day_name = now.strftime("%A").lower()
    active_sources = select_sources_for_day(all_sources, day_name, full_rotation=full_rotation, p0_p1_only=p0_p1_only)
    run_id = f"run_{now.strftime('%Y%m%d_%H%M%S')}_{mode}"
    win_start, win_end, _ = compute_recovery_window(
        db,
        default_rolling_days=limits_cfg["rolling_window_days"],
        initial_start=limits_cfg["initial_retroactive_start_date"],
    )

    db.start_run(run_id, mode, day_name, len(active_sources))

    attempted = succeeded = partial = failed = 0
    new_cnt = upd_cnt = 0

    if mode == "online":
        timeout = int(limits_cfg.get("http_timeout_seconds", 12))
        backoff = list(limits_cfg.get("retry_backoff_seconds", [2, 5]))
        max_workers = int(limits_cfg.get("max_concurrent_requests", 4))
        shared_pdf_client = ResilientHTTPClient(timeout=timeout, retry_backoff=backoff)
        pdf_budget = [5]

        # Pre-carrega ETag e Last-Modified antes das threads
        cache_meta: Dict[str, Tuple[Optional[str], Optional[str]]] = {}
        for s in active_sources:
            row = db.conn.execute(
                "SELECT etag, last_modified FROM sources_registry WHERE source_id = ?", (s["source_id"],)
            ).fetchone()
            cache_meta[s["source_id"]] = (row["etag"], row["last_modified"]) if row else (None, None)

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(
                    _fetch_single_source,
                    s,
                    cache_meta[s["source_id"]][0],
                    cache_meta[s["source_id"]][1],
                    win_start,
                    win_end,
                    timeout,
                    backoff,
                )
                for s in active_sources
            ]

            for fut in as_completed(futures):
                attempted += 1
                outcome = fut.result()
                s = outcome["source"]

                if outcome["kind"] == "api":
                    api_res = outcome["api_res"]
                    if not api_res["ok"]:
                        failed += 1
                        db.record_source_result(
                            s["source_id"], run_id, "falha_temporaria",
                            error_type=outcome["error_type"], error_message=api_res.get("error"),
                        )
                        continue
                    n, u = ingest_candidates(db, api_res["opportunities"], exclusions_cfg, run_id)
                    new_cnt += n
                    upd_cnt += u
                    succeeded += 1
                    db.record_source_result(
                        s["source_id"], run_id, "cobertura_confirmada", documents_count=api_res["documents_count"]
                    )
                    continue

                res = outcome["res"]
                if not res["ok"]:
                    failed += 1
                    db.record_source_result(
                        s["source_id"], run_id, "falha_temporaria",
                        http_status=res.get("status_code"), error_type="http_error", error_message=res.get("error"),
                    )
                    continue
                if res["not_modified"]:
                    succeeded += 1
                    db.record_source_result(s["source_id"], run_id, "cobertura_confirmada")
                    continue
                valid, reason = validate_html_response(res["content"])
                if not valid:
                    failed += 1
                    db.record_source_result(
                        s["source_id"], run_id, "falha_temporaria",
                        http_status=res.get("status_code"), error_type=reason, error_message=f"Validacao rejeitada: {reason}",
                    )
                    continue

                links = extract_links_and_items(res["content"], s["url"])
                candidates = extract_candidate_opportunities_from_links(links, s)
                n, u = ingest_candidates(db, candidates, exclusions_cfg, run_id, client=shared_pdf_client, pdf_budget=pdf_budget)
                new_cnt += n
                upd_cnt += u
                succeeded += 1
                db.record_source_result(
                    s["source_id"], run_id, "cobertura_confirmada",
                    etag=res.get("etag"), last_modified=res.get("last_modified"),
                    content_hash=res.get("content_hash"), documents_count=len(links),
                )

    stats = {
        "status": "completed",
        "sources_planned": len(active_sources),
        "sources_attempted": attempted,
        "sources_succeeded": succeeded,
        "sources_partial": partial,
        "sources_failed": failed,
        "new_opportunities": new_cnt,
        "updated_opportunities": upd_cnt,
        "recovery_window_start": win_start,
        "recovery_window_end": win_end,
        "notes": f"Modo {mode} ({day_name}). Coleta paralela 4x. Catalogo total: {len(all_sources)}. Novidades: {new_cnt}.",
    }
    db.finish_run(run_id, stats)
    written = generate_all_outputs(db, run_id, ROOT / "reports", stats)
    record_report_delivery_state(db, run_id, stats)
    db.close()
    logger.info("Execucao %s concluida. Fontes: %d/%d | Novas: %d", run_id, succeeded, attempted, new_cnt)
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Radar Juridico Brasil")
    parser.add_argument("--mode", choices=["online", "baseline"], default="online")
    parser.add_argument("--full-rotation", action="store_true")
    parser.add_argument("--p0-p1-only", action="store_true")
    args = parser.parse_args()
    run_pipeline(mode=args.mode, full_rotation=args.full_rotation, p0_p1_only=args.p0_p1_only)
