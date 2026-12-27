"""Only for working on the apps and for their tests: the same page and the same Python functions in
an ordinary browser, at an address of this computer alone. Not part of the finished .exe files.
"""
import json
import mimetypes
import queue
from concurrent.futures import Future
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("font/ttf", ".ttf")


def serve(app, port):
    from pathlib import Path

    class Page(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def answer(self, body, kind="application/json", status=200):
            self.send_response(status)
            self.send_header("content-type", kind)
            self.send_header("content-length", str(len(body)))
            self.send_header("cache-control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/events":
                waiting = queue.Queue()
                app.ears.append(waiting.put)
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.send_header("cache-control", "no-store")
                self.end_headers()
                try:
                    while True:
                        try:
                            text = "data: " + json.dumps(waiting.get(timeout=10), ensure_ascii=False, default=str) + "\n\n"
                        except queue.Empty:
                            text = ": still here\n\n"
                        self.wfile.write(text.encode())
                        self.wfile.flush()
                except OSError:
                    app.ears.remove(waiting.put) if waiting.put in app.ears else None
                return
            root = Path(app.ui()).resolve()
            file = (root / (path.lstrip("/") or "index.html")).resolve()
            if not file.is_file() or root not in file.parents:
                self.answer(b"", "text/plain", 404)
                return
            self.answer(file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/octet-stream")

        def do_POST(self):
            message = json.loads(self.rfile.read(int(self.headers["content-length"])))
            name = message.get("do", "")
            if name.startswith("shell.") or "stop" in message:
                if name == "shell.theme":
                    app.settings.put(theme="light" if message["with"].get("light") else "dark")
                elif "stop" in message:
                    app.dispatch(message, lambda _: None)
                self.answer(b'{"ok":null}')
                return
            done = Future()
            app.dispatch(message, done.set_result)
            self.answer(json.dumps(done.result(), ensure_ascii=False, default=str).encode())

    ThreadingHTTPServer.request_queue_size = 128
    ThreadingHTTPServer.handle_error = lambda *_: None  # a browser that has gone away
    server = ThreadingHTTPServer(("127.0.0.1", port), Page)
    server.daemon_threads = True
    print(f"http://127.0.0.1:{port}", flush=True)
    server.serve_forever()
