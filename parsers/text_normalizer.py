import re
import unicodedata


def normalize_text(text: str) -> str:
    if not text:
        return ""
    nfkd = unicodedata.normalize("NFKD", text)
    no_accents = "".join(c for c in nfkd if not unicodedata.combining(c))
    cleaned = re.sub(r"\s+", " ", no_accents).strip().lower()
    return cleaned


def extract_edital_number(text: str) -> str:
    m = re.search(r"edital\s*(?:n[.º°o]*)?\s*(\d{1,4}/\d{4})", text, re.IGNORECASE)
    return m.group(1) if m else ""


def extract_currency_values(text: str) -> list[float]:
    matches = re.findall(r"R\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})", text)
    values = []
    for m in matches:
        try:
            values.append(float(m.replace(".", "").replace(",", ".")))
        except ValueError:
            pass
    return values
