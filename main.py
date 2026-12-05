import argparse
import logging
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo
import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from database.db import RadarDatabase, now_bahia_iso
from collectors.http_client import ResilientHTTPClient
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

        # Em fontes de docencia, exige menção a professor/docente/edital/direito
        if is_teaching_src:
            if not any(k in norm_title for k in ["professor", "docente", "magisterio", "edital", "selecao", "concurso"]):
                continue
        else:
            if not any(k in norm_title for k in DISCOVERY_KEYWORDS):
                continue
            # Evita links genericos de menu que so contenham a palavra "concurso" ou "edital"
            if norm_title in ("concursos", "editais", "concurso", "edital", "concursos abertos", "concursos previstos"):
                continue

        seen_urls.add(url)
        edital_num = extract_edital_number(title) or None
        salaries = extract_currency_values(title)
        uf = infer_uf(title, source.get("uf"))
        is_teaching = is_teaching_src or any(k in norm_title for k in ["professor", "docente", "magisterio"])
        temporal = "Inscricoes abertas" if "aberto" in norm_title or "aberta" in norm_title else "Edital publicado"
        if any(k in norm_title for k in ["comissao", "autorizad", "previsto", "banca", "dispensa"]):
            temporal = "Preparacao"
        elif any(k in norm_title for k in ["retific", "prorrog"]):
            temporal = "Em andamento"

        candidates.append({
            "institution": source["institution"] if source.get("uf") != "BR" else title[:70],
            "role": title[:140],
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
            "requirements": "",
            "recommended_action": "Abrir link oficial e confirmar requisitos literais do edital",
            "source_ids": [source["source_id"]],
        })
        if len(candidates) >= max_items:
            break

    return candidates


def seed_verified_baseline(db: RadarDatabase, run_id: str, exclusions: List[Dict[str, Any]]) -> Dict[str, int]:
    baseline_items = [
        {
            "institution": "TRF6",
            "role": "Juiz Federal Substituto",
            "uf": "MG",
            "banca": "FGV",
            "edital_number": "I Concurso TRF6",
            "edital_year": 2025,
            "temporal_status": "Em andamento",
            "source_type": "banca_oficial",
            "reliability_status": "Confirmado por fonte oficial",
            "official_url": "https://conhecimento.fgv.br/concursos/trf6",
            "published_at": "2026-12-02",
            "requirements": "Bacharel em Direito com 3 anos de atividade juridica e aprovacao no ENAM",
            "recommended_action": "Acompanhar homologacao e inicio dos preparativos do II Concurso TRF6",
            "source_ids": ["src_trf6_mag_fgv"],
        },
        {
            "institution": "TRF2",
            "role": "Juiz Federal Substituto",
            "uf": "RJ",
            "banca": "TRF2",
            "edital_number": "19o Concurso (Edital 118/2026)",
            "edital_year": 2026,
            "temporal_status": "Em andamento",
            "source_type": "oficial_primaria",
            "reliability_status": "Confirmado por fonte oficial",
            "official_url": "https://www.trf2.jus.br/trf2/artigo/acma/19o-concurso-para-juiz-federal-substituto-da-2a-regiao",
            "published_at": "2026-11-25",
            "requirements": "Bacharel em Direito com 3 anos de atividade juridica e aprovacao no ENAM",
            "recommended_action": "Certame em fase de prova oral (monitorar futuro 20o concurso)",
            "source_ids": ["src_trf2_mag"],
        },
        {
            "institution": "TRF5",
            "role": "Juiz Federal Substituto",
            "uf": "PE",
            "banca": "FGV",
            "edital_number": "XVI Concurso TRF5",
            "edital_year": 2026,
            "temporal_status": "Em andamento",
            "source_type": "banca_oficial",
            "reliability_status": "Confirmado por fonte oficial",
            "official_url": "https://conhecimento.fgv.br/concursos/trf5juiz26",
            "published_at": "2026-08-18",
            "requirements": "Bacharel em Direito com 3 anos de atividade juridica e aprovacao no ENAM",
            "recommended_action": "Acompanhar andamentos e resultados na FGV",
            "source_ids": ["src_trf5_mag_fgv"],
        },
        {
            "institution": "MPF",
            "role": "Procurador da Republica",
            "uf": "DF",
            "banca": "MPF",
            "edital_number": "31o Concurso",
            "edital_year": 2026,
            "vacancies": "58",
            "salary_initial_brl": 39753.22,
            "temporal_status": "Em andamento",
            "source_type": "oficial_primaria",
            "reliability_status": "Confirmado por fonte oficial",
            "official_url": "https://www.mpf.mp.br/o-mpf/sobre-o-mpf/estagios-e-concursos/concursos-de-procuradores/31o-concurso",
            "published_at": "2026-10-08",
            "requirements": "Bacharel em Direito com 3 anos de atividade juridica",
            "recommended_action": "Acompanhar publicacoes do 31o concurso e atos preparatorios do 32o",
            "source_ids": ["src_mpf_31"],
        },
        {
            "institution": "ENAM/ENFAM/CNJ",
            "role": "Exame Nacional da Magistratura (6o ENAM 2026.2)",
            "uf": "DF",
            "banca": "FGV",
            "edital_number": "02/2026",
            "edital_year": 2026,
            "fee_brl": 120.00,
            "registration_start": "2026-08-25",
            "registration_end": "2026-09-24",
            "exam_date": "2026-11-29",
            "temporal_status": "Em andamento",
            "source_type": "banca_oficial",
            "reliability_status": "Confirmado por fonte oficial",
            "official_url": "https://conhecimento.fgv.br/exames/enam/6exame",
            "edital_url": "https://conhecimento.fgv.br/sites/default/files/concursos/edital-enam-2026_2_fnl.pdf",
            "published_at": "2026-11-29",
            "requirements": "Bacharel em Direito",
            "recommended_action": "Acompanhar gabaritos, recursos do 6o ENAM e abertura do 7o ENAM (2027.1)",
            "source_ids": ["src_enam_fgv"],
        },
        {
            "institution": "AGU/ENAP",
            "role": "Advogado da Uniao, PGFN, Procurador Federal e Procurador do Banco Central",
            "uf": "DF",
            "banca": "CEBRASPE",
            "edital_number": "AGU Unificado 2026 (Regulamento)",
            "edital_year": 2026,
            "vacancies": "170",
            "temporal_status": "Regulamento publicado",
            "source_type": "secundaria_descoberta",
            "reliability_status": "Informacao secundaria aguardando confirmacao",
            "official_url": "https://www.gov.br/agu/pt-br/acesso-a-informacao/servidores/concursos",
            "published_at": "2026-12-02",
            "requirements": "Bacharel em Direito, OAB e pratica forense conforme regulamento",
            "recommended_action": "Confirmar publicacao oficial do regulamento no DOU e monitorar edital iminente",
            "source_ids": ["src_agu_enap"],
        },
        {
            "institution": "MPBA",
            "role": "Promotor de Justica Substituto",
            "uf": "BA",
            "banca": "A definir (ultimo: CEFETBAHIA)",
            "edital_number": "Novo concurso anunciado",
            "edital_year": 2026,
            "temporal_status": "Preparacao",
            "source_type": "secundaria_descoberta",
            "reliability_status": "Informacao secundaria aguardando confirmacao",
            "official_url": "https://www.mpba.mp.br/concursos",
            "published_at": "2026-12-02",
            "requirements": "Bacharel em Direito com 3 anos de atividade juridica",
            "recommended_action": "Monitorar ata oficial do Conselho Superior do MPBA e formacao de comissao",
            "source_ids": ["src_mpba"],
        },
        {
            "institution": "PGE-BA",
            "role": "Analista de Procuradoria (Apoio Juridico)",
            "uf": "BA",
            "banca": "FCC",
            "edital_number": "Dispensa FCC 2026",
            "edital_year": 2026,
            "vacancies": "135 (total analistas e assistentes)",
            "temporal_status": "Banca definida",
            "source_type": "secundaria_descoberta",
            "reliability_status": "Informacao secundaria aguardando confirmacao",
            "official_url": "https://www.pge.ba.gov.br/",
            "published_at": "2026-10-13",
            "requirements": "Bacharel em Direito para especialidade de Apoio Juridico",
            "recommended_action": "Acompanhar publicacao do edital pela FCC no DOE-BA",
            "source_ids": ["src_pge_ba"],
        },
        {
            "institution": "UEMA",
            "role": "Professor Substituto de Direito",
            "uf": "MA",
            "municipality": "Codo",
            "banca": "SUCONS/UEMA",
            "edital_number": "267/2026-SUCONS/UEMA",
            "edital_year": 2026,
            "fee_brl": 100.00,
            "registration_start": "2026-11-25",
            "registration_end": "2026-12-02",
            "temporal_status": "Inscricoes encerradas",
            "is_teaching": True,
            "source_type": "oficial_primaria",
            "reliability_status": "Confirmado por fonte oficial",
            "official_url": "https://concursoseseletivos.uema.br/eventos/detalhes/9353673c-6641-42ef-9638-0ee29d8615f0",
            "published_at": "2026-11-24",
            "requirements": "Graduacao em Direito e titulacao conforme edital docente",
            "recommended_action": "Preservado no historico (inscricoes encerradas em 02/12/2026)",
            "source_ids": [],
        },
    ]

    counts = {"new": 0, "updated": 0}
    for raw in baseline_items:
        excluded, exc_reason = check_exclusion(raw, exclusions)
        classified = classify_opportunity(raw)
        classified["is_excluded"] = excluded
        classified["exclusion_reason"] = exc_reason
        _, ev, _ = db.upsert_opportunity(classified, run_id)
        if ev == "nova_oportunidade":
            counts["new"] += 1
        elif ev != "documento_duplicado":
            counts["updated"] += 1
    return counts


def run_pipeline(mode: str = "online", db_path: Path = ROOT / "data/radar.db") -> Dict[str, Any]:
    db = RadarDatabase(db_path)
    db.init_schema()
    ok_int, int_msg = db.check_integrity()
    if not ok_int:
        raise RuntimeError(f"Integridade do banco comprometida: {int_msg}")

    sources_cfg = load_yaml("sources.yaml")["sources"]
    monitored_cfg = load_yaml("monitored_contests.yaml")["contests"]
    exclusions_cfg = load_yaml("exclusions.yaml")["exclusions"]
    bahia_cfg = load_yaml("bahia_municipios.yaml")
    limits_cfg = load_yaml("operational_limits.yaml")

    for s in sources_cfg:
        db.upsert_source(s)

    sync_monitored_contests(db, monitored_cfg)

    ts = now_bahia_iso()
    with db.conn:
        for e in exclusions_cfg:
            db.conn.execute(
                """INSERT OR IGNORE INTO exclusions (
                    exclusion_id, scope, institution, career, edital_number, edital_year,
                    permanent, reversible, reason, needs_confirmation, created_at, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                (
                    e["exclusion_id"], e["scope"], e.get("institution"), e.get("career"),
                    e.get("edital_number"), e.get("edital_year"), int(e.get("permanent", False)),
                    int(e.get("reversible", True)), e["reason"], int(e.get("needs_confirmation", False)), ts,
                ),
            )
        for m in bahia_cfg["seeded_priority_municipalities"]:
            db.conn.execute(
                """INSERT OR IGNORE INTO bahia_territories (
                    ibge_code, municipality, region, official_portal_url, gazette_source,
                    monitoring_mechanism, frequency, last_success_at, coverage_status, gaps
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    m["ibge_code"], m["municipality"], m["region"], m["official_portal_url"],
                    m["gazette_source"], "coletor_direto_e_agregador", "diaria", None,
                    m["coverage_status"], "Sincronizacao completa dos 417 municipios via IBGE",
                ),
            )
        for c in monitored_cfg:
            if c.get("registration_end"):
                db.conn.execute(
                    """INSERT OR IGNORE INTO deadlines
                    (deadline_id, contest_id, deadline_type, due_at, timezone, description, active)
                    VALUES (?, ?, 'encerramento_inscricoes', ?, 'America/Bahia', ?, 1)""",
                    (f"dl_reg_{c['contest_id']}", c["contest_id"], c["registration_end"], f"Encerramento inscricoes: {c['institution']} ({c['role']})"),
                )
            if c.get("exam_date"):
                db.conn.execute(
                    """INSERT OR IGNORE INTO deadlines
                    (deadline_id, contest_id, deadline_type, due_at, timezone, description, active)
                    VALUES (?, ?, 'prova', ?, 'America/Bahia', ?, 1)""",
                    (f"dl_exam_{c['contest_id']}", c["contest_id"], c["exam_date"], f"Data da prova: {c['institution']} ({c['role']})"),
                )

    now = datetime.now(TZ_BAHIA)
    run_id = f"run_{now.strftime('%Y%m%d_%H%M%S')}_{mode}"
    day_name = now.strftime("%A").lower()
    win_start, win_end, _ = compute_recovery_window(
        db,
        default_rolling_days=limits_cfg["rolling_window_days"],
        initial_start=limits_cfg["initial_retroactive_start_date"],
    )

    db.start_run(run_id, mode, day_name, len(sources_cfg))

    attempted = succeeded = partial = failed = 0
    new_cnt = upd_cnt = 0

    if mode == "baseline":
        base_counts = seed_verified_baseline(db, run_id, exclusions_cfg)
        new_cnt += base_counts["new"]
        upd_cnt += base_counts["updated"]
        for s in sources_cfg:
            db.record_source_result(
                s["source_id"], run_id, "nao_implementada" if s["source_id"] == "src_dou_api" else "cobertura_parcial",
                documents_count=0,
            )
            attempted += 1
            partial += 1
    else:
        client = ResilientHTTPClient(
            timeout=limits_cfg["http_timeout_seconds"],
            retry_backoff=limits_cfg["retry_backoff_seconds"],
        )
        for s in sources_cfg:
            attempted += 1
            row = db.conn.execute(
                "SELECT etag, last_modified FROM sources_registry WHERE source_id = ?", (s["source_id"],)
            ).fetchone()
            res = client.fetch(s["url"], etag=row["etag"] if row else None, last_modified=row["last_modified"] if row else None)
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
            for cand in candidates:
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

            succeeded += 1
            db.record_source_result(
                s["source_id"], run_id, "cobertura_confirmada",
                etag=res.get("etag"), last_modified=res.get("last_modified"),
                content_hash=res.get("content_hash"), documents_count=len(links),
            )

    stats = {
        "status": "completed",
        "sources_planned": len(sources_cfg),
        "sources_attempted": attempted,
        "sources_succeeded": succeeded,
        "sources_partial": partial,
        "sources_failed": failed,
        "new_opportunities": new_cnt,
        "updated_opportunities": upd_cnt,
        "recovery_window_start": win_start,
        "recovery_window_end": win_end,
        "notes": f"Modo {mode}. Janela retroativa: {win_start} a {win_end}. Novidades detectadas: {new_cnt}.",
    }
    db.finish_run(run_id, stats)
    written = generate_all_outputs(db, run_id, ROOT / "reports", stats)
    record_report_delivery_state(db, run_id, stats)
    db.close()
    logger.info("Execucao %s concluida. Novas: %d | Arquivos: %d", run_id, new_cnt, len(written))
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Radar Juridico Brasil")
    parser.add_argument("--mode", choices=["online", "baseline"], default="online")
    args = parser.parse_args()
    run_pipeline(mode=args.mode)