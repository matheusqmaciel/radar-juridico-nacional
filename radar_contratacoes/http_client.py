"""Cliente HTTP economico e resiliente usando apenas biblioteca padrao Python.

Implementa:
- ETag e Last-Modified (cache condicional)
- Respeito a Retry-After em HTTP 429 (sem esperas longas dentro de runners)
- Poucas tentativas com backoff exponencial e variacao em 5xx/timeout
- Classificacao explicita de 401/403/CAPTCHA, 404, 429, 5xx
- Limite estrito de redirecionamentos e tamanho de resposta
- Deteccao de HTML retornado no lugar de JSON ou PDF
- Validacao de resposta vazia antes de registrar zero resultados
- Pacing minimo por dominio (baixa concorrencia)
"""
from __future__ import annotations

import hashlib
import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional

from .models import FetchStatus, HttpOutcome

DEFAULT_UA = (
    "Mozilla/5.0 (compatible; Google-Agent; "
    "+https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
)


class _LimitedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, max_redirects: int = 3) -> None:
        super().__init__()
        self.max_redirects = max_redirects
        self.count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.count += 1
        if self.count > self.max_redirects:
            raise urllib.error.HTTPError(
                newurl, code, f"Limite de {self.max_redirects} redirecionamentos excedido", headers, fp
            )
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme not in ("http", "https"):
            raise urllib.error.URLError(f"Esquema de redirecionamento bloqueado: {parsed.scheme}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _parse_retry_after(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    try:
        return max(0.0, float(value.strip()))
    except ValueError:
        return None


def _looks_like_captcha(raw: bytes) -> bool:
    sample = raw[:4096].lower()
    return any(tok in sample for tok in (b"captcha", b"cf-chl-bypass", b"g-recaptcha", b"hcaptcha", b"access denied"))


class SafeHttpClient:
    def __init__(
        self,
        *,
        user_agent: str = DEFAULT_UA,
        timeout_seconds: int = 12,
        max_retries: int = 2,
        max_retry_wait_seconds: float = 5.0,
        min_domain_interval_seconds: float = 1.5,
        max_bytes: int = 5_000_000,
        max_redirects: int = 3,
        sleep_fn: Callable[[float], None] = time.sleep,
        transport_fn: Optional[Callable[[urllib.request.Request, int], tuple[int, str, dict[str, str], bytes, int]]] = None,
    ) -> None:
        self.user_agent = user_agent
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.max_retry_wait_seconds = max_retry_wait_seconds
        self.min_domain_interval_seconds = min_domain_interval_seconds
        self.max_bytes = max_bytes
        self.max_redirects = max_redirects
        self.sleep_fn = sleep_fn
        self.transport_fn = transport_fn
        self._last_domain_ts: dict[str, float] = {}
        self.domain_rate_limited: dict[str, int] = {}

    def _pace(self, url: str) -> None:
        host = urllib.parse.urlparse(url).netloc.lower()
        prev = self._last_domain_ts.get(host)
        if prev is not None and self.min_domain_interval_seconds > 0:
            gap = time.monotonic() - prev
            if gap < self.min_domain_interval_seconds:
                self.sleep_fn(self.min_domain_interval_seconds - gap)
        self._last_domain_ts[host] = time.monotonic()

    def _default_transport(
        self, req: urllib.request.Request, timeout: int
    ) -> tuple[int, str, dict[str, str], bytes, int]:
        redir = _LimitedRedirectHandler(max_redirects=self.max_redirects)
        opener = urllib.request.build_opener(redir)
        with opener.open(req, timeout=timeout) as resp:
            data = resp.read(self.max_bytes + 1)
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp.geturl(), hdrs, data, redir.count

    def get(
        self,
        url: str,
        *,
        expected_type: str = "json",
        etag: Optional[str] = None,
        last_modified: Optional[str] = None,
    ) -> HttpOutcome:
        headers = {"User-Agent": self.user_agent}
        if expected_type == "json":
            headers["Accept"] = "application/json"
        elif expected_type == "pdf":
            headers["Accept"] = "application/pdf"
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified

        host = urllib.parse.urlparse(url).netloc.lower()
        t0 = time.monotonic()

        for attempt in range(self.max_retries + 1):
            self._pace(url)
            req = urllib.request.Request(url, headers=headers, method="GET")
            try:
                fn = self.transport_fn or self._default_transport
                status, final_url, resp_hdrs, raw, redir_count = fn(req, self.timeout_seconds)
                elapsed = round(time.monotonic() - t0, 3)

                if status == 304:
                    return HttpOutcome(
                        ok=True,
                        url=url,
                        final_url=final_url,
                        status_code=304,
                        fetch_status=FetchStatus.OK_NO_RESULTS,
                        headers=resp_hdrs,
                        elapsed_seconds=elapsed,
                        not_modified=True,
                        redirect_count=redir_count,
                    )

                truncated = len(raw) > self.max_bytes
                if truncated:
                    raw = raw[: self.max_bytes]
                    return HttpOutcome(
                        ok=False,
                        url=url,
                        final_url=final_url,
                        status_code=status,
                        fetch_status=FetchStatus.DOC_NOT_RETRIEVED,
                        headers=resp_hdrs,
                        raw_bytes=b"",
                        elapsed_seconds=elapsed,
                        error_detail=f"Arquivo excedeu limite maximo de {self.max_bytes} bytes.",
                        truncated=True,
                        redirect_count=redir_count,
                    )

                ct = resp_hdrs.get("content-type", "").lower()
                sha = hashlib.sha256(raw).hexdigest() if raw else None

                # Resposta vazia so e aceita como sem resultados se HTTP 204 ou JSON vazio valido
                if status == 204:
                    return HttpOutcome(
                        ok=True,
                        url=url,
                        final_url=final_url,
                        status_code=204,
                        fetch_status=FetchStatus.OK_NO_RESULTS,
                        headers=resp_hdrs,
                        elapsed_seconds=elapsed,
                        redirect_count=redir_count,
                    )
                if not raw.strip():
                    return HttpOutcome(
                        ok=False,
                        url=url,
                        final_url=final_url,
                        status_code=status,
                        fetch_status=FetchStatus.TEMP_UNAVAILABLE,
                        headers=resp_hdrs,
                        elapsed_seconds=elapsed,
                        error_detail=f"Corpo vazio inesperado com HTTP {status}.",
                        redirect_count=redir_count,
                    )

                if expected_type == "json":
                    stripped = raw.lstrip()
                    if "html" in ct or stripped.startswith((b"<!doctype", b"<html", b"<HTML")):
                        st_err = FetchStatus.ACCESS_BLOCKED if _looks_like_captcha(raw) else FetchStatus.TEMP_UNAVAILABLE
                        return HttpOutcome(
                            ok=False,
                            url=url,
                            final_url=final_url,
                            status_code=status,
                            fetch_status=st_err,
                            headers=resp_hdrs,
                            elapsed_seconds=elapsed,
                            error_detail="HTML recebido no lugar de JSON.",
                            redirect_count=redir_count,
                        )
                    try:
                        parsed = json.loads(raw.decode("utf-8", errors="replace"))
                    except json.JSONDecodeError as exc:
                        return HttpOutcome(
                            ok=False,
                            url=url,
                            final_url=final_url,
                            status_code=status,
                            fetch_status=FetchStatus.TEMP_UNAVAILABLE,
                            headers=resp_hdrs,
                            elapsed_seconds=elapsed,
                            error_detail=f"JSON invalido: {exc}",
                            redirect_count=redir_count,
                        )
                    self.domain_rate_limited[host] = 0
                    return HttpOutcome(
                        ok=True,
                        url=url,
                        final_url=final_url,
                        status_code=status,
                        fetch_status=FetchStatus.OK_WITH_RESULTS if parsed else FetchStatus.OK_NO_RESULTS,
                        headers=resp_hdrs,
                        raw_bytes=raw,
                        json_data=parsed,
                        content_sha256=sha,
                        elapsed_seconds=elapsed,
                        redirect_count=redir_count,
                    )

                if expected_type == "pdf":
                    if not raw.startswith(b"%PDF-"):
                        return HttpOutcome(
                            ok=False,
                            url=url,
                            final_url=final_url,
                            status_code=status,
                            fetch_status=FetchStatus.DOC_NOT_RETRIEVED,
                            headers=resp_hdrs,
                            elapsed_seconds=elapsed,
                            error_detail=f"Conteudo nao e PDF valido (Content-Type: {ct or 'ausente'}).",
                            redirect_count=redir_count,
                        )
                    return HttpOutcome(
                        ok=True,
                        url=url,
                        final_url=final_url,
                        status_code=status,
                        fetch_status=FetchStatus.OK_WITH_RESULTS,
                        headers=resp_hdrs,
                        raw_bytes=raw,
                        content_sha256=sha,
                        elapsed_seconds=elapsed,
                        redirect_count=redir_count,
                    )

                if _looks_like_captcha(raw):
                    return HttpOutcome(
                        ok=False,
                        url=url,
                        final_url=final_url,
                        status_code=status,
                        fetch_status=FetchStatus.ACCESS_BLOCKED,
                        headers=resp_hdrs,
                        elapsed_seconds=elapsed,
                        error_detail="Bloqueio ou desafio CAPTCHA detectado no HTML.",
                        redirect_count=redir_count,
                    )
                return HttpOutcome(
                    ok=True,
                    url=url,
                    final_url=final_url,
                    status_code=status,
                    fetch_status=FetchStatus.OK_WITH_RESULTS,
                    headers=resp_hdrs,
                    raw_bytes=raw,
                    content_sha256=sha,
                    elapsed_seconds=elapsed,
                    redirect_count=redir_count,
                )

            except urllib.error.HTTPError as err:
                elapsed = round(time.monotonic() - t0, 3)
                hdrs = {k.lower(): v for k, v in (err.headers.items() if err.headers else [])}
                code = err.code
                if code == 304:
                    return HttpOutcome(
                        ok=True,
                        url=url,
                        final_url=url,
                        status_code=304,
                        fetch_status=FetchStatus.OK_NO_RESULTS,
                        headers=hdrs,
                        elapsed_seconds=elapsed,
                        not_modified=True,
                    )
                if code == 401:
                    return HttpOutcome(
                        ok=False,
                        url=url,
                        final_url=url,
                        status_code=401,
                        fetch_status=FetchStatus.AUTH_REQUIRED,
                        headers=hdrs,
                        elapsed_seconds=elapsed,
                        error_detail="Autenticacao necessaria (HTTP 401).",
                    )
                if code == 403:
                    return HttpOutcome(
                        ok=False,
                        url=url,
                        final_url=url,
                        status_code=403,
                        fetch_status=FetchStatus.ACCESS_BLOCKED,
                        headers=hdrs,
                        elapsed_seconds=elapsed,
                        error_detail="Acesso bloqueado pela origem (HTTP 403). Nunca tratar como zero resultados.",
                    )
                if code == 404:
                    return HttpOutcome(
                        ok=False,
                        url=url,
                        final_url=url,
                        status_code=404,
                        fetch_status=FetchStatus.DOC_NOT_RETRIEVED,
                        headers=hdrs,
                        elapsed_seconds=elapsed,
                        error_detail="Recurso nao encontrado (HTTP 404). Verificar referencia atual no portal de origem.",
                    )
                if code == 429:
                    self.domain_rate_limited[host] = self.domain_rate_limited.get(host, 0) + 1
                    ra = _parse_retry_after(hdrs.get("retry-after"))
                    # Respeita Retry-After curto; evita gastar minutos em espera longa
                    if attempt < self.max_retries and ra is not None and ra <= self.max_retry_wait_seconds:
                        self.min_domain_interval_seconds = min(5.0, max(self.min_domain_interval_seconds * 1.5, ra))
                        self.sleep_fn(ra)
                        continue
                    return HttpOutcome(
                        ok=False,
                        url=url,
                        final_url=url,
                        status_code=429,
                        fetch_status=FetchStatus.TEMP_UNAVAILABLE,
                        headers=hdrs,
                        elapsed_seconds=elapsed,
                        retry_after_seconds=ra,
                        error_detail=f"Limite de taxa excedido (HTTP 429, Retry-After={ra}). Checkpoint deve ser preservado.",
                    )
                if 500 <= code < 600 and attempt < self.max_retries:
                    wait = min(self.max_retry_wait_seconds, (0.8 * (2**attempt)) + random.uniform(0.05, 0.25))
                    self.sleep_fn(wait)
                    continue
                return HttpOutcome(
                    ok=False,
                    url=url,
                    final_url=url,
                    status_code=code,
                    fetch_status=FetchStatus.TEMP_UNAVAILABLE,
                    headers=hdrs,
                    elapsed_seconds=elapsed,
                    error_detail=f"Erro HTTP {code}: {err.reason}",
                )
            except Exception as exc:
                elapsed = round(time.monotonic() - t0, 3)
                if attempt < self.max_retries:
                    wait = min(self.max_retry_wait_seconds, (0.8 * (2**attempt)) + random.uniform(0.05, 0.25))
                    self.sleep_fn(wait)
                    continue
                return HttpOutcome(
                    ok=False,
                    url=url,
                    final_url=url,
                    status_code=None,
                    fetch_status=FetchStatus.TEMP_UNAVAILABLE,
                    elapsed_seconds=elapsed,
                    error_detail=f"Falha de rede/timeout: {type(exc).__name__}: {exc}",
                )

        return HttpOutcome(
            ok=False,
            url=url,
            final_url=url,
            status_code=None,
            fetch_status=FetchStatus.TEMP_UNAVAILABLE,
            elapsed_seconds=round(time.monotonic() - t0, 3),
            error_detail="Tentativas esgotadas.",
        )
