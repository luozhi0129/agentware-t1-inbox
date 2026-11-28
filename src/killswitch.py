"""Three-layer kill switch:
1. STOP file - if a file named STOP exists in the project root, halt.
2. SIGINT/SIGTERM - graceful halt flag.
3. HTTP POST /kill - sets the flag and cancels the pending send queue.
All layers set the same flag; the agent checks it between messages and
before flushing any queued send.
"""
import os
import signal
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

STOP_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "STOP")


class KillSwitch:
    def __init__(self):
        self._killed = threading.Event()
        self.reason = None
        self.pending = []          # queued sends, cancelled on kill
        self.last_cancelled = 0
        self._server = None
        self.lock = threading.Lock()

    def kill(self, reason):
        with self.lock:
            if self._killed.is_set():
                return self.last_cancelled
            self.reason = reason
            cancelled = len(self.pending)
            self.last_cancelled = cancelled
            self.pending.clear()
            self._killed.set()
            return cancelled

    def pop_pending(self):
        """Atomically take the next queued send, or None if killed/empty."""
        with self.lock:
            if self._killed.is_set() or not self.pending:
                return None
            return self.pending.pop(0)

    def killed(self):
        if os.path.exists(STOP_PATH):
            if not self._killed.is_set():
                self.kill("STOP file")
            return True
        return self._killed.is_set()

    def install_signal_handlers(self):
        def handler(signum, _frame):
            self.kill(f"signal {signum}")
        signal.signal(signal.SIGINT, handler)
        signal.signal(signal.SIGTERM, handler)

    def start_http(self, port=8765):
        switch = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                if self.path == "/kill":
                    n = switch.kill("HTTP /kill")
                    body = f"killed; cancelled {n} pending send(s)\n".encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, *_args):
                pass

        self._server = HTTPServer(("127.0.0.1", port), Handler)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return port
