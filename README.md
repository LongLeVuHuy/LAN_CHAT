# LAN Chat và Chia sẻ File

**LAN Chat** là ứng dụng nhắn tin và truyền tệp ngang hàng (P2P) trong mạng nội bộ IPv4. Các máy tự động tìm thấy nhau qua **UDP Broadcast**, trao đổi tin nhắn 1-1 / nhóm và đồng bộ lịch sử qua **TCP**, đồng thời mở kết nối **TCP riêng** cho từng lượt gửi tệp để cuộc trò chuyện không bị gián đoạn khi đang truyền file. Toàn bộ trạng thái hội thoại nằm trong bộ nhớ RAM (không dùng cơ sở dữ liệu) và được giữ lại chừng nào còn ít nhất một thành viên đang hoạt động.

## Tính năng chính

- **Tự động phát hiện peer (`--bcast auto`)**: Mặc định tự động dò đúng địa chỉ broadcast của subnet đang kết nối (ví dụ `172.20.10.15` cho Hotspot `/28`, `192.168.1.255` cho Wi-Fi `/24`), tự cập nhật khi đổi mạng và tự lùi về `127.255.255.255` nếu máy chưa nối mạng.
- **Chạy đa kịch bản linh hoạt**: Hỗ trợ chạy nhiều máy trong cùng LAN/Hotspot, nhiều cửa sổ trên cùng một máy, hoặc kết hợp đồng thời cả hai mà không cần cấu hình broadcast thủ công.
- **Chat 1-1 & Khôi phục lịch sử thông minh theo IP (RAM-only)**:
  - Khi một peer tắt rồi mở lại từ cùng địa chỉ IP, hệ thống tự nhận diện theo thứ tự ưu tiên: trùng `(IP, port)` -> peer offline cùng IP và cùng tên -> peer offline duy nhất ở cùng IP (kể cả khi đổi cổng TCP hoặc đổi tên hiển thị), đồng thời không làm lẫn lịch sử khi mở nhiều cửa sổ song song trên cùng một máy.
  - Peer còn hoạt động sẽ gộp lịch sử và **đồng bộ ngược lại** toàn bộ lịch sử 1-1 (cũng như các nhóm chưa rời) qua nhiều frame `HISTORY_SYNC` chia lô dưới giới hạn `64 KiB`.
- **Chat nhóm linh hoạt (rời nhóm, thêm lại & xem tin nhắn cũ)**:
  - Tạo nhóm, mở/rời nhóm, **thêm lại người đã rời nhóm**, đếm số tin chưa đọc.
  - Khi thêm thành viên mới hoặc thêm lại người cũ vào nhóm, hệ thống tự động đồng bộ lại toàn bộ lịch sử tin nhắn trước đó của nhóm theo đúng thứ tự thời gian và thông báo tới các thành viên hiện tại.
- **Truyền file trực tiếp và lưu về máy**:
  - Mỗi lượt gửi file chạy trên luồng và kết nối TCP riêng, không chặn chat 1-1 hay chat nhóm, hiển thị tiến độ theo phần trăm.
  - File nhận được luôn được ghi an toàn qua tệp tạm `.part` rồi lưu vào thư mục `downloads/` (hoặc `--downloads`), tự động đánh số `(1)`, `(2)`, ... khi trùng tên để giữ nguyên tệp cũ.
- **Hai chế độ giao diện**:
  - **Web GUI cục bộ** (`gui.py` + `ui.html`): Dùng hoàn toàn thư viện chuẩn Python (`http.server`, SSE `/api/events`), hỗ trợ giao diện Sáng/Tối, kéo-thả gửi file, quản lý thành viên nhóm trực tiếp, nhật ký Socket và bố cục responsive cho cả màn hình hẹp / di động.
  - **Console CLI** (`lanchat.py`): Giao diện dòng lệnh với `prompt_toolkit`, giữ nguyên dòng đang gõ dở khi có tin mới hoặc tiến độ gửi file.

## Cấu trúc dự án

| Tệp / Thư mục | Vai trò |
|---|---|
| `peer.py` | Lõi xử lý P2P (`LanChat`), tự dò broadcast, UDP discovery, khớp IP thông minh, TCP chat 1-1/nhóm, đồng bộ `HISTORY_SYNC` và truyền file |
| `protocol.py` | Định dạng bản tin JSON theo frame độ dài 4-byte (`MAX_FRAME = 64 KiB`, `CHUNK_SIZE = 64 KiB`) và kiểm tra hợp lệ ID, tên peer, nhóm |
| `gui.py` | HTTP/SSE bridge (`GuiBridge`, `GuiServer`) phục vụ giao diện web cục bộ trên `127.0.0.1` |
| `ui.html` | Giao diện web một tệp (chat 1-1, chat nhóm, kéo-thả gửi file, modal thành viên, nhật ký socket, responsive) |
| `lanchat.py` | Điểm vào chính cho Console CLI (`--gui` để mở giao diện web) |
| `requirements.txt` | Khai báo phụ thuộc tối thiểu (`prompt_toolkit` cho CLI) |
| `giai_thich_he_thong.md` | Tài liệu giải thích chi tiết kiến trúc, giao thức và luồng hoạt động |
| `bao_cao.tex` / `bao_cao.pdf` | Mã nguồn LaTeX và bản PDF báo cáo đồ án |
| `LAN_Chat_Socket_Project.docx.pdf` | Tài liệu mô tả yêu cầu đồ án gốc |

## Cài đặt (Windows & Linux)

Yêu cầu **Python 3.11 trở lên**.

**Trên Windows (PowerShell):**

~~~powershell
git clone https://github.com/LongLeVuHuy/LAN_CHAT.git
cd LAN_CHAT
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

**Trên Linux (bash):**

~~~bash
git clone https://github.com/LongLeVuHuy/LAN_CHAT.git
cd LAN_CHAT
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
~~~

*(Nếu Ubuntu/Debian báo thiếu `venv`, cài trước bằng `sudo apt update && sudo apt install -y python3-venv`.)*

Nếu đã clone từ trước, kéo bản cập nhật mới nhất bằng:

~~~bash
git pull origin main
~~~

## Hướng dẫn sử dụng

### 1. Giao diện Web (GUI)

Khởi chạy `gui.py` để mở trình duyệt và nhập thông tin trực tiếp trên modal, hoặc truyền tham số ngay trên dòng lệnh:

~~~powershell
# Windows (PowerShell)
.\.venv\Scripts\python.exe gui.py
.\.venv\Scripts\python.exe gui.py --name Quan
.\.venv\Scripts\python.exe lanchat.py --name Quan --gui
~~~

~~~bash
# Linux (bash) - riêng gui.py có thể chạy thẳng bằng python3 nếu không cần .venv
./.venv/bin/python gui.py
./.venv/bin/python gui.py --name Minh
./.venv/bin/python lanchat.py --name Minh --gui
~~~

**Kết hợp nhiều cửa sổ trên cùng máy và nhiều máy trong cùng mạng LAN/Hotspot** (không cần thêm `--bcast` vì mặc định là `auto`):

~~~powershell
# Trên Máy 1 (Windows) - Cửa sổ 1
.\.venv\Scripts\python.exe gui.py --name Long --port 5001 --downloads downloads-long

# Trên Máy 1 (Windows) - Cửa sổ 2 (cùng máy nên cần khác --port)
.\.venv\Scripts\python.exe gui.py --name Huy --port 5002 --downloads downloads-huy
~~~

~~~bash
# Trên Máy 2 (Linux) - khác IP nên có thể dùng lại --port 5000 hoặc 5001
./.venv/bin/python gui.py --name Minh --port 5001 --downloads downloads-minh
~~~

### 2. Giao diện Console (CLI)

**Chạy trên 2 máy cùng mạng LAN/Hotspot:**

~~~powershell
# Máy Windows
.\.venv\Scripts\python.exe lanchat.py --name Quan
~~~

~~~bash
# Máy Linux
./.venv/bin/python lanchat.py --name Minh
~~~

**Chạy nhiều cửa sổ trên cùng 1 máy** (mỗi cửa sổ dùng `--port` TCP khác nhau và chung `--udp-port`; trên Linux thay `.\.venv\Scripts\python.exe` bằng `./.venv/bin/python`):

~~~powershell
# Terminal 1
.\.venv\Scripts\python.exe lanchat.py --name Quan --port 5001 --downloads downloads-quan
# Terminal 2
.\.venv\Scripts\python.exe lanchat.py --name Minh --port 5002 --downloads downloads-minh
# Terminal 3 (thử tin chưa đọc / chat nhóm / thêm lại thành viên)
.\.venv\Scripts\python.exe lanchat.py --name Huy --port 5003 --downloads downloads-huy
~~~

**Các lệnh trong Console CLI:**

| Lệnh | Tác dụng |
|---|---|
| `/list` | Xem danh sách peer online, trạng thái và số tin chưa đọc |
| `/chat <tên hoặc số>` | Mở hoặc chuyển cuộc chat 1-1 (ví dụ `/chat Minh` hoặc `/chat 1`) |
| `/groups` | Xem danh sách nhóm và số tin chưa đọc |
| `/group create <tên> <peer1> [...]` | Tạo nhóm chat mới với các peer online (ví dụ `/group create "Nhóm 1" Minh Huy`) |
| `/group open <tên hoặc số>` | Mở hoặc chuyển sang nhóm chat |
| `/group add <peer>` | Thêm (hoặc thêm lại) peer đang online vào nhóm đang mở và đồng bộ lịch sử nhóm |
| `/group leave` | Rời hẳn nhóm đang mở |
| `<nội dung văn bản>` | Gửi một dòng tin nhắn tới peer hoặc nhóm đang mở |
| `/status <online\|away>` | Đổi trạng thái và phát thông báo qua UDP |
| `/send <đường dẫn>` | Gửi file qua kết nối TCP riêng (ví dụ `/send ".\tai-lieu.pdf"`) |
| `/leave` | Đóng khung chat hiện tại |
| `/help` | Xem hướng dẫn lệnh |
| `/quit` | Thoát ứng dụng |

File nhận được mặc định lưu vào thư mục `downloads/` (hoặc thư mục truyền qua `--downloads`). Nếu tên file bị trùng, hệ thống tự thêm hậu tố `(1)`, `(2)`, ... để giữ nguyên file cũ.

### 3. Tham số dòng lệnh

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `--name` | *(bắt buộc ở CLI; tùy chọn ở GUI)* | Tên hiển thị (1–40 ký tự hiển thị được) |
| `--port` | `5000` | Cổng TCP lắng nghe kết nối chat và nhận file |
| `--udp-port` | `9999` | Cổng UDP dùng chung để tìm peer |
| `--bcast` | `auto` | Địa chỉ IPv4 broadcast, hoặc `auto` để tự dò theo card mạng đang dùng |
| `--downloads` | `downloads` | Thư mục lưu tệp nhận được |
| `--gui` | `False` | *(Chỉ ở `lanchat.py`)* Khởi chạy giao diện web thay vì console |
| `--ui-port` | `0` | Cổng HTTP cục bộ cho giao diện web (`0` = tự chọn cổng trống) |
| `--no-open` | `False` | *(Chỉ ở `gui.py`)* Không tự mở tab trình duyệt khi khởi động |

## Lưu ý kiến trúc (RAM-only & Đồng bộ lịch sử)

- Ứng dụng **không sử dụng cơ sở dữ liệu** hay lưu nhật ký tin nhắn ra ổ đĩa: toàn bộ lịch sử 1-1 và nhóm được giữ trong RAM (`LanChat._history`, tối đa `500` mục mỗi hội thoại).
- Miễn là **ít nhất một peer còn hoạt động**, lịch sử 1-1 (theo IP) và lịch sử nhóm vẫn được giữ lại và tự động đồng bộ cho peer khởi động lại hoặc thành viên mới/quay lại nhóm. Khi **tất cả** các peer cùng tắt, lịch sử chat trong RAM sẽ kết thúc theo phiên, trong khi các tệp đã truyền vẫn được lưu bền vững trong thư mục `downloads/`.

## Khắc phục sự cố thường gặp (Troubleshooting)

1. **Hai máy cùng Wi-Fi nhưng không thấy nhau (hoặc Wireshark không bắt được UDP từ máy kia):**
   - **Wi-Fi trường học / công cộng bật Client Isolation hoặc chặn Broadcast**: Thử `ping <IP_máy_kia>` trên terminal; nếu `Request timed out`, Access Point đang cô lập thiết bị. Hãy chuyển cả 2 máy sang dùng **Mobile Hotspot** từ điện thoại hoặc dùng router Wi-Fi riêng.
   - **Windows Firewall chặn kết nối đến**: Nếu mạng đang ở profile `Public`, Windows Firewall có thể chặn Inbound UDP `9999` và TCP `5000+` tới `python.exe`. Hãy chuyển kết nối Wi-Fi sang **Private** hoặc mở Inbound rule cho `python.exe` trên cả 2 máy.
   - **Linux Firewall (`ufw`) chặn kết nối đến**: Nếu bật `ufw`, mở cổng UDP `9999` và dải TCP đang dùng:
     ```bash
     sudo ufw allow 9999/udp
     sudo ufw allow 5000:5010/tcp
     ```
2. **Dùng nhầm `--bcast 127.255.255.255` khi muốn kết nối máy khác:**
   - `127.255.255.255` là địa chỉ **loopback**, gói tin chỉ đi vòng trong nội bộ 1 máy và không ra card Wi-Fi/Ethernet. Hãy bỏ cờ `--bcast` để dùng mặc định `auto`. Chỉ dùng `--bcast 127.255.255.255` khi muốn thử nghiệm kín hoàn toàn trên 1 máy.
3. **Lỗi mở cổng hoặc không nhận được tin trên cùng máy:**
   - Khi mở nhiều cửa sổ trên cùng 1 máy, mỗi cửa sổ **phải dùng `--port` TCP khác nhau** (ví dụ `5001`, `5002`) nhưng **phải dùng chung `--udp-port`** (mặc định `9999`).

## Tài liệu và Báo cáo

- [Giải thích cách hệ thống hoạt động](giai_thich_he_thong.md)
- [Báo cáo dự án (PDF)](bao_cao.pdf)
- [Mã nguồn báo cáo LaTeX](bao_cao.tex)

Biên dịch lại báo cáo trong thư mục dự án bằng `tectonic bao_cao.tex` hoặc `xelatex bao_cao.tex`.
