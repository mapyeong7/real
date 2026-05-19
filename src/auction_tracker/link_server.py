from __future__ import annotations

import html
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from .config import Settings
from .models import AuctionItem, ItemWithNote
from .state import StateStore


DEFAULT_LINK_HOST = "127.0.0.1"
DEFAULT_LINK_PORT = 8765
DETAIL_SCREEN_PATH = "/pgj/websquare/websquare.html?w2xPath=/pgj/ui/pgj100/PGJ15BM01.xml"


def run_link_server(settings: Settings, *, host: str = DEFAULT_LINK_HOST, port: int = DEFAULT_LINK_PORT) -> None:
    store = StateStore(settings.app.state_db)
    store.initialize()
    server = ThreadingHTTPServer((host, port), _handler_class(settings, store))
    print(f"Link server running: http://{host}:{port}/")
    print("Use Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nLink server stopped.")
    finally:
        server.server_close()


def build_open_item_html(row: ItemWithNote, base_url: str) -> str:
    item = row.item
    payload = _court_detail_payload(item)
    target_url = f"{base_url.rstrip('/')}{DETAIL_SCREEN_PATH}"
    title = f"{item.case_number} / 물건 {item.item_number}"
    address = item.address or "(주소 없음)"
    payload_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    target_json = json.dumps(target_url, ensure_ascii=False)
    title_json = json.dumps(title, ensure_ascii=False)

    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>법원경매 물건 열기</title>
  <style>
    html, body {{ margin: 0; min-height: 100%; font-family: system-ui, sans-serif; background: #f6f7f9; color: #1f2937; }}
    main {{ max-width: 760px; margin: 12vh auto; padding: 28px; background: white; border: 1px solid #d8dde6; border-radius: 8px; box-shadow: 0 12px 36px rgba(15, 23, 42, .12); }}
    h1 {{ margin: 0 0 10px; font-size: 22px; }}
    p {{ margin: 8px 0; line-height: 1.5; }}
    button {{ margin-top: 18px; padding: 10px 16px; border: 0; border-radius: 6px; background: #2563eb; color: white; font-weight: 700; cursor: pointer; }}
    code {{ display: inline-block; margin-top: 10px; padding: 8px; background: #eef2f7; border-radius: 5px; word-break: break-all; }}
  </style>
</head>
<body>
  <main>
    <h1>법원경매 물건 열기</h1>
    <p id="status">법원경매 공식 상세 화면을 여는 중입니다.</p>
    <p>자동으로 열리지 않으면 아래 버튼을 누르세요.</p>
    <button type="button" id="openButton">물건 화면 열기</button>
    <p><code>{html.escape(title)}<br>{html.escape(address)}</code></p>
  </main>
  <script>
    const TARGET_URL = {target_json};
    const PAYLOAD = {payload_json};
    const PAGE_TITLE = {title_json};
    const statusBox = document.getElementById("status");
    const openButton = document.getElementById("openButton");
    let detailWindow = null;
    let sendCount = 0;
    let timer = null;

    function sendPayload() {{
      if (!detailWindow || detailWindow.closed) return;
      detailWindow.postMessage({{
        _wq_type: "dataObject",
        dataObject: {{
          type: "json",
          name: "param",
          data: PAYLOAD
        }}
      }}, "https://www.courtauction.go.kr");
      sendCount += 1;
      if (sendCount > 5) {{
        statusBox.textContent = PAGE_TITLE + " 화면을 열었습니다. 이 보조 탭은 닫아도 됩니다.";
      }}
      if (sendCount >= 300 && timer) clearInterval(timer);
    }}

    function openDetail() {{
      sendCount = 0;
      detailWindow = window.open(TARGET_URL, "courtAuctionItem");
      if (!detailWindow) {{
        statusBox.textContent = "브라우저가 자동 팝업을 막았습니다. 버튼을 눌러 물건 화면을 여세요.";
        return;
      }}
      detailWindow.focus();
      statusBox.textContent = "법원경매 화면에 물건 정보를 전달하는 중입니다.";
      if (timer) clearInterval(timer);
      timer = setInterval(sendPayload, 100);
      sendPayload();
    }}

    openButton.addEventListener("click", openDetail);
    setTimeout(openDetail, 80);
  </script>
</body>
</html>
"""


def build_missing_item_html(item_id: str) -> str:
    escaped = html.escape(item_id)
    return f"""<!doctype html>
<html lang="ko">
<head><meta charset="utf-8"><title>물건을 찾을 수 없음</title></head>
<body style="font-family: system-ui, sans-serif; padding: 32px;">
  <h1>물건을 찾을 수 없습니다</h1>
  <p>DB에 해당 item_id가 없습니다.</p>
  <code>{escaped}</code>
  <p>먼저 <code>auction run</code> 또는 <code>auction export excel</code>을 실행해 최신 DB와 엑셀을 맞춰주세요.</p>
</body>
</html>
"""


def _handler_class(settings: Settings, store: StateStore) -> type[BaseHTTPRequestHandler]:
    class LinkRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - stdlib naming
            parsed = urlparse(self.path)
            if parsed.path == "/open":
                item_id = parse_qs(parsed.query).get("item_id", [""])[0].strip()
                if not item_id:
                    self._send_html(build_missing_item_html(""), HTTPStatus.BAD_REQUEST)
                    return
                item = store.get_item_with_note(item_id)
                if item is None:
                    self._send_html(build_missing_item_html(item_id), HTTPStatus.NOT_FOUND)
                    return
                self._send_html(build_open_item_html(item, settings.courtauction.base_url))
                return
            if parsed.path in {"", "/"}:
                self._send_html(_index_html())
                return
            if parsed.path == "/health":
                self._send_text("ok\n")
                return
            if parsed.path == "/favicon.ico":
                self.send_response(HTTPStatus.NO_CONTENT)
                self.end_headers()
                return
            self._send_html("<h1>Not found</h1>", HTTPStatus.NOT_FOUND)

        def log_message(self, format: str, *args: Any) -> None:
            print(f"{self.address_string()} - {format % args}")

        def _send_html(self, body: str, status: HTTPStatus = HTTPStatus.OK) -> None:
            encoded = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def _send_text(self, body: str, status: HTTPStatus = HTTPStatus.OK) -> None:
            encoded = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    return LinkRequestHandler


def _index_html() -> str:
    return """<!doctype html>
<html lang="ko">
<head><meta charset="utf-8"><title>경매 링크 서버</title></head>
<body style="font-family: system-ui, sans-serif; padding: 32px;">
  <h1>경매 링크 서버 실행 중</h1>
  <p>엑셀의 링크를 클릭하면 이 서버가 DB에서 물건을 찾아 법원경매 화면을 엽니다.</p>
</body>
</html>
"""


def _court_detail_payload(item: AuctionItem) -> dict[str, Any]:
    raw = _original_raw(item)
    court_code = str(raw.get("boCd") or "").strip()
    case_number = str(raw.get("srnSaNo") or item.case_number or "").strip()
    item_number = str(raw.get("maemulSer") or item.item_number or "").strip()
    srch_info = {
        "sideDvsCd": "2",
        "menuNm": "물건상세검색",
        "pgmId": "PGJ151M01",
        "cortAuctnSrchCondCd": "0004601",
        "mvprpRletDvsCd": "00031R",
        "cortStDvs": "2",
        "rprsAdongSdCd": str(raw.get("rprsAdongSdCd") or ""),
        "rprsAdongSggCd": str(raw.get("rprsAdongSggCd") or ""),
        "rprsAdongEmdCd": str(raw.get("rprsAdongEmdCd") or ""),
        "csNo": case_number,
        "cortOfcCd": court_code,
    }
    return {
        "csNo": case_number,
        "cortOfcCd": court_code,
        "dspslGdsSeq": item_number,
        "pgmId": "PGJ151M01",
        "srchInfo": srch_info,
        "prevInfo": {"prevPgmId": "PGJ151M01", "pageNum": 1},
    }


def _original_raw(item: AuctionItem) -> dict[str, Any]:
    raw = item.raw.get("raw", item.raw)
    return raw if isinstance(raw, dict) else {}
