"""Command-line entry point for LAN Chat."""

import argparse
import ipaddress
import shlex

from prompt_toolkit import PromptSession
from prompt_toolkit.patch_stdout import patch_stdout

import protocol
from peer import AUTO_BROADCAST, LanChat, parse_broadcast_arg

HELP = """Lệnh trong LAN Chat
  /list                              Xem peer online và số tin chưa đọc
  /chat <tên hoặc số>                Mở hoặc chuyển cuộc chat 1-1
  /groups                            Xem danh sách nhóm và số tin chưa đọc
  /group create <tên> <peer1> [...]  Tạo nhóm chat mới với các peer online
  /group open <tên hoặc số>          Mở hoặc chuyển sang nhóm chat
  /group add <peer>                  Thêm peer online vào nhóm đang mở
  /group leave                       Rời hẳn nhóm đang mở
  /status <online|away>              Đổi trạng thái
  /send <đường dẫn>                  Gửi file đến peer hoặc nhóm đang chat
  /leave                             Đóng khung chat hiện tại
  /help                              Xem trợ giúp
  /quit                              Thoát
  Nội dung thường                    Gửi một dòng tin nhắn"""


def _handle_group_command(app, argument):
    if not argument:
        raise ValueError("Dùng /group create|open|add|leave. Gõ /help để xem cú pháp.")
    try:
        tokens = shlex.split(argument)
    except ValueError as exc:
        raise ValueError(f"Cú pháp /group chưa đúng: {exc}") from exc
    if not tokens:
        raise ValueError("Dùng /group create|open|add|leave.")
    sub = tokens[0].lower()
    if sub == "create" and len(tokens) >= 3:
        app.create_group(tokens[1], tokens[2:])
    elif sub == "open" and len(tokens) >= 2:
        app.open_group(" ".join(tokens[1:]))
    elif sub == "add" and len(tokens) >= 2:
        app.add_group_member(" ".join(tokens[1:]))
    elif sub == "leave" and len(tokens) == 1:
        app.leave_group()
    else:
        raise ValueError("Cú pháp /group chưa đúng. Gõ /help để xem chi tiết.")


def handle_line(app, line):
    if not line.strip():
        return True
    if not line.startswith("/"):
        app.send_message(line)
        return True

    parts = line.split(maxsplit=1)
    command = parts[0].lower()
    argument = parts[1].strip() if len(parts) == 2 else ""
    if command == "/list" and not argument:
        app.list_peers()
    elif command == "/chat" and argument:
        app.open_chat(argument)
    elif command == "/groups" and not argument:
        app.list_groups()
    elif command == "/group":
        _handle_group_command(app, argument)
    elif command == "/status" and argument:
        app.set_status(argument.lower())
    elif command == "/send" and argument:
        if len(argument) >= 2 and argument[0] == argument[-1] and argument[0] in "\"'":
            argument = argument[1:-1]
        if not argument:
            raise ValueError("Dùng /send <đường dẫn>")
        app.send_file(argument)
    elif command == "/leave" and not argument:
        app.leave()
    elif command == "/help" and not argument:
        print(HELP, flush=True)
    elif command == "/quit" and not argument:
        return False
    else:
        raise ValueError("Lệnh hoặc đối số chưa đúng. Gõ /help để xem cú pháp.")
    return True


def port_number(value):
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("cổng phải là số nguyên") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("cổng phải nằm trong khoảng 1–65535")
    return port


def _broadcast_address(value):
    try:
        return parse_broadcast_arg(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("địa chỉ broadcast phải là IPv4 hợp lệ hoặc 'auto'") from exc


def main():
    parser = argparse.ArgumentParser(description="Chat và chia sẻ file qua LAN")
    parser.add_argument("--name", required=True, help="tên hiển thị")
    parser.add_argument("--port", default=5000, type=port_number, help="cổng TCP local")
    parser.add_argument("--udp-port", default=9999, type=port_number, help="cổng UDP chung")
    parser.add_argument("--bcast", default=AUTO_BROADCAST, type=_broadcast_address,
                        help="địa chỉ IPv4 broadcast hoặc 'auto' để tự dò theo mạng đang dùng (mặc định: auto)")
    parser.add_argument("--downloads", default="downloads", help="thư mục lưu file nhận")
    parser.add_argument("--gui", action="store_true", help="mở giao diện web thay cho console")
    parser.add_argument("--ui-port", default=0, type=int, help="cổng HTTP giao diện cục bộ")
    args = parser.parse_args()

    if args.gui:
        import gui
        return gui.run_gui(
            name=args.name,
            port=args.port,
            udp_port=args.udp_port,
            broadcast=str(args.bcast),
            downloads=args.downloads,
            ui_port=args.ui_port,
        )

    try:
        app = LanChat(args.name, args.port, args.udp_port, str(args.bcast), args.downloads,
                      lambda line: print(line, flush=True))
    except protocol.ProtocolError as exc:
        parser.error(str(exc))

    terminal = PromptSession()
    exit_code = 0
    with patch_stdout():
        try:
            app.start()
            print("Gõ /help để xem các lệnh.", flush=True)
            while True:
                try:
                    line = terminal.prompt("> ")
                except EOFError:
                    break
                try:
                    if not handle_line(app, line):
                        break
                except (ValueError, OSError, EOFError) as exc:
                    print(f"[!] {protocol.safe_display(str(exc))}", flush=True)
        except KeyboardInterrupt:
            pass
        except OSError as exc:
            print(f"[!] Không khởi động được: {exc}", flush=True)
            exit_code = 1
        finally:
            app.close()
    print("Tạm biệt!", flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
