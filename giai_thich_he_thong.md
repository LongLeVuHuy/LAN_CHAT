# Cách LAN Chat hoạt động từ lúc mở app đến khi đồng bộ lịch sử & nhận file

Hãy hình dung bạn mở ứng dụng với tên **Quan**, còn máy bên cạnh mở với tên **Minh** (và thêm máy thứ ba tên **Huy**). Ban đầu hai chương trình chưa có địa chỉ của nhau. Chỉ sau vài giây, các máy tự tìm thấy nhau, nhắn tin 1-1, lập nhóm, thêm/rời thành viên, đồng bộ lại lịch sử chat trong RAM và truyền file song song. Tài liệu này lần theo từng bước xử lý trong mã nguồn.

## 1. Mỗi máy mở những socket nào?

Điểm vào có thể là `lanchat.py` (Console CLI hoặc `--gui`) hoặc `gui.py` (Web GUI tại `127.0.0.1`). Cả hai đều khởi tạo lớp `LanChat` trong [`peer.py`](peer.py) và gọi `start()`, chuẩn bị hai socket IPv4 gốc:

| Socket | Lúc mở app | Khi dùng |
|---|---|---|
| UDP discovery (`SOCK_DGRAM`) | Bind cổng chung `9999` (`--udp-port`), bật `SO_BROADCAST` và `SO_REUSEADDR` | Phát và nhận datagram `HELLO` định kỳ |
| TCP listener (`SOCK_STREAM`) | Bind cổng TCP của phiên (ví dụ `5001`), rồi `listen()` | Chờ kết nối mới và tách socket riêng qua `accept()` cho từng phiên chat hoặc lượt gửi file |

- Hai máy khác nhau có IP khác nhau nên đều có thể dùng chung cổng TCP `5000`.
- Khi mở nhiều cửa sổ trên cùng một máy, mỗi cửa sổ chọn một `--port` TCP khác nhau nhưng dùng chung `--udp-port`.
- Nếu dùng Web GUI (`gui.py`), `GuiServer` mở thêm một HTTP server cục bộ chỉ lắng nghe trên `127.0.0.1` và đẩy cập nhật thời gian thực tới [`ui.html`](ui.html) qua Server-Sent Events (`/api/events`).

## 2. Tự dò broadcast (`--bcast auto`) và phát hiện qua UDP `HELLO`

Khi bật `--bcast auto` (mặc định), hàm `detect_broadcast_address()` trong `peer.py` đọc danh sách giao diện IPv4 đang hoạt động (Windows dùng `GetIpAddrTable` qua `ctypes`, Linux/macOS dùng `ip`/`ifconfig`), chọn địa chỉ broadcast của đúng subnet đang định tuyến mặc định (ví dụ `192.168.1.255` cho `/24` hoặc `172.20.10.15` cho Hotspot `/28`), và lùi về `127.255.255.255` nếu máy chưa nối mạng LAN.

```text
Quan (192.168.1.10) ─ UDP HELLO tới 192.168.1.255:9999 ──▶ LAN
                                                           ├─ Minh:9999
                                                           └─ Huy:9999

Minh recvfrom()  → IP nguồn 192.168.1.10
Payload JSON     → {"v":1,"type":"HELLO","id":"<uuid>","name":"Quan","port":5001,"status":"online"}
```

- Mỗi phiên chạy tạo một UUID 32 ký tự (`self.identity`) để phân biệt các peer và tự bỏ qua gói `HELLO` của chính mình.
- Luồng `_broadcast_presence()` phát `HELLO` mỗi `3` giây (`PRESENCE_INTERVAL`), hoặc phát ngay khi người dùng đổi trạng thái (`online`/`away`).
- Luồng `_receive_presence()` cập nhật `last_seen` bằng `time.monotonic()`. Nếu quá `10` giây (`PEER_TIMEOUT`) không thấy gói mới, `_expire_peers()` đưa peer đó ra khỏi danh sách online (nhưng vẫn giữ thông tin endpoint, tên và lịch sử chat trong RAM để xem lại hoặc đồng bộ khi kết nối lại).

## 3. Khôi phục & đồng bộ lịch sử chat 1-1 theo IP (không dùng database)

Vì ứng dụng **không có database** và **không lưu lịch sử tin nhắn ra ổ đĩa**, mỗi phiên mới mở lại sẽ có một UUID mới và RAM trống. Để lịch sử chat không bị mất miễn là vẫn còn ít nhất một bên hoạt động, `peer.py` xử lý theo hai chiều:

1. **Khớp thông minh peer cùng IP (`_find_stale_peer_ids_locked`)** khi `_receive_presence()` thấy một UUID mới từ `address:port`:
   - **Ưu tiên 1**: Trùng chính xác `(address, port)` — khôi phục ngay cả khi người dùng đổi tên hiển thị.
   - **Ưu tiên 2**: Có peer đang offline ở cùng `address` và trùng tên hiển thị — an toàn ngay cả khi đổi cổng TCP.
   - **Ưu tiên 3**: Nếu trên cùng `address` không còn peer nào khác đang online và chỉ có đúng **1 peer offline** — tự động gộp ngay cả khi người đó đổi cả cổng lẫn tên (phổ biến khi mỗi máy một người trên LAN), nhưng vẫn giữ tách biệt hoàn toàn khi nhiều cửa sổ chạy song song trên `127.0.0.1`.
2. **Gộp state & cập nhật định danh**:
   - Lịch sử 1-1 `("peer", old_id)`, hộp tin chưa đọc, khung chat đang mở, và quyền thành viên trong các nhóm chưa rời được chuyển từ `old_id` sang `identity` mới.
   - Trường `sender_id` của các tin nhắn cũ thuộc `old_id` (trong cả chat 1-1 lẫn nhóm) được cập nhật sang `identity` mới để phía vừa kết nối lại nhận diện đúng đâu là tin nhắn của chính mình (`outgoing = True`).
3. **Đồng bộ ngược lịch sử qua TCP (`HISTORY_SYNC`)**:
   - Luồng nền `_sync_reconnected_peer()` chia danh sách lịch sử 1-1 (tối đa `MAX_HISTORY = 500` mục) thành các gói `HISTORY_SYNC` có kích thước an toàn dưới ngưỡng `MAX_FRAME = 64 KiB` (`<= 56 KiB` mỗi lô), kèm `sync_id`, `part`, `total` và danh sách `items`.
   - Với các nhóm mà peer đó vẫn còn là thành viên, `_sync_reconnected_peer()` cũng gửi kèm `GROUP_SYNC` và `HISTORY_SYNC` của nhóm để tự khôi phục phòng nhóm cho peer vừa mở lại.

## 4. Chat 1-1 và Chat nhóm (rời nhóm, thêm lại & xem tin cũ)

### Chat 1-1
Khi chọn một peer đang online, `_ensure_chat_connection()` thiết lập kết nối TCP tới `(address, port)` nếu chưa có và bắt tay bằng `CHAT` → `WELCOME`. Các frame `MSG` đi hai chiều trên socket này. Nếu người nhận đang xem hội thoại khác, tin nhắn vào `_inbox[peer_id]` và tăng bộ đếm chưa đọc.

### Chat nhóm & Đồng bộ thành viên
- **Tạo nhóm (`create_group`)**: Tạo `group_id` (UUID), lưu vào `self._groups[group_id]` và gửi `GROUP_SYNC` chứa `group_id`, `group_name`, `members`, `member_names` tới các thành viên.
- **Nhắn tin nhóm (`send_group_message`)**: Gửi `GROUP_MSG` (kèm `msg_id` duy nhất để chống lặp qua `_seen_group_msgs`) trực tiếp tới từng thành viên trong `group.members`.
- **Rời nhóm (`leave_group`)**: Xóa nhóm khỏi `self._groups` của người rời và gửi `GROUP_LEAVE` tới các thành viên còn lại để xóa `identity` khỏi `group.members`. Nếu một thành viên nào đó lỡ bỏ sót `GROUP_LEAVE` và tiếp tục gửi `GROUP_MSG`, bên đã rời sẽ từ chối dựng lại nhóm và gửi ngược `GROUP_LEAVE` để làm sạch danh sách thành viên.
- **Thêm thành viên mới hoặc thêm lại người đã rời (`add_group_member`)**:
  1. Cập nhật `group.members` và gửi `GROUP_SYNC` (đồng bộ lại danh sách thành viên hiện tại) cho thành viên mới/quay lại trước, rồi gửi tới các thành viên hiện có (các thành viên hiện có nhận biết thành viên vừa thêm qua phần chênh lệch thành viên và ghi thông báo hệ thống tương ứng).
  2. Gửi tiếp các lô `HISTORY_SYNC` (`scope="group"`) chứa toàn bộ lịch sử tin nhắn trước đó của nhóm cho thành viên vừa vào/quay lại.
  3. Bên nhận (`_handle_history_sync`) ghép dữ liệu đồng bộ với lịch sử cục bộ theo `id` (chống trùng lặp), giữ lại `saved_name` nếu là file đã tải ở máy mình và sắp xếp lại theo dấu thời gian `ts` để mọi thông báo hệ thống và tin nhắn hiện đúng trình tự.

## 5. Framing TCP 4-byte (`protocol.py`)

TCP là luồng byte liên tục nên hai bản tin gửi sát nhau có thể bị gộp hoặc tách đoạn. Hàm `send_frame()` và `recv_frame()` trong [`protocol.py`](protocol.py) dùng giao thức tiền tố độ dài 4 byte:

```text
[4 byte big-endian N][N byte JSON UTF-8][4 byte big-endian M][M byte JSON UTF-8]
     độ dài frame 1        payload 1         độ dài frame 2        payload 2
```

- `MAX_FRAME = 64 KiB` (`65536` byte) áp dụng cho mọi frame điều khiển/chat JSON.
- Các bản tin đồng bộ lịch sử lớn luôn được hàm `_send_history_sync()` chia thành nhiều frame nhỏ hơn `56 KiB` (và tự cắt gọn nội dung quá lớn của 1 mục đơn lẻ nếu cần) để không bao giờ vượt giới hạn khung.

## 6. Truyền file độc lập và lưu về máy

Khi gửi file (`/send` ở CLI hoặc nút đính kèm / kéo-thả ở Web GUI), `_send_file()` mở một **socket TCP riêng** tới `(peer.address, peer.port)`:

```text
Quan ── TCP chat: [MSG / GROUP_MSG / HISTORY_SYNC] ──────▶ Minh
Quan ── TCP file: [FILE metadata][byte 1 … byte S] ──────▶ Minh
Quan ◀─ TCP file: [SAVED] ─────────────────────────────── Minh
```

1. Frame đầu tiên là `FILE` chứa định danh, tên tệp (được kiểm tra an toàn bởi `_file_name()`, chặn path traversal và tên thiết bị Windows như `CON`), kích thước `size` và `group_id` (nếu gửi vào nhóm).
2. Tiếp theo là đúng `size` byte dữ liệu nhị phân, đọc ghi theo từng khối `CHUNK_SIZE = 64 KiB`.
3. Bên nhận ghi vào tệp tạm `.incoming-*.part` trong thư mục `downloads/` (hoặc `--downloads`), đổi tên thành tệp đích sau khi nhận đủ `size` byte (nếu trùng tên thì thêm hậu tố `(1)`, `(2)`, ...), rồi gửi lại frame `SAVED` xác nhận lưu xong.
4. Vì chạy trên socket TCP riêng và luồng riêng, chat 1-1 và chat nhóm vẫn hoạt động trơn tru trong khi file dung lượng lớn đang truyền. (Với thẻ file cũ xuất hiện qua `HISTORY_SYNC`, giao diện hiển thị thông tin tên và dung lượng file đã chia sẻ trong lịch sử mà không truyền lại tệp nhị phân.)

## 7. Đa luồng và đồng bộ khóa

- `self._lock` (`threading.Lock`) bảo vệ dữ liệu dùng chung (`_peers`, `_peer_endpoints`, `_chats`, `_groups`, `_history`, `_inbox`, `_group_inbox`, `_transfers`, `_sync_buffers`). Mọi thao tác socket blocking (`recvfrom`, `accept`, `connect`, `recv_frame`, `sendall`) đều nằm ngoài `self._lock`.
- `self._send_locks[sock]` đảm bảo hai luồng không ghi đan xen byte lên cùng một socket TCP khi `HISTORY_SYNC` và `MSG`/`GROUP_MSG` gửi đồng thời.
- `self._output_lock` tuần tự hóa thông báo ra CLI (`patch_stdout()`) và đồng bộ hóa thứ tự xuất tin chưa đọc khi người dùng mở hội thoại.
