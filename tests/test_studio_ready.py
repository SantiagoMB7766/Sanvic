from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from tools.studio import ready


def test_studio_waits_for_backend_and_bundle_on_same_socket():
    statuses = {"/api/v1/health": 503, "/": 200, "/assets/app.js": 404}

    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response(statuses[self.path])
            self.end_headers()

        def do_GET(self):
            self.do_HEAD()
            if self.path == "/":
                self.wfile.write(b'<script src="/assets/app.js"></script>')

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            assert not ready(server.server_port)
            statuses["/api/v1/health"] = 200
            assert not ready(server.server_port)
            statuses["/assets/app.js"] = 200
            assert ready(server.server_port)
        finally:
            server.shutdown()
            thread.join()
