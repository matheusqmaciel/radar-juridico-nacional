from pathlib import Path
from typing import Any, Dict, List
import re
from pypdf import PdfReader
from parsers.text_normalizer import normalize_text, extract_currency_values

LEGAL_ROLE_PATTERNS = [
    r"procurador(?:\s+municipal|\s+juridico|\s+do\s+estado|\s+federal|\s+legislativo)?",
    r"advogado(?:\s+publico|\s+da\s+uniao)?",
    r"assessor\s+juridico",
    r"consultor\s+juridico",
    r"analista\s+judiciario\s*[-:,]?\s*area\s+judiciaria",
    r"oficial\s+de\s+justica",
    r"delegado\s+de\s+policia",
    r"juiz\s+(?:federal|de\s+direito|do\s+trabalho)",
    r"promotor\s+de\s+justica",
    r"defensor\s+publico",
    r"professor\s+(?:substituto|efetivo|adjunto|assistente|auxiliar|temporario)?[^.\n]{0,80}direito",
]


def extract_text_from_pdf(pdf_path: Path, enable_ocr: bool = True, max_ocr_pages: int = 15) -> Dict[str, Any]:
    reader = PdfReader(str(pdf_path))
    pages_text = []
    for page in reader.pages:
        pages_text.append(page.extract_text() or "")
    full_text = "\n".join(pages_text).strip()
    used_ocr = False

    if len(full_text) < 100 and enable_ocr:
        try:
            import pypdfium2 as pdfium
            import pytesseract
            pdf = pdfium.PdfDocument(str(pdf_path))
            ocr_chunks = []
            for i in range(min(len(pdf), max_ocr_pages)):
                bitmap = pdf[i].render(scale=2)
                pil_img = bitmap.to_pil()
                ocr_chunks.append(pytesseract.image_to_string(pil_img, lang="por"))
            full_text = "\n".join(ocr_chunks).strip()
            used_ocr = True
        except Exception as exc:
            return {
                "text": full_text,
                "pages": len(reader.pages),
                "used_ocr": False,
                "ocr_error": str(exc),
                "is_scanned_unreadable": len(full_text) < 100,
            }

    return {
        "text": full_text,
        "pages": len(reader.pages),
        "used_ocr": used_ocr,
        "is_scanned_unreadable": len(full_text) < 50,
    }


def scan_edital_for_legal_vacancies(text: str) -> Dict[str, Any]:
    norm = normalize_text(text)
    found_roles: List[str] = []
    for pat in LEGAL_ROLE_PATTERNS:
        for m in re.finditer(pat, norm):
            snippet = m.group(0).strip()
            if snippet not in found_roles:
                found_roles.append(snippet)

    salaries = extract_currency_values(text)
    has_law_degree = "bacharel em direito" in norm or "graduacao em direito" in norm or "diploma de direito" in norm
    has_oab = "oab" in norm or "ordem dos advogados" in norm
    has_legal_practice = "atividade juridica" in norm or "pratica juridica" in norm
    has_interdisciplinary = "area correlata" in norm or "areas afins" in norm or "interdisciplinar" in norm or "politicas publicas" in norm
    requires_doctorate = "doutorado em direito" in norm and "mestrado" not in norm

    return {
        "legal_roles_found": found_roles,
        "has_relevant_vacancy": len(found_roles) > 0 or has_law_degree,
        "salaries_found_brl": salaries,
        "mentions_law_degree": has_law_degree,
        "mentions_oab": has_oab,
        "mentions_legal_practice": has_legal_practice,
        "mentions_interdisciplinary": has_interdisciplinary,
        "requires_doctorate_only": requires_doctorate,
    }
