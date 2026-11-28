# LAN Chat và Chia sẻ File

**LAN Chat** là ứng dụng nhắn tin và truyền tệp ngang hàng (P2P) trong mạng nội bộ IPv4. Các máy tự động tìm thấy nhau qua **UDP Broadcast**, trao đổi tin nhắn 1-1 / nhóm qua **TCP**, và mở kết nối **TCP riêng** cho từng lượt gửi tệp để cuộc trò chuyện không bị gián đoạn khi đang truyền file.

## Tính năng chính

- **Tự động phát hiện peer (`--bcast auto`)**: Mặc định tự động dò đúng địa chỉ broadcast của subnet đang kết nối (ví dụ `172.20.10.15` cho Hotspot `/28`, `192.168.1.255` cho Wi-Fi `/24`), tự cập nhật khi đổi mạng và tự lùi về `127.255.255.255` nếu máy chưa nối mạng.
- **Chạy đa kịch bản linh hoạt**: Hỗ trợ chạy nhiều máy trong cùng LAN/Hotspot, nhiều cửa sổ trên cùng một máy, hoặc kết hợp đồng thời cả hai mà không cần cấu hình broadcast thủ công.
- **Chat 1-1 và Chat nhóm**: Tạo nhóm, mở/rời nhóm, thêm thành viên đang online, đếm số tin chưa đọc, tự gộp lịch sử khi một peer khởi động lại trên cùng endpoint và đổi trạng thái `online` / `away`.
- **Truyền file trực tiếp không chặn chat**: Mỗi lượt gửi file chạy trên luồng và kết nối TCP riêng, hiển thị tiến độ theo phần trăm, tự động đánh số tên tệp khi trùng để tránh ghi đè bản cũ.
- **Hai chế độ giao diện**:
  - **Web GUI cục bộ** (`gui.py` + `ui.html`): Dùng hoàn toàn thư viện chuẩn Python (`http.server`, SSE `/api/events`), mở trực tiếp trên trình duyệt tại `127.0.0.1`.
  - **Console CLI** (`lanchat.py`): Giao diện dòng lệnh mượt mà với `prompt_toolkit`, giữ nguyên dòng đang gõ dở khi có tin mới hoặc tiến độ gửi file.

## Cấu trúc dự án

| Tệp / Thư mục | Vai trò |
|---|---|
| `peer.py` | Lõi xử lý P2P (`LanChat`), tự dò broadcast, UDP discovery, TCP chat 1-1, nhóm và truyền file |
| `protocol.py` | Định dạng bản tin JSON theo frame độ dài 4-byte và kiểm tra hợp lệ tên peer, nhóm, tên file |
| `gui.py` | HTTP/SSE bridge (`GuiBridge`, `GuiServer`) phục vụ giao diện web cục bộ |
| `ui.html` | Giao diện web (chat 1-1, chat nhóm, kéo thả gửi file, log hệ thống) |
| `lanchat.py` | Điểm vào chính cho CLI (`--gui` để mở giao diện web) |
| `test_lanchat.py` | Bộ kiểm thử đơn vị và kiểm thử tích hợp (`unittest`) |
| `giai_thich_he_thong.md` | Tài liệu giải thích chi tiết kiến trúc và luồng hoạt động |
| `bao_cao.tex` / `bao_cao.pdf` | Mã nguồn LaTeX và bản PDF báo cáo đồ án |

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
# Terminal 3 (nếu muốn thử tin chưa đọc / chat nhóm)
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
| `/group add <peer>` | Thêm peer đang online vào nhóm đang mở |
| `/group leave` | Rời hẳn nhóm đang mở |
| `<nội dung văn bản>` | Gửi một dòng tin nhắn tới peer hoặc nhóm đang mở |
| `/status <online\|away>` | Đổi trạng thái và phát thông báo qua UDP |
| `/send <đường dẫn>` | Gửi file qua kết nối TCP riêng (ví dụ `/send "C:\Du lieu\bai tap.pdf"`) |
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

## Khắc phục sự cố thường gặp (Troubleshooting)

1. **Hai máy cùng Wi-Fi nhưng không thấy nhau (hoặc Wireshark không bắt được UDP từ máy kia):**
   - **Wi-Fi trường học / công cộng bật Client Isolation hoặc chặn Broadcast**: Thử `ping <IP_máy_kia>` trên PowerShell; nếu `Request timed out`, Access Point đang cô lập thiết bị. Hãy chuyển cả 2 máy sang dùng **Mobile Hotspot** từ điện thoại hoặc dùng router Wi-Fi riêng.
   - **Windows Firewall chặn kết nối đến**: Nếu mạng đang ở profile `Public`, Windows Firewall có thể chặn Inbound UDP `9999` và TCP `5000+` tới `python.exe`. Hãy chuyển kết nối Wi-Fi sang **Private** hoặc bấm **Allow** / mở Inbound rule cho `python.exe` trên cả 2 máy.
   - **Linux Firewall (`ufw`) chặn kết nối đến**: Nếu bật `ufw`, mở cổng UDP `9999` và dải TCP đang dùng:
     ```bash
     sudo ufw allow 9999/udp
     sudo ufw allow 5000:5010/tcp
     ```
2. **Dùng nhầm `--bcast 127.255.255.255` khi muốn kết nối máy khác:**
   - `127.255.255.255` là địa chỉ **loopback**, gói tin chỉ đi vòng trong nội bộ 1 máy và không ra card Wi-Fi/Ethernet. Hãy bỏ cờ `--bcast` để dùng mặc định `auto` (vừa thấy các cửa sổ trên cùng máy, vừa thấy các máy khác trong mạng). Chỉ dùng `--bcast 127.255.255.255` khi muốn test kín hoàn toàn trên 1 máy.
3. **Lỗi mở cổng hoặc không nhận được tin trên cùng máy:**
   - Khi mở nhiều cửa sổ trên cùng 1 máy, mỗi cửa sổ **phải dùng `--port` TCP khác nhau** (ví dụ `5001`, `5002`) nhưng **phải dùng chung `--udp-port`** (mặc định `9999`).

## Kiểm thử và minh chứng

Chạy toàn bộ bộ kiểm thử tự động và kiểm tra mã băm file sau khi truyền:

~~~powershell
# Windows (PowerShell)
.\.venv\Scripts\python.exe -m unittest -v
Get-FileHash -Algorithm SHA256 -LiteralPath '.\duong-dan-file'
~~~

~~~bash
# Linux (bash)
./.venv/bin/python -m unittest -v
sha256sum ./duong-dan-file
~~~

- **Kiểm tra console không bị ghi đè dòng đang nhập**: Gõ dở một dòng ở máy Minh rồi gửi tin hoặc gửi file từ máy Quan; dòng đang gõ của Minh phải giữ nguyên để nhập tiếp.
- **Kiểm tra chat song song khi truyền file**: Gửi một tệp dung lượng đủ lớn và gửi tin nhắn trong lúc phần trăm tiến độ đang chạy, sau đó đối chiếu SHA-256 ở hai đầu.
- **Kiểm tra bằng Wireshark**:
  - Chọn đúng card `Wi-Fi` hoặc `Ethernet` đang kết nối và bắt gói trước khi mở chat.
  - Lọc UDP discovery: `udp.dstport == 9999` → kiểm tra gói `HELLO`, IP nguồn, IP broadcast và cổng TCP trong payload JSON.
  - Lọc TCP chat/file: `tcp.port == 5000` (hoặc `tcp.port == 5002` tùy `--port` máy nhận) → chọn stream có bắt tay `SYN`, `SYN-ACK`, `ACK`.
  - Lưu ảnh chụp cạnh báo cáo với tên `wireshark-udp.png` và `wireshark-tcp.png` trước khi biên dịch lại báo cáo.

## Tài liệu và Báo cáo

- [Giải thích cách hệ thống hoạt động](giai_thich_he_thong.md)
- [Báo cáo dự án (PDF)](bao_cao.pdf)
- [Mã nguồn báo cáo LaTeX](bao_cao.tex)

Biên dịch lại báo cáo trong thư mục dự án bằng `tectonic bao_cao.tex` hoặc `xelatex bao_cao.tex`.
