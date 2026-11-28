# LAN Chat và chia sẻ file

LAN Chat cho phép các máy trong cùng mạng LAN IPv4 nhắn tin riêng, trò chuyện nhóm và gửi tệp trực tiếp cho nhau. Mỗi máy tìm các máy khác bằng UDP broadcast và trao đổi tin nhắn qua TCP. Ứng dụng dùng kết nối TCP riêng cho từng lượt gửi tệp, nên bạn có thể tiếp tục nhắn tin trong lúc truyền.

## Cài đặt trên Windows

Cần Python 3.11 trở lên. Trong PowerShell, tải mã nguồn rồi cài thư viện cho giao diện dòng lệnh. Nếu đã có thư mục dự án, mở PowerShell tại đó và bắt đầu từ lệnh tạo môi trường ảo.

~~~powershell
git clone https://github.com/LongLeVuHuy/LAN_CHAT.git
cd LAN_CHAT
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

## Mở giao diện nhắn tin (GUI)

Chạy `gui.py` để mở trình duyệt và nhập tên hiển thị, hoặc truyền tên ngay khi khởi động. Mỗi máy mở giao diện tại địa chỉ `127.0.0.1` và cổng HTTP do ứng dụng in ra trong terminal.

~~~powershell
# Nhập tên trên giao diện
.\.venv\Scripts\python.exe gui.py
# Tự động vào app với tên Quan
.\.venv\Scripts\python.exe gui.py --name Quan
# Hoặc chạy từ entry point chính:
.\.venv\Scripts\python.exe lanchat.py --name Quan --gui
~~~

Thử nhiều người dùng trên cùng một máy, hoặc kết hợp vừa nhiều cửa sổ trên cùng một máy vừa nhiều máy khác nhau trong cùng mạng LAN/Hotspot (mặc định `--bcast auto` tự dò địa chỉ broadcast của mạng đang dùng; nếu chưa nối mạng sẽ tự chuyển về `127.255.255.255`):

~~~powershell
.\.venv\Scripts\python.exe gui.py --name Quan --port 5001 --downloads downloads-quan
.\.venv\Scripts\python.exe gui.py --name Minh --port 5002 --downloads downloads-minh
.\.venv\Scripts\python.exe gui.py --name Huy  --port 5003 --downloads downloads-huy
~~~

## Chạy bằng Console (CLI) trên hai máy cùng LAN

Sao chép thư mục dự án sang hai máy, cài đặt trên cả hai rồi chạy mỗi lệnh trên máy tương ứng. Mặc định cả hai dùng UDP 9999, TCP 5000 và `--bcast auto` để tự dò đúng broadcast của subnet (ví dụ `172.20.10.15` cho Hotspot iPhone `/28` hoặc `192.168.1.255` cho Wi-Fi `/24`).

~~~powershell
# Máy thứ nhất
.\.venv\Scripts\python.exe lanchat.py --name Quan
# Máy thứ hai
.\.venv\Scripts\python.exe lanchat.py --name Minh
~~~

Nếu muốn chỉ định thủ công (hoặc chỉ test nội bộ trên 1 máy mà không phát ra mạng ngoài), dùng `--bcast <IP>`: ví dụ `--bcast 192.168.1.255` cho LAN `192.168.1.0/24` hoặc `--bcast 127.255.255.255` cho loopback. Nếu firewall chặn lưu lượng đến, cho phép Python trên mạng Private hoặc cấu hình cho phép UDP 9999 và TCP cổng đã chọn. Wi-Fi công cộng/trường học có thể bật Client Isolation cô lập các máy — khi đó hãy dùng Mobile Hotspot hoặc router riêng.

## Thử trên một máy

Mở hai terminal cùng thư mục. Mỗi phiên cần cổng TCP riêng và chung cổng UDP. Khi cùng chạy trên một mạng LAN/Hotspot, các cửa sổ trên cùng máy và các máy khác trong mạng sẽ tự thấy nhau mà không cần thêm `--bcast`:

~~~powershell
# Terminal 1
.\.venv\Scripts\python.exe lanchat.py --name Quan --port 5001 --downloads downloads-quan
# Terminal 2
.\.venv\Scripts\python.exe lanchat.py --name Minh --port 5002 --downloads downloads-minh
# Terminal 3 nếu muốn thử tin chưa đọc
.\.venv\Scripts\python.exe lanchat.py --name Huy --port 5003 --downloads downloads-huy
~~~

| Lệnh | Tác dụng |
|---|---|
| `/list` | Xem peer, trạng thái và số tin chưa đọc |
| `/chat` Minh hoặc `/chat` 1 | Chọn peer theo tên hoặc theo danh sách vừa in |
| `/groups` | Xem danh sách nhóm và số tin chưa đọc |
| `/group create` "Nhóm 1" Minh Huy | Tạo nhóm chat mới với các peer online |
| `/group open` "Nhóm 1" hoặc 1 | Mở nhóm theo tên hoặc số thứ tự |
| `/group add` Huy | Thêm peer online vào nhóm đang mở |
| `/group leave` | Rời hẳn nhóm đang mở |
| Một dòng văn bản | Gửi tin cho peer hoặc nhóm đang mở |
| `/status` away hoặc `/status` online | Đổi trạng thái và thông báo qua UDP |
| `/send` "C:\Du lieu\bai tap.pdf" | Gửi file qua kết nối riêng |
| `/leave` | Đóng khung chat đang chọn |
| `/help` | Xem cú pháp |
| `/quit` | Thoát |

Sau khi thiết lập một cuộc chat, đầu bên kia có thể chọn lại người gọi bằng `/chat` để mở tin chưa đọc và trả lời. File nhận mặc định vào downloads/ tính từ thư mục làm việc. Tệp trùng tên được đánh số để giữ cả hai bản.

## Kiểm thử và minh chứng

~~~powershell
.\.venv\Scripts\python.exe -m unittest -v
Get-FileHash -Algorithm SHA256 -LiteralPath '.\duong-dan-file'
~~~

- Để thử console, gõ dở một dòng ở máy Minh. Từ Quan, gửi một tin. Dòng của Minh phải còn nguyên và có thể gõ tiếp. Thử tương tự khi có thông báo tiến độ.
- Để thử chat đồng thời khi truyền file, truyền một file đủ lớn và gửi tin khi tiến độ đang chạy. Sau đó đối chiếu SHA-256 hai bản.
- Với Wireshark, chọn giao diện Wi-Fi/Ethernet đang dùng và bắt trước khi mở chat. Dùng bộ lọc hiển thị **udp.dstport == 9999**, xem một gói HELLO và đối chiếu IP nguồn, IP broadcast, cổng TCP trong JSON. Để bắt TCP, dùng **tcp.port == 5002** nếu máy nhận nghe cổng 5002, rồi chọn stream có SYN, SYN-ACK và ACK. Nếu cả hai máy dùng cổng mặc định, thay 5002 bằng 5000.
- Lưu ảnh thật cạnh báo cáo với tên **wireshark-udp.png** và **wireshark-tcp.png**. Báo cáo sẽ tự đưa ảnh vào lần biên dịch tiếp theo. Dùng hai máy thật cho demo 10 phút theo yêu cầu đề.

## Tài liệu

- [Giải thích cách hệ thống hoạt động](giai_thich_he_thong.md)
- [Báo cáo dự án (PDF)](bao_cao.pdf)
- [Mã nguồn báo cáo LaTeX](bao_cao.tex)

Biên dịch trong thư mục này bằng **tectonic bao_cao.tex** hoặc **xelatex bao_cao.tex**. Điền tên nhóm, MSSV, giảng viên và ngày nộp trong tệp LaTeX.
