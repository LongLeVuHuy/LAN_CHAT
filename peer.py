"""Peer discovery, chat sessions, group chat, and file transfers over IPv4 sockets."""

import ctypes
import ipaddress
import json
import ntpath
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

import protocol

PRESENCE_INTERVAL = 3
PEER_TIMEOUT = 10
CONNECT_TIMEOUT = 4
FILE_TIMEOUT = 15
MAX_HISTORY = 500
MAX_GROUP_MEMBERS = 100
AUTO_BROADCAST = "auto"
_WIN_INVALID_IP_TYPES = 0x0008 | 0x0040 | 0x0080  # disconnected, deleted, transient


def _is_usable_lan_ip(addr):
    return not (addr.is_loopback or addr.is_link_local or addr.is_unspecified)


def _primary_local_ipv4():
    """Best-effort local IPv4 address used for default outbound routing."""
    for target in (("8.8.8.8", 80), ("10.255.255.255", 1)):
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.connect(target)
            ip = sock.getsockname()[0]
            addr = ipaddress.IPv4Address(ip)
            if _is_usable_lan_ip(addr):
                return str(addr)
        except (OSError, ValueError):
            pass
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
    return None


def _windows_ipv4_interfaces():
    """Read active IPv4 (address, netmask) pairs via Windows IP Helper API."""
    if sys.platform != "win32":
        return []
    try:
        iphlpapi = ctypes.windll.iphlpapi
        size = ctypes.c_ulong(0)
        iphlpapi.GetIpAddrTable(None, ctypes.byref(size), False)
        if size.value < 4:
            return []
        buf = ctypes.create_string_buffer(size.value)
        if iphlpapi.GetIpAddrTable(buf, ctypes.byref(size), False) != 0:
            return []
        raw = buf.raw
        count = struct.unpack_from("<I", raw, 0)[0]
        interfaces = []
        for idx in range(count):
            base = 4 + idx * 24
            if base + 24 > len(raw):
                break
            wtype = struct.unpack_from("<H", raw, base + 22)[0]
            if wtype & _WIN_INVALID_IP_TYPES:
                continue
            addr = ipaddress.IPv4Address(raw[base:base + 4])
            mask = ipaddress.IPv4Address(raw[base + 8:base + 12])
            interfaces.append((addr, mask))
        return interfaces
    except (OSError, AttributeError, ValueError, struct.error):
        return []


def _posix_ipv4_interfaces():
    """Best-effort IPv4 (address, netmask) lookup for Linux and macOS."""
    interfaces = []
    try:
        proc = subprocess.run(
            ["ip", "-o", "-4", "addr", "show", "up"],
            capture_output=True, text=True, timeout=2, check=False,
        )
        if proc.returncode == 0:
            for match in re.finditer(r"\binet\s+(\d+\.\d+\.\d+\.\d+)/(\d+)", proc.stdout):
                iface = ipaddress.IPv4Interface(f"{match.group(1)}/{match.group(2)}")
                interfaces.append((iface.ip, iface.netmask))
            if interfaces:
                return interfaces
    except (OSError, subprocess.SubprocessError, ValueError):
        pass

    try:
        proc = subprocess.run(
            ["ifconfig"],
            capture_output=True, text=True, timeout=2, check=False,
        )
        if proc.returncode == 0:
            for match in re.finditer(
                r"\binet\s+(\d+\.\d+\.\d+\.\d+)\s+netmask\s+(0x[0-9a-fA-F]+|\d+\.\d+\.\d+\.\d+)",
                proc.stdout,
            ):
                raw_mask = match.group(2)
                mask = (ipaddress.IPv4Address(int(raw_mask, 16))
                        if raw_mask.startswith(("0x", "0X"))
                        else ipaddress.IPv4Address(raw_mask))
                interfaces.append((ipaddress.IPv4Address(match.group(1)), mask))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return interfaces


def select_broadcast_address(interfaces, primary_ip=None):
    """Pick the best subnet broadcast address for LAN discovery."""
    valid = []
    for addr, mask in interfaces:
        if not _is_usable_lan_ip(addr):
            continue
        try:
            iface = ipaddress.IPv4Interface(f"{addr}/{mask}")
        except ValueError:
            continue
        if not 0 < iface.network.prefixlen < 31:
            continue
        valid.append((addr, str(iface.network.broadcast_address)))

    if primary_ip:
        for addr, bcast in valid:
            if str(addr) == primary_ip:
                return bcast

    for addr, bcast in valid:
        if addr.is_private:
            return bcast

    if valid:
        return valid[0][1]

    if primary_ip:
        try:
            if _is_usable_lan_ip(ipaddress.IPv4Address(primary_ip)):
                return "255.255.255.255"
        except ValueError:
            pass
    return "127.255.255.255"


def detect_broadcast_address():
    """Detect the active subnet's IPv4 broadcast address (or loopback when offline)."""
    interfaces = _windows_ipv4_interfaces() if sys.platform == "win32" else _posix_ipv4_interfaces()
    return select_broadcast_address(interfaces, _primary_local_ipv4())


def parse_broadcast_arg(value):
    """Validate 'auto' or an explicit IPv4 broadcast address."""
    if value is None:
        return AUTO_BROADCAST
    text = str(value).strip()
    if not text or text.lower() == AUTO_BROADCAST:
        return AUTO_BROADCAST
    return str(ipaddress.IPv4Address(text))


def parse_port_arg(value):
    """Validate a TCP/UDP port integer in range 1..65535."""
    try:
        port = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("cổng phải là số nguyên") from exc
    if not 1 <= port <= 65535:
        raise ValueError("cổng phải nằm trong khoảng 1–65535")
    return port


@dataclass(frozen=True)
class Peer:
    identity: str
    name: str
    address: str
    port: int
    status: str
    last_seen: float


@dataclass
class Group:
    group_id: str
    name: str
    members: set
    member_names: dict


class LanChat:
    def __init__(self, name, port, udp_port, broadcast=AUTO_BROADCAST, downloads="downloads", notify=print, on_event=None):
        self.identity = uuid.uuid4().hex
        self.name = protocol.peer_name(name)
        self.port = port
        self.udp_port = udp_port
        normalized_broadcast = parse_broadcast_arg(broadcast)
        self._auto_broadcast = normalized_broadcast == AUTO_BROADCAST
        self.broadcast = detect_broadcast_address() if self._auto_broadcast else normalized_broadcast
        self.downloads = Path(downloads)
        self.notify = notify
        self.on_event = on_event

        self._lock = threading.Lock()
        self._output_lock = threading.Lock()
        self._stop = threading.Event()
        self._presence_changed = threading.Event()
        self._sockets = set()
        self._send_locks = {}
        self._threads = set()
        self._status = "online"
        self._peers = {}
        self._peer_endpoints = {}
        self._known_names = {self.identity: self.name}
        self._listed_ids = ()
        self._chats = {}
        self._active = None
        self._inbox = {}

        self._groups = {}
        self._listed_group_ids = ()
        self._active_group = None
        self._group_inbox = {}
        self._seen_group_msgs = deque()
        self._seen_group_msg_set = set()

        self._history = {}
        self._offline_hint = set()
        self._sync_buffers = {}
        self._transfers = {}
        self._logs = deque(maxlen=200)

    def start(self):
        try:
            listener = self._new_socket(socket.SOCK_STREAM)
            listener.bind(("", self.port))
            listener.listen()
            listener.settimeout(0.5)
            self.port = listener.getsockname()[1]

            discovery = self._new_socket(socket.SOCK_DGRAM)
            discovery.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    discovery.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            discovery.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            discovery.bind(("", self.udp_port))
            discovery.settimeout(0.5)
        except OSError:
            self.close()
            raise

        self._start_worker(self._accept, listener)
        self._start_worker(self._receive_presence, discovery)
        self._start_worker(self._broadcast_presence, discovery)
        mode = " (auto)" if self._auto_broadcast else ""
        self._say(f"[*] {self.name} | TCP {self.port} | UDP {self.udp_port} → {self.broadcast}{mode}")
        self._emit("ready")

    def _emit(self, kind, payload=None):
        if self.on_event is None:
            return
        try:
            self.on_event(kind, payload)
        except Exception:
            pass

    def _now_str(self):
        return time.strftime("%H:%M:%S")

    def _say(self, message):
        with self._lock:
            self._logs.append({"time": self._now_str(), "text": message})
        with self._output_lock:
            self.notify(message)
        self._emit("log", {"text": message})

    def _record_history(self, key, item):
        item.setdefault("ts", time.time())
        with self._lock:
            items = self._history.setdefault(key, [])
            items.append(item)
            if len(items) > MAX_HISTORY:
                del items[:-MAX_HISTORY]

    def _record_system(self, key, sender_id, sender_name, text, *, outgoing=False):
        self._record_history(key, {
            "id": uuid.uuid4().hex,
            "kind": "system",
            "sender_id": sender_id,
            "sender_name": sender_name,
            "text": text,
            "time": self._now_str(),
            "outgoing": outgoing,
        })

    def _start_worker(self, target, *args):
        def run():
            try:
                target(*args)
            finally:
                with self._lock:
                    self._threads.discard(threading.current_thread())

        with self._lock:
            if self._stop.is_set():
                return False
            worker = threading.Thread(target=run, daemon=True)
            self._threads.add(worker)
            worker.start()
            return True

    def _track(self, sock):
        with self._lock:
            if not self._stop.is_set():
                self._sockets.add(sock)
                self._send_locks[sock] = threading.Lock()
                return sock
        sock.close()
        raise OSError("Ứng dụng đang đóng")

    def _new_socket(self, kind):
        return self._track(socket.socket(socket.AF_INET, kind))

    def _send_frame(self, sock, record):
        with self._lock:
            lock = self._send_locks.get(sock)
        if lock is None:
            protocol.send_frame(sock, record)
            return
        with lock:
            protocol.send_frame(sock, record)

    def _close_socket(self, sock):
        with self._lock:
            self._sockets.discard(sock)
            self._send_locks.pop(sock, None)
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        sock.close()

    def close(self):
        with self._lock:
            self._stop.set()
            sockets = tuple(self._sockets)
            workers = tuple(self._threads)
        self._presence_changed.set()
        for sock in sockets:
            self._close_socket(sock)
        deadline = time.monotonic() + 2
        for worker in workers:
            if worker is not threading.current_thread():
                worker.join(max(0, deadline - time.monotonic()))

    def _broadcast_presence(self, sock):
        previous_error = None
        while not self._stop.is_set():
            self._presence_changed.clear()
            if self._stop.is_set():
                break
            if self._auto_broadcast:
                detected = detect_broadcast_address()
                updated = False
                with self._lock:
                    if detected != self.broadcast:
                        self.broadcast = detected
                        updated = True
                if updated:
                    self._say(f"[*] Đã cập nhật địa chỉ broadcast: {detected}")
                    self._emit("status", {"broadcast": detected})
            with self._lock:
                status = self._status
                target = self.broadcast
            packet = protocol.encode_presence(self.identity, self.name, self.port, status)
            try:
                sock.sendto(packet, (target, self.udp_port))
                previous_error = None
            except OSError as exc:
                if not self._stop.is_set() and str(exc) != previous_error:
                    self._say(f"[!] Không gửi được UDP broadcast: {exc}")
                previous_error = str(exc)
            if self._stop.is_set():
                break
            self._presence_changed.wait(PRESENCE_INTERVAL)

    def _find_stale_peer_ids_locked(self, identity, name, address, port):
        """Find disconnected same-IP peer IDs that should merge into `identity`."""
        same_ip_ids = [
            old_id for old_id, old_ep in self._peer_endpoints.items()
            if old_id != identity and old_ep[0] == address
        ]
        if not same_ip_ids:
            return []
        exact = [oid for oid in same_ip_ids if self._peer_endpoints[oid] == (address, port)]
        if exact:
            return exact
        if identity in self._peers:
            return []
        offline_same_ip = [
            oid for oid in same_ip_ids
            if (oid not in self._peers) or (oid in self._offline_hint)
        ]
        online_same_ip = [oid for oid in same_ip_ids if oid not in offline_same_ip]
        name_cf = name.casefold()
        name_matches = [
            oid for oid in offline_same_ip
            if self._known_names.get(oid, "").casefold() == name_cf
        ]
        if name_matches:
            return name_matches
        if len(online_same_ip) == 0 and len(offline_same_ip) == 1:
            return offline_same_ip
        return []

    def _receive_presence(self, sock):
        while not self._stop.is_set():
            try:
                data, (address, _) = sock.recvfrom(4096)
                identity, name, port, status = protocol.decode_presence(data)
                if identity != self.identity:
                    peer = Peer(identity, name, address, port, status, time.monotonic())
                    endpoint = (address, port)
                    stale_sockets = []
                    merged_active = False
                    merged_groups = False
                    groups_to_sync = set()
                    should_sync_peer = False
                    with self._lock:
                        self._offline_hint.discard(identity)
                        stale_ids = self._find_stale_peer_ids_locked(identity, name, address, port)
                        for old_id in stale_ids:
                            self._peers.pop(old_id, None)
                            self._offline_hint.discard(old_id)
                            stale_sockets.extend(self._chats.pop(old_id, []))

                            old_history = self._history.pop(("peer", old_id), [])
                            if old_history:
                                for item in old_history:
                                    if item.get("sender_id") == old_id:
                                        item["sender_id"] = identity
                                cur_history = self._history.get(("peer", identity), [])
                                combined = old_history + cur_history
                                seen_item_ids = set()
                                deduped = []
                                for item in combined:
                                    iid = item.get("id")
                                    if iid and iid in seen_item_ids:
                                        continue
                                    if iid:
                                        seen_item_ids.add(iid)
                                    deduped.append(item)
                                self._history[("peer", identity)] = deduped[-MAX_HISTORY:]

                            for (hkind, _hid), g_items in self._history.items():
                                if hkind == "group":
                                    for item in g_items:
                                        if item.get("sender_id") == old_id:
                                            item["sender_id"] = identity

                            old_inbox = self._inbox.pop(old_id, [])
                            if old_inbox:
                                self._inbox[identity] = old_inbox + self._inbox.get(identity, [])
                            if self._active == old_id:
                                self._active = identity
                                merged_active = True
                            for gid, group in self._groups.items():
                                if old_id in group.members:
                                    group.members.discard(old_id)
                                    group.members.add(identity)
                                    group.member_names.pop(old_id, None)
                                    group.member_names[identity] = name
                                    merged_groups = True
                                    groups_to_sync.add(gid)
                            self._known_names.pop(old_id, None)
                            self._peer_endpoints.pop(old_id, None)

                        previous = self._peers.get(identity)
                        is_new = previous is None and not stale_ids
                        changed = (
                            previous is None
                            or bool(stale_ids)
                            or previous.name != name
                            or previous.status != status
                            or previous.address != address
                            or previous.port != port
                        )
                        self._peers[identity] = peer
                        self._peer_endpoints[identity] = endpoint
                        self._known_names[identity] = name
                        for group in self._groups.values():
                            if identity in group.members:
                                group.member_names[identity] = name
                        if stale_ids:
                            should_sync_peer = bool(self._history.get(("peer", identity))) or bool(groups_to_sync)
                    for stale_sock in stale_sockets:
                        self._close_socket(stale_sock)
                    if should_sync_peer:
                        self._start_worker(self._sync_reconnected_peer, identity, sorted(groups_to_sync))
                    if is_new:
                        self._say(f"[*] {name} đã xuất hiện ({address}:{port}, {status}).")
                    if changed:
                        self._emit("peers")
                    if merged_active:
                        self._emit("active")
                    if merged_groups:
                        self._emit("groups")
            except (socket.timeout, protocol.ProtocolError):
                pass
            except OSError as exc:
                if self._stop.is_set():
                    return
                # Windows reports a truncated UDP datagram as WSAEMSGSIZE.
                if getattr(exc, "winerror", None) != 10040:
                    self._say(f"[!] Luồng nhận UDP đã dừng: {exc}")
                    return
            self._expire_peers()

    def _expire_peers(self):
        deadline = time.monotonic() - PEER_TIMEOUT
        with self._lock:
            expired = [peer for peer in self._peers.values() if peer.last_seen <= deadline]
            for peer in expired:
                del self._peers[peer.identity]
                self._offline_hint.add(peer.identity)
        for peer in expired:
            self._say(f"[*] {peer.name} đã offline ({peer.address}:{peer.port}).")
        if expired:
            self._emit("peers")

    def set_status(self, status):
        if status not in protocol.STATUSES:
            raise ValueError("Dùng /status online hoặc /status away")
        with self._lock:
            self._status = status
        self._presence_changed.set()
        self._say(f"[*] Trạng thái của bạn: {status}")
        self._emit("status", {"status": status})

    def list_peers(self):
        with self._lock:
            peers = sorted(self._peers.values(), key=lambda peer: (
                peer.name.casefold(), peer.address, peer.port, peer.identity,
            ))
            self._listed_ids = tuple(peer.identity for peer in peers)
            counts = [len(self._inbox.get(peer.identity, ())) for peer in peers]
        if not peers:
            self._say("[*] Chưa tìm thấy peer nào.")
        for index, (peer, count) in enumerate(zip(peers, counts), start=1):
            unread = f" | {count} tin chưa đọc" if count else ""
            self._say(f"  {index}. {peer.name} ({peer.address}:{peer.port}) {peer.status}{unread}")

    def _find_peer(self, selector):
        with self._lock:
            if selector.isascii() and selector.isdecimal() and len(selector) <= 9:
                index = int(selector) - 1
                if 0 <= index < len(self._listed_ids):
                    peer = self._peers.get(self._listed_ids[index])
                    if peer:
                        return peer
                raise ValueError("Số thứ tự không còn hợp lệ. Hãy chạy /list.")
            matches = [peer for peer in self._peers.values()
                       if peer.name.casefold() == selector.casefold()]
        if len(matches) > 1:
            raise ValueError("Tên bị trùng. Hãy chọn theo số thứ tự trong /list.")
        if not matches:
            raise ValueError("Không tìm thấy peer đang online.")
        return matches[0]

    def _identity_frame(self, kind, target):
        return {"v": protocol.VERSION, "type": kind, "id": self.identity,
                "name": self.name, "target": target}

    def _read_identity(self, frame):
        if (frame is None or frame.get("v") != protocol.VERSION
                or frame.get("target") != self.identity):
            raise protocol.ProtocolError("Phiên bản hoặc peer đích không khớp")
        identity = protocol.peer_id(frame.get("id"))
        if identity == self.identity:
            raise protocol.ProtocolError("Không thể kết nối với chính mình")
        return identity, protocol.peer_name(frame.get("name"))

    def _connect(self, peer):
        sock = self._new_socket(socket.SOCK_STREAM)
        try:
            sock.settimeout(CONNECT_TIMEOUT)
            sock.connect((peer.address, peer.port))
            return sock
        except OSError:
            self._close_socket(sock)
            raise

    def _accept(self, listener):
        while not self._stop.is_set():
            try:
                sock, _ = listener.accept()
                self._track(sock)
            except socket.timeout:
                continue
            except OSError as exc:
                if not self._stop.is_set():
                    self._say(f"[!] Không tiếp tục nhận được kết nối TCP: {exc}")
                return
            if not self._start_worker(self._handle_connection, sock):
                self._close_socket(sock)

    def _handle_connection(self, sock):
        try:
            sock.settimeout(CONNECT_TIMEOUT)
            first = protocol.recv_frame(sock)
            if first is None:
                return
            identity, name = self._read_identity(first)
            try:
                peer_ip = sock.getpeername()[0]
            except OSError:
                peer_ip = None
            with self._lock:
                self._known_names[identity] = name
                if peer_ip:
                    self._peer_endpoints.setdefault(identity, (peer_ip, 0))
            kind = first.get("type")
            if kind == "CHAT":
                self._send_frame(sock, self._identity_frame("WELCOME", identity))
                sock.settimeout(None)
                self._attach_chat(identity, sock)
                self._read_chat(sock, identity, name)
            elif kind == "FILE":
                sock.settimeout(FILE_TIMEOUT)
                self._receive_file(sock, first, identity, name)
            else:
                raise protocol.ProtocolError("Kết nối phải bắt đầu bằng CHAT hoặc FILE")
        except (OSError, EOFError, protocol.ProtocolError) as exc:
            if not self._stop.is_set():
                self._say(f"[!] Kết nối đến bị lỗi: {exc}")
        finally:
            self._close_socket(sock)

    def _attach_chat(self, identity, sock):
        with self._lock:
            self._chats.setdefault(identity, []).append(sock)

    def _ensure_chat_connection(self, peer):
        with self._lock:
            established = bool(self._chats.get(peer.identity))
        if established:
            return
        sock = self._connect(peer)
        try:
            self._send_frame(sock, self._identity_frame("CHAT", peer.identity))
            reply = protocol.recv_frame(sock)
            identity, name = self._read_identity(reply)
            if reply.get("type") != "WELCOME" or identity != peer.identity:
                raise protocol.ProtocolError("Peer không xác nhận kết nối chat")
            sock.settimeout(None)
            with self._lock:
                self._known_names[identity] = name
            self._attach_chat(identity, sock)
            if not self._start_worker(self._read_chat, sock, identity, name):
                raise OSError("Ứng dụng đang đóng")
        except (OSError, EOFError, protocol.ProtocolError):
            self._detach_chat(peer.identity, sock)
            self._close_socket(sock)
            raise

    def open_chat(self, selector):
        peer = self._find_peer(selector)
        self._activate_peer(peer)

    def open_chat_by_id(self, identity):
        identity = protocol.peer_id(identity)
        with self._lock:
            peer = self._peers.get(identity)
            has_record = identity in self._known_names or ("peer", identity) in self._history
        if peer is not None:
            self._activate_peer(peer)
            return
        if not has_record:
            raise ValueError("Không tìm thấy peer.")
        with self._output_lock:
            with self._lock:
                self._active = identity
                self._active_group = None
                history = self._inbox.pop(identity, [])
                peer_name = self._known_names.get(identity, identity[:8])
            self.notify(f"[*] Đang xem lịch sử với {peer_name} (offline).")
            for name, message in history:
                self.notify(f"[{name}] {message}")
        self._emit("active")

    def _activate_peer(self, peer):
        self._ensure_chat_connection(peer)

        # Publish the backlog before a receiver displays messages for the new selection.
        with self._output_lock:
            with self._lock:
                if not self._chats.get(peer.identity):
                    raise OSError(f"Kết nối với {peer.name} đã đóng.")
                self._active = peer.identity
                self._active_group = None
                history = self._inbox.pop(peer.identity, [])
            self.notify(f"[*] Đang chat với {peer.name} ({peer.address}:{peer.port}).")
            if history:
                self.notify(f"[*] {len(history)} tin chưa đọc:")
                for name, message in history:
                    self.notify(f"[{name}] {message}")
        self._emit("active")

    def _validate_group_meta(self, record):
        gid = protocol.group_id(record.get("group_id"))
        gname = protocol.group_name(record.get("group_name"))
        raw_members = record.get("members")
        if not isinstance(raw_members, list) or not 1 <= len(raw_members) <= MAX_GROUP_MEMBERS:
            raise protocol.ProtocolError("Danh sách thành viên nhóm không hợp lệ")
        members = {protocol.peer_id(item) for item in raw_members}
        names = {}
        raw_names = record.get("member_names")
        if isinstance(raw_names, dict):
            for key, value in raw_names.items():
                if isinstance(key, str) and isinstance(value, str):
                    try:
                        names[protocol.peer_id(key)] = protocol.peer_name(value)
                    except protocol.ProtocolError:
                        pass
        return gid, gname, members, names

    def _upsert_group_from_frame(self, gid, gname, members, names, sender_id, sender_name):
        joined_new = False
        added_names = []
        with self._lock:
            members = set(members) | {self.identity, sender_id}
            group = self._groups.get(gid)
            if group is None:
                joined_new = True
                merged_names = dict(names)
                merged_names[sender_id] = sender_name
                merged_names[self.identity] = self.name
                for mid in members:
                    if mid in self._known_names:
                        merged_names[mid] = self._known_names[mid]
                group = Group(gid, gname, members, merged_names)
                self._groups[gid] = group
            else:
                prev_members = set(group.members)
                group.name = gname
                group.members = members
                group.member_names.update(names)
                group.member_names[sender_id] = sender_name
                group.member_names[self.identity] = self.name
                for mid in list(group.members):
                    if mid in self._known_names:
                        group.member_names[mid] = self._known_names[mid]
                added_names = [
                    group.member_names.get(mid, mid[:8])
                    for mid in sorted(group.members - prev_members)
                    if mid != self.identity
                ]
        return group, joined_new, added_names

    def _serialize_history_item(self, item):
        wire = {
            "id": str(item.get("id") or uuid.uuid4().hex),
            "kind": item.get("kind", "text"),
            "sender_id": item.get("sender_id", self.identity),
            "sender_name": item.get("sender_name", self.name),
            "text": str(item.get("text", "")),
            "time": str(item.get("time", "")),
        }
        if isinstance(item.get("ts"), (int, float)) and not isinstance(item.get("ts"), bool):
            wire["ts"] = item["ts"]
        if wire["kind"] == "file":
            if item.get("file_name"):
                wire["file_name"] = str(item["file_name"])
            if type(item.get("file_size")) is int:
                wire["file_size"] = item["file_size"]
        return wire

    def _fit_sync_item(self, wire, base_frame):
        def frame_bytes(item_obj):
            candidate = dict(base_frame, items=[item_obj])
            return len(json.dumps(candidate, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

        limit = 56 * 1024
        if frame_bytes(wire) <= limit:
            return wire
        trimmed = dict(wire)
        text = trimmed["text"]
        while text and frame_bytes(trimmed) > limit:
            cut = max(1, len(text) // 2)
            text = text[:cut]
            trimmed["text"] = text + "…"
        while trimmed["text"] and frame_bytes(trimmed) > limit:
            trimmed["text"] = trimmed["text"][:-2]
        return trimmed

    def _send_history_sync(self, target_id, scope, items, group_id=None):
        if not items:
            return
        sync_id = uuid.uuid4().hex
        base = {"type": "HISTORY_SYNC", "scope": scope, "sync_id": sync_id, "part": 999, "total": 999}
        if group_id is not None:
            base["group_id"] = group_id
        base_bytes = len(json.dumps(dict(base, items=[]), ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        batches = []
        current = []
        current_bytes = 0
        limit = 56 * 1024
        for raw in items:
            wire = self._fit_sync_item(self._serialize_history_item(raw), base)
            item_bytes = len(json.dumps(wire, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            if current and base_bytes + current_bytes + item_bytes + 1 > limit:
                batches.append(current)
                current = [wire]
                current_bytes = item_bytes + 1
            else:
                current.append(wire)
                current_bytes += item_bytes + 1
        if current:
            batches.append(current)

        total = len(batches)
        for part, batch in enumerate(batches, start=1):
            frame = {"type": "HISTORY_SYNC", "scope": scope, "sync_id": sync_id,
                     "part": part, "total": total, "items": batch}
            if group_id is not None:
                frame["group_id"] = group_id
            self._send_to_peer_id(target_id, frame)

    def _sync_reconnected_peer(self, target_id, group_ids):
        try:
            with self._lock:
                peer_items = list(self._history.get(("peer", target_id), ()))
            if peer_items:
                self._send_history_sync(target_id, "peer", peer_items)
            for gid in group_ids:
                with self._lock:
                    group = self._groups.get(gid)
                    if group is None or target_id not in group.members:
                        continue
                    sync_frame = self._group_sync_frame(group, "GROUP_SYNC")
                    group_items = list(self._history.get(("group", gid), ()))
                self._send_to_peer_id(target_id, sync_frame)
                if group_items:
                    self._send_history_sync(target_id, "group", group_items, group_id=gid)
        except (OSError, EOFError, protocol.ProtocolError):
            pass

    def _sync_group_history_to_member(self, target_id, group_id, items_snapshot):
        try:
            self._send_history_sync(target_id, "group", items_snapshot, group_id=group_id)
        except (OSError, EOFError, protocol.ProtocolError):
            pass

    def _validate_history_item(self, raw):
        if not isinstance(raw, dict):
            raise protocol.ProtocolError("Mục lịch sử không hợp lệ")
        iid = raw.get("id")
        hkind = raw.get("kind")
        if not isinstance(iid, str) or not 1 <= len(iid) <= 64:
            raise protocol.ProtocolError("Mã tin lịch sử không hợp lệ")
        if hkind not in {"text", "system", "file"}:
            raise protocol.ProtocolError("Loại tin lịch sử không hợp lệ")
        sender_id = protocol.peer_id(raw.get("sender_id"))
        sender_name = protocol.peer_name(raw.get("sender_name"))
        text = raw.get("text")
        htime = raw.get("time")
        if not isinstance(text, str) or not isinstance(htime, str) or len(htime) > 16:
            raise protocol.ProtocolError("Nội dung tin lịch sử không hợp lệ")
        item = {
            "id": iid,
            "kind": hkind,
            "sender_id": sender_id,
            "sender_name": sender_name,
            "text": protocol.safe_display(text),
            "time": protocol.safe_display(htime),
            "outgoing": sender_id == self.identity,
        }
        ts = raw.get("ts")
        if isinstance(ts, (int, float)) and not isinstance(ts, bool):
            item["ts"] = float(ts)
        if hkind == "file":
            fname = raw.get("file_name")
            fsize = raw.get("file_size")
            item["file_name"] = protocol.safe_display(fname) if isinstance(fname, str) and len(fname) <= 180 else ""
            item["file_size"] = fsize if type(fsize) is int and fsize >= 0 else 0
            item["saved_name"] = None
            item["transfer_id"] = None
        return item

    def _handle_history_sync(self, record, identity, name):
        scope = record.get("scope")
        sync_id = record.get("sync_id")
        part = record.get("part")
        total = record.get("total")
        raw_items = record.get("items")
        if (scope not in {"peer", "group"}
                or not isinstance(sync_id, str) or not 1 <= len(sync_id) <= 64
                or type(part) is not int or type(total) is not int
                or not 1 <= part <= total <= 100
                or not isinstance(raw_items, list) or len(raw_items) > MAX_HISTORY):
            raise protocol.ProtocolError("Gói đồng bộ lịch sử không hợp lệ")
        gid = protocol.group_id(record.get("group_id")) if scope == "group" else None
        parsed_items = [self._validate_history_item(item) for item in raw_items]

        completed = None
        with self._lock:
            if scope == "group" and gid not in self._groups:
                return
            buf_key = (identity, sync_id)
            buf = self._sync_buffers.get(buf_key)
            if buf is None:
                if len(self._sync_buffers) >= 32:
                    oldest_key = next(iter(self._sync_buffers))
                    self._sync_buffers.pop(oldest_key, None)
                buf = {"scope": scope, "group_id": gid, "total": total, "parts": {}}
                self._sync_buffers[buf_key] = buf
            elif buf["total"] != total or buf["scope"] != scope or buf["group_id"] != gid:
                raise protocol.ProtocolError("Siêu dữ liệu đồng bộ lịch sử không nhất quán")
            buf["parts"][part] = parsed_items
            if len(buf["parts"]) == total:
                self._sync_buffers.pop(buf_key, None)
                completed = [item for idx in range(1, total + 1) for item in buf["parts"][idx]]

        if completed is None:
            return

        key = ("peer", identity) if scope == "peer" else ("group", gid)
        added_count = 0
        gname = None
        with self._lock:
            if scope == "group":
                group = self._groups.get(gid)
                if group is None:
                    return
                gname = group.name
            existing = self._history.get(key, [])
            existing_by_id = {it["id"]: it for it in existing if "id" in it}
            synced_ids = set()
            merged = []
            for it in completed:
                if it["id"] in synced_ids:
                    continue
                synced_ids.add(it["id"])
                if it["id"] in existing_by_id:
                    merged.append(existing_by_id[it["id"]])
                else:
                    merged.append(it)
                    added_count += 1
            for it in existing:
                if it.get("id") not in synced_ids:
                    merged.append(it)
            if all(isinstance(it.get("ts"), (int, float)) for it in merged):
                merged.sort(key=lambda it: it["ts"])
            self._history[key] = merged[-MAX_HISTORY:]

        if added_count > 0:
            if scope == "peer":
                self._say(f"[*] Đã đồng bộ {added_count} tin nhắn cũ với {name}.")
            else:
                self._say(f'[*] Đã đồng bộ {added_count} tin nhắn cũ của nhóm "{gname}".')
            self._emit("message", {"kind": key[0], "id": key[1]})

    def _remember_group_msg(self, msg_id):
        if msg_id in self._seen_group_msg_set:
            return False
        if len(self._seen_group_msgs) >= 500:
            oldest = self._seen_group_msgs.popleft()
            self._seen_group_msg_set.discard(oldest)
        self._seen_group_msgs.append(msg_id)
        self._seen_group_msg_set.add(msg_id)
        return True

    def _read_chat(self, sock, identity, name):
        try:
            while not self._stop.is_set():
                record = protocol.recv_frame(sock)
                if record is None or record.get("type") == "BYE":
                    return
                kind = record.get("type")
                if kind == "MSG":
                    if not isinstance(record.get("text"), str):
                        raise protocol.ProtocolError("Frame chat không hợp lệ")
                    msg_id = record.get("msg_id")
                    if msg_id is not None and (not isinstance(msg_id, str) or not 1 <= len(msg_id) <= 64):
                        raise protocol.ProtocolError("Mã tin chat không hợp lệ")
                    message = protocol.safe_display(record["text"])
                    self._record_history(("peer", identity), {
                        "id": msg_id or uuid.uuid4().hex,
                        "kind": "text",
                        "sender_id": identity,
                        "sender_name": name,
                        "text": message,
                        "time": self._now_str(),
                        "outgoing": False,
                    })
                    with self._output_lock:
                        with self._lock:
                            if sock not in self._chats.get(identity, ()):
                                return
                            active = self._active_group is None and identity == self._active
                            if not active:
                                inbox = self._inbox.setdefault(identity, [])
                                inbox.append((name, message))
                                count = len(inbox)
                        if active:
                            self.notify(f"[{name}] {message}")
                        else:
                            self.notify(f"[*] Tin mới từ {name} ({count} chưa đọc).")
                    self._emit("message", {"kind": "peer", "id": identity})
                elif kind == "GROUP_SYNC":
                    gid, gname, members, names = self._validate_group_meta(record)
                    group, joined_new, added_names = self._upsert_group_from_frame(
                        gid, gname, members, names, identity, name,
                    )
                    if joined_new:
                        notice = f'{name} đã thêm bạn vào nhóm "{gname}" ({len(group.members)} thành viên).'
                        self._record_system(("group", gid), identity, name, notice)
                        self._say(f"[*] {notice}")
                    elif added_names:
                        notice = f'{name} đã thêm {", ".join(added_names)} vào nhóm "{gname}".'
                        self._record_system(("group", gid), identity, name, notice)
                        self._say(f"[*] {notice}")
                        self._emit("message", {"kind": "group", "id": gid})
                    self._emit("groups")
                elif kind == "GROUP_MSG":
                    gid, gname, members, names = self._validate_group_meta(record)
                    if not isinstance(record.get("text"), str):
                        raise protocol.ProtocolError("Frame tin nhóm không hợp lệ")
                    msg_id = record.get("msg_id")
                    if msg_id is not None and not isinstance(msg_id, str):
                        raise protocol.ProtocolError("Mã tin nhóm không hợp lệ")
                    message = protocol.safe_display(record["text"])
                    with self._lock:
                        group = self._groups.get(gid)
                        if group is None:
                            is_member = False
                        else:
                            is_member = True
                            if msg_id and not self._remember_group_msg(msg_id):
                                continue
                            group.name = gname
                            group.members.add(identity)
                            group.member_names[identity] = name
                            for mid in list(group.members):
                                if mid in self._known_names:
                                    group.member_names[mid] = self._known_names[mid]
                    if not is_member:
                        try:
                            self._send_frame(sock, {"type": "GROUP_LEAVE", "group_id": gid})
                        except OSError:
                            pass
                        continue
                    self._record_history(("group", gid), {
                        "id": msg_id or uuid.uuid4().hex,
                        "kind": "text",
                        "sender_id": identity,
                        "sender_name": name,
                        "text": message,
                        "time": self._now_str(),
                        "outgoing": False,
                    })
                    with self._output_lock:
                        with self._lock:
                            if sock not in self._chats.get(identity, ()):
                                return
                            active = self._active_group == gid
                            if not active:
                                inbox = self._group_inbox.setdefault(gid, [])
                                inbox.append((name, message))
                                count = len(inbox)
                        if active:
                            self.notify(f"[{gname} | {name}] {message}")
                        else:
                            self.notify(f"[*] Tin nhóm mới [{gname}] từ {name} ({count} chưa đọc).")
                    self._emit("message", {"kind": "group", "id": gid})
                elif kind == "GROUP_LEAVE":
                    gid = protocol.group_id(record.get("group_id"))
                    group_name = None
                    with self._lock:
                        group = self._groups.get(gid)
                        if group is not None and identity in group.members:
                            group.members.discard(identity)
                            group_name = group.name
                    if group_name is not None:
                        notice = f'{name} đã rời nhóm "{group_name}".'
                        self._record_system(("group", gid), identity, name, notice)
                        self._say(f"[*] {notice}")
                        self._emit("groups")
                elif kind == "HISTORY_SYNC":
                    self._handle_history_sync(record, identity, name)
                else:
                    raise protocol.ProtocolError("Frame chat không hợp lệ")
        except (OSError, EOFError, protocol.ProtocolError) as exc:
            if not self._stop.is_set():
                self._say(f"[!] Lỗi nhận tin từ {name}: {exc}")
        finally:
            self._detach_chat(identity, sock, name)
            self._close_socket(sock)

    def _detach_chat(self, identity, sock, name=None):
        with self._lock:
            connections = self._chats.get(identity)
            if not connections or sock not in connections:
                return
            connections.remove(sock)
            if connections:
                return
            del self._chats[identity]
            self._offline_hint.add(identity)
            for key in [k for k in self._sync_buffers if k[0] == identity]:
                self._sync_buffers.pop(key, None)
            if self._active == identity:
                self._active = None
        if name and not self._stop.is_set():
            self._say(f"[*] Đã mất hoặc đóng kết nối chat với {name}.")
        self._emit("active")

    def _send_to_peer_id(self, target_id, frame):
        with self._lock:
            connections = list(self._chats.get(target_id, ()))
            peer = self._peers.get(target_id)
        if not connections:
            if peer is None:
                raise OSError("Peer đang offline")
            self._ensure_chat_connection(peer)
            with self._lock:
                connections = list(self._chats.get(target_id, ()))
        if not connections:
            raise OSError("Không thiết lập được kết nối chat")
        sock = connections[0]
        try:
            self._send_frame(sock, frame)
        except OSError:
            self._detach_chat(target_id, sock, peer.name if peer else None)
            self._close_socket(sock)
            raise

    def _group_sync_frame(self, group, kind="GROUP_SYNC"):
        return {
            "type": kind,
            "group_id": group.group_id,
            "group_name": group.name,
            "members": sorted(group.members),
            "member_names": {mid: group.member_names.get(mid, self._known_names.get(mid, mid[:8]))
                             for mid in group.members},
        }

    def create_group(self, name, selectors=(), *, member_ids=None, activate=True):
        name = protocol.group_name(name)
        resolved = {}
        for selector in selectors:
            peer = self._find_peer(selector)
            resolved[peer.identity] = peer
        if member_ids is not None:
            with self._lock:
                for raw_id in member_ids:
                    pid = protocol.peer_id(raw_id)
                    if pid == self.identity:
                        continue
                    peer = self._peers.get(pid)
                    if peer is None:
                        raise ValueError("Có thành viên không còn online.")
                    resolved[pid] = peer
        if not resolved:
            raise ValueError("Cần chọn ít nhất 1 thành viên đang online.")

        members = {self.identity} | set(resolved)
        member_names = {self.identity: self.name}
        for pid, peer in resolved.items():
            member_names[pid] = peer.name
        group = Group(uuid.uuid4().hex, name, members, member_names)
        sync_frame = self._group_sync_frame(group, "GROUP_SYNC")

        with self._lock:
            self._groups[group.group_id] = group
            if activate:
                self._active = None
                self._active_group = group.group_id

        failed = []
        for pid, peer in resolved.items():
            try:
                self._send_to_peer_id(pid, sync_frame)
            except (OSError, EOFError, protocol.ProtocolError):
                failed.append(peer.name)

        notice = f'Đã tạo nhóm "{name}" ({len(group.members)} thành viên).'
        self._record_system(("group", group.group_id), self.identity, self.name, notice, outgoing=True)
        self._say(f"[*] {notice}")
        if failed:
            self._say(f"[!] Chưa đồng bộ nhóm tới: {', '.join(failed)}")
        self._emit("groups")
        return group

    def list_groups(self):
        with self._lock:
            groups = sorted(self._groups.values(), key=lambda g: (g.name.casefold(), g.group_id))
            self._listed_group_ids = tuple(g.group_id for g in groups)
            counts = [len(self._group_inbox.get(g.group_id, ())) for g in groups]
        if not groups:
            self._say("[*] Bạn chưa tham gia nhóm nào.")
        for index, (group, count) in enumerate(zip(groups, counts), start=1):
            unread = f" | {count} tin chưa đọc" if count else ""
            self._say(f"  {index}. {group.name} ({len(group.members)} thành viên){unread}")

    def _find_group(self, selector):
        with self._lock:
            if selector.isascii() and selector.isdecimal() and len(selector) <= 9:
                index = int(selector) - 1
                if 0 <= index < len(self._listed_group_ids):
                    group = self._groups.get(self._listed_group_ids[index])
                    if group:
                        return group
                raise ValueError("Số thứ tự nhóm không còn hợp lệ. Hãy chạy /groups.")
            if selector in self._groups:
                return self._groups[selector]
            matches = [group for group in self._groups.values()
                       if group.name.casefold() == selector.casefold()]
        if len(matches) > 1:
            raise ValueError("Tên nhóm bị trùng. Hãy chọn theo số thứ tự trong /groups.")
        if not matches:
            raise ValueError("Không tìm thấy nhóm.")
        return matches[0]

    def open_group(self, selector):
        group = self._find_group(selector)
        with self._output_lock:
            with self._lock:
                if group.group_id not in self._groups:
                    raise ValueError("Nhóm không còn tồn tại.")
                self._active = None
                self._active_group = group.group_id
                history = self._group_inbox.pop(group.group_id, [])
                member_count = len(group.members)
            self.notify(f'[*] Đang chat nhóm "{group.name}" ({member_count} thành viên).')
            if history:
                self.notify(f"[*] {len(history)} tin nhóm chưa đọc:")
                for sender_name, message in history:
                    self.notify(f"[{group.name} | {sender_name}] {message}")
        self._emit("active")

    def add_group_member(self, selector, group_id=None):
        with self._lock:
            gid = group_id or self._active_group
            group = self._groups.get(gid) if gid else None
        if group is None:
            raise ValueError("Hãy mở hoặc chỉ định một nhóm trước.")

        peer = None
        if isinstance(selector, str) and len(selector) == 32:
            with self._lock:
                peer = self._peers.get(selector)
        if peer is None:
            peer = self._find_peer(selector)

        with self._lock:
            group = self._groups.get(gid)
            if group is None:
                raise ValueError("Nhóm không còn tồn tại.")
            if peer.identity in group.members:
                raise ValueError(f"{peer.name} đã ở trong nhóm.")
            history_snapshot = list(self._history.get(("group", gid), ()))
            group.members.add(peer.identity)
            group.member_names[peer.identity] = peer.name
            others = [mid for mid in group.members if mid != self.identity]
            sync_frame = self._group_sync_frame(group, "GROUP_SYNC")
            gname = group.name

        # Send GROUP_SYNC to the newly added member first so the group exists before HISTORY_SYNC arrives.
        ordered_others = [peer.identity] + [mid for mid in others if mid != peer.identity]
        new_member_synced = False
        for mid in ordered_others:
            try:
                self._send_to_peer_id(mid, sync_frame)
                if mid == peer.identity:
                    new_member_synced = True
            except (OSError, EOFError, protocol.ProtocolError):
                pass

        if new_member_synced and history_snapshot:
            self._start_worker(self._sync_group_history_to_member, peer.identity, gid, history_snapshot)

        notice = f'Đã thêm {peer.name} vào nhóm "{gname}".'
        self._record_system(("group", gid), self.identity, self.name, notice, outgoing=True)
        self._say(f"[*] {notice}")
        self._emit("groups")

    def send_group_message(self, group_id, message):
        with self._lock:
            group = self._groups.get(group_id)
            if group is None:
                raise ValueError("Nhóm không tồn tại.")
            gname = group.name
            others = [mid for mid in group.members if mid != self.identity]
            frame = self._group_sync_frame(group, "GROUP_MSG")
        msg_id = uuid.uuid4().hex
        frame.update(msg_id=msg_id, text=message)

        sent = 0
        for mid in others:
            with self._lock:
                can_reach = bool(self._chats.get(mid)) or (mid in self._peers)
            if not can_reach:
                continue
            try:
                self._send_to_peer_id(mid, frame)
                sent += 1
            except (OSError, EOFError, protocol.ProtocolError):
                pass

        safe_text = protocol.safe_display(message)
        self._record_history(("group", group_id), {
            "id": msg_id,
            "kind": "text",
            "sender_id": self.identity,
            "sender_name": self.name,
            "text": safe_text,
            "time": self._now_str(),
            "outgoing": True,
        })
        self._say(f"[{gname} | {self.name}] {safe_text}")
        if others and sent == 0:
            self._say(f"[!] Chưa gửi được tới thành viên nào đang online trong nhóm {gname}.")
        self._emit("message", {"kind": "group", "id": group_id})

    def leave_group(self, group_id=None):
        with self._lock:
            gid = group_id or self._active_group
            group = self._groups.pop(gid, None) if gid else None
            if group is None:
                raise ValueError("Hiện chưa chọn hoặc không ở trong nhóm nào.")
            self._group_inbox.pop(gid, None)
            if self._active_group == gid:
                self._active_group = None
            others = [mid for mid in group.members if mid != self.identity]
            gname = group.name
        frame = {"type": "GROUP_LEAVE", "group_id": gid}
        for mid in others:
            with self._lock:
                can_reach = bool(self._chats.get(mid)) or (mid in self._peers)
            if not can_reach:
                continue
            try:
                self._send_to_peer_id(mid, frame)
            except (OSError, EOFError, protocol.ProtocolError):
                pass
        self._say(f'[*] Đã rời nhóm "{gname}".')
        self._emit("groups")

    def send_message(self, message):
        with self._lock:
            active_group = self._active_group
            identity = self._active
            connections = list(self._chats.get(identity, ()))
            peer = self._peers.get(identity)
        if active_group is not None:
            self.send_group_message(active_group, message)
            return
        if not connections:
            raise ValueError("Hãy chọn peer bằng /chat trước.")
        sock = connections[0]
        msg_id = uuid.uuid4().hex
        try:
            self._send_frame(sock, {"type": "MSG", "msg_id": msg_id, "text": message})
        except OSError:
            self._detach_chat(identity, sock, peer.name if peer else None)
            self._close_socket(sock)
            raise
        safe_text = protocol.safe_display(message)
        self._record_history(("peer", identity), {
            "id": msg_id,
            "kind": "text",
            "sender_id": self.identity,
            "sender_name": self.name,
            "text": safe_text,
            "time": self._now_str(),
            "outgoing": True,
        })
        self._say(f"[{self.name}] {safe_text}")
        self._emit("message", {"kind": "peer", "id": identity})

    def leave(self):
        with self._lock:
            if self._active_group is not None:
                self._active_group = None
                leaving_group = True
                connections = []
            else:
                leaving_group = False
                identity = self._active
                if identity is None:
                    raise ValueError("Hiện chưa có cuộc chat nào.")
                self._active = None
                connections = self._chats.pop(identity, [])
        if leaving_group:
            self._say("[*] Đã rời khỏi khung chat nhóm.")
            self._emit("active")
            return
        for sock in connections:
            try:
                self._send_frame(sock, {"type": "BYE"})
            except OSError:
                pass
            finally:
                self._close_socket(sock)
        self._say("[*] Đã rời cuộc chat.")
        self._emit("active")

    def send_file(self, path):
        with self._lock:
            group_id = self._active_group
            peer = self._peers.get(self._active)
        if group_id is not None:
            self.send_file_to_group(group_id, path)
            return
        if peer is None:
            raise ValueError("Hãy chọn một peer đang online bằng /chat.")
        path = Path(path).expanduser()
        if not path.is_file():
            raise ValueError("Không tìm thấy file.")
        self._start_worker(self._send_file, peer, path, None, None, None, None)

    def send_file_to_peer(self, peer_id, path, *, display_name=None, cleanup_path=None):
        peer_id = protocol.peer_id(peer_id)
        with self._lock:
            peer = self._peers.get(peer_id)
        if peer is None:
            if cleanup_path is not None:
                Path(cleanup_path).unlink(missing_ok=True)
            raise ValueError("Peer hiện đã offline.")
        path = Path(path).expanduser()
        if not path.is_file():
            if cleanup_path is not None:
                Path(cleanup_path).unlink(missing_ok=True)
            raise ValueError("Không tìm thấy file.")
        filename = self._file_name(display_name or path.name)
        cleanup_ref = {"remaining": 1, "lock": threading.Lock(), "path": Path(cleanup_path)} if cleanup_path else None
        if not self._start_worker(self._send_file, peer, path, filename, None, cleanup_ref, None):
            if cleanup_path is not None:
                Path(cleanup_path).unlink(missing_ok=True)
            raise OSError("Ứng dụng đang đóng")

    def send_file_to_group(self, group_id, path, *, display_name=None, cleanup_path=None):
        with self._lock:
            group = self._groups.get(group_id)
            if group is None:
                peers = []
            else:
                peers = [self._peers[mid] for mid in group.members
                         if mid != self.identity and mid in self._peers]
        if group is None:
            if cleanup_path is not None:
                Path(cleanup_path).unlink(missing_ok=True)
            raise ValueError("Nhóm không tồn tại.")
        if not peers:
            if cleanup_path is not None:
                Path(cleanup_path).unlink(missing_ok=True)
            raise ValueError("Chưa có thành viên nào khác đang online trong nhóm.")
        path = Path(path).expanduser()
        if not path.is_file():
            if cleanup_path is not None:
                Path(cleanup_path).unlink(missing_ok=True)
            raise ValueError("Không tìm thấy file.")
        filename = self._file_name(display_name or path.name)
        size = path.stat().st_size
        transfer_id = uuid.uuid4().hex
        self._record_history(("group", group_id), {
            "id": transfer_id,
            "kind": "file",
            "sender_id": self.identity,
            "sender_name": self.name,
            "text": f"Đã gửi file {protocol.safe_display(filename)}",
            "file_name": protocol.safe_display(filename),
            "file_size": size,
            "transfer_id": transfer_id,
            "time": self._now_str(),
            "outgoing": True,
        })
        self._emit("message", {"kind": "group", "id": group_id})

        cleanup_ref = ({"remaining": len(peers), "lock": threading.Lock(), "path": Path(cleanup_path)}
                       if cleanup_path else None)
        for peer in peers:
            started = self._start_worker(
                self._send_file, peer, path, filename, group_id, cleanup_ref, False, transfer_id
            )
            if not started and cleanup_ref is not None:
                self._release_cleanup(cleanup_ref)

    @staticmethod
    def _release_cleanup(cleanup_ref):
        if cleanup_ref is None:
            return
        should_delete = False
        with cleanup_ref["lock"]:
            cleanup_ref["remaining"] -= 1
            if cleanup_ref["remaining"] <= 0:
                should_delete = True
        if should_delete:
            cleanup_ref["path"].unlink(missing_ok=True)

    def _progress(self, label, done, size, previous):
        percent = min(99, done * 100 // size) if size else 0
        step = percent // 10 * 10
        if step > previous:
            self._say(f"[*] {label} — {step}%")
            return step
        return previous

    def _put_transfer_locked(self, transfer_id, entry):
        self._transfers[transfer_id] = entry
        while len(self._transfers) > 100:
            victim = next(
                (tid for tid, t in self._transfers.items()
                 if tid != transfer_id and t.get("status") in ("done", "error")),
                None,
            )
            if victim is None:
                victim = next((tid for tid in self._transfers if tid != transfer_id), None)
            if victim is None:
                break
            self._transfers.pop(victim, None)

    def _update_transfer(self, transfer_id, **fields):
        with self._lock:
            entry = self._transfers.get(transfer_id)
            if entry is not None:
                entry.update(fields)
        self._emit("transfer", {"id": transfer_id})

    def _send_file(self, peer, path, display_name=None, group_id=None, cleanup_ref=None, record_in_history=True, file_id=None):
        raw_name = display_name or path.name
        label = f"Gửi {protocol.safe_display(raw_name)} cho {peer.name}"
        sock = None
        transfer_id = uuid.uuid4().hex
        hist_id = file_id or transfer_id
        try:
            filename = self._file_name(raw_name)
            with path.open("rb") as source:
                size = os.fstat(source.fileno()).st_size
                with self._lock:
                    self._put_transfer_locked(transfer_id, {
                        "id": transfer_id,
                        "direction": "send",
                        "peer_id": peer.identity,
                        "peer_name": peer.name,
                        "group_id": group_id,
                        "filename": protocol.safe_display(filename),
                        "size": size,
                        "done": 0,
                        "percent": 0,
                        "status": "sending",
                        "saved_name": None,
                        "error": None,
                        "time": self._now_str(),
                    })
                if record_in_history is not False and group_id is None:
                    self._record_history(("peer", peer.identity), {
                        "id": hist_id,
                        "kind": "file",
                        "sender_id": self.identity,
                        "sender_name": self.name,
                        "text": f"Đã gửi file {protocol.safe_display(filename)}",
                        "file_name": protocol.safe_display(filename),
                        "file_size": size,
                        "transfer_id": transfer_id,
                        "time": self._now_str(),
                        "outgoing": True,
                    })
                self._emit("transfer", {"id": transfer_id})

                sock = self._connect(peer)
                sock.settimeout(FILE_TIMEOUT)
                record = self._identity_frame("FILE", peer.identity)
                record.update(filename=filename, size=size, msg_id=hist_id)
                if group_id is not None:
                    record["group_id"] = group_id
                protocol.send_frame(sock, record)
                done = 0
                step = self._progress(label, done, size, -1)
                while done < size:
                    chunk = source.read(min(protocol.CHUNK_SIZE, size - done))
                    if not chunk:
                        raise OSError("Kích thước file đã giảm trong lúc truyền")
                    sock.sendall(chunk)
                    done += len(chunk)
                    new_step = self._progress(label, done, size, step)
                    if new_step != step or done == size:
                        pct = min(99, done * 100 // size) if size else 99
                        self._update_transfer(transfer_id, done=done, percent=pct)
                    step = new_step
                result = protocol.recv_frame(sock)
                if not result or result.get("type") != "SAVED":
                    raise protocol.ProtocolError("Bên nhận chưa xác nhận lưu được file")
            self._update_transfer(transfer_id, done=size, percent=100, status="done")
            self._say(f"[*] {label} — 100% (đã lưu ở máy nhận).")
        except (OSError, EOFError, protocol.ProtocolError) as exc:
            self._update_transfer(transfer_id, status="error", error=str(exc))
            if not self._stop.is_set():
                self._say(f"[!] {label} thất bại: {exc}")
        finally:
            if sock is not None:
                self._close_socket(sock)
            self._release_cleanup(cleanup_ref)

    @staticmethod
    def _file_name(name):
        if (not isinstance(name, str) or not 1 <= len(name) <= 180
                or not name.isprintable() or name.endswith((".", " "))
                or any(char in name for char in r'<>:"/\|?*')):
            raise protocol.ProtocolError("Tên file không hợp lệ")
        is_reserved = getattr(ntpath, 'isreserved', None)
        reserved = is_reserved(name) if is_reserved else PureWindowsPath(name).is_reserved()
        if reserved:
            raise protocol.ProtocolError("Tên file dành riêng cho hệ điều hành")
        return name

    def _publish_file(self, temporary, filename):
        path = self.downloads / filename
        for index in range(10000):
            candidate = path if index == 0 else path.with_name(f"{path.stem} ({index}){path.suffix}")
            try:
                with candidate.open("xb"):
                    pass
            except FileExistsError:
                continue
            try:
                temporary.replace(candidate)
            except OSError:
                candidate.unlink(missing_ok=True)
                raise
            return candidate
        raise OSError("Không tìm được tên file chưa tồn tại")

    def _receive_file(self, sock, record, identity, name):
        size = record.get("size")
        if type(size) is not int or size < 0:
            raise protocol.ProtocolError("Kích thước file không hợp lệ")
        filename = self._file_name(record.get("filename"))
        raw_gid = record.get("group_id")
        group_id = protocol.group_id(raw_gid) if raw_gid is not None else None
        msg_id = record.get("msg_id")
        if msg_id is not None and (not isinstance(msg_id, str) or not 1 <= len(msg_id) <= 64):
            raise protocol.ProtocolError("Mã tệp không hợp lệ")
        label = f"Nhận {filename} từ {name}"
        self.downloads.mkdir(parents=True, exist_ok=True)
        temporary = None
        transfer_id = uuid.uuid4().hex
        hist_id = msg_id or transfer_id
        with self._lock:
            self._put_transfer_locked(transfer_id, {
                "id": transfer_id,
                "direction": "receive",
                "peer_id": identity,
                "peer_name": name,
                "group_id": group_id,
                "filename": protocol.safe_display(filename),
                "size": size,
                "done": 0,
                "percent": 0,
                "status": "receiving",
                "saved_name": None,
                "error": None,
                "time": self._now_str(),
            })
            is_group_member = bool(group_id and group_id in self._groups)
        target_key = ("group", group_id) if is_group_member else ("peer", identity)
        self._record_history(target_key, {
            "id": hist_id,
            "kind": "file",
            "sender_id": identity,
            "sender_name": name,
            "text": f"Đã gửi file {protocol.safe_display(filename)}",
            "file_name": protocol.safe_display(filename),
            "file_size": size,
            "transfer_id": transfer_id,
            "saved_name": None,
            "time": self._now_str(),
            "outgoing": False,
        })
        self._emit("message", {"kind": target_key[0], "id": target_key[1]})
        try:
            with tempfile.NamedTemporaryFile(
                dir=self.downloads, prefix=".incoming-", suffix=".part", delete=False,
            ) as target:
                temporary = Path(target.name)
                done = 0
                step = self._progress(label, done, size, -1)
                while done < size:
                    chunk = sock.recv(min(protocol.CHUNK_SIZE, size - done))
                    if not chunk:
                        raise EOFError("Mất kết nối trước khi nhận đủ file")
                    target.write(chunk)
                    done += len(chunk)
                    new_step = self._progress(label, done, size, step)
                    if new_step != step or done == size:
                        pct = min(99, done * 100 // size) if size else 99
                        self._update_transfer(transfer_id, done=done, percent=pct)
                    step = new_step
            destination = self._publish_file(temporary, filename)
            with self._lock:
                for item in self._history.get(target_key, ()):
                    if item.get("id") == hist_id:
                        item["saved_name"] = destination.name
            self._update_transfer(transfer_id, done=size, percent=100, status="done", saved_name=destination.name)
            self._say(f"[*] {label} — 100% ({destination}).")
            protocol.send_frame(sock, {"type": "SAVED"})
            self._emit("message", {"kind": target_key[0], "id": target_key[1]})
        except Exception as exc:
            self._update_transfer(transfer_id, status="error", error=str(exc))
            raise
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def get_state(self):
        with self._lock:
            known_peer_ids = set(self._peers) | set(self._inbox)
            for key_kind, key_id in self._history:
                if key_kind == "peer":
                    known_peer_ids.add(key_id)
            peers_list = []
            for pid in known_peer_ids:
                online_peer = self._peers.get(pid)
                last_ep = self._peer_endpoints.get(pid, ("", 0))
                history = self._history.get(("peer", pid), ())
                last_item = history[-1] if history else None
                peers_list.append({
                    "id": pid,
                    "name": online_peer.name if online_peer else self._known_names.get(pid, pid[:8]),
                    "address": online_peer.address if online_peer else last_ep[0],
                    "port": online_peer.port if online_peer else last_ep[1],
                    "status": online_peer.status if online_peer else "offline",
                    "online": online_peer is not None,
                    "unread": len(self._inbox.get(pid, ())),
                    "last_message": last_item["text"] if last_item else "",
                    "last_time": last_item["time"] if last_item else "",
                })
            peers_list.sort(key=lambda p: (not p["online"], p["name"].casefold(), p["id"]))

            groups_list = []
            for gid, group in self._groups.items():
                history = self._history.get(("group", gid), ())
                last_item = history[-1] if history else None
                members = []
                for mid in sorted(group.members, key=lambda m: (m != self.identity, group.member_names.get(m, m).casefold())):
                    online = (mid == self.identity) or (mid in self._peers)
                    mname = self.name if mid == self.identity else (
                        self._peers[mid].name if mid in self._peers else group.member_names.get(mid, self._known_names.get(mid, mid[:8]))
                    )
                    members.append({"id": mid, "name": mname, "online": online})
                groups_list.append({
                    "id": gid,
                    "name": group.name,
                    "members": members,
                    "unread": len(self._group_inbox.get(gid, ())),
                    "last_message": last_item["text"] if last_item else "",
                    "last_time": last_item["time"] if last_item else "",
                })
            groups_list.sort(key=lambda g: (g["name"].casefold(), g["id"]))

            active = {"kind": None, "id": None}
            if self._active_group is not None:
                active = {"kind": "group", "id": self._active_group}
            elif self._active is not None:
                active = {"kind": "peer", "id": self._active}

            history_out = {}
            for (hkind, hid), items in self._history.items():
                history_out[f"{hkind}:{hid}"] = [dict(item) for item in items]

            transfers = {tid: dict(t) for tid, t in self._transfers.items()}
            logs = list(self._logs)

            return {
                "me": {
                    "id": self.identity,
                    "name": self.name,
                    "port": self.port,
                    "udp_port": self.udp_port,
                    "broadcast": self.broadcast,
                    "status": self._status,
                    "downloads": str(self.downloads),
                },
                "peers": peers_list,
                "groups": groups_list,
                "active": active,
                "history": history_out,
                "transfers": transfers,
                "logs": logs,
            }
