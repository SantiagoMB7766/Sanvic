from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from tools.studio import ready


def test_studio_waits_for_backend_and_bundle_on_same_socket(capsys):
    statuses = {"/api/v1/health": 503, "/": 200, "/assets/app.js": 404, "/assets/style.css": 200}
    sizes = {"/assets/app.js": 0, "/assets/style.css": 0}

    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response(statuses[self.path])
            if self.path in sizes:
                self.send_header("Content-Length", str(sizes[self.path]))
            self.end_headers()

        def log_message(self, *args):
            pass

        def do_GET(self):
            self.do_HEAD()
            if self.path == "/":
                self.wfile.write(b'<script src="/assets/app.js"></script><link href="/assets/style.css">')

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            assert not ready(server.server_port)
            assert "señal · servicio · HTTP 503" in capsys.readouterr().err
            statuses["/api/v1/health"] = 200
            assert not ready(server.server_port)
            assert "JS · HTTP 404" in capsys.readouterr().err
            statuses["/assets/app.js"] = 200
            assert not ready(server.server_port, replay=True)
            diagnostic = capsys.readouterr().err
            assert "arranque · replay · JS · VACÍO" in diagnostic
            assert "app.js" not in diagnostic and "127.0.0.1" not in diagnostic
            sizes["/assets/app.js"] = 100
            assert not ready(server.server_port)
            assert "CSS · VACÍO" in capsys.readouterr().err
            sizes["/assets/style.css"] = 50
            assert ready(server.server_port)
        finally:
            server.shutdown()
            thread.join()
