"""
Mercari Inventory Tracker - Main Application
Flask-based GUI with Playwright scraping and Google Sheets integration.
"""

import json
import logging
import os
import sys
import threading
import webbrowser
from queue import Queue

from flask import Flask, render_template, Response, jsonify

from scraper import scrape_mercari_profile
from sheets import update_sheet

# Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Hardcoded config ──
PROFILE_URL = "https://jp.mercari.com/user/profile/791615526"
SHEET_URL = "https://docs.google.com/spreadsheets/d/1gmq3w_yAGSdMXWxrFmtXnpKlZI_pRThmVd147oOdS40/edit"
CREDENTIALS_FILE = "credentials.json"


def get_base_dir():
    """Get the base directory - works both in dev and PyInstaller bundle."""
    if getattr(sys, "frozen", False):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def get_credentials_path():
    """Resolve credentials.json path (bundled or alongside exe)."""
    if getattr(sys, "frozen", False):
        # For macOS .app bundle: exe is at .app/Contents/MacOS/MercariInventory
        # Go up 3 levels to find the directory containing the .app
        exe_path = os.path.dirname(sys.executable)  # Contents/MacOS
        contents_dir = os.path.dirname(exe_path)     # Contents
        app_dir = os.path.dirname(contents_dir)       # MercariInventory.app
        alongside_app = os.path.join(os.path.dirname(app_dir), CREDENTIALS_FILE)
        if os.path.exists(alongside_app):
            return alongside_app
        # Also check next to the executable directly (Windows .exe case)
        beside_exe = os.path.join(exe_path, CREDENTIALS_FILE)
        if os.path.exists(beside_exe):
            return beside_exe
    # Fallback to project directory
    return os.path.join(get_base_dir(), CREDENTIALS_FILE)


app = Flask(
    __name__,
    template_folder=os.path.join(get_base_dir(), "templates"),
)

# Global stop event for cancelling the scraping pipeline
_stop_event = threading.Event()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/extract", methods=["POST"])
def extract():
    """
    Run the full extraction pipeline:
    1. Scrape Mercari profile
    2. Upload to Google Sheets

    Returns Server-Sent Events (SSE) stream for real-time progress.
    """
    cred_path = get_credentials_path()
    if not os.path.exists(cred_path):
        return {"error": f"credentials.json が見つかりません: {cred_path}"}, 400

    # Queue for SSE messages
    message_queue = Queue()
    _stop_event.clear()

    def run_pipeline():
        try:
            # Step 1: Scrape (0% → 70%)
            # Use asymptotic formula: pct = 70 * (1 - 1/(1 + step*0.15))
            # This smoothly approaches 70% regardless of page count
            scrape_step = [0]

            def on_scrape_progress(msg):
                scrape_step[0] += 1
                step = scrape_step[0]
                pct = int(70 * (1 - 1 / (1 + step * 0.5)))
                pct = max(pct, 2)  # at least 2%
                message_queue.put({"type": "progress", "message": msg, "percent": pct})

            items = scrape_mercari_profile(
                profile_url=PROFILE_URL,
                progress_callback=on_scrape_progress,
                stop_event=_stop_event,
            )

            if not items:
                message_queue.put({
                    "type": "error",
                    "message": "商品が見つかりませんでした。URL を確認してください。",
                })
                return

            # Step 2: Upload to Google Sheets (75% → 95%)
            sheet_step = [0]

            def on_sheet_progress(msg):
                sheet_step[0] += 1
                pct = min(70 + sheet_step[0] * 8, 95)  # 78%, 86%, 94% → cap 95%
                message_queue.put({"type": "progress", "message": msg, "percent": pct})

            count = update_sheet(
                spreadsheet_url=SHEET_URL,
                credentials_path=cred_path,
                items=items,
                progress_callback=on_sheet_progress,
            )

            message_queue.put({
                "type": "complete",
                "message": f"完了: {count} 件の商品を Google Sheets に書き込みました",
                "count": count,
                "percent": 100,
            })

        except Exception as e:
            logger.exception("Pipeline error")
            message_queue.put({"type": "error", "message": str(e)})

        finally:
            message_queue.put(None)  # Signal completion

    # Start pipeline in background thread
    thread = threading.Thread(target=run_pipeline, daemon=True)
    thread.start()

    def generate():
        while True:
            msg = message_queue.get()
            if msg is None:
                break
            yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.route("/api/stop", methods=["POST"])
def stop():
    """Signal the scraping pipeline to stop and save partial data."""
    _stop_event.set()
    return jsonify({"status": "stopping"})


def main():
    """Launch the application."""
    port = 5847
    url = f"http://127.0.0.1:{port}"

    # Open browser after a short delay
    def open_browser():
        import time
        time.sleep(1.5)
        webbrowser.open(url)

    threading.Thread(target=open_browser, daemon=True).start()

    print(f"\n  Mercari 在庫管理ツール")
    print(f"  ブラウザで開いています: {url}")
    print(f"  終了するには Ctrl+C を押してください\n")

    app.run(host="127.0.0.1", port=port, debug=False)


if __name__ == "__main__":
    main()
