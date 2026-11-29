# LAN Chat và Chia sẻ File

**LAN Chat** là ứng dụng nhắn tin và gửi tệp ngang hàng (Peer-to-Peer) trong mạng nội bộ IPv4 bằng Python 3.11+.

- **Không cần máy chủ trung tâm**: Các máy tự tìm thấy nhau qua **UDP Broadcast**, nhắn tin 1-1 / chat nhóm và đồng bộ lịch sử qua **TCP**.
- **Không dùng cơ sở dữ liệu (RAM-only)**: Lịch sử chat, danh sách bạn và nhóm nằm hoàn toàn trong RAM khi còn ít nhất một người đang mở ứng dụng. Nếu bạn bấm **Tắt chat** để thoát ứng dụng rồi mở lại, lịch sử sẽ tự động khôi phục từ máy người chat cùng nếu họ chưa tắt.
- **Lưu tệp về máy**: Mỗi lượt gửi tệp mở một kết nối TCP riêng để không làm gián đoạn luồng chat và lưu tệp trực tiếp vào thư mục `downloads/` của người nhận.
- **Hai giao diện**: Giao diện web hiện đại (`gui.py`) và giao diện dòng lệnh (`lanchat.py`).

---

## Mục lục

1. [Chuẩn bị trước khi chạy (Cho tất cả thành viên)](#1-chuẩn-bị-trước-khi-chạy-cho-tất-cả-thành-viên)
2. [Hướng dẫn sử dụng Web GUI (Khuyên dùng)](#2-hướng-dẫn-sử-dụng-web-gui-khuyên-dùng)
3. [Ba kịch bản chạy thử cho nhóm](#3-ba-kịch-bản-chạy-thử-cho-nhóm)
4. [Hướng dẫn sử dụng Console CLI](#4-hướng-dẫn-sử-dụng-console-cli)
5. [Xử lý lỗi thường gặp](#5-xử-lý-lỗi-thường-gặp)
6. [Cấu trúc mã nguồn & Tài liệu chi tiết](#6-cấu-trúc-mã-nguồn--tài-liệu-chi-tiết)

---

## 1. Chuẩn bị trước khi chạy (Cho tất cả thành viên)

### Bước 1.1: Tải mã nguồn và cài môi trường Python

Yêu cầu: **Python 3.11 trở lên** và **Git**.

**Trên Windows (PowerShell):**

```powershell
git clone https://github.com/LongLeVuHuy/LAN_CHAT.git
cd LAN_CHAT
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**Trên Linux / macOS (Terminal):**

```bash
git clone https://github.com/LongLeVuHuy/LAN_CHAT.git
cd LAN_CHAT
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
```

> *(Nếu Ubuntu/Debian báo thiếu module `venv`, chạy trước `sudo apt update && sudo apt install -y python3-venv`. Nếu chỉ dùng giao diện web `gui.py`, Python thuần chuẩn 3.11+ đã đủ chạy mà không cần thư viện ngoài.)*

Khi nhóm có cập nhật mới trên GitHub, mở terminal trong thư mục `LAN_CHAT` và chạy:

```bash
git pull origin main
```

### Bước 1.2: Kết nối chung mạng LAN / Wi-Fi / Hotspot

- **Tất cả các máy trong nhóm phải kết nối vào cùng một mạng** (cùng Wi-Fi gia đình/văn phòng, cùng bộ phát LAN, hoặc tất cả bắt chung **Mobile Hotspot** phát từ một điện thoại).
- **Tránh Wi-Fi trường học / quán cà phê / khách sạn**, vì nhiều nơi bật chế độ cô lập thiết bị (**AP / Client Isolation**) khiến hai máy cùng Wi-Fi vẫn bị chặn không nhìn thấy nhau.
- Kiểm tra nhanh hai máy có thông mạng với nhau không:
  - Xem IP máy mình: gõ `ipconfig` (Windows) hoặc `ip a` (Linux/macOS).
  - Thử `ping <IP-máy-bạn>` (ví dụ `ping 192.168.1.15`). Nếu thấy phản hồi (`Reply from ...`), mạng đã thông.

### Bước 1.3: Mở Firewall (Rất quan trọng khi chạy khác máy)

Khi chạy lần đầu trên **Windows**, nếu cửa sổ **Windows Defender Firewall** hiện lên hỏi quyền cho `python.exe`:
- Tích chọn cả **Private networks** (và Public nếu đang đặt nhầm profile mạng) → bấm **Allow access**.
- Nên đặt mạng Wi-Fi/Hotspot đang dùng sang chế độ **Private network** trong Settings của Windows để không bị chặn gói UDP/TCP đến.

Nếu chạy trên **Linux có bật `ufw`**, mở cổng UDP `9999` và cổng TCP `5000` (hoặc dải cổng muốn dùng):

```bash
sudo ufw allow 9999/udp
sudo ufw allow 5000:5010/tcp
```

---

## 2. Hướng dẫn sử dụng Web GUI (Khuyên dùng)

### Bước 2.1: Khởi chạy giao diện web

Mỗi thành viên mở terminal ngay trong thư mục `LAN_CHAT` và chạy:

- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\python.exe gui.py
  ```
- **Linux / macOS:**
  ```bash
  ./.venv/bin/python gui.py
  ```

*(Hoặc điền sẵn tên từ dòng lệnh: `.\.venv\Scripts\python.exe gui.py --name Minh`.)*

Trình duyệt sẽ tự động mở một địa chỉ cục bộ dạng `http://127.0.0.1:<cổng-ngẫu-nhiên>`.

### Bước 2.2: Nhập thông tin kết nối trên trình duyệt

Ngay khi mở trang web, hộp thoại **Tham gia LAN Chat** hiện ra kèm **Lưu ý kết nối mạng LAN**:

| Ô nhập | Giá trị khuyên dùng | Giải thích cho thành viên nhóm |
|---|---|---|
| **Tên hiển thị** | Tên của bạn (ví dụ `An`, `Bình`) | Độ dài 1–40 ký tự. |
| **Cổng TCP** | `5000` (mỗi người 1 máy) | Dùng để nhận tin nhắn và file. **Hai máy khác nhau dùng chung `5000` bình thường.** Nếu mở nhiều cửa sổ trên **cùng 1 máy**, mỗi cửa sổ phải nhập cổng TCP khác nhau (`5001`, `5002`, ...). |
| **Cổng UDP Broadcast** | `9999` | **Bắt buộc giống nhau ở mọi máy/cửa sổ** thì mới tìm thấy nhau. |
| **Địa chỉ UDP Broadcast** | `auto` | Giao diện có nút chọn nhanh: `auto` (tự dò subnet Wi-Fi/Hotspot), IP subnet hiện tại (ví dụ `192.168.1.255`), hoặc `127.255.255.255` (chỉ test nội bộ trên 1 máy). |
| **Thư mục nhận file** | `downloads` | File bạn bè gửi sẽ tự lưu vào đây. |

Nhấn **Bắt đầu kết nối**. Sau 1–3 giây, tên của các thành viên cùng mạng sẽ tự xuất hiện ở cột **Mọi người**.

### Bước 2.3: Các thao tác chat, nhóm, gửi file & đổi cấu hình mạng

- **Chat 1-1**: Bấm vào tên một người ở cột **Mọi người** → nhập tin nhắn hoặc thả emoji và nhấn `Enter` để gửi. Nếu bên kia chưa mở khung chat với bạn, cột trái của họ sẽ hiện chấm số tin chưa đọc + thông báo góc trên phải.
- **Chat nhóm**:
  - Bấm **`+ Tạo nhóm`** → đặt tên nhóm và tích chọn các bạn đang online.
  - Bấm nút **Thành viên** trên thanh tiêu đề nhóm để xem ai đang `online`/`offline` theo thời gian thực, hoặc bấm **`+ Thêm`** để mời người mới / **thêm lại người đã rời nhóm** (hệ thống tự động đồng bộ lại toàn bộ lịch sử tin nhắn cũ của nhóm cho họ).
  - Bấm **Rời nhóm** nếu muốn rời hẳn khỏi phòng chat đó (ngừng nhận tin nhắn nhóm tiếp theo).
- **Gửi và nhận file**: Bấm biểu tượng ghim kẹp giấy hoặc **kéo-thả thẳng tệp vào khung chat**. Tiến độ hiển thị theo `%`. Người nhận chỉ cần bấm **`⬇ Tải xuống`** trên thẻ file hoặc mở trực tiếp thư mục `downloads/` (nếu trùng tên, hệ thống tự thêm `(1)`, `(2)`, ... để không ghi đè file cũ).
- **Đổi trạng thái & Nhật ký Socket**: Bấm vào nhãn `online` dưới tên của bạn để chuyển sang `away`, hoặc bấm biểu tượng terminal (`>_`) để xem log UDP/TCP trực tiếp.
- **Đổi cấu hình UDP / TCP trực tiếp**: Bấm biểu tượng bánh răng **`⚙`** ở góc trên bên trái để chỉnh lại cổng TCP, cổng UDP Broadcast hoặc địa chỉ Broadcast rồi bấm **Áp dụng & Kết nối lại** mà không cần tắt terminal (nếu nhập cổng đang bị chiếm, app tự giữ lại kết nối cũ an toàn).

### Bước 2.4: Tắt chat (Thoát ứng dụng) và Khôi phục lịch sử khi mở lại

- Ở cuối cột bên trái có nút **`⏻ Tắt chat (Thoát ứng dụng)`**.
- Khi bấm nút này: **toàn bộ tiến trình ứng dụng sẽ tắt hẳn**, giải phóng hết cổng UDP/TCP và kết thúc chương trình (`gui.py` tự dừng).
- **Điều gì xảy ra với lịch sử chat?**
  - **Nếu người chat cùng bạn (hoặc các thành viên nhóm) VẪN ĐANG MỞ ứng dụng**: Khi bạn chạy lại `gui.py` từ cùng máy (cùng IP), hệ thống tự động nhận diện lại bạn và đẩy toàn bộ lịch sử chat 1-1 (cùng các nhóm bạn chưa rời) từ RAM của người kia về cho bạn.
  - **Nếu TẤT CẢ mọi người cùng tắt ứng dụng**: Vì hệ thống không dùng cơ sở dữ liệu, mọi lịch sử chat trong RAM sẽ mất hết; riêng các tệp đã gửi/nhận vẫn còn nguyên trong thư mục `downloads/`.

---

## 3. Ba kịch bản chạy thử cho nhóm

### Kịch bản A: Nhiều máy thật trong cùng Wi-Fi / Hotspot (Khuyên dùng khi thuyết trình)

Mỗi thành viên chạy đúng lệnh giống nhau trên máy của mình (chỉ khác `--name`):

```powershell
# Máy 1 (Windows)
.\.venv\Scripts\python.exe gui.py --name Quan

# Máy 2 (Windows)
.\.venv\Scripts\python.exe gui.py --name Huy
```

```bash
# Máy 3 (Linux / macOS)
./.venv/bin/python gui.py --name Minh
```

*(Mặc định mọi máy tự dùng TCP `5000`, UDP `9999`, `--bcast auto`.)*

### Kịch bản B: Test nhiều cửa sổ trên CÙNG 1 MÁY (Không cần máy thứ hai)

Mở 2–3 cửa sổ terminal khác nhau trên cùng máy tính. **Mỗi cửa sổ phải khác `--port` TCP và `--downloads`, nhưng dùng chung `--udp-port 9999` và `--bcast 127.255.255.255`:**

```powershell
# Cửa sổ 1
.\.venv\Scripts\python.exe gui.py --name An --port 5001 --bcast 127.255.255.255 --downloads downloads-an

# Cửa sổ 2
.\.venv\Scripts\python.exe gui.py --name Binh --port 5002 --bcast 127.255.255.255 --downloads downloads-binh

# Cửa sổ 3
.\.venv\Scripts\python.exe gui.py --name Chi --port 5003 --bcast 127.255.255.255 --downloads downloads-chi
```

### Kịch bản C: Kết hợp nhiều cửa sổ trên 1 máy + nhiều máy khác nhau

Trên Máy 1 mở 2 cửa sổ dùng chung `--bcast auto` nhưng khác cổng TCP (`5001`, `5002`); Máy 2 dùng `--bcast auto` (cổng `5000` hoặc `5001`). Cả 3 người đều thấy nhau bình thường, và khi 1 người tắt mở lại vẫn khôi phục đúng lịch sử của cửa sổ đó mà không làm lẫn sang cửa sổ đang mở song song.

---

## 4. Hướng dẫn sử dụng Console CLI

Nếu thích dùng giao diện dòng lệnh (`prompt_toolkit`), chạy:

```powershell
# Windows
.\.venv\Scripts\python.exe lanchat.py --name Quan
```

```bash
# Linux / macOS
./.venv/bin/python lanchat.py --name Minh
```

*(Có thể thêm `--gui` vào `lanchat.py --name Quan --gui` để mở Web GUI.)*

**Các lệnh chính trong Console CLI:**

| Lệnh | Tác dụng |
|---|---|
| `/list` | Xem danh sách peer đang online, trạng thái và số tin chưa đọc |
| `/chat <tên hoặc số>` | Mở cuộc trò chuyện 1-1 (ví dụ `/chat Minh` hoặc `/chat 1`) |
| `/groups` | Xem danh sách nhóm và số tin chưa đọc |
| `/group create <tên> <peer1> [...]` | Tạo nhóm mới (ví dụ `/group create "Nhom Do An" Minh Huy`) |
| `/group open <tên hoặc số>` | Mở hoặc chuyển sang nhóm chat |
| `/group add <peer>` | Thêm người mới hoặc thêm lại người cũ vào nhóm đang mở |
| `/group leave` | Rời hẳn nhóm đang mở |
| `<nội dung tin nhắn>` | Gửi tin nhắn tới người hoặc nhóm đang mở |
| `/send <đường dẫn file>` | Gửi tệp qua kết nối TCP riêng (ví dụ `/send ".\bao_cao.pdf"`) |
| `/status <online\|away>` | Đổi trạng thái hiển thị |
| `/help` | Xem lại danh sách lệnh |
| `/quit` | Tắt ứng dụng (thoát tiến trình) |

**Các tham số dòng lệnh dùng chung:**

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `--name` | *(bắt buộc ở CLI; tùy chọn ở GUI)* | Tên hiển thị (1–40 ký tự) |
| `--port` | `5000` | Cổng TCP lắng nghe chat và nhận file |
| `--udp-port` | `9999` | Cổng UDP Broadcast tìm bạn chat |
| `--bcast` | `auto` | Địa chỉ UDP Broadcast (`auto`, `192.168.1.255`, `127.255.255.255`, ...) |
| `--downloads` | `downloads` | Thư mục lưu tệp nhận được |
| `--ui-port` | `0` | *(Chỉ ở `gui.py` / `--gui`)* Cổng HTTP web cục bộ (`0` = tự chọn) |
| `--no-open` | `False` | *(Chỉ ở `gui.py`)* Không tự mở trình duyệt lúc khởi động |

---

## 5. Xử lý lỗi thường gặp

1. **Hai máy cùng Wi-Fi nhưng không thấy nhau trong cột "Mọi người":**
   - Kiểm tra xem 2 máy có nhập **cùng Cổng UDP Broadcast** (mặc định `9999`) và **cùng mạng con** không (không dùng `127.255.255.255` khi chat khác máy).
   - Chạy `ping <IP-máy-kia>`. Nếu `Request timed out`, mạng Wi-Fi đó đang bật cô lập thiết bị → chuyển cả nhóm sang **Mobile Hotspot** hoặc Wi-Fi riêng.
   - Kiểm tra Windows Firewall / `ufw` đã cho phép `python.exe` nhận UDP `9999` và TCP `5000` chưa.
2. **Báo lỗi `Address already in use` / không mở được cổng TCP:**
   - Trên cùng 1 máy đang có cửa sổ khác (hoặc ứng dụng khác) dùng cổng TCP `5000`. Hãy đổi **Cổng TCP** sang `5001`, `5002`, ... (nhưng **giữ nguyên Cổng UDP `9999`**).
3. **Bấm Tắt chat rồi mở lại không thấy tin nhắn cũ:**
   - Chỉ khôi phục được nếu **người bạn đã chat cùng vẫn đang mở ứng dụng** trên cùng mạng LAN (vì lịch sử nằm trong RAM, không lưu file lịch sử chat). Nếu cả hai cùng tắt hết thì phiên mới bắt đầu trắng, còn file đã tải vẫn nằm trong `downloads/`.
4. **Đổi mạng Wi-Fi giữa chừng hoặc máy ảo VPN làm kẹt Broadcast:**
   - Bấm **`⚙`** trên Web GUI → chọn `auto` (hoặc chọn đúng địa chỉ broadcast của card Wi-Fi đang dùng) → bấm **Áp dụng & Kết nối lại**.

---

## 6. Cấu trúc mã nguồn & Tài liệu chi tiết

| Tệp / Thư mục | Vai trò |
|---|---|
| `peer.py` | Lõi P2P (`LanChat`): tự dò subnet, UDP discovery, khớp định danh theo IP, chat 1-1/nhóm, chia lô `HISTORY_SYNC`, truyền file TCP riêng |
| `protocol.py` | Đóng gói frame TCP 4 byte (`MAX_FRAME = 64 KiB`), mã hóa/giải mã gói `HELLO`, kiểm tra hợp lệ dữ liệu |
| `gui.py` | Máy chủ HTTP + SSE cục bộ (`127.0.0.1`), hỗ trợ đổi cấu hình mạng trực tiếp và tắt tiến trình qua nút **Tắt chat** |
| `ui.html` | Giao diện web cục bộ đáp ứng đa kích thước màn hình |
| `lanchat.py` | Giao diện dòng lệnh CLI (`prompt_toolkit`) |
| `giai_thich_he_thong.md` | Tài liệu giải thích chi tiết từng hàm, thuật toán và các câu hỏi mạng chuyên sâu (TCP port, UDP port, `127.255.255.255` vs `255.255.255.255`, ...) |
| `bao_cao.tex` / `bao_cao.pdf` | Báo cáo đồ án (LaTeX & PDF) |
| `graphify-out/` | Bản đồ tri thức cấu trúc mã nguồn (`graph.html`, `graph.json`, `GRAPH_REPORT.md`) |
