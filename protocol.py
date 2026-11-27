"""Wire formats shared by all peers."""

import json
import socket
import struct
import uuid

VERSION = 1
STATUSES = {"online", "away"}
HEADER = struct.Struct("!I")
MAX_FRAME = 64 * 1024
CHUNK_SIZE = 64 * 1024


class ProtocolError(ValueError):
    """The received bytes do not describe a valid LAN Chat message."""


def peer_id(value):
    if isinstance(value, str):
        try:
            if uuid.UUID(value).hex == value:
                return value
        except ValueError:
            pass
    raise ProtocolError("Mã peer không hợp lệ")


def peer_name(value):
    if isinstance(value, str) and value.strip() == value and 1 <= len(value) <= 40:
        if value.isprintable():
            return value
    raise ProtocolError("Tên peer phải có 1–40 ký tự hiển thị được")


def group_id(value):
    if isinstance(value, str):
        try:
            if uuid.UUID(value).hex == value:
                return value
        except ValueError:
            pass
    raise ProtocolError("Mã nhóm không hợp lệ")


def group_name(value):
    if isinstance(value, str) and value.strip() == value and 1 <= len(value) <= 40:
        if value.isprintable():
            return value
    raise ProtocolError("Tên nhóm phải có 1–40 ký tự hiển thị được")


def encode_presence(identity, name, port, status):
    return json.dumps(
        {"v": VERSION, "type": "HELLO", "id": identity, "name": name,
         "port": port, "status": status},
        ensure_ascii=False, separators=(",", ":"),
    ).encode("utf-8")


def decode_presence(data):
    record = decode_object(data)
    port = record.get("port")
    status = record.get("status")
    if (record.get("v") != VERSION or record.get("type") != "HELLO"
            or type(port) is not int or not 1 <= port <= 65535
            or not isinstance(status, str) or status not in STATUSES):
        raise ProtocolError("Gói hiện diện không hợp lệ")
    return peer_id(record.get("id")), peer_name(record.get("name")), port, status


def decode_object(data):
    try:
        record = json.loads(data.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ProtocolError("JSON UTF-8 không hợp lệ") from exc
    if not isinstance(record, dict):
        raise ProtocolError("Bản tin phải là một JSON object")
    return record


def recv_exact(sock: socket.socket, size: int, *, allow_eof=False):
    data = bytearray()
    while len(data) < size:
        part = sock.recv(size - len(data))
        if not part:
            if allow_eof and not data:
                return None
            raise EOFError("TCP đóng trước khi nhận đủ dữ liệu")
        data.extend(part)
    return bytes(data)


def send_frame(sock, record):
    try:
        payload = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except UnicodeError as exc:
        raise ProtocolError("Nội dung không mã hóa được dưới dạng UTF-8") from exc
    if not 0 < len(payload) <= MAX_FRAME:
        raise ProtocolError("Frame JSON vượt giới hạn 64 KiB")
    sock.sendall(HEADER.pack(len(payload)) + payload)


def recv_frame(sock):
    prefix = recv_exact(sock, HEADER.size, allow_eof=True)
    if prefix is None:
        return None
    (size,) = HEADER.unpack(prefix)
    if not 0 < size <= MAX_FRAME:
        raise ProtocolError("Độ dài frame JSON không hợp lệ")
    return decode_object(recv_exact(sock, size))


def safe_display(value):
    return "".join(character if character.isprintable() else "�" for character in value)
