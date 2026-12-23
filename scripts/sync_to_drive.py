"""Espelha os relatorios estruturados da pasta reports/ para o Google Drive (sem dados sensiveis)."""
import json
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports"
DEFAULT_FOLDER_ID = "1vPHjVDdtFDkLEFrSF-lYb7B4CroOYboq"
HTTP_TIMEOUT_SECONDS = 180
CHUNK_SIZE_BYTES = 2 * 1024 * 1024
MAX_ATTEMPTS = 3

FILES_TO_SYNC = [
    ("latest_report.md", "text/markdown", True),
    ("new_opportunities.json", "application/json", True),
    ("monitored_contests.json", "application/json", True),
    ("upcoming_deadlines.json", "application/json", True),
    ("failed_sources.json", "application/json", True),
    ("execution_status.json", "application/json", True),
    ("latest_report.json", "application/json", False),
]


def _upload_with_retries(service, folder_id: str, fname: str, fpath: Path, mime: str) -> None:
    from googleapiclient.http import MediaFileUpload

    q = f"name = '{fname}' and '{folder_id}' in parents and trashed = false"
    last_err = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            existing = service.files().list(q=q, fields="files(id, name)", pageSize=5).execute(num_retries=3).get("files", [])
            use_resumable = fpath.stat().st_size > 256 * 1024
            media = MediaFileUpload(str(fpath), mimetype=mime, resumable=use_resumable, chunksize=CHUNK_SIZE_BYTES if use_resumable else -1)
            if existing:
                request = service.files().update(fileId=existing[0]["id"], media_body=media)
            else:
                request = service.files().create(body={"name": fname, "parents": [folder_id]}, media_body=media, fields="id")
            if use_resumable:
                response = None
                while response is None:
                    _, response = request.next_chunk(num_retries=3)
            else:
                request.execute(num_retries=3)
            return
        except Exception as exc:
            last_err = exc
            if attempt < MAX_ATTEMPTS:
                time.sleep(5 * attempt)
    raise last_err


def sync_reports_to_drive() -> dict:
    sa_json = os.environ.get("GDRIVE_SERVICE_ACCOUNT_JSON", "").strip()
    folder_id = os.environ.get("GDRIVE_FOLDER_ID", "").strip() or DEFAULT_FOLDER_ID
    if not sa_json:
        print("Aviso: segredo GDRIVE_SERVICE_ACCOUNT_JSON nao configurado. Sincronizacao ignorada.")
        return {"synced": 0, "skipped": True, "failed": []}

    import google_auth_httplib2
    import httplib2
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    info = json.loads(sa_json)
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/drive.file", "https://www.googleapis.com/auth/drive"]
    )
    authed_http = google_auth_httplib2.AuthorizedHttp(creds, http=httplib2.Http(timeout=HTTP_TIMEOUT_SECONDS))
    service = build("drive", "v3", http=authed_http, cache_discovery=False)

    synced = 0
    failed = []
    critical_failures = []
    for fname, mime, is_critical in FILES_TO_SYNC:
        fpath = REPORTS_DIR / fname
        if not fpath.exists():
            continue
        try:
            _upload_with_retries(service, folder_id, fname, fpath, mime)
            synced += 1
        except Exception as exc:
            failed.append({"file": fname, "error": str(exc)})
            print(f"Erro ao sincronizar {fname}: {exc}")
            if is_critical:
                critical_failures.append(fname)

    print(f"Sincronizados {synced} arquivos no Google Drive (falhas: {len(failed)}).")
    if critical_failures:
        raise RuntimeError(f"Falha em arquivos criticos: {', '.join(critical_failures)}")
    return {"synced": synced, "skipped": False, "failed": failed}


if __name__ == "__main__":
    sync_reports_to_drive()
