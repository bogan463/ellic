import json
import time
import urllib.request
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LATEST_STATE = {
    "timestamp": int(time.time() * 1000),
    "arena": {"width_m": 4.0, "height_m": 4.0},
    "robots": {
        "ellic_1": {"id": "0010", "active": False, "x_m": 0.0, "y_m": 0.0, "d0_m": 0.0, "d1_m": 0.0, "rssi_dbm": -100},
        "ellic_2": {"id": "0020", "active": False, "x_m": 0.0, "y_m": 0.0, "d0_m": 0.0, "d1_m": 0.0, "rssi_dbm": -100},
    },
}


class UWBHandler(BaseHTTPRequestHandler):
    def _set_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._set_cors()
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path in ("/", "/index.html", "/uwbpos.html"):
            try:
                with open("uwbpos.html", "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self._set_cors()
                self.end_headers()
                self.wfile.write(content)
            except FileNotFoundError:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"uwbpos.html not found")

        elif parsed.path == "/api/state":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._set_cors()
            self.end_headers()
            self.wfile.write(json.dumps(LATEST_STATE).encode("utf-8"))

        elif parsed.path == "/api/peer":
            qs = urllib.parse.parse_qs(parsed.query)
            peer_url = qs.get("url", [""])[0].strip().rstrip("/")
            if not peer_url:
                self.send_response(400)
                self._set_cors()
                self.end_headers()
                self.wfile.write(b'{"error":"missing url"}')
                return
            if not peer_url.endswith("/api/state"):
                peer_url += "/api/state"
            try:
                req = urllib.request.Request(peer_url, headers={"User-Agent": "UWB-Relay/1.0"})
                with urllib.request.urlopen(req, timeout=2.0) as resp:
                    data = resp.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._set_cors()
                self.end_headers()
                self.wfile.write(data)
            except Exception as e:
                self.send_response(502)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._set_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif parsed.path == "/api/stream":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self._set_cors()
            self.end_headers()
            try:
                while True:
                    payload = f"data: {json.dumps(LATEST_STATE)}\n\n".encode("utf-8")
                    self.wfile.write(payload)
                    self.wfile.flush()
                    time.sleep(0.05)
            except (BrokenPipeError, ConnectionResetError):
                pass
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        global LATEST_STATE
        if self.path == "/api/push":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
                data["timestamp"] = int(time.time() * 1000)
                LATEST_STATE = data
                self.send_response(200)
                self._set_cors()
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            except Exception as e:
                self.send_response(400)
                self._set_cors()
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 8080), UWBHandler)
    print("UWB Relay Server (with Peer Sync) running at http://localhost:8080")
    server.serve_forever()
