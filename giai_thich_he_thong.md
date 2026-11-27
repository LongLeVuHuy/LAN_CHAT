# Cách LAN Chat hoạt động từ lúc mở app đến khi nhận file

Hãy hình dung bạn mở app với tên Quan, còn máy bên cạnh mở với tên Minh. Ban đầu hai chương trình chưa có địa chỉ của nhau. Sau vài giây, Quan thấy Minh trong danh sách, chọn Minh rồi nhắn tin. Tài liệu này lần theo hành trình đó và chỉ ra chỗ xử lý trong mã nguồn.

## 1. Mỗi máy mở những socket nào?

Mở `lanchat.py`. Hàm `main()` tạo một LanChat và gọi `start()` trong `peer.py`. Tại đây ứng dụng chuẩn bị hai socket:

| Socket | Lúc mở app | Khi dùng |
|---|---|---|
| UDP discovery | Bind cổng chung 9999, bật quyền gửi broadcast | Gửi và nhận thông báo hiện diện |
| TCP listener | Bind cổng của phiên, ví dụ 5002 của Minh, rồi `listen()` | Chờ kết nối mới và tạo socket TCP riêng qua `accept()` |

Một địa chỉ IP xác định máy hoặc giao diện mạng. Cổng giúp hệ điều hành đưa dữ liệu đến chương trình cần nhận. Khi bind tới địa chỉ IPv4 trống, ứng dụng lắng nghe trên các giao diện local. Lúc hai người chat, socket được `accept()` mới là socket chuyển dữ liệu. Listener tiếp tục chờ những kết nối khác.

Hai máy khác nhau có thể cùng nghe TCP 5000 vì chúng có IP khác nhau. Nếu chạy hai app trên một máy, hãy chọn hai cổng TCP khác nhau. UDP là cổng đã thống nhất để phát hiện peer. Ứng dụng cấu hình socket UDP để các phiên thử trên cùng máy có thể cùng nghe cổng đó.

## 2. Chưa biết IP của nhau, làm sao HELLO đến được?

Giả sử Quan có IP 192.168.1.10, Minh có 192.168.1.12, cùng mạng 192.168.1.0/24. Với mạng này, địa chỉ broadcast theo subnet là 192.168.1.255. Mặc định app nhắm 255.255.255.255, địa chỉ broadcast giới hạn trong mạng cục bộ. Bạn có thể chỉ định địa chỉ subnet bằng tùy chọn `--bcast`.

~~~text
Quan 192.168.1.10 ─ UDP HELLO tới 192.168.1.255:9999 ──▶ LAN
                                                           ├─ Minh:9999
                                                           └─ Huy:9999

Minh `recvfrom()`  →  IP nguồn 192.168.1.10
Payload JSON     →  tên Quan, cổng TCP 5001, trạng thái online
~~~

Luồng `_broadcast_presence()` dùng `sendto()` để gửi một datagram mỗi 3 giây. Tại máy Minh, hệ điều hành thấy UDP có cổng đích 9999 và đưa datagram đến socket đang nghe. Hàm `recvfrom()` cung cấp dữ liệu và địa chỉ nguồn. Địa chỉ TCP của Quan được ghép từ **IP nguồn của datagram** và **cổng TCP trong JSON**. Cổng nguồn UDP thuộc socket discovery.

Mỗi phiên có UUID để tự bỏ qua gói mình phát và phân biệt các người dùng cùng tên. Khi `_receive_presence()` nhận được một HELLO hợp lệ, nó cập nhật _peers[UUID] và lưu thời điểm bằng `time.monotonic()`. Nếu mới thấy UUID đó, Minh được báo Quan vừa xuất hiện. Sau 10 giây không nghe thêm, `_expire_peers()` loại Quan khỏi danh sách. Mốc này tính từ gói nhận cuối cùng. Đổi sang away cập nhật trạng thái và kích hoạt công bố sớm, peer vẫn có thể nhận chat.

**Tự thử.** Ở Minh, chạy `/list`. Ở Quan, nhập `/status away`. Quan sát Minh thấy trạng thái mới. Sau đó tắt Quan và đếm khoảng 10 giây từ gói HELLO cuối đến thông báo offline.

## 3. Quan gõ `/chat Minh` thì chuyện gì xảy ra?

1. Trong `lanchat.py`, `handle_line()` phân biệt lệnh bắt đầu bằng dấu / và nội dung chat thường. Nó gọi `open_chat("Minh")`.
2. Trong `peer.py`, `_find_peer()` lấy thông tin Minh từ bảng discovery. Nếu đã có kết nối chat tới Minh thì dùng lại.
3. Nếu cần mở mới, Quan gọi `connect()`. Hệ điều hành hai bên trao đổi **SYN → SYN-ACK → ACK** để thiết lập TCP. Ở máy Minh, `_accept()` nhận socket của kết nối mới.
4. Sau đó, ứng dụng Quan gửi frame CHAT chứa UUID của Quan và UUID đích. Minh trả WELCOME. Đây là lời giới thiệu ở tầng ứng dụng, chạy sau bắt tay TCP.
5. Ứng dụng ghi socket vào _chats và duy trì luồng đọc. Cùng một kết nối TCP có thể chuyển dữ liệu theo hai hướng.

Ví dụ Quan gõ **Chào Minh!** rồi nhấn Enter. `send_message()` gửi một frame MSG. Bên Minh, `_read_chat()` đọc frame và so sánh UUID người gửi với `_active`. Nếu đang xem cuộc trò chuyện với Quan, Minh thấy tin ngay. Nếu đang chat với Huy, tin được lưu vào `_inbox` theo UUID của Quan và giao diện báo số chưa đọc. Khi Minh chọn `/chat Quan`, chương trình lấy các tin đã giữ, hiển thị chúng và xóa bộ đếm của Quan. Chuyển sang peer khác vẫn giữ các kết nối trước đó. Dùng `/leave` khi muốn đóng cuộc chat đang chọn.

## 4. Tại sao đọc TCP cần 4 byte rồi mới đọc nội dung?

TCP đưa cho chương trình một **dòng byte có thứ tự**. Hai lần `sendall()` liên tiếp có thể được nhìn thấy ở bên nhận dưới dạng nhiều đoạn ngắn, hoặc một đoạn lớn chứa cả hai nội dung. Để tìm ranh giới từng tin, xem `send_frame()` và `recv_frame()` trong `protocol.py`.

~~~text
[4 byte ghi N][N byte JSON UTF-8][4 byte ghi M][M byte JSON UTF-8]
  độ dài frame     payload 1       độ dài frame     payload 2
~~~

1. Bên gửi chuyển object sang JSON, mã hóa UTF-8, đếm số byte N và đặt N vào 4 byte big-endian theo thứ tự byte mạng.
2. Bên nhận dùng `recv_exact()` để lặp đến khi có đủ 4 byte prefix, kiểm tra N, rồi lặp tiếp đến khi đủ N byte.
3. Nó giải mã payload thành một object và xử lý trường type. Lần đọc sau bắt đầu ở prefix tiếp theo.

Chữ **á** ở dạng Unicode thông dụng chiếm 2 byte trong UTF-8. Độ dài ghi trong header là số byte của toàn bộ JSON sau mã hóa, gồm cả tên trường và dấu cú pháp. Nếu mới nhận 19 trong 30 byte, vòng lặp còn phải chờ 11 byte. Nếu `recv()` trả về dữ liệu rỗng giữa frame, kết nối đã kết thúc trước khi frame hoàn chỉnh.

## 5. File đi qua đâu và vì sao chat vẫn chạy?

Lệnh `/send` giao công việc cho một luồng gửi file. Luồng này mở **socket TCP riêng** tới cùng cổng nghe của máy đích. TCP listener của Minh trả hai socket khác nhau cho hai kết nối. Một socket phục vụ chat, socket kia phục vụ file.

~~~text
Quan ── TCP chat: [MSG] [MSG] [MSG] ─────────────────────▶ Minh
Quan ── TCP file: [FILE metadata][byte 1 … byte S] ───────▶ Minh
Quan ◀─ TCP file: [SAVED] ──────────────────────────────── Minh
~~~

Frame FILE báo tên file và kích thước S. Sau frame đó, bên gửi chuyển đúng S byte thô, từng khối tối đa 64 KiB. Bên Minh ghi vào file tạm trong `downloads/`, dùng số byte đã xử lý để tính tiến độ và đổi tên file tạm sau khi nhận đủ. Nếu đã có tài liệu trùng tên, Minh giữ bản cũ và thêm (1), (2),… cho file mới. Sau khi lưu thành công, Minh gửi SAVED để bên Quan hiển thị 100%.

Nếu đường truyền ngắt giữa chừng, `recv()` có thể trả dữ liệu rỗng hoặc báo lỗi. Hàm `_receive_file()` đi qua khối finally và dọn file tạm. Timeout truyền là 15 giây cho một thao tác socket. Minh vẫn có thể nhận tin qua socket chat kể cả khi luồng file đang chờ. Nếu đặt nguyên file và MSG kế tiếp trên một socket, bên nhận sẽ phải đọc xong S byte để đến được header MSG.

## 6. Các luồng phối hợp như thế nào?

Luồng chính chạy prompt và xử lý lệnh. Luồng phát UDP chờ bộ đếm thời gian. Luồng nhận UDP chờ datagram, định kỳ kiểm tra peer hết hạn. Acceptor chờ kết nối và chuyển socket mới cho worker. Các worker đọc chat hoặc file. Luồng gửi file đọc file và đợi xác nhận.

`_lock` bảo vệ phần trạng thái mà nhiều luồng có thể đụng cùng lúc. Chẳng hạn, `_read_chat()` kiểm tra peer hiện tại và thêm tin vào hộp chưa đọc trong cùng một đoạn giữ khóa. `open_chat()` dùng cùng khóa để chuyển người đang xem và lấy tin chưa đọc. Nếu luồng UDP giữ khóa trong lúc chờ gói, luồng chính có thể bị kẹt khi gọi `/list`. Do đó mã chỉ giữ khóa quanh thao tác với dữ liệu dùng chung.

Khi các luồng cần thông báo, `_say()` dùng khóa xuất. Trong lúc bạn đang gõ, `patch_stdout()` của prompt_toolkit đưa thông báo ra phía trên rồi vẽ lại dòng nhập. Nội dung bạn đã gõ nằm trong vùng nhập của prompt, nên vẫn tiếp tục chỉnh sửa được.

## 7. Cách đọc mã và kiểm tra hiểu bài

1. Mở [`lanchat.py`](lanchat.py), đọc `main()` và `handle_line()` để thấy các điểm vào.
2. Mở [`peer.py`](peer.py), lần theo `start()` → `_broadcast_presence()` → `_receive_presence()` → `_expire_peers()`.
3. Đọc `open_chat()` ở phía mở và `_handle_connection()` ở phía nhận. Sau đó xem `send_message()` và `_read_chat()`, chú ý cách `_active` và `_inbox` phối hợp.
4. Mở [`protocol.py`](protocol.py), đọc `send_frame()`, `recv_frame()`, `recv_exact()`. Tự vẽ dòng byte của hai bản tin đứng liền nhau.
5. Đọc `_send_file()`, `_receive_file()` và [bài kiểm thử](test_lanchat.py) để xem cách dựng một kết nối file đang chờ, rồi kiểm tra chat vẫn hoạt động.

Ba câu để tự kiểm tra:

- Nếu nhận HELLO từ 192.168.1.10:9999 và JSON ghi port 5001, bạn sẽ gọi TCP connect đến đâu? **192.168.1.10:5001.**
- Nếu đã đọc prefix và thấy N là 40 nhưng `recv()` mới trả về 13 byte, đọc thêm bao nhiêu byte? **27 byte.**
- Nếu Minh đang chat với Huy mà Quan gửi tin, tin nằm ở đâu? **Trong hộp chưa đọc theo UUID của Quan tại máy Minh. Chọn `/chat Quan` để mở.**
