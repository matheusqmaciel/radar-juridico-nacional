from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
import json
from parsers.text_normalizer import normalize_text

TZ_BAHIA = ZoneInfo("America/Bahia")

PNCP_BASE_URL = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
QUERIDO_DIARIO_BASE_URL = "https://queridodiario.ok.org.br/api/gazettes"

PNCP_CONTEST_KEYWORDS = [
    "concurso publico",
    "processo seletivo",
    "banca organizadora",
    "organizacao de concurso",
    "realizacao de concurso",
    "procurador",
    "magistratura",
    "defensoria",
    "promotor de justica",
    "delegado de policia",
    "professor substituto",
    "docente",
]

BAHIA_KEY_TERRITORY_IDS = [
    "2927408",  # Salvador
    "2910800",  # Feira de Santana
    "2933307",  # Vitoria da Conquista
    "2905701",  # Camacari
    "2913606",  # Ilheus
    "2914802",  # Itabuna
    "2918407",  # Juazeiro
    "2919207",  # Lauro de Freitas
    "2903201",  # Barreiras
]


def parse_pncp_items(payload: Dict[str, Any], source_id: str) -> List[Dict[str, Any]]:
    data = payload.get("data") or []
    results: List[Dict[str, Any]] = []
    for item in data:
        objeto = str(item.get("objetoCompra") or "").strip()
        norm_obj = normalize_text(objeto)
        if not objeto or not any(k in norm_obj for k in PNCP_CONTEST_KEYWORDS):
            continue

        orgao = item.get("orgaoEntidade") or {}
        unidade = item.get("unidadeOrgao") or {}
        cnpj = str(orgao.get("cnpj") or "").strip()
        ano = item.get("anoCompra") or datetime.now(TZ_BAHIA).year
        seq = item.get("sequencialCompra") or ""
        inst = str(orgao.get("razaoSocial") or unidade.get("nomeUnidade") or "Orgao Publico PNCP").strip()
        uf = str(unidade.get("ufSigla") or "").upper() or None
        mun = str(unidade.get("municipioNome") or "").strip() or None
        pub_date = str(item.get("dataPublicacaoPncp") or "")[:10] or datetime.now(TZ_BAHIA).date().isoformat()
        official_url = (
            f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}"
            if cnpj and seq
            else "https://pncp.gov.br/app/editais"
        )
        is_teaching = any(k in norm_obj for k in ["professor", "docente", "magisterio"])

        results.append({
            "institution": inst[:100],
            "role": f"Contratacao de banca / concurso: {objeto[:140]}",
            "uf": uf,
            "municipality": mun,
            "edital_number": f"PNCP-{ano}-{seq}" if seq else f"PNCP-{abs(hash(objeto)) % 1000000}",
            "edital_year": int(ano),
            "temporal_status": "Banca definida",
            "is_teaching": is_teaching,
            "is_bahia": uf == "BA",
            "source_type": "oficial_primaria",
            "reliability_status": "Confirmado por fonte oficial",
            "official_url": official_url,
            "published_at": pub_date,
            "requirements": "",
            "recommended_action": "Verificar contratacao de banca no PNCP e acompanhar publicacao do edital",
            "source_ids": [source_id],
        })
    return results


def fetch_pncp_contracts(client: Any, start_date: str, end_date: str, source_id: str) -> Dict[str, Any]:
    di = start_date.replace("-", "")
    df = end_date.replace("-", "")
    all_opps: List[Dict[str, Any]] = []
    errors: List[str] = []
    # Modalidades 8 (Dispensa) e 9 (Inexigibilidade) concentram contratacoes de bancas
    for modalidade in (8, 9):
        qs = urlencode({
            "dataInicial": di,
            "dataFinal": df,
            "codigoModalidadeContratacao": modalidade,
            "pagina": 1,
            "tamanhoPagina": 50,
        })
        url = f"{PNCP_BASE_URL}?{qs}"
        res = client.fetch(url)
        if not res["ok"]:
            errors.append(f"mod={modalidade}: {res.get('error')}")
            continue
        try:
            payload = json.loads(res["content"])
            all_opps.extend(parse_pncp_items(payload, source_id))
        except Exception as exc:
            errors.append(f"mod={modalidade} json_error: {exc}")

    return {
        "ok": len(errors) < 2,
        "opportunities": all_opps,
        "documents_count": len(all_opps),
        "error": ", ".join(errors) if errors else None,
    }


def parse_querido_diario_items(payload: Dict[str, Any], source_id: str) -> List[Dict[str, Any]]:
    gazettes = payload.get("gazettes") or []
    results: List[Dict[str, Any]] = []
    for g in gazettes:
        mun = str(g.get("territory_name") or "Municipio").strip()
        uf = str(g.get("state_code") or "").upper() or None
        pub_date = str(g.get("date") or datetime.now(TZ_BAHIA).date().isoformat())[:10]
        excerpts = g.get("excerpts") or []
        snippet = " ".join(excerpts)[:220].replace("\n", " ").strip()
        norm_snip = normalize_text(snippet)
        url = g.get("url") or g.get("txt_url") or "https://queridodiario.ok.org.br/"

        role = "Concurso ou Selecao Juridica Municipal (Diario Oficial)"
        is_teaching = False
        if "procurador" in norm_snip:
            role = f"Procurador Municipal ({mun}/{uf})"
        elif "assessor juridico" in norm_snip or "consultor juridico" in norm_snip:
            role = f"Assessor ou Consultor Juridico ({mun}/{uf})"
        elif "professor" in norm_snip or "docente" in norm_snip:
            role = f"Docencia Juridica / Professor ({mun}/{uf})"
            is_teaching = True

        results.append({
            "institution": f"Prefeitura / Municipio de {mun}",
            "role": role,
            "uf": uf,
            "municipality": mun,
            "edital_number": f"QD-{pub_date}-{g.get('territory_id', '0')}",
            "edital_year": int(pub_date[:4]),
            "temporal_status": "Edital publicado",
            "is_teaching": is_teaching,
            "is_bahia": uf == "BA",
            "source_type": "oficial_primaria",
            "reliability_status": "Confirmado por fonte oficial",
            "official_url": url,
            "published_at": pub_date,
            "requirements": snippet,
            "recommended_action": "Abrir Diario Oficial no Querido Diario e conferir texto integral da publicacao",
            "source_ids": [source_id],
        })
    return results


def fetch_querido_diario(
    client: Any,
    start_date: str,
    end_date: str,
    source_id: str,
    bahia_only: bool = False,
) -> Dict[str, Any]:
    params: List[tuple[str, str]] = [
        ("published_since", start_date),
        ("published_until", end_date),
        ("querystring", '"procurador municipal" "concurso"'),
        ("excerpt_size", "350"),
        ("number_of_excerpts", "2"),
        ("size", "25"),
    ]
    if bahia_only:
        for tid in BAHIA_KEY_TERRITORY_IDS:
            params.append(("territory_ids", tid))

    url = f"{QUERIDO_DIARIO_BASE_URL}?{urlencode(params)}"
    res = client.fetch(url)
    if not res["ok"]:
        return {"ok": False, "opportunities": [], "documents_count": 0, "error": res.get("error")}
    try:
        payload = json.loads(res["content"])
        opps = parse_querido_diario_items(payload, source_id)
        return {"ok": True, "opportunities": opps, "documents_count": len(opps), "error": None}
    except Exception as exc:
        return {"ok": False, "opportunities": [], "documents_count": 0, "error": str(exc)}
