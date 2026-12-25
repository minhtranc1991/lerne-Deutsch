"""Server tĩnh cho game trên máy chủ: python game/serve.py [port] (mặc định 127.0.0.1:8081; GAME_HOST=0.0.0.0 để mở thẳng ra IP).
Chỉ phục vụ game/game. Đặt GAME_PASSWORD để bật Basic Auth (user bất kỳ)."""
import base64
import hmac
import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "game"


class H(SimpleHTTPRequestHandler):
    def __init__(self, *args, password="", **kw):
        self.password = password
        super().__init__(*args, **kw)

    def send_head(self):  # dùng chung cho GET và HEAD
        if self.password:
            try:
                given = base64.b64decode(self.headers.get("Authorization", "")[6:]).split(b":", 1)[1]
                ok = hmac.compare_digest(given, self.password.encode())
            except Exception:
                ok = False
            if not ok:
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="game"')
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
        return super().send_head()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")  # trình duyệt hỏi lại, data.js không đổi thì trả 304
        super().end_headers()


def make_server(host, port, password=""):
    return ThreadingHTTPServer((host, port), partial(H, directory=str(ROOT), password=password))


if __name__ == "__main__":
    host, pw = os.environ.get("GAME_HOST", "127.0.0.1"), os.environ.get("GAME_PASSWORD", "")
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8081
    print(f"Game: http://{host}:{port}/ (Basic Auth: {'on' if pw else 'OFF'})", flush=True)
    make_server(host, port, pw).serve_forever()
