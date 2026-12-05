"""Coletor Playwright seletivo para portais SPA/JavaScript. Respeita CAPTCHA e autenticacao."""
import logging
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database.db import RadarDatabase
from parsers.html_parser import validate_html_response, extract_links_and_items
from main import extract_candidate_opportunities_from_links, ingest_candidates
from reports.generator import generate_all_outputs

TZ_BAHIA = ZoneInfo("America/Bahia")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("radar_playwright")


def run_playwright_sources(db_path: Path = ROOT / "data/radar.db") -> dict:
    from playwright.sync_api import sync_playwright

    with open(ROOT / "config/js_sources.yaml", "r", encoding="utf-8") as f:
        js_sources = yaml.safe_load(f)["sources"]
    with open(ROOT / "config/exclusions.yaml", "r", encoding="utf-8") as f:
        exclusions = yaml.safe_load(f)["exclusions"]

    db = RadarDatabase(db_path)
    db.init_schema()
    now = datetime.now(TZ_BAHIA)
    run_id = f"run_{now.strftime('%Y%m%d_%H%M%S')}_playwright"
    db.start_run(run_id, "playwright_selective", now.strftime("%A").lower(), len(js_sources))

    succeeded = failed = new_cnt = upd_cnt = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            locale="pt-BR",
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )
        page = context.new_page()
        page.set_default_timeout(30000)

        for s in js_sources:
            db.upsert_source({
                **s,
                "method": "playwright_js",
                "frequency": "diaria",
                "priority_tier": "P3",
                "fallback_source_id": "src_pci_ba" if s.get("uf") == "BA" else "src_pci_nacional",
            })
            try:
                page.goto(s["url"], wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(int(s.get("wait_ms", 4000)))
                html = page.content()
                valid, reason = validate_html_response(html)
                if not valid:
                    failed += 1
                    db.record_source_result(s["source_id"], run_id, "falha_temporaria", error_type=reason, error_message=f"Playwright rejeitado: {reason}")
                    continue
                links = extract_links_and_items(html, s["url"])
                cands = extract_candidate_opportunities_from_links(links, s)
                n, u = ingest_candidates(db, cands, exclusions, run_id)
                new_cnt += n
                upd_cnt += u
                succeeded += 1
                db.record_source_result(s["source_id"], run_id, "cobertura_confirmada", documents_count=len(links))
            except Exception as exc:
                failed += 1
                db.record_source_result(s["source_id"], run_id, "falha_temporaria", error_type="playwright_error", error_message=str(exc)[:300])

        browser.close()

    stats = {
        "status": "completed",
        "sources_planned": len(js_sources),
        "sources_attempted": len(js_sources),
        "sources_succeeded": succeeded,
        "sources_partial": 0,
        "sources_failed": failed,
        "new_opportunities": new_cnt,
        "updated_opportunities": upd_cnt,
        "notes": f"Playwright seletivo concluido: {succeeded}/{len(js_sources)} sucesso, {new_cnt} novidades.",
    }
    db.finish_run(run_id, stats)
    generate_all_outputs(db, run_id, ROOT / "reports", stats)
    db.close()
    logger.info(stats["notes"])
    return stats


if __name__ == "__main__":
    run_playwright_sources()
