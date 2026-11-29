"""Local web GUI server (zero external dependencies) for LAN Chat."""

import argparse
import json
import mimetypes
import os
import queue
import shutil
import tempfile
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import protocol
from peer import AUTO_BROADCAST, LanChat, detect_broadcast_address, parse_broadcast_arg, parse_port_arg

MAX_UPLOAD_BYTES = 512 * 1024 * 1024
UI_HTML_PATH = Path(__file__).with_name("ui.html")


class GuiBridge:
    """Thread-safe bridge between LanChat core and HTTP/SSE clients."""

    def __init__(self, defaults, app=None):
        self.defaults = dict(defaults)
        self._lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._app = app
        self._owns_app = app is None
        self._subscribers = set()
        self._stop = threading.Event()
        if app is not None and app.on_event is None:
            app.on_event = self._on_app_event

    def _on_app_event(self, kind, payload=None):
        self.notify_subscribers()

    def notify_subscribers(self):
        with self._lock:
            subs = tuple(self._subscribers)
        for sub in subs:
            try:
                sub.put_nowait(True)
            except queue.Full:
                pass

    def subscribe(self):
        sub = queue.Queue(maxsize=4)
        with self._lock:
            self._subscribers.add(sub)
        return sub

    def unsubscribe(self, sub):
        with self._lock:
            self._subscribers.discard(sub)

    def get_app(self):
        with self._lock:
            return self._app

    def start_app(self, *, name, port, udp_port, broadcast, downloads, restart=False):
        valid_name = protocol.peer_name(str(name).strip())
        tcp_port = parse_port_arg(port)
        udp_port_num = parse_port_arg(udp_port)
        normalized_broadcast = parse_broadcast_arg(broadcast)
        target_downloads = str(downloads or "downloads").strip() or "downloads"

        with self._start_lock:
            with self._lock:
                old_app = self._app
                prev_cfg = dict(self.defaults)
                if old_app is not None and not restart:
                    raise ValueError("Phiên LAN Chat đã được khởi động.")
                if restart and old_app is not None:
                    self._app = None
                else:
                    old_app = None
            if old_app is not None:
                old_app.close()

            app = LanChat(
                name=valid_name,
                port=tcp_port,
                udp_port=udp_port_num,
                broadcast=normalized_broadcast,
                downloads=target_downloads,
                notify=lambda line: print(line, flush=True),
                on_event=self._on_app_event,
            )
            try:
                app.start()
            except OSError:
                if old_app is not None:
                    try:
                        rollback = LanChat(
                            name=prev_cfg["name"],
                            port=int(prev_cfg["port"]),
                            udp_port=int(prev_cfg["udp_port"]),
                            broadcast=prev_cfg["broadcast"],
                            downloads=prev_cfg["downloads"],
                            notify=lambda line: print(line, flush=True),
                            on_event=self._on_app_event,
                        )
                        rollback.start()
                        with self._lock:
                            self._app = rollback
                            self._owns_app = True
                        self.notify_subscribers()
                    except Exception:
                        pass
                raise
            with self._lock:
                self._app = app
                self._owns_app = True
                self.defaults.update({
                    "name": app.name,
                    "port": app.port,
                    "udp_port": app.udp_port,
                    "broadcast": normalized_broadcast,
                    "downloads": str(app.downloads),
                })
        self.notify_subscribers()
        return app

    def snapshot(self):
        with self._lock:
            app = self._app
            defaults = dict(self.defaults)
        defaults["detected_broadcast"] = detect_broadcast_address()
        return {
            "started": app is not None,
            "defaults": defaults,
            "state": app.get_state() if app is not None else None,
        }

    def request_shutdown(self):
        self._stop.set()
        self.notify_subscribers()

    def close(self):
        self.request_shutdown()
        with self._lock:
            app = self._app if self._owns_app else None
            self._app = None
        if app is not None:
            app.close()


class _QuietThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class GuiServer:
    """Wraps a local HTTP server bound to 127.0.0.1 for the LAN Chat UI."""

    def __init__(self, bridge, ui_port=0):
        self.bridge = bridge
        handler_cls = self._make_handler(bridge)
        self.httpd = _QuietThreadingHTTPServer(("127.0.0.1", ui_port), handler_cls)
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def close(self):
        self.bridge.close()
        self.httpd.shutdown()
        self.httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2)

    @staticmethod
    def _make_handler(bridge):
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):
                return

            def _send_json(self, code, payload):
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _read_json(self):
                length = int(self.headers.get("Content-Length", "0") or "0")
                if length <= 0 or length > 2 * 1024 * 1024:
                    raise ValueError("Payload JSON không hợp lệ.")
                raw = self.rfile.read(length)
                try:
                    data = json.loads(raw.decode("utf-8"))
                except (UnicodeError, ValueError) as exc:
                    raise ValueError("JSON không hợp lệ.") from exc
                if not isinstance(data, dict):
                    raise ValueError("Dữ liệu phải là JSON object.")
                return data

            def _require_app(self):
                app = bridge.get_app()
                if app is None:
                    raise LookupError("Chưa khởi động phiên LAN Chat.")
                return app

            def do_GET(self):
                parsed = urllib.parse.urlsplit(self.path)
                path = parsed.path
                try:
                    if path == "/":
                        html = UI_HTML_PATH.read_bytes()
                        self.send_response(200)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.send_header("Content-Length", str(len(html)))
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(html)
                    elif path == "/api/state":
                        self._send_json(200, bridge.snapshot())
                    elif path == "/api/events":
                        self._handle_sse()
                    elif path.startswith("/api/downloads/"):
                        self._handle_download(path[len("/api/downloads/"):])
                    else:
                        self._send_json(404, {"error": "Không tìm thấy endpoint."})
                except LookupError as exc:
                    self._send_json(404, {"error": str(exc)})
                except (ValueError, protocol.ProtocolError) as exc:
                    self._send_json(400, {"error": str(exc)})
                except OSError as exc:
                    self._send_json(500, {"error": str(exc)})

            def _handle_sse(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()

                sub = bridge.subscribe()
                try:
                    while not bridge._stop.is_set():
                        data = json.dumps(bridge.snapshot(), ensure_ascii=False)
                        self.wfile.write(f"data: {data}\n\n".encode("utf-8"))
                        self.wfile.flush()
                        try:
                            sub.get(timeout=15)
                            if bridge._stop.is_set():
                                break
                            # Coalesce rapid state updates within 30ms.
                            while True:
                                sub.get(timeout=0.03)
                        except queue.Empty:
                            if bridge._stop.is_set():
                                break
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                except (OSError, BrokenPipeError):
                    pass
                finally:
                    bridge.unsubscribe(sub)

            def _handle_download(self, raw_name):
                app = self._require_app()
                decoded = urllib.parse.unquote(raw_name)
                filename = LanChat._file_name(decoded)
                base_dir = app.downloads.resolve()
                target = (base_dir / filename).resolve()
                if target.parent != base_dir or not target.is_file():
                    raise LookupError("Không tìm thấy file đã nhận.")
                ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
                size = target.stat().st_size
                quoted = urllib.parse.quote(target.name)
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(size))
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quoted}")
                self.end_headers()
                with target.open("rb") as fh:
                    shutil.copyfileobj(fh, self.wfile, 64 * 1024)

            def do_POST(self):
                parsed = urllib.parse.urlsplit(self.path)
                path = parsed.path
                try:
                    if path == "/api/quit":
                        self.close_connection = True
                        self._send_json(200, {"ok": True})
                        self.wfile.flush()
                        threading.Timer(0.15, bridge.request_shutdown).start()
                        return

                    if path == "/api/start":
                        body = self._read_json()
                        bridge.start_app(
                            name=body.get("name", ""),
                            port=body.get("port", 5000),
                            udp_port=body.get("udp_port", 9999),
                            broadcast=body.get("broadcast", AUTO_BROADCAST),
                            downloads=body.get("downloads", "downloads"),
                            restart=bool(body.get("restart", False)),
                        )
                        self._send_json(200, bridge.snapshot())
                        return

                    app = self._require_app()
                    if path == "/api/status":
                        body = self._read_json()
                        app.set_status(str(body.get("status", "")).lower())
                    elif path == "/api/open-chat":
                        body = self._read_json()
                        app.open_chat_by_id(str(body.get("peer_id", "")))
                    elif path == "/api/send":
                        body = self._read_json()
                        kind = body.get("kind")
                        target_id = str(body.get("target_id", ""))
                        text = body.get("text", "")
                        if not isinstance(text, str) or not text.strip():
                            raise ValueError("Nội dung tin nhắn không được để trống.")
                        if kind == "group":
                            app.open_group(target_id)
                            app.send_group_message(target_id, text)
                        elif kind == "peer":
                            app.open_chat_by_id(target_id)
                            app.send_message(text)
                        else:
                            raise ValueError("Loại hội thoại không hợp lệ.")
                    elif path == "/api/group/create":
                        body = self._read_json()
                        members = body.get("member_ids")
                        if not isinstance(members, list):
                            raise ValueError("Danh sách thành viên không hợp lệ.")
                        group = app.create_group(str(body.get("name", "")), member_ids=members)
                        self._send_json(200, {"ok": True, "group_id": group.group_id, "state": bridge.snapshot()})
                        return
                    elif path == "/api/group/open":
                        body = self._read_json()
                        app.open_group(str(body.get("group_id", "")))
                    elif path == "/api/group/add":
                        body = self._read_json()
                        app.add_group_member(str(body.get("peer_id", "")), group_id=str(body.get("group_id", "")))
                    elif path == "/api/group/leave":
                        body = self._read_json()
                        app.leave_group(str(body.get("group_id", "")))
                    elif path == "/api/send-file":
                        self._handle_send_file(app, parsed.query)
                    else:
                        self._send_json(404, {"error": "Không tìm thấy endpoint."})
                        return
                    self._send_json(200, {"ok": True, "state": bridge.snapshot()})
                except LookupError as exc:
                    self._send_json(404, {"error": str(exc)})
                except (ValueError, protocol.ProtocolError, EOFError) as exc:
                    self._send_json(400, {"error": str(exc)})
                except OSError as exc:
                    self._send_json(500, {"error": str(exc)})

            def _handle_send_file(self, app, query):
                params = urllib.parse.parse_qs(query)
                kind = (params.get("kind") or [""])[0]
                target_id = (params.get("target_id") or [""])[0]
                raw_name = self.headers.get("X-Filename", "")
                filename = LanChat._file_name(urllib.parse.unquote(raw_name))
                length_hdr = self.headers.get("Content-Length")
                if length_hdr is None:
                    raise ValueError("Thiếu Content-Length.")
                size = int(length_hdr)
                if size < 0 or size > MAX_UPLOAD_BYTES:
                    raise ValueError("Kích thước file vượt giới hạn 512 MiB.")

                tmp_fd, tmp_name = tempfile.mkstemp(prefix="lanchat-upload-", suffix=".tmp")
                tmp_path = Path(tmp_name)
                try:
                    with os.fdopen(tmp_fd, "wb") as out:
                        remaining = size
                        while remaining > 0:
                            chunk = self.rfile.read(min(64 * 1024, remaining))
                            if not chunk:
                                raise EOFError("Upload bị ngắt giữa chừng.")
                            out.write(chunk)
                            remaining -= len(chunk)
                except Exception:
                    tmp_path.unlink(missing_ok=True)
                    raise

                if kind == "group":
                    app.send_file_to_group(target_id, tmp_path, display_name=filename, cleanup_path=tmp_path)
                elif kind == "peer":
                    app.send_file_to_peer(target_id, tmp_path, display_name=filename, cleanup_path=tmp_path)
                else:
                    tmp_path.unlink(missing_ok=True)
                    raise ValueError("Loại hội thoại gửi file không hợp lệ.")

        return Handler


def run_gui(*, name=None, port=5000, udp_port=9999, broadcast=AUTO_BROADCAST,
            downloads="downloads", ui_port=0, open_browser=True):
    defaults = {
        "name": name or "",
        "port": port,
        "udp_port": udp_port,
        "broadcast": broadcast,
        "downloads": downloads,
    }
    bridge = GuiBridge(defaults)
    if name:
        try:
            bridge.start_app(
                name=name,
                port=port,
                udp_port=udp_port,
                broadcast=broadcast,
                downloads=downloads,
            )
        except (ValueError, protocol.ProtocolError, OSError) as exc:
            print(f"[!] Không khởi động được: {exc}", flush=True)
            bridge.close()
            return 1

    server = GuiServer(bridge, ui_port=ui_port)
    url = server.start()
    print(f"[*] Giao diện LAN Chat: {url}", flush=True)
    print("[*] Nhấn Ctrl+C để thoát.", flush=True)
    if open_browser:
        threading.Timer(0.25, lambda: webbrowser.open(url)).start()

    try:
        while not bridge._stop.is_set():
            bridge._stop.wait(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
    print("Tạm biệt!", flush=True)
    return 0


def _port_number(value):
    try:
        return parse_port_arg(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _broadcast_address(value):
    try:
        return parse_broadcast_arg(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("địa chỉ broadcast phải là IPv4 hợp lệ hoặc 'auto'") from exc


def main():
    parser = argparse.ArgumentParser(description="Giao diện web cục bộ cho LAN Chat")
    parser.add_argument("--name", default=None, help="tên hiển thị (bỏ trống để nhập trên giao diện)")
    parser.add_argument("--port", default=5000, type=_port_number, help="cổng TCP local")
    parser.add_argument("--udp-port", default=9999, type=_port_number, help="cổng UDP chung")
    parser.add_argument("--bcast", default=AUTO_BROADCAST, type=_broadcast_address,
                        help="địa chỉ IPv4 broadcast hoặc 'auto' để tự dò theo mạng đang dùng (mặc định: auto)")
    parser.add_argument("--downloads", default="downloads", help="thư mục lưu file nhận")
    parser.add_argument("--ui-port", default=0, type=int, help="cổng HTTP giao diện cục bộ")
    parser.add_argument("--no-open", action="store_true", help="không tự mở trình duyệt")
    args = parser.parse_args()
    return run_gui(
        name=args.name,
        port=args.port,
        udp_port=args.udp_port,
        broadcast=str(args.bcast),
        downloads=args.downloads,
        ui_port=args.ui_port,
        open_browser=not args.no_open,
    )


if __name__ == "__main__":
    raise SystemExit(main())
