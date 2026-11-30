# 내 PC 전용 사이트 서버
# 사이트(index.html)를 http://localhost:8780 으로 열고,
# '부서 작업물 찾기' 버튼을 누르면 그 자리에서 research.py 로 찾아 바로 보여줍니다.
# 내 컴퓨터(127.0.0.1)에서만 접속할 수 있고, 다른 컴퓨터나 다른 웹사이트에서는 쓸 수 없습니다.
#
# 실행: open_site.bat 더블클릭 (또는 python serve.py)

import http.server
import json
import os
import sys
from pathlib import Path

import research

ROOT = Path(__file__).parent
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8780


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")   # 새로 찾은 결과(data/research.js)가 바로 보이도록
        super().end_headers()

    def do_POST(self):
        # 다른 웹사이트가 몰래 부르지 못하도록, 우리 사이트만 붙이는 머리말이 있어야 받습니다.
        if self.path != "/api/research" or self.headers.get("X-LH-News") != "1":
            self.send_error(403)
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            job = research.find_job(body.get("link", ""))
            result = research.lookup(job) if job else {"status": "error", "message": "공고 목록에 없는 공고예요"}
        except Exception as e:
            result = {"status": "error", "message": str(e)}
        data = json.dumps(result, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    os.chdir(ROOT)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"LH 취업 이슈노트: http://localhost:{PORT}  (이 창을 닫으면 꺼집니다)")
    server.serve_forever()
