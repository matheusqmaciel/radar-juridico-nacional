import hashlib
import time
from typing import Any, Dict, Optional
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BRAZILIAN_PUBLIC_DOMAINS = (".gov.br", ".jus.br", ".mp.br", ".edu.br", ".leg.br", ".def.br", ".uneb.br", ".ufba.br")


class ResilientHTTPClient:
    def __init__(self, timeout: int = 25, retry_backoff: Optional[list[int]] = None):
        self.timeout = timeout
        self.retry_backoff = retry_backoff or [2, 5, 12]
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            "Connection": "keep-alive",
        })

    def fetch(
        self,
        url: str,
        etag: Optional[str] = None,
        last_modified: Optional[str] = None,
    ) -> Dict[str, Any]:
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified

        last_err = None
        verify_ssl = True
        for attempt in range(len(self.retry_backoff) + 1):
            try:
                resp = self.session.get(
                    url,
                    headers=headers,
                    timeout=self.timeout,
                    allow_redirects=True,
                    verify=verify_ssl,
                )
                if resp.status_code == 304:
                    return {
                        "ok": True,
                        "not_modified": True,
                        "status_code": 304,
                        "etag": etag,
                        "last_modified": last_modified,
                        "content": "",
                        "content_hash": None,
                    }
                if resp.status_code == 200:
                    text = resp.text
                    chash = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()
                    return {
                        "ok": True,
                        "not_modified": False,
                        "status_code": 200,
                        "etag": resp.headers.get("ETag"),
                        "last_modified": resp.headers.get("Last-Modified"),
                        "content": text,
                        "content_hash": chash,
                    }
                last_err = f"HTTP {resp.status_code}"
                if resp.status_code in (403, 404, 429):
                    break
            except requests.exceptions.SSLError as exc:
                last_err = str(exc)
                # Portais publicos brasileiros frequentemente omitem cadeia intermediaria ICP-Brasil no Linux
                if verify_ssl and any(dom in url.lower() for dom in BRAZILIAN_PUBLIC_DOMAINS):
                    verify_ssl = False
                    continue
            except requests.RequestException as exc:
                last_err = str(exc)

            if attempt < len(self.retry_backoff):
                time.sleep(self.retry_backoff[attempt])

        return {
            "ok": False,
            "not_modified": False,
            "status_code": None,
            "error": last_err or "erro_desconhecido",
        }