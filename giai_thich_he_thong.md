# Giải thích chi tiết kiến trúc, mã nguồn và nguyên lý mạng LAN Chat

Tài liệu này giải thích toàn diện cấu trúc hệ thống **LAN Chat**, logic từng hàm trong mã nguồn, các phương pháp xử lý mạng/đa luồng/đồng bộ dữ liệu đã áp dụng, và giải đáp cặn kẽ các nguyên lý mạng cốt lõi (tại sao khác cổng TCP trên cùng một máy, tại sao cùng cổng UDP Broadcast, sự khác biệt giữa `127.255.255.255`, `255.255.255.255` và broadcast theo subnet, cơ chế tắt ứng dụng và khôi phục lịch sử trên RAM).

---

## 1. Kiến trúc tổng thể

### 1.1 Mô hình ngang hàng (P2P), lưu trạng thái trên RAM và lưu tệp về đĩa
Hệ thống hoạt động theo mô hình **peer-to-peer (P2P)** trong mạng nội bộ IPv4 (Wi-Fi gia đình, Router LAN hoặc Mobile Hotspot):
- **Không có máy chủ trung tâm**: Mọi máy chạy cùng mã nguồn (`LanChat`), vừa đóng vai trò client (chủ động mở kết nối đi) vừa đóng vai trò server (lắng nghe kết nối đến).
- **Không có cơ sở dữ liệu**: Lịch sử trò chuyện (`_history`), hộp tin chưa đọc (`_inbox`, `_group_inbox`), danh sách bạn (`_peers`) và danh sách nhóm (`_groups`) nằm hoàn toàn trong **RAM** (giới hạn `MAX_HISTORY = 500` mục gần nhất cho mỗi hội thoại) và tồn tại chừng nào còn ít nhất một peer đang hoạt động.
- **Lưu tệp về máy**: Tệp nhị phân gửi qua mạng được truyền qua kết nối TCP riêng và ghi bền vững xuống thư mục `downloads/` (hoặc `--downloads`) của máy nhận.

```text
+-------------------------------------------------------------------+
| Giao diện người dùng                                              |
|  - Console CLI (lanchat.py: PromptSession + patch_stdout)         |
|  - Web GUI cục bộ (ui.html <--HTTP/SSE 127.0.0.1--> gui.py)       |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
| Lõi xử lý P2P (peer.py: lớp LanChat)                              |
|  - Tự dò subnet & phát/nhận UDP Broadcast HELLO                   |
|  - Ghép định danh thông minh theo IP & đồng bộ HISTORY_SYNC       |
|  - Chat 1-1, Chat nhóm, Rời/Thêm lại thành viên                   |
|  - Truyền tệp TCP đa luồng độc lập với chat                       |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
| Tầng đóng gói & kiểm tra biên (protocol.py)                       |
|  - Khung TCP 4-byte độ dài (!I) + JSON UTF-8 (tối đa 64 KiB)      |
|  - Kiểm tra hợp lệ UUID, tên peer/nhóm, gói HELLO, safe_display   |
+-------------------------------------------------------------------+
```

Ngay lúc mở Web GUI, `ui.html` kết nối cục bộ tới `gui.py` (tại `127.0.0.1`), hiển thị sẵn lưu ý yêu cầu các máy kết nối chung một mạng LAN/Wi-Fi/Hotspot và cho phép nhập hoặc đổi trực tiếp **Cổng TCP**, **Cổng UDP Broadcast** và **Địa chỉ UDP Broadcast**.

---

## 2. Phân tích chi tiết từng tệp và các hàm cốt lõi

### 2.1 `protocol.py` — Định dạng khung tin và kiểm tra dữ liệu biên

| Thành phần / Hàm | Vai trò & Logic xử lý |
|---|---|
| `VERSION = 1`, `STATUSES = {"online", "away"}`, `HEADER = struct.Struct("!I")`, `MAX_FRAME = 65536`, `CHUNK_SIZE = 65536` | Quy ước phiên bản giao thức, trạng thái hiện diện, tiền tố độ dài 4 byte không dấu big-endian (`!I`), kích thước frame tối đa `64 KiB` và khối đọc tệp `64 KiB`. |
| `_uuid_hex(value, error_msg)` → `peer_id()`, `group_id()` | Kiểm tra chuỗi có đúng dạng UUID hex 32 ký tự (`uuid.UUID(value).hex == value`); sai ném `ProtocolError`. |
| `_display_name(value, error_msg)` → `peer_name()`, `group_name()` | Kiểm tra tên 1–40 ký tự, không có khoảng trắng đầu/cuối (`strip() == value`), toàn bộ ký tự đều hiển thị được (`isprintable()`). |
| `encode_presence()` / `decode_presence()` | Đóng gói và xác thực gói UDP `HELLO` gồm `v`, `type`, `id`, `name`, `port` (`1..65535`), `status`. |
| `recv_exact(sock, size, allow_eof=False)` | Lặp `sock.recv()` cho tới khi thu đủ đúng `size` byte (xử lý phân mảnh TCP). Nếu `allow_eof=True` và socket đóng sạch ngay byte đầu, trả `None`; đứt giữa chừng ném `EOFError`. |
| `send_frame(sock, record)` | Mã hóa `record` thành JSON UTF-8 gọn (`separators=(",", ":")`), kiểm tra `0 < len(payload) <= MAX_FRAME`, gửi tiền tố 4 byte `!I` + `payload` qua `sock.sendall()`. |
| `recv_frame(sock)` | Đọc 4 byte đầu lấy kích thước `size`, chặn ngay nếu `size` ngoài `(0, 65536]` để chống tràn bộ nhớ do dữ liệu giả mạo, rồi đọc đúng `size` byte và giải mã qua `decode_object()`. |
| `safe_display(value)` | Thay thế các ký tự điều khiển không in được bằng ký tự thay thế để tránh lỗi hiển thị / chèn mã điều khiển trên UI hoặc CLI. |

---

### 2.2 `peer.py` — Lõi P2P (`LanChat`)

#### A. Tự dò card mạng & chuẩn hóa tham số
- `_is_usable_lan_ip(addr)`: Loại bỏ loopback (`127.x.x.x`), link-local APIPA (`169.254.x.x`) và `0.0.0.0`.
- `_primary_local_ipv4()`: Mở socket UDP tạm rồi gọi `sock.connect(("8.8.8.8", 80))` (dự phòng `("10.255.255.255", 1)`). **Lệnh này không gửi gói nào ra mạng** mà chỉ nhờ hệ điều hành tra bảng định tuyến để biết IP card mạng đang dùng làm đường ra mặc định.
- `_windows_ipv4_interfaces()`: Dùng `ctypes.windll.iphlpapi.GetIpAddrTable` đọc bảng IPv4 + netmask của Windows, bỏ qua địa chỉ không hợp lệ (`_WIN_INVALID_IP_TYPES = 0x0008 | 0x0040 | 0x0080`).
- `_posix_ipv4_interfaces()`: Trên Linux/macOS, chạy `ip -o -4 addr show up` (dự phòng `ifconfig`) và trích xuất `(IP, Netmask)`.
- `select_broadcast_address(interfaces, primary_ip)`: Tính địa chỉ broadcast của các card mạng hợp lệ (`0 < prefixlen < 31`) theo thứ tự ưu tiên: (1) card trùng `primary_ip`, (2) mạng private đầu tiên, (3) mạng hợp lệ đầu tiên, (4) `255.255.255.255` nếu có IP ngoài loopback nhưng thiếu mask, hoặc lùi về `127.255.255.255` khi máy chưa có mạng LAN.
- `detect_broadcast_address()`, `parse_broadcast_arg()`, `parse_port_arg()`: Tự động dò địa chỉ broadcast hoặc kiểm tra địa chỉ IPv4 / `"auto"` và cổng `1..65535`.

#### B. Vòng đời socket, khóa và luồng nền
- `start()`:
  1. Mở TCP listener (`SOCK_STREAM`), bind `("", port)` với `timeout = 0.5s`, lưu `self.port = listener.getsockname()[1]` (hỗ trợ `--port 0` tự chọn cổng).
  2. Mở UDP discovery socket (`SOCK_DGRAM`), bật `SO_REUSEADDR` (và `SO_REUSEPORT` nếu hệ điều hành hỗ trợ), bật `SO_BROADCAST`, bind `("", self.udp_port)`.
  3. Khởi chạy 3 luồng nền (`_start_worker`): `_accept`, `_receive_presence`, `_broadcast_presence`.
- `_track()`, `_new_socket()`, `_send_frame()`, `_close_socket()`, `close()`: Quản lý tập socket và luồng đang sống trong `self._sockets` / `self._threads`. Khi gọi `close()`, đặt cờ `_stop`, đánh thức `_presence_changed`, đóng toàn bộ socket và `join` các luồng nền trong tối đa 2 giây.

#### C. Khám phá UDP & Khớp định danh thông minh theo IP
- `_broadcast_presence(sock)`: Chu kỳ `PRESENCE_INTERVAL = 3` giây (hoặc tức thời khi `set_status()` đặt sự kiện `_presence_changed`). Nếu đang ở chế độ `--bcast auto`, tự gọi lại `detect_broadcast_address()` để cập nhật ngay khi đổi Wi-Fi/Hotspot, rồi gửi gói `HELLO` tới `(self.broadcast, self.udp_port)`.
- `_find_stale_peer_ids_locked(identity, name, address, port)`: Khi thấy một `identity` mới đến từ địa chỉ `address` đã từng ghi nhận trong `self._peer_endpoints`, tìm các định danh cũ `old_id` cần ghép theo **3 mức ưu tiên**:
  1. **Trùng chính xác `(address, port)`**: ghép ngay cả khi người đó vừa đổi tên hiển thị.
  2. **Cùng `address`, `old_id` đang offline (`oid not in _peers` hoặc `oid in _offline_hint`) và trùng tên (không phân biệt hoa/thường)**: ghép an toàn ngay cả khi người đó mở lại ở một cổng TCP khác.
  3. **Cùng `address`, không còn peer nào khác đang online trên IP đó và chỉ có đúng 1 peer offline**: ghép tự động cả khi đổi cả tên lẫn cổng (đúng trường hợp mỗi máy một người), nhưng **tuyệt đối không** đụng vào lịch sử của các cửa sổ khác đang chạy song song trên `127.0.0.1`.
- `_receive_presence(sock)`:
  - Xóa `identity` khỏi `_offline_hint`. Nếu `stale_ids` khác rỗng: đóng socket cũ của `old_id`, gộp `_history[("peer", old_id)]` vào `("peer", identity)` (khử trùng theo `id`, cắt giữ `MAX_HISTORY`), cập nhật `sender_id` từ `old_id` → `identity` trong cả lịch sử 1-1 lẫn lịch sử nhóm, gộp hộp tin chưa đọc `_inbox`, chuyển `_active`, thay thế `old_id` → `identity` trong `group.members` của các nhóm chưa rời, sau đó nhả khóa và chạy luồng nền `_sync_reconnected_peer()`.
- `_expire_peers()`: Kiểm tra mỗi `0.5s`; quá `PEER_TIMEOUT = 10` giây không nhận `HELLO` thì xóa peer khỏi `_peers` (chuyển sang offline), thêm vào `_offline_hint`, nhưng giữ nguyên `_peer_endpoints`, `_known_names` và `_history` trong RAM.

#### D. Kết nối TCP, Chat 1-1, Nhóm chat & Đồng bộ `HISTORY_SYNC`
- `_accept()`, `_handle_connection(sock)`: Nhận kết nối TCP đến, đọc frame đầu tiên và xác thực qua `_read_identity()` (`v == 1`, `target == self.identity`, `id != self.identity`). Ghi sớm `(peer_ip, 0)` vào `_peer_endpoints` từ `sock.getpeername()[0]` (tránh mất dấu IP nếu peer chỉ kết nối đồng bộ TCP rồi tắt trước chu kỳ UDP 3s tiếp theo). Phân nhánh `CHAT` (trả `WELCOME`, đưa vào `_chats` và chạy `_read_chat`) hoặc `FILE` (chạy `_receive_file`).
- `_ensure_chat_connection(peer)`: Tạo kết nối TCP đi tới `(peer.address, peer.port)` nếu chưa có trong `_chats[peer.identity]` (`CONNECT_TIMEOUT = 4s`), bắt tay `CHAT` → `WELCOME`, rồi chạy `_read_chat`.
- `send_message(message)`: Lấy bản sao danh sách socket `list(self._chats.get(identity, ()))`, sinh `msg_id` duy nhất và gửi `{"type": "MSG", "msg_id": msg_id, "text": message}` để hai đầu lưu chung một `id`.
- `create_group()`, `add_group_member()`, `send_group_message()`, `leave_group()`:
  - `create_group`: Tạo `Group`, phát `GROUP_SYNC` tới các thành viên.
  - `add_group_member`: Thêm người mới hoặc **thêm lại người đã rời nhóm**. Gửi `GROUP_SYNC` tới thành viên được thêm **trước** để tạo phòng nhóm trên máy họ rồi mới báo cho các thành viên khác, sau đó chạy `_sync_group_history_to_member()` truyền lại toàn bộ lịch sử nhóm trước đó.
  - `send_group_message`: Phát `GROUP_MSG` kèm `msg_id`; phía nhận nhớ `500` mã gần nhất bằng `_remember_group_msg()` (`deque` + `set`) để chống lặp.
  - `leave_group`: Xóa nhóm khỏi `self._groups` và phát `GROUP_LEAVE`. Nếu máy đã rời vẫn nhận nhầm `GROUP_MSG` từ ai đó chưa kịp cập nhật, `_read_chat()` gửi ngược `GROUP_LEAVE` sửa lỗi.
- **Chia lô & hợp nhất lịch sử (`HISTORY_SYNC`)**:
  - `_serialize_history_item()` & `_fit_sync_item()`: Loại bỏ trường cục bộ (`saved_name`, `transfer_id`), cắt gọn tin nhắn đơn vượt `56 KiB`.
  - `_send_history_sync()`: Đếm dung lượng từng bản ghi theo $O(N)$ để chia lô `<= 56 KiB` (nằm dưới trần `MAX_FRAME = 64 KiB`), gắn `sync_id`, `part`, `total`.
  - `_validate_history_item()` & `_handle_history_sync()`: Kiểm tra hợp lệ từng mục, gom các mảnh theo `(identity, sync_id)` trong `_sync_buffers`, hợp nhất khử trùng theo `id` (giữ bản ghi cục bộ nếu trùng để bảo toàn `saved_name`/`transfer_id`), tính lại `outgoing = (sender_id == self.identity)`, sắp xếp lại theo `ts` và giữ tối đa `MAX_HISTORY = 500`.

#### E. Truyền tệp độc lập & lưu xuống ổ đĩa
- `send_file()`, `send_file_to_peer()`, `send_file_to_group()`: Tách sang luồng `_send_file()` và kết nối TCP riêng (`FILE_TIMEOUT = 15s`). Trong chat nhóm, gửi song song tới mọi thành viên online và dùng `_release_cleanup()` đếm tham chiếu để chỉ xóa file upload tạm khi tất cả luồng gửi xong.
- `_send_file()` & `_receive_file()`: Gửi frame `FILE` kèm `msg_id` dùng chung, đọc ghi từng khối `CHUNK_SIZE = 64 KiB`, cập nhật tiến độ mỗi `10%`, lưu vào `_transfers` qua `_put_transfer_locked()` (tự dọn các bản ghi cũ đã xong khi quá `100` mục).
- `_file_name()` & `_publish_file()`: Lọc bỏ ký tự cấm, `..`, và tên thiết bị Windows (`CON`, `PRN`, `NUL`, ...). Ghi dữ liệu vào `.incoming-*.part` trong `downloads/`, nhận đủ `size` byte mới đổi tên sang tệp đích (tự thêm `(1)`, `(2)`, ... nếu trùng tên) rồi gửi frame `SAVED`.

#### F. Mô hình đa luồng và đồng bộ khóa
| Khóa | Phạm vi bảo vệ | Nguyên tắc an toàn |
|---|---|---|
| `self._lock` (`threading.Lock`) | `_peers`, `_peer_endpoints`, `_chats`, `_groups`, `_history`, `_inbox`, `_group_inbox`, `_transfers`, `_sync_buffers`, `_offline_hint` | Chỉ giữ khi đọc/sửa RAM; **không bao giờ giữ** qua `recvfrom`, `accept`, `connect`, `recv_frame`, `sendall`. |
| `self._send_locks[sock]` | Từng socket TCP | Tuần tự hóa việc ghi frame trên cùng socket (ví dụ `MSG` và `HISTORY_SYNC` không xen byte). |
| `self._output_lock` | Console CLI (`notify`) | Giữ thứ tự thông báo mạch lạc khi đổi phòng chat. |

---

### 2.3 `gui.py`, `ui.html` & `lanchat.py` — Giao diện Web & CLI

- **`gui.py` (`GuiBridge`, `GuiServer`, `run_gui`)**:
  - `GuiBridge.start_app(..., restart=False)`: Kiểm tra trước tên, cổng TCP/UDP và địa chỉ broadcast; dưới `self._start_lock`, hỗ trợ vừa khởi động mới vừa đổi cấu hình mạng trực tiếp (`restart=True`), có cơ chế **rollback** khôi phục cấu hình cũ nếu bind cổng mới thất bại (`OSError`).
  - `GuiBridge.request_shutdown()` & `POST /api/quit`: Khi người dùng bấm **Tắt chat**, `Handler.do_POST` đóng kết nối HTTP hiện tại (`self.close_connection = True`), trả `{"ok": true}`, đặt lịch `0.15s` gọi `bridge.request_shutdown()`. Hàm `request_shutdown()` đặt cờ `bridge._stop` và đánh thức toàn bộ luồng SSE (`/api/events`). Trong `run_gui()`, vòng lặp chính `while not bridge._stop.is_set(): bridge._stop.wait(0.5)` thoát ngay xuống khối `finally: server.close()`, đóng toàn bộ `LanChat` + `ThreadingHTTPServer` và kết thúc tiến trình sạch với mã `0`.
  - **SSE Pub/Sub** (`subscribe`, `unsubscribe`, `notify_subscribers`, `_handle_sse`): Đẩy snapshot JSON ngay khi trạng thái thay đổi (gom các cập nhật trong `30 ms`).
  - `GuiServer`: Chạy `ThreadingHTTPServer` trên `127.0.0.1`, phục vụ `GET /`, `/api/state`, `/api/events`, `/api/downloads/<tên>` (chống path traversal) và `POST /api/quit`, `/api/start`, `/api/status`, `/api/open-chat`, `/api/send`, `/api/group/*`, `/api/send-file` (giới hạn `MAX_UPLOAD_BYTES = 512 MiB`).
- **`ui.html`**:
  - HTML/CSS/JS thuần một tệp, dùng hàm `el()` tạo DOM bằng `textContent` để chống XSS.
  - Modal `#startModal`: Hiện lưu ý mạng LAN, nút chọn nhanh Broadcast (`auto`, subnet hiện tại, `127.255.255.255`), nhập Tên, Cổng TCP, Cổng UDP Broadcast, Địa chỉ Broadcast, Thư mục nhận file; mở lại bất kỳ lúc nào qua biểu tượng `⚙`.
  - Nút **`⏻ Tắt chat (Thoát ứng dụng)`** ở chân sidebar trái (`#quitBtn`): gọi `POST /api/quit`, đóng `EventSource`, vô hiệu hóa khung nhập và hiển thị màn hình `#closedOverlay` báo tiến trình đã dừng hoàn toàn.
- **`lanchat.py`**: Giao diện CLI dùng `PromptSession()` + `patch_stdout()` của `prompt_toolkit`; hỗ trợ `--gui` để khởi chạy Web GUI.

---

## 3. Bảng tổng hợp các bản tin giao thức

| Kênh | `type` | Trường chính | Chức năng |
|---|---|---|---|
| UDP | `HELLO` | `v`, `id`, `name`, `port`, `status` | Công bố hiện diện định kỳ (3s) hoặc khi đổi `online`/`away` |
| TCP | `CHAT` / `WELCOME` | `v`, `type`, `id`, `name`, `target` | Bắt tay xác thực hai đầu khi mở kết nối chat TCP |
| TCP | `MSG` | `msg_id`, `text` | Tin nhắn 1-1 dùng chung `msg_id` để khử trùng lặp |
| TCP | `BYE` | `type` | Báo đóng luồng chat 1-1 (CLI `/leave` hoặc đóng socket) |
| TCP | `GROUP_SYNC` | `group_id`, `group_name`, `members`, `member_names` | Tạo nhóm, cập nhật danh sách thành viên, thêm lại/mời người mới |
| TCP | `GROUP_MSG` | `group_id`, `group_name`, `members`, `member_names`, `msg_id`, `text` | Tin nhắn nhóm có `msg_id` chống lặp |
| TCP | `GROUP_LEAVE` | `group_id` | Báo rời nhóm dứt điểm |
| TCP | `HISTORY_SYNC` | `scope`, `sync_id`, `part`, `total`, `items`, *(tùy chọn `group_id`)* | Đồng bộ lại lịch sử 1-1 hoặc nhóm (chia lô `<= 56 KiB`) |
| TCP | `FILE` / `SAVED` | `filename`, `size`, `msg_id`, *(tùy chọn `group_id`)* | Mở luồng truyền tệp riêng; `SAVED` xác nhận máy nhận đã lưu xong |

---

## 4. Hành trình dữ liệu đầu-cuối (End-to-End)

1. **Khởi động & Cấu hình mạng**: Chạy `gui.py` (hoặc `lanchat.py`). Trên Web GUI, người dùng xem lưu ý mạng LAN, nhập tên, cổng TCP, cổng UDP và địa chỉ Broadcast (nên để `auto` khi chạy LAN thật).
2. **Tự tìm thấy nhau**: Các máy cùng phát và lắng nghe `HELLO` qua UDP Broadcast → tự hiển thị tên, IP, cổng TCP và trạng thái `online` trong mục **Mọi người**.
3. **Chat 1-1, Nhóm & Truyền file**: Tin nhắn và tệp đi trực tiếp qua TCP giữa các peer; tệp chạy trên socket TCP riêng và lưu vào `downloads/`.
4. **Tắt chat & Mở lại giữ lịch sử**: Khi A bấm **Tắt chat (Thoát ứng dụng)**, tiến trình của A dừng hoàn toàn (`POST /api/quit` → `server.close()`). Nếu B vẫn đang mở ứng dụng, lần sau A chạy lại `gui.py` từ cùng địa chỉ IP (dù đổi cổng TCP hay đổi tên), B nhận diện qua `_find_stale_peer_ids_locked()` và đồng bộ trả toàn bộ lịch sử 1-1 cùng các nhóm chưa rời về cho A qua `HISTORY_SYNC`. Nếu cả A và B cùng tắt thì mọi lịch sử trong RAM giải phóng hết, chỉ còn các file đã tải nằm trong `downloads/`.

---

## 5. Giải thích chuyên sâu các nguyên lý mạng và câu hỏi thường gặp

Phần này giải đáp chi tiết các câu hỏi kỹ thuật thường gặp khi thiết kế, chạy thử và bảo vệ đồ án.

### 5.1 Tại sao mở nhiều cửa sổ trên CÙNG MỘT MÁY phải dùng các cổng TCP (`--port`) khác nhau, trong khi HAI MÁY KHÁC NHAU lại dùng chung cổng `5000` được?

Một kết nối/điểm nghe TCP trên hệ điều hành được định danh bởi cặp **(Địa chỉ IP, Số hiệu cổng TCP)**:

- **Trên cùng 1 máy tính**: Tất cả các cửa sổ ứng dụng chạy trên máy đó đều dùng chung **một địa chỉ IP** (ví dụ `127.0.0.1` hoặc `192.168.1.10`). Khi cửa sổ 1 gọi `bind(("", 5000))` và `listen()`, nhân hệ điều hành cấp quyền lắng nghe độc quyền tại cổng TCP `5000`. Nếu cửa sổ 2 cũng gọi `bind(("", 5000))` và `listen()`, hệ điều hành lập tức báo lỗi **`Address already in use` (`WinError 10048` / `EADDRINUSE`)**, vì nếu có gói TCP `SYN` gửi tới `192.168.1.10:5000`, kernel không thể biết phải giao gói đó cho cửa sổ 1 hay cửa sổ 2. Vì vậy trên cùng 1 máy, mỗi cửa sổ bắt buộc phải chọn cổng TCP khác nhau (ví dụ `5001`, `5002`, `5003`).
- **Trên hai máy khác nhau**: Máy A có IP `192.168.1.10`, máy B có IP `192.168.1.11`. Khi đó:
  - Điểm nghe của A là `(192.168.1.10, 5000)`
  - Điểm nghe của B là `(192.168.1.11, 5000)`
  Hai cặp `(IP, Port)` này **hoàn toàn khác nhau**, không xung đột chút nào, nên mỗi thành viên dùng mặc định `--port 5000` vẫn giao tiếp bình thường.

### 5.2 Tại sao tất cả máy và mọi cửa sổ lại PHẢI dùng CÙNG MỘT cổng UDP Broadcast (`--udp-port`, mặc định `9999`), và làm sao nhiều cửa sổ trên 1 máy vẫn mở chung được cổng UDP `9999`?

1. **Tại sao bắt buộc phải giống cổng UDP Broadcast?**
   - Ở giai đoạn tìm nhau ban đầu, các máy **chưa biết IP và cổng TCP của nhau**. Để quảng bá sự hiện diện, hàm `_broadcast_presence()` bắn gói tin UDP `HELLO` tới đúng một đích duy nhất: `(broadcast_ip, self.udp_port)`.
   - Broadcast mang bản chất "phát loa 1-tới-nhiều": nếu Máy A phát lên cổng `9999`, còn Máy B lại chỉ ghé tai nghe ở cổng `8888`, hệ điều hành Máy B sẽ vứt bỏ gói UDP cổng `9999` vì không có tiến trình nào nhận ở cổng đó → hai máy **không bao giờ thấy nhau**. Do đó mọi máy và mọi cửa sổ muốn nói chuyện với nhau bắt buộc dùng chung một `--udp-port`.

2. **Tại sao nhiều cửa sổ trên cùng 1 máy lại dùng chung được cổng UDP `9999` mà không bị lỗi như TCP?**
   - Trong `peer.py` (`start()`), ngay trước khi `bind(("", self.udp_port))`, chương trình bật các cờ socket sau:
     ```python
     udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
     if hasattr(socket, "SO_REUSEPORT"):
         udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
     ```
   - Khác với TCP (chỉ 1 tiến trình nghe một cổng để thiết lập kết nối điểm-điểm), đối với **UDP Broadcast**, khi bật `SO_REUSEADDR` (trên Windows/Linux) và `SO_REUSEPORT` (trên macOS/BSD), hệ điều hành cho phép nhiều socket UDP cùng bind vào cổng `9999` và **nhân bản mỗi datagram broadcast gửi đến** cho tất cả các cửa sổ đang lắng nghe cổng `9999`.
   - Khi mỗi cửa sổ đều nhận lại cả gói `HELLO` do chính mình vừa phát, dòng kiểm tra `if identity != self.identity:` trong `_receive_presence()` sẽ tự lọc bỏ gói của bản thân và chỉ giữ gói của các cửa sổ/máy khác.

### 5.3 Địa chỉ `127.255.255.255` là gì? Khác gì so với `255.255.255.255` và Broadcast Subnet (ví dụ `192.168.1.255`)?

Đây là điểm rất quan trọng quyết định việc hai máy thật có tìm thấy nhau hay không:

| Loại địa chỉ | Giá trị ví dụ | Phạm vi truyền gói tin | Khi nào dùng? | Nhược điểm / Lưu ý |
|---|---|---|---|---|
| **Loopback Broadcast** | `127.255.255.255` | **Chỉ nằm trong nội bộ 1 máy tính** (thuộc dải `127.0.0.0/8` của card mạng ảo Loopback) | Dùng khi test mở **nhiều cửa sổ trên cùng 1 máy** mà không muốn phát gói ra Wi-Fi/LAN hoặc khi máy đang offline | **Không bao giờ đi ra card Wi-Fi hay Ethernet.** Nếu hai máy thật nhập `127.255.255.255`, mỗi máy chỉ tự "hét" trong chính máy mình nên không bao giờ thấy máy kia. |
| **Limited Broadcast** | `255.255.255.255` | Toàn bộ mạng cục bộ gắn trực tiếp (router lớp 3 không định tuyến đi qua mạng khác) | Ít được khuyên dùng làm mặc định vì phụ thuộc cách hệ điều hành chọn card mạng | Trên Windows/Linux có **nhiều card mạng** (Wi-Fi thật + card ảo WSL, Docker, VMware, VPN), hệ điều hành thường đẩy `255.255.255.255` **nhầm sang một card ảo** thay vì đẩy ra Wi-Fi thật → máy kia không nhận được gói `HELLO`. |
| **Directed Subnet Broadcast** | `192.168.1.255` (mạng `/24`), `172.20.10.15` (Hotspot `/28`), `10.10.255.255` (`/16`) | Toàn bộ máy thuộc **đúng mạng con (subnet) đang kết nối**, đi thẳng ra đúng card Wi-Fi/LAN thật | **Cách chuẩn và ổn định nhất cho mọi mạng LAN / Hotspot** (đây là giá trị mà chế độ `--bcast auto` tự tính ra) | Phải khớp với subnet mà các máy đang kết nối; nếu hai máy nối khác router/subnet thì không nhận được broadcast của nhau. |

**Công thức hệ thống dùng để tự tính Broadcast Subnet (trong `select_broadcast_address()`):**

$$\text{Broadcast} = \text{IP} \;\big|\; (\sim \text{Subnet Mask} \;\&\; \text{0xFFFFFFFF})$$

- **Ví dụ 1 — Wi-Fi gia đình (`192.168.1.23 / 255.255.255.0`, tức `/24`)**:
  - Giữ nguyên 24 bit đầu (`192.168.1`), bật toàn bộ 8 bit host cuối lên `1` (`255`) → Broadcast = **`192.168.1.255`**.
- **Ví dụ 2 — Mobile Hotspot iPhone (`172.20.10.4 / 255.255.255.240`, tức `/28`)**:
  - Host chỉ có 4 bit cuối (`16` địa chỉ từ `172.20.10.0` đến `172.20.10.15`). Nếu đoán mò `.255` (`172.20.10.255`) sẽ **trật ngoài dải mạng** và bị hệ điều hành/router chặn! Công thức chuẩn tính đúng Broadcast = **`172.20.10.15`**.
- **Ví dụ 3 — Máy tính không có Wi-Fi/LAN (Offline hoàn toàn)**:
  - `detect_broadcast_address()` không tìm thấy card mạng vật lý hợp lệ nào nên chủ động lùi về **`127.255.255.255`**, giúp người dùng vẫn mở nhiều cửa sổ trên 1 máy để kiểm thử bình thường mà không bị lỗi `Network is unreachable`.

### 5.4 Tại sao hệ thống phải dùng CẢ UDP và TCP thay vì chỉ dùng một giao thức?

- **UDP** nhanh, không cần thiết lập kết nối trước và **hỗ trợ Broadcast** (TCP hoàn toàn không có Broadcast). Giai đoạn đầu chưa biết IP của bạn chat nên bắt buộc dùng UDP Broadcast (`HELLO`).
- **TCP** có bắt tay 3 bước, đảm bảo dữ liệu đến đủ 100%, đúng thứ tự byte, tự truyền lại khi rớt gói và điều khiển luồng. Do đó toàn bộ **tin nhắn chat (`MSG`, `GROUP_MSG`)**, **đồng bộ lịch sử (`HISTORY_SYNC`)** và **truyền tệp nhị phân (`FILE`)** phải chạy trên TCP.

### 5.5 Tại sao gửi tin qua TCP phải gắn thêm 4 byte độ dài (`!I`), còn UDP thì không?

- **UDP truyền theo từng gói tin rời rạc (Message-Oriented)**: 1 lần gọi `sendto(500 byte)` tương ứng với 1 lần `recvfrom()` trả ra đúng 500 byte nguyên vẹn của gói đó — không bị dính sang gói sau.
- **TCP truyền theo dòng byte liên tục (Byte-Stream)**: TCP không có khái niệm "tin nhắn". Nếu bên gửi gọi `sendall(frame1)` rồi `sendall(frame2)` sát nhau, bên nhận gọi `recv()` một lần có thể nhận dính cả `frame1 + một nửa frame2`. Vì vậy `protocol.py` đặt thêm **4 byte header (`!I`)** trước mỗi payload JSON để `recv_exact()` biết chính xác phải đọc bao nhiêu byte thì hết một frame.

### 5.6 Tại sao truyền file phải mở một kết nối TCP riêng biệt thay vì dùng chung socket chat?

Nếu gửi một tệp dung lượng lớn (ví dụ 200 MB) trên cùng socket TCP đang dùng để chat:
- Hàng đợi gửi bị chiếm kín bởi 200 MB byte của tệp → toàn bộ tin nhắn văn bản `MSG`, `GROUP_MSG` gửi sau đó đều phải xếp hàng đợi cho tới khi 200 MB gửi xong mới đi qua được. Hiện tượng này gọi là **nghẽn đầu hàng (Head-of-Line Blocking)**.
- Mở một kết nối TCP riêng cho từng lượt gửi file (`_send_file()` / `_receive_file()`) tách biệt hoàn toàn băng thông luồng tệp với luồng tin nhắn chữ trên hệ điều hành, giúp người dùng vẫn nhắn tin qua lại mượt mà trong lúc file đang chạy phần trăm.

### 5.7 Điều gì xảy ra với dữ liệu khi bấm "Tắt chat"? (RAM-only so với lưu đĩa)

| Tình huống | Kết nối UDP/TCP & Tiến trình | Lịch sử tin nhắn (trong RAM) | Các tệp đã truyền (`downloads/`) |
|---|---|---|---|
| **Chỉ A bấm "Tắt chat"** (B hoặc nhóm vẫn đang mở) | Tiến trình của A dừng hoàn toàn (`exit 0`). Quá `10s`, B đánh dấu A `offline`. | **Vẫn còn trong RAM của B.** Khi A mở lại `gui.py` từ cùng IP, B tự ghép IP qua `_find_stale_peer_ids_locked()` và đẩy lại toàn bộ lịch sử qua `HISTORY_SYNC`. | Vẫn còn nguyên trên ổ đĩa của cả A và B. |
| **Cả A và B đều bấm "Tắt chat"** | Mọi tiến trình đều tắt hoàn toàn. | **Mất hết**, vì thiết kế RAM-only không ghi nhật ký tin nhắn ra ổ đĩa hay SQLite. Lần mở sau bắt đầu cuộc trò chuyện mới. | **Vẫn còn nguyên** trên ổ đĩa trong thư mục `downloads/` của từng máy. |

### 5.8 Tại sao đôi khi cùng kết nối Wi-Fi (như Wi-Fi trường học) mà vẫn không thấy nhau?

Nguyên nhân thường nằm ở tầng hạ tầng mạng hoặc tường lửa chứ không phải lỗi code:
1. **AP / Client Isolation trên Wi-Fi công cộng**: Router trường học/quán cà phê cố tình chặn mọi gói tin đi ngang giữa hai thiết bị cùng Wi-Fi để chống tấn công nội bộ (thử `ping <IP-máy-bạn>` sẽ thấy `Request timed out`). Cách khắc phục đơn giản nhất là tạo **Mobile Hotspot** từ một điện thoại để các máy cùng kết nối vào.
2. **Tường lửa (Windows Defender Firewall / Linux `ufw`)**: Profile mạng ở chế độ `Public` thường chặn kết nối UDP `9999` và TCP `5000` đi vào `python.exe`. Cần chọn profile `Private` hoặc cho phép `python.exe` qua Firewall.
3. **Chọn nhầm card mạng VPN / Máy ảo hoặc chọn `127.255.255.255`**: Kiểm tra lại ô **Địa chỉ UDP Broadcast** trên modal cấu hình (bấm nút **`⚙`** và chọn `auto` hoặc subnet Wi-Fi thật).
