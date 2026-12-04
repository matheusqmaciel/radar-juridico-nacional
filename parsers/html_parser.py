from typing import Dict, List, Tuple
from bs4 import BeautifulSoup
from parsers.text_normalizer import normalize_text

BLOCK_INDICATORS = [
    "captcha",
    "recaptcha",
    "cloudflare",
    "access denied",
    "acesso negado",
    "forbidden",
    "pagina nao encontrada",
    "erro 404",
    "erro 500",
    "temporariamente indisponivel",
]


def validate_html_response(html: str, expected_keywords: List[str] | None = None) -> Tuple[bool, str]:
    if not html or len(html.strip()) < 80:
        return (False, "html_vazio_ou_insuficiente")
    norm = normalize_text(html[:8000])
    for ind in BLOCK_INDICATORS:
        if ind in norm and len(norm) < 2500:
            return (False, f"bloqueio_ou_erro_detectado:{ind}")
    soup = BeautifulSoup(html, "lxml")
    body_text = soup.get_text(" ", strip=True)
    if len(body_text) < 50:
        return (False, "conteudo_textual_vazio")
    if expected_keywords:
        norm_body = normalize_text(body_text)
        if not any(normalize_text(k) in norm_body for k in expected_keywords):
            return (False, "estrutura_alterada_sem_elementos_esperados")
    return (True, "ok")


def extract_links_and_items(html: str, base_url: str = "") -> List[Dict[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    items = []
    for a in soup.find_all("a", href=True):
        title = a.get_text(" ", strip=True)
        href = a["href"].strip()
        if not title or len(title) < 6:
            continue
        if href.startswith("/") and base_url:
            href = base_url.rstrip("/") + href
        items.append({"title": title, "url": href})
    return items


def extract_next_page_url(html: str, base_url: str = "") -> str | None:
    soup = BeautifulSoup(html, "lxml")
    for a in soup.find_all("a", href=True):
        txt = normalize_text(a.get_text(" ", strip=True))
        rel = a.get("rel") or []
        if "next" in rel or txt in ("proxima", "proximo", "seguinte", "next", ">", ">>"):
            href = a["href"].strip()
            if href.startswith("/") and base_url:
                return base_url.rstrip("/") + href
            return href
    return None
