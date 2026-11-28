"""Regression checks for TCP framing and multi-peer LAN Chat behavior."""

import ipaddress
import json
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import gui
import lanchat
import peer
import protocol
from peer import LanChat


class ProtocolTests(unittest.TestCase):
    def test_fragmented_and_adjacent_frames(self):
        text = "Chào Việt Nam"
        first = json.dumps({"type": "MSG", "text": text}, ensure_ascii=False).encode()
        reader, writer = socket.socketpair()
        with reader, writer:
            reader.settimeout(2)

            def send_fragments():
                packet = protocol.HEADER.pack(len(first)) + first
                for index in range(0, len(packet), 3):
                    writer.sendall(packet[index:index + 3])
                protocol.send_frame(writer, {"type": "BYE"})
                writer.shutdown(socket.SHUT_WR)

            thread = threading.Thread(target=send_fragments)
            thread.start()
            self.assertEqual(protocol.recv_frame(reader), {"type": "MSG", "text": text})
            self.assertEqual(protocol.recv_frame(reader), {"type": "BYE"})
            self.assertIsNone(protocol.recv_frame(reader))
            thread.join()

    def test_truncated_frame_and_invalid_length(self):
        reader, writer = socket.socketpair()
        with reader, writer:
            writer.sendall(protocol.HEADER.pack(10) + b"{}")
            writer.shutdown(socket.SHUT_WR)
            with self.assertRaises(EOFError):
                protocol.recv_frame(reader)
        reader, writer = socket.socketpair()
        with reader, writer:
            writer.sendall(protocol.HEADER.pack(protocol.MAX_FRAME + 1))
            with self.assertRaises(protocol.ProtocolError):
                protocol.recv_frame(reader)

    def test_peer_and_filename_validation(self):
        identity = uuid.uuid4().hex
        presence = protocol.encode_presence(identity, "Quân", 5001, "away")
        self.assertEqual(protocol.decode_presence(presence), (identity, "Quân", 5001, "away"))
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_presence(b'{"v": 1, "type": "HELLO", "port": 99999}')
        for filename in ("../lost.txt", r"..\lost.txt", "CON", "payload:stream", "."):
            with self.subTest(filename=filename), self.assertRaises(protocol.ProtocolError):
                LanChat._file_name(filename)

    def test_group_validation(self):
        gid = uuid.uuid4().hex
        self.assertEqual(protocol.group_id(gid), gid)
        self.assertEqual(protocol.group_name("Nhóm Đồ Án 1"), "Nhóm Đồ Án 1")
        with self.assertRaises(protocol.ProtocolError):
            protocol.group_id("invalid-group-id")
        for bad in ("", "  abc", "a" * 41, "line\nbreak"):
            with self.subTest(bad=bad), self.assertRaises(protocol.ProtocolError):
                protocol.group_name(bad)

    def test_broadcast_selection_and_parsing(self):
        hotspot = [(ipaddress.IPv4Address("172.20.10.3"), ipaddress.IPv4Address("255.255.255.240"))]
        self.assertEqual(peer.select_broadcast_address(hotspot, "172.20.10.3"), "172.20.10.15")

        multi_nic = [
            (ipaddress.IPv4Address("127.0.0.1"), ipaddress.IPv4Address("255.0.0.0")),
            (ipaddress.IPv4Address("169.254.10.2"), ipaddress.IPv4Address("255.255.0.0")),
            (ipaddress.IPv4Address("172.29.112.1"), ipaddress.IPv4Address("255.255.240.0")),
            (ipaddress.IPv4Address("192.168.1.10"), ipaddress.IPv4Address("255.255.255.0")),
        ]
        self.assertEqual(peer.select_broadcast_address(multi_nic, "192.168.1.10"), "192.168.1.255")

        campus = [(ipaddress.IPv4Address("10.232.10.172"), ipaddress.IPv4Address("255.255.0.0"))]
        self.assertEqual(peer.select_broadcast_address(campus), "10.232.255.255")

        vpn_and_apipa = [
            (ipaddress.IPv4Address("169.254.1.5"), ipaddress.IPv4Address("255.255.0.0")),
            (ipaddress.IPv4Address("10.8.0.2"), ipaddress.IPv4Address("255.255.255.255")),
        ]
        self.assertEqual(peer.select_broadcast_address(vpn_and_apipa), "127.255.255.255")
        self.assertEqual(peer.select_broadcast_address([], "192.168.1.50"), "255.255.255.255")

        self.assertEqual(peer.parse_broadcast_arg("auto"), peer.AUTO_BROADCAST)
        self.assertEqual(peer.parse_broadcast_arg(" AUTO "), peer.AUTO_BROADCAST)
        self.assertEqual(peer.parse_broadcast_arg(""), peer.AUTO_BROADCAST)
        self.assertEqual(peer.parse_broadcast_arg("192.168.1.255"), "192.168.1.255")
        with self.assertRaises(ValueError):
            peer.parse_broadcast_arg("not-an-ip")


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.logs = {}
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reservation:
            reservation.bind(("", 0))
            self.udp_port = reservation.getsockname()[1]

    def peer(self, name):
        log = self.logs[name] = []
        app = LanChat(name, 0, self.udp_port, "127.255.255.255", self.root / name, log.append)
        self.addCleanup(app.close)
        app.start()
        return app

    def wait_for(self, predicate, timeout=7):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.025)
        self.fail(f"Hết thời gian chờ. Nhật ký: {self.logs!r}")

    def sees(self, name, snippet):
        return any(snippet in line for line in self.logs[name])

    def test_discovery_status_unread_chat_and_expiry(self):
        an = self.peer("An")
        binh = self.peer("Bình")
        chi = self.peer("Chi")
        self.wait_for(lambda: self.sees("An", "Bình đã xuất hiện")
                      and self.sees("Bình", "Chi đã xuất hiện")
                      and self.sees("Chi", "An đã xuất hiện"))
        binh.set_status("away")
        self.wait_for(lambda: an._find_peer("Bình").status == "away")
        an.list_peers()
        self.assertTrue(self.sees("An", "1. Bình"))
        an.open_chat("1")
        binh.open_chat("Chi")
        an.send_message("Đây là tin thứ nhất.")
        an.send_message("Đây là tin thứ hai.")
        self.wait_for(lambda: self.sees("Bình", "Tin mới từ An (2 chưa đọc)"))
        binh.open_chat("An")
        self.assertTrue(self.sees("Bình", "[An] Đây là tin thứ nhất."))
        self.assertTrue(self.sees("Bình", "[An] Đây là tin thứ hai."))
        binh.send_message("Bình đã đọc.")
        self.wait_for(lambda: self.sees("An", "[Bình] Bình đã đọc."))
        an.leave()
        self.wait_for(lambda: self.sees("Bình", "đóng kết nối chat với An"))
        chi.close()
        self.wait_for(lambda: self.sees("An", "Chi đã offline"), timeout=12)
        with self.assertRaisesRegex(ValueError, "online"):
            an.open_chat("Chi")

    def test_transfer_success_collision_and_chat_during_interruption(self):
        an = self.peer("An")
        binh = self.peer("Bình")
        self.wait_for(lambda: self.sees("An", "Bình đã xuất hiện")
                      and self.sees("Bình", "An đã xuất hiện"))
        an.open_chat("Bình")
        source = self.root / "tệp thử.bin"
        payload = bytes(range(256)) * 2560
        source.write_bytes(payload)
        binh.downloads.mkdir()
        existing = binh.downloads / source.name
        existing.write_bytes(b"previous")
        an.send_file(source)
        self.wait_for(lambda: self.sees("An", "100% (đã lưu"))
        self.assertEqual(existing.read_bytes(), b"previous")
        self.assertEqual((binh.downloads / "tệp thử (1).bin").read_bytes(), payload)
        empty = self.root / "rỗng.txt"
        empty.touch()
        an.send_file(empty)
        self.wait_for(lambda: self.sees("An", "Gửi rỗng.txt cho Bình — 100%"))
        self.assertEqual((binh.downloads / empty.name).read_bytes(), b"")
        with self.assertRaisesRegex(ValueError, "Không tìm thấy"):
            an.send_file(self.root / "missing.bin")

        with socket.create_connection(("127.0.0.1", binh.port), timeout=3) as attachment:
            protocol.send_frame(attachment, {"v": 1, "type": "FILE", "id": an.identity,
                                             "name": "An", "target": binh.identity,
                                             "filename": "dở.bin", "size": 100000})
            attachment.sendall(b"partial")
            self.wait_for(lambda: self.sees("Bình", "Nhận dở.bin từ An — 0%"))
            binh.open_chat("An")
            an.send_message("Chat vẫn chạy khi file đang nhận.")
            self.wait_for(lambda: self.sees("Bình", "[An] Chat vẫn chạy khi file đang nhận."))
            binh.send_message("Đã nhận được tin trong khi truyền.")
            self.wait_for(lambda: self.sees("An", "Đã nhận được tin trong khi truyền."))
        self.wait_for(lambda: self.sees("Bình", "Mất kết nối trước khi nhận đủ file"))
        self.assertFalse((binh.downloads / "dở.bin").exists())
        self.assertEqual(list(binh.downloads.glob("*.part")), [])

    def test_group_chat_and_file_transfer(self):
        an = self.peer("An")
        binh = self.peer("Bình")
        chi = self.peer("Chi")
        self.wait_for(lambda: self.sees("An", "Bình đã xuất hiện")
                      and self.sees("An", "Chi đã xuất hiện")
                      and self.sees("Bình", "An đã xuất hiện")
                      and self.sees("Chi", "An đã xuất hiện"))

        group = an.create_group("Nhóm Mạng", ["Bình"])
        self.wait_for(lambda: self.sees("Bình", 'thêm bạn vào nhóm "Nhóm Mạng"'))

        an.send_message("Chào nhóm nhé!")
        self.wait_for(lambda: self.sees("Bình", "Tin nhóm mới [Nhóm Mạng] từ An (1 chưa đọc)"))

        binh.open_group("Nhóm Mạng")
        self.assertTrue(self.sees("Bình", "[Nhóm Mạng | An] Chào nhóm nhé!"))
        binh.send_message("Bình đã vào nhóm.")
        self.wait_for(lambda: self.sees("An", "[Nhóm Mạng | Bình] Bình đã vào nhóm."))

        an.add_group_member("Chi", group_id=group.group_id)
        self.wait_for(lambda: self.sees("Chi", 'thêm bạn vào nhóm "Nhóm Mạng"'))
        chi.open_group("Nhóm Mạng")
        chi.send_message("Chi điểm danh!")
        self.wait_for(lambda: self.sees("An", "[Nhóm Mạng | Chi] Chi điểm danh!")
                      and self.sees("Bình", "[Nhóm Mạng | Chi] Chi điểm danh!"))

        sample = self.root / "tailieu.txt"
        content = b"LAN Chat Group File Transfer!" * 128
        sample.write_bytes(content)
        an.send_file_to_group(group.group_id, sample)
        self.wait_for(lambda: (binh.downloads / "tailieu.txt").is_file()
                      and (chi.downloads / "tailieu.txt").is_file()
                      and self.sees("An", "Gửi tailieu.txt cho Bình — 100%")
                      and self.sees("An", "Gửi tailieu.txt cho Chi — 100%"))
        self.assertEqual((binh.downloads / "tailieu.txt").read_bytes(), content)
        self.assertEqual((chi.downloads / "tailieu.txt").read_bytes(), content)

        binh.leave_group(group.group_id)
        self.wait_for(lambda: self.sees("An", 'Bình đã rời nhóm "Nhóm Mạng"')
                      and self.sees("Chi", 'Bình đã rời nhóm "Nhóm Mạng"'))
        self.assertNotIn(binh.identity, [m["id"] for m in an.get_state()["groups"][0]["members"]])

    def test_cli_group_commands(self):
        an = self.peer("An")
        binh = self.peer("Bình")
        self.wait_for(lambda: self.sees("An", "Bình đã xuất hiện")
                      and self.sees("Bình", "An đã xuất hiện"))
        self.assertTrue(lanchat.handle_line(an, '/group create "Nhóm 1" Bình'))
        self.wait_for(lambda: self.sees("Bình", 'thêm bạn vào nhóm "Nhóm 1"'))
        self.assertTrue(lanchat.handle_line(an, "/groups"))
        self.assertTrue(self.sees("An", "1. Nhóm 1 (2 thành viên)"))
        self.assertTrue(lanchat.handle_line(binh, "/groups"))
        self.assertTrue(lanchat.handle_line(binh, "/group open 1"))
        self.assertTrue(lanchat.handle_line(binh, "Xin chào qua CLI"))
        self.wait_for(lambda: self.sees("An", "[Nhóm 1 | Bình] Xin chào qua CLI"))
        self.assertTrue(lanchat.handle_line(binh, "/group leave"))
        self.wait_for(lambda: self.sees("An", 'Bình đã rời nhóm "Nhóm 1"'))

    def test_peer_restart_same_endpoint_merges_without_duplicate(self):
        huy = self.peer("Huy")
        an1_log = self.logs["An1"] = []
        an1 = LanChat("An", 0, self.udp_port, "127.255.255.255", self.root / "An1", an1_log.append)
        an1.start()
        an_port = an1.port
        self.wait_for(lambda: self.sees("Huy", "An đã xuất hiện")
                      and any("Huy đã xuất hiện" in line for line in an1_log))
        an1.open_chat("Huy")
        an1.send_message("xin chao")
        self.wait_for(lambda: self.sees("Huy", "Tin mới từ An (1 chưa đọc)"))
        an1.close()

        an2_log = self.logs["An2"] = []
        an2 = LanChat("An", an_port, self.udp_port, "127.255.255.255", self.root / "An2", an2_log.append)
        self.addCleanup(an2.close)
        an2.start()
        self.wait_for(lambda: any("Huy đã xuất hiện" in line for line in an2_log)
                      and huy._find_peer("An").identity == an2.identity)
        an2.open_chat("Huy")
        an2.send_message("hello Huy")
        self.wait_for(lambda: self.sees("Huy", "Tin mới từ An (2 chưa đọc)"))

        state = huy.get_state()
        an_peers = [p for p in state["peers"] if p["name"] == "An"]
        self.assertEqual(len(an_peers), 1)
        self.assertTrue(an_peers[0]["online"])
        self.assertEqual(an_peers[0]["id"], an2.identity)
        texts = [m["text"] for m in state["history"][f"peer:{an2.identity}"]]
        self.assertEqual(texts, ["xin chao", "hello Huy"])

    def test_auto_broadcast_discovery_and_chat(self):
        an_log = self.logs["AnAuto"] = []
        binh_log = self.logs["BinhAuto"] = []
        an = LanChat("An", 0, self.udp_port, peer.AUTO_BROADCAST, self.root / "AnAuto", an_log.append)
        binh = LanChat("Bình", 0, self.udp_port, peer.AUTO_BROADCAST, self.root / "BinhAuto", binh_log.append)
        self.addCleanup(an.close)
        self.addCleanup(binh.close)
        an.start()
        binh.start()

        self.wait_for(lambda: any("Bình đã xuất hiện" in line for line in an_log)
                      and any("An đã xuất hiện" in line for line in binh_log))
        an.open_chat("Bình")
        an.send_message("Tự động dò broadcast thành công!")
        self.wait_for(lambda: any("Tin mới từ An" in line for line in binh_log))


class GuiTests(unittest.TestCase):
    def test_gui_server_endpoints(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        app = LanChat("Quan", 0, 0, "127.255.255.255", temp.name, lambda _: None)
        app.start()
        self.addCleanup(app.close)

        bridge = gui.GuiBridge({
            "name": app.name,
            "port": app.port,
            "udp_port": app.udp_port,
            "broadcast": app.broadcast,
            "downloads": str(app.downloads),
        }, app=app)
        server = gui.GuiServer(bridge, ui_port=0)
        url = server.start()
        self.addCleanup(server.close)

        with urllib.request.urlopen(url + "/") as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("LAN Chat", html)

        with urllib.request.urlopen(url + "/api/state") as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(payload["started"])
            self.assertEqual(payload["state"]["me"]["name"], "Quan")

        req = urllib.request.Request(
            url + "/api/status",
            data=json.dumps({"status": "away"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["state"]["state"]["me"]["status"], "away")

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(url + "/api/downloads/..%2Fpeer.py")
        self.assertIn(ctx.exception.code, (400, 404))

    def test_gui_start_auto_and_invalid_broadcast(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as tcp_res:
            tcp_res.bind(("", 0))
            tcp_port = tcp_res.getsockname()[1]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reservation:
            reservation.bind(("", 0))
            udp_port = reservation.getsockname()[1]

        bridge = gui.GuiBridge({
            "name": "",
            "port": tcp_port,
            "udp_port": udp_port,
            "broadcast": peer.AUTO_BROADCAST,
            "downloads": temp.name,
        })
        server = gui.GuiServer(bridge, ui_port=0)
        url = server.start()
        self.addCleanup(server.close)

        with urllib.request.urlopen(url + "/api/state") as resp:
            snapshot = json.loads(resp.read().decode("utf-8"))
            self.assertFalse(snapshot["started"])
            self.assertEqual(snapshot["defaults"]["broadcast"], peer.AUTO_BROADCAST)
            self.assertTrue(snapshot["defaults"]["detected_broadcast"])

        bad_req = urllib.request.Request(
            url + "/api/start",
            data=json.dumps({
                "name": "Quan",
                "port": tcp_port,
                "udp_port": udp_port,
                "broadcast": "invalid-ip",
                "downloads": temp.name,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(bad_req)
        self.assertEqual(ctx.exception.code, 400)

        ok_req = urllib.request.Request(
            url + "/api/start",
            data=json.dumps({
                "name": "Quan",
                "port": tcp_port,
                "udp_port": udp_port,
                "broadcast": "auto",
                "downloads": temp.name,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(ok_req) as resp:
            started = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(started["started"])
            self.assertEqual(started["defaults"]["broadcast"], peer.AUTO_BROADCAST)
            self.assertEqual(started["state"]["me"]["broadcast"], peer.detect_broadcast_address())


if __name__ == "__main__":
    unittest.main()
