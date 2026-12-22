import http.server
import socketserver
import json
import time
import threading

PORT = 8080

state_lock = threading.Lock()
latest_state = {
    "timestamp": int(time.time() * 1000),
    "arena": {"width_m": 4.0, "height_m": 4.0},
    "robots": {
        "ellic_1": {"id": "0010", "active": False, "x_m": 0.0, "y_m": 0.0, "d0_m": None, "d1_m": None, "rssi_dbm": None},
        "ellic_2": {"id": "0020", "active": False, "x_m": 0.0, "y_m": 0.0, "d0_m": None, "d1_m": None, "rssi_dbm": None}
    }
}

sse_clients = []
sse_lock = threading.Lock()


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


class UWBHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            self.path = "/uwbpos.html"
            return super().do_GET()

        if self.path == "/api/state":
            with state_lock:
                payload = json.dumps(latest_state, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
            return

        if self.path == "/api/stream":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            q = []
            cond = threading.Condition()
            client = (cond, q)
            with sse_lock:
                sse_clients.append(client)

            try:
                with state_lock:
                    init_msg = f"data: {json.dumps(latest_state, ensure_ascii=False)}\n\n".encode("utf-8")
                self.wfile.write(init_msg)
                self.wfile.flush()

                while True:
                    with cond:
                        if not q:
                            cond.wait(timeout=15.0)
                        items = list(q)
                        q.clear()
                    if not items:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                    else:
                        for msg in items:
                            self.wfile.write(msg)
                        self.wfile.flush()
            except Exception:
                pass
            finally:
                with sse_lock:
                    if client in sse_clients:
                        sse_clients.remove(client)
            return

        return super().do_GET()

    def do_POST(self):
        if self.path == "/api/push":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
                with state_lock:
                    latest_state.update(data)
                    latest_state["timestamp"] = int(time.time() * 1000)
                    msg = f"data: {json.dumps(latest_state, ensure_ascii=False)}\n\n".encode("utf-8")

                with sse_lock:
                    for cond, q in sse_clients:
                        with cond:
                            q.append(msg)
                            if len(q) > 5:
                                q.pop(0)
                            cond.notify()

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            except Exception as e:
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": str(e)}).encode("utf-8"))
            return

        self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args):
        if "/api/push" not in (args[0] if args else ""):
            super().log_message(format, *args)


if __name__ == "__main__":
    with ThreadingHTTPServer(("0.0.0.0", PORT), UWBHandler) as httpd:
        print(f"UWB Relay Server running at http://localhost:{PORT}")
        print(f"JSON API for Unreal Engine: http://localhost:{PORT}/api/state")
        httpd.serve_forever()
