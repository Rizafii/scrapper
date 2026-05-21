"""
UMKM Scraper - Flask Web Application
Main application dengan SSE progress updates.
"""

import os
import json
import asyncio
import threading
import queue
import uuid
from datetime import datetime
from flask import (
    Flask, render_template, request, jsonify,
    Response, send_from_directory
)
from scraper.google_maps import GoogleMapsScraper
from scraper.instagram_finder import InstagramFinder
from scraper.exporter import ExcelExporter

app = Flask(__name__)

# Global state untuk tracking progress per session
sessions = {}


class ScrapingSession:
    """Mengelola satu sesi scraping."""

    def __init__(self, session_id, keyword, city, max_results, search_instagram):
        self.session_id = session_id
        self.keyword = keyword
        self.city = city
        self.max_results = max_results
        self.search_instagram = search_instagram
        self.status = "pending"  # pending, running, completed, error
        self.progress = 0
        self.message = ""
        self.results = []
        self.filename = None
        self.filepath = None
        self.error = None
        self.event_queue = queue.Queue()
        self.created_at = datetime.now().isoformat()

    def emit_event(self, message, percent, data=None):
        """Push event ke SSE queue."""
        self.message = message
        self.progress = percent if percent >= 0 else self.progress
        event = {
            "message": message,
            "percent": self.progress,
            "status": self.status,
            "total_results": len(self.results),
        }
        if data:
            event["new_item"] = data
            self.results.append(data) if data not in self.results else None
        self.event_queue.put(event)


def run_scraper_async(session):
    """Jalankan scraper dalam thread terpisah."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    try:
        session.status = "running"
        session.emit_event("Memulai proses scraping...", 2)

        # === Google Maps Scraping ===
        def maps_callback(message, percent, data=None):
            session.emit_event(message, percent, data)

        scraper = GoogleMapsScraper(progress_callback=maps_callback)
        results = loop.run_until_complete(
            scraper.search(session.keyword, session.city, session.max_results)
        )

        if not results:
            session.status = "completed"
            session.emit_event("Tidak ada data ditemukan.", 100)
            session.event_queue.put(None)  # Signal end
            return

        session.results = results

        # === Instagram Search ===
        if session.search_instagram:
            session.emit_event("Mencari akun Instagram...", 75)
            finder = InstagramFinder(progress_callback=maps_callback)
            results = finder.find_accounts(results, session.city)
            session.results = results

        # === Export to Excel ===
        session.emit_event("Mengexport data ke Excel...", 96)
        exporter = ExcelExporter(output_dir="output")
        filepath, filename = exporter.export(
            results, session.keyword, session.city
        )
        session.filepath = filepath
        session.filename = filename

        session.status = "completed"
        session.emit_event(
            f"Selesai! {len(results)} data berhasil discrape.",
            100
        )

    except Exception as e:
        session.status = "error"
        session.error = str(e)
        session.emit_event(f"Error: {str(e)}", -1)

    finally:
        session.event_queue.put(None)  # Signal end
        loop.close()


# ==================== ROUTES ====================

@app.route("/")
def index():
    """Halaman utama."""
    return render_template("index.html")


@app.route("/api/scrape", methods=["POST"])
def start_scrape():
    """Mulai proses scraping."""
    data = request.get_json()

    keyword = data.get("keyword", "").strip()
    city = data.get("city", "").strip()
    max_results = int(data.get("max_results", 20))
    search_instagram = data.get("search_instagram", True)

    if not keyword or not city:
        return jsonify({"error": "Keyword dan kota harus diisi."}), 400

    if max_results < 1 or max_results > 100:
        max_results = min(max(max_results, 1), 100)

    session_id = str(uuid.uuid4())[:8]
    session = ScrapingSession(
        session_id, keyword, city, max_results, search_instagram
    )
    sessions[session_id] = session

    # Start scraping in background thread
    thread = threading.Thread(
        target=run_scraper_async,
        args=(session,),
        daemon=True
    )
    thread.start()

    return jsonify({
        "session_id": session_id,
        "message": "Scraping dimulai.",
    })


@app.route("/api/progress/<session_id>")
def progress(session_id):
    """SSE endpoint untuk progress updates."""
    session = sessions.get(session_id)
    if not session:
        return jsonify({"error": "Session tidak ditemukan."}), 404

    def generate():
        while True:
            try:
                event = session.event_queue.get(timeout=60)
                if event is None:
                    # Send final event
                    final = {
                        "message": session.message,
                        "percent": 100,
                        "status": session.status,
                        "total_results": len(session.results),
                        "filename": session.filename,
                        "results": session.results,
                    }
                    if session.error:
                        final["error"] = session.error
                    yield f"data: {json.dumps(final)}\n\n"
                    break
                yield f"data: {json.dumps(event)}\n\n"
            except queue.Empty:
                # Send keepalive
                yield f"data: {json.dumps({'keepalive': True})}\n\n"

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        }
    )


@app.route("/api/download/<filename>")
def download_file(filename):
    """Download file Excel hasil scraping."""
    output_dir = os.path.join(os.getcwd(), "output")
    if not os.path.isfile(os.path.join(output_dir, filename)):
        return jsonify({"error": "File tidak ditemukan."}), 404
    return send_from_directory(
        output_dir, filename,
        as_attachment=True,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@app.route("/api/history")
def history():
    """Riwayat scraping."""
    output_dir = os.path.join(os.getcwd(), "output")
    files = []
    if os.path.isdir(output_dir):
        for f in sorted(os.listdir(output_dir), reverse=True):
            if f.endswith(".xlsx"):
                fpath = os.path.join(output_dir, f)
                stat = os.stat(fpath)
                files.append({
                    "filename": f,
                    "size": f"{stat.st_size / 1024:.1f} KB",
                    "created": datetime.fromtimestamp(
                        stat.st_ctime
                    ).strftime("%d/%m/%Y %H:%M"),
                })
    return jsonify(files)


if __name__ == "__main__":
    os.makedirs("output", exist_ok=True)
    print("\n  🚀 UMKM Scraper berjalan di http://localhost:5000\n")
    app.run(debug=True, port=5000, threaded=True)
