"""Local web application: serve UI, retrieve examples, generate with Gemma."""
import json
import mimetypes
import os
from pathlib import Path
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, unquote

import gemini_editor
from generation import FORM_RHYMES, Corpus, Gemma, generate_pantun

ROOT = Path(__file__).resolve().parent
STATIC = {
    "/static/wayang-puteri.webp": ROOT / "static" / "wayang-puteri.webp",
    "/static/wayang-hulubalang.webp": ROOT / "static" / "wayang-hulubalang.webp",
    "/static/wayang-puteri-hijau.webp": ROOT / "static" / "wayang-puteri-hijau.webp",
    "/static/wayang-indigo.png": ROOT / "static" / "wayang-indigo.png",
    "/static/laman-sungai.jpg": ROOT / "static" / "laman-sungai.jpg",
    "/": ROOT / "templates" / "index.html",
    "/index.html": ROOT / "templates" / "index.html",
    "/static/app.js": ROOT / "static" / "app.js",
    "/static/styles.css": ROOT / "static" / "styles.css",
    "/static/floral.svg": ROOT / "static" / "floral.svg",
    "/static/batik-floral.png": ROOT / "static" / "batik-floral.png",
    "/app.js": ROOT / "static" / "app.js",
    "/styles.css": ROOT / "static" / "styles.css",
    "/floral.svg": ROOT / "static" / "floral.svg",
    "/batik-floral.png": ROOT / "static" / "batik-floral.png",
}


def load_env():
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if line.strip() and not line.lstrip().startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def load_corpus(root):
    # A locally imported collection always takes precedence over the starter set.
    dataset = root / "data" / "pantun.json"
    if not dataset.is_file():
        dataset = root / "examples" / "pantun.json"
    return Corpus(json.loads(dataset.read_text(encoding="utf-8")))


def create_server(port=None, model=None, corpus=None):
    load_env()
    port = int(os.getenv("PORT", "5175")) if port is None else port
    model = model or Gemma()
    if corpus is None:
        corpus = load_corpus(ROOT)
    report_path = ROOT / "data" / "import-report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def json_response(self, status, data):
            body = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            if path == "/api/status":
                return self.json_response(200, {"model": model.model, "backend": model.backend,
                    "model_status": model.status(), "dataset": {"pantun_count": len(corpus.records),
                        "files": [{"file": x["file"], "status": x["status"], "accepted_rows": x.get("accepted_rows", 0),
                                   "ocr_pages": len(x.get("ocr_required_pages", [])), "error": x.get("error")}
                                  for x in report.get("files", [])]}})
            asset_path = STATIC.get(path)
            if asset_path is None:
                return self.json_response(404, {"error": "Not found"})
            try:
                body = asset_path.read_bytes()
            except FileNotFoundError:
                return self.json_response(404, {"error": "Not found"})
            self.send_response(200)
            suffix = asset_path.suffix.lower()
            content_type = mimetypes.guess_type(asset_path.name)[0] or "application/octet-stream"
            self.send_header("Content-Type", content_type + ("; charset=utf-8" if suffix in (".html", ".css", ".js", ".svg") else ""))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            path = urlsplit(self.path).path
            if path not in ("/api/generate", "/api/refine"):
                return self.json_response(404, {"error": "Not found"})
            # Only same-origin JSON requests; source files and secrets are never served.
            origin = self.headers.get("Origin")
            if origin and origin not in (f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}"):
                return self.json_response(403, {"error": "Origin tidak dibenarkan."})
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self.json_response(415, {"error": "Permintaan mesti JSON."})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 10000:
                    return self.json_response(413, {"error": "Permintaan terlalu besar atau kosong."})
                self.connection.settimeout(15)
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError()
                request, mode, previous = data.get("request", ""), data.get("mode", "maksud"), data.get("previous", "")
                kerat = data.get("kerat", 4)
                if type(kerat) is not int or kerat not in FORM_RHYMES:
                    return self.json_response(400, {"error": "Pilih pantun 2, 4, 6 atau 8 kerat."})
                if not isinstance(request, str) or not 1 <= len(request.strip()) <= 400 or mode not in ("tema", "maksud") or not isinstance(previous, str) or len(previous) > 2000:
                    raise ValueError()
            except (ValueError, OSError):
                return self.json_response(400, {"error": "Masukkan idea 1-400 aksara dan mod tema atau maksud yang sah."})
            feedback = data.get("feedback", "")
            if not isinstance(feedback, str) or len(feedback) > 600 or (feedback.strip() and not previous.strip()):
                return self.json_response(400, {"error": "Maklum balas memerlukan draf asal dan maksimum 600 aksara."})
            if path == "/api/refine":
                hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
                if self.headers.get("Host") not in hosts:
                    return self.json_response(403, {"error": "Hos tidak dibenarkan."})
                preserve = data.get("preserve_opening", False)
                if not previous.strip() or type(preserve) is not bool:
                    return self.json_response(400, {"error": "Draf pantun diperlukan."})
            if not corpus.records:
                return self.json_response(503, {"error": "Dataset belum disediakan. Sediakan dataset dahulu sebelum menjana pantun."})
            if not lock.acquire(blocking=False):
                return self.json_response(429, {"error": "Model sedang menjana pantun. Cuba sebentar lagi."})
            try:
                if path == "/api/refine":
                    result = gemini_editor.refine(request.strip(), previous, kerat, feedback.strip(), preserve, corpus)
                else:
                    result = generate_pantun(corpus, model, request.strip(), mode, previous, kerat, feedback.strip())
                self.json_response(200, result)
            except ValueError as exc:
                self.json_response(422, {"error": str(exc)})
            except RuntimeError as exc:
                self.json_response(503, {"error": str(exc)})
            except Exception as exc:
                print(f"Generation failed: {type(exc).__name__}: {exc}", flush=True)
                self.json_response(500, {"error": "Penjanaan gagal. Semak terminal pelayan dan cuba lagi."})
            finally:
                lock.release()

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    server = create_server()
    print(f"Bina Pantun: http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
