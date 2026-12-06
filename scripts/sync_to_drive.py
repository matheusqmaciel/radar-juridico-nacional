"""Espelha os relatorios estruturados da pasta reports/ para o Google Drive (sem dados sensiveis)."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports"
DEFAULT_FOLDER_ID = "1vPHjVDdtFDkLEFrSF-lYb7B4CroOYboq"

FILES_TO_SYNC = [
    ("latest_report.md", "text/markdown"),
    ("latest_report.json", "application/json"),
    ("new_opportunities.json", "application/json"),
    ("monitored_contests.json", "application/json"),
    ("upcoming_deadlines.json", "application/json"),
    ("failed_sources.json", "application/json"),
    ("execution_status.json", "application/json"),
]


def sync_reports_to_drive() -> dict:
    sa_json = os.environ.get("GDRIVE_SERVICE_ACCOUNT_JSON", "").strip()
    folder_id = os.environ.get("GDRIVE_FOLDER_ID", "").strip() or DEFAULT_FOLDER_ID

    if not sa_json:
        print("Aviso: segredo GDRIVE_SERVICE_ACCOUNT_JSON nao configurado. Sincronizacao com o Drive ignorada sem erro.")
        return {"synced": 0, "skipped": True}

    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    info = json.loads(sa_json)
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/drive.file", "https://www.googleapis.com/auth/drive"]
    )
    service = build("drive", "v3", credentials=creds, cache_discovery=False)

    synced = 0
    for fname, mime in FILES_TO_SYNC:
        fpath = REPORTS_DIR / fname
        if not fpath.exists():
            continue

        # Verifica se o arquivo ja existe na pasta para atualizar no lugar (evita duplicatas)
        q = f"name = '{fname}' and '{folder_id}' in parents and trashed = false"
        existing = service.files().list(q=q, fields="files(id, name)", pageSize=5).execute().get("files", [])
        media = MediaFileUpload(str(fpath), mimetype=mime, resumable=False)

        if existing:
            service.files().update(fileId=existing[0]["id"], media_body=media).execute()
        else:
            metadata = {"name": fname, "parents": [folder_id]}
            service.files().create(body=metadata, media_body=media, fields="id").execute()
        synced += 1

    print(f"Sincronizados {synced} arquivos de relatorio no Google Drive com sucesso.")
    return {"synced": synced, "skipped": False}


if __name__ == "__main__":
    sync_reports_to_drive()
