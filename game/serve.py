"""Server tĩnh cho game trên máy chủ: python game/serve.py [port] (mặc định 127.0.0.1:8081; GAME_HOST=0.0.0.0 để mở thẳng ra IP).
Phục vụ game/game và lưu tiến độ chung (GET/POST /save.json -> game/save.json). Đặt GAME_PASSWORD để bật Basic Auth (user bất kỳ)."""
import base64
import hmac
import json
import os
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "game"
SAVE = ROOT.parent / "save.json"
LOCK = threading.Lock()


class H(SimpleHTTPRequestHandler):
    def __init__(self, *args, password="", save=SAVE, **kw):
        self.password, self.save = password, save
        super().__init__(*args, **kw)

    def authorized(self):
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
                return False
        return True

    def send_head(self):  # dùng chung cho GET và HEAD
        return super().send_head() if self.authorized() else None

    def do_GET(self):
        if self.path.split("?")[0] != "/save.json":
            return super().do_GET()
        if self.authorized():
            body = self.save.read_bytes() if self.save.exists() else b"{}"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def do_POST(self):
        if not self.authorized():
            return
        size = int(self.headers.get("Content-Length") or 0)
        # bắt Content-Type json để trang khác không gửi ké được bằng mật khẩu trình duyệt đã nhớ
        if self.path != "/save.json" or self.headers.get("Content-Type") != "application/json" or not 0 < size <= 2_000_000:
            return self.send_error(400)
        try:
            body = self.rfile.read(size)
            t = json.loads(body)["t"] + 0
        except Exception:
            return self.send_error(400)
        with LOCK:  # ponytail: một người chơi, bản mới nhất thắng; cần nhiều người thì tách file theo user
            old = json.loads(self.save.read_bytes()).get("t", 0) if self.save.exists() else 0
            if t >= old:
                tmp = self.save.with_suffix(".tmp")
                tmp.write_bytes(body)
                tmp.replace(self.save)
        self.send_response(204)
        self.end_headers()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")  # trình duyệt hỏi lại, data.js không đổi thì trả 304
        super().end_headers()


def make_server(host, port, password="", save=SAVE):
    return ThreadingHTTPServer((host, port), partial(H, directory=str(ROOT), password=password, save=save))


if __name__ == "__main__":
    host, pw = os.environ.get("GAME_HOST", "127.0.0.1"), os.environ.get("GAME_PASSWORD", "")
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8081
    print(f"Game: http://{host}:{port}/ (Basic Auth: {'on' if pw else 'OFF'})", flush=True)
    make_server(host, port, pw).serve_forever()
