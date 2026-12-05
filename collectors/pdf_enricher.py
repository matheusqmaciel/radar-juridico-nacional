import hashlib
from pathlib import Path
from typing import Any, Dict, Optional
from parsers.pdf_parser import extract_text_from_pdf, scan_edital_for_legal_vacancies


def enrich_opportunity_from_pdf(
    opp: Dict[str, Any],
    client: Any,
    pdf_dir: Path,
    max_pdf_mb: int = 10,
) -> Dict[str, Any]:
    pdf_url = opp.get("edital_url") or (opp.get("official_url") if str(opp.get("official_url") or "").lower().endswith(".pdf") else None)
    if not pdf_url:
        return opp

    pdf_dir.mkdir(parents=True, exist_ok=True)
    fname = hashlib.sha256(pdf_url.encode("utf-8")).hexdigest()[:20] + ".pdf"
    dest = pdf_dir / fname

    if not dest.exists():
        try:
            resp = client.session.get(pdf_url, timeout=25, stream=True, verify=False)
            if resp.status_code != 200:
                return opp
            clen = int(resp.headers.get("Content-Length") or 0)
            if clen > max_pdf_mb * 1024 * 1024:
                return opp
            total = 0
            with open(dest, "wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    total += len(chunk)
                    if total > max_pdf_mb * 1024 * 1024:
                        dest.unlink(missing_ok=True)
                        return opp
                    f.write(chunk)
        except Exception:
            dest.unlink(missing_ok=True)
            return opp

    try:
        parsed = extract_text_from_pdf(dest, enable_ocr=False)
        text = parsed.get("text") or ""
        if len(text) < 80:
            return opp
        scan = scan_edital_for_legal_vacancies(text)
        enriched = dict(opp)
        if scan["legal_roles_found"]:
            enriched["requirements"] = (
                f"Vagas juridicas detectadas no PDF: {', '.join(scan['legal_roles_found'][:5])}. "
                + ("Exige Bacharel em Direito. " if scan["mentions_law_degree"] else "")
                + ("Menciona OAB. " if scan["mentions_oab"] else "")
                + ("Menciona atividade juridica. " if scan["mentions_legal_practice"] else "")
                + ("Admite area correlata/interdisciplinar. " if scan["mentions_interdisciplinary"] else "")
            ).strip()
        if scan["salaries_found_brl"] and not enriched.get("salary_initial_brl"):
            enriched["salary_initial_brl"] = max(scan["salaries_found_brl"])
        return enriched
    except Exception:
        return opp
