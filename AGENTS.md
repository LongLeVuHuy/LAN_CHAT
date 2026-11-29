# AGENTS.md

Guidance for coding agents working in this repository (`LAN_CHAT`).

## 1. Project Overview & Core Constraints

- **Architecture**: Peer-to-peer (P2P) IPv4 LAN chat and file-transfer application in Python 3.11+.
  - **Discovery**: UDP Broadcast (`HELLO` presence frames on `--udp-port`, default `9999`) with automatic subnet broadcast detection (`--bcast auto`).
  - **Messaging & History Sync**: Direct TCP connections (`--port`, default `5000`) with smart same-IP reconnect matching, chunked `HISTORY_SYNC`, group leave/re-add, and group history replay for new/re-added members.
  - **File Transfer**: Dedicated TCP connection per transfer so 1-1 and group chats stay unblocked; received files are saved to `--downloads` (default `downloads/`).
- **No Database / RAM-Only Conversation State**: Chat history (`LanChat._history`), unread inboxes (`_inbox`, `_group_inbox`), peer state (`_peers`), and group state (`_groups`) live strictly in memory while at least one peer stays active. Do **not** introduce SQLite, external databases, or disk persistence for chat logs unless explicitly requested. Received binary files still save to `downloads/` as expected.
- **Minimal Dependencies**:
  - `protocol.py`, `peer.py`, `gui.py`, and `ui.html` rely solely on the Python standard library and vanilla HTML/CSS/JS.
  - `lanchat.py` uses `prompt_toolkit` (see `requirements.txt`).
  - Never add new third-party dependencies without explicit user approval.

## 2. Repository Map

| File | Responsibility |
|---|---|
| `protocol.py` | 4-byte big-endian length-prefixed UTF-8 JSON framing (`MAX_FRAME = 64 KiB`, `CHUNK_SIZE = 64 KiB`), `HELLO` UDP presence encode/decode, peer/group/filename validators (`ProtocolError`). |
| `peer.py` | `LanChat` core: subnet broadcast detection, UDP discovery & expiry, smart IP reconnect matching, TCP 1-1 & group messaging, chunked `HISTORY_SYNC`, separate TCP file transfers, thread safety via `self._lock`, `self._send_locks`, and `self._output_lock`. |
| `gui.py` | Local `127.0.0.1` HTTP + SSE server (`GuiBridge`, `GuiServer`) bridging `LanChat` state and actions to the web UI, supporting live UDP/TCP network reconfiguration (`POST /api/start` with `restart`) and clean process shutdown (`POST /api/quit`). |
| `ui.html` | Single-file responsive web frontend (LAN notice & custom UDP broadcast/TCP port modal, 1-1 chat, group chat, live member modal, drag-and-drop file upload, socket log drawer, `"Tắt chat"` exit flow). |
| `lanchat.py` | Console CLI entry point (`prompt_toolkit`), supporting `--gui` to launch the web UI. |
| `README.md` / `giai_thich_he_thong.md` / `bao_cao.tex` | Vietnamese documentation and project report. |

## 3. Common Commands

**Syntax check:**
- Windows (PowerShell): `.\.venv\Scripts\python.exe -m py_compile protocol.py peer.py gui.py lanchat.py`
- Linux (bash): `./.venv/bin/python -m py_compile protocol.py peer.py gui.py lanchat.py`

**Launch Web GUI:**
- Windows: `.\.venv\Scripts\python.exe gui.py --name <Ten>`
- Linux: `./.venv/bin/python gui.py --name <Ten>`

**Launch Console CLI:**
- Windows: `.\.venv\Scripts\python.exe lanchat.py --name <Ten>`
- Linux: `./.venv/bin/python lanchat.py --name <Ten>`

## 4. Coding Conventions & Guardrails

- **No hardcoded local paths**: Keep all paths relative or derived dynamically (`Path(__file__)`, `Path(downloads)`, etc.) so the repository remains portable across machines and GitHub clones.
- **Boundary validation**: Validate all untrusted network frames, IDs, names, history items, and file paths in `protocol.py` / `_read_chat` / `_validate_history_item` / `_receive_file` before mutating state or touching the filesystem.
- **Frame size limit**: Respect `protocol.MAX_FRAME` (`64 KiB`) on all TCP JSON frames; chunk large sync payloads (such as `HISTORY_SYNC`) across multiple frames rather than raising `MAX_FRAME` arbitrarily.
- **Multi-window local testing**: Keep concurrent peers on the same IP (`127.0.0.1` with different `--port` values) working cleanly without colliding history across active online windows.
- **Thread safety**: Guard shared `LanChat` state with `self._lock`, serialize writes per TCP socket with `self._send_locks`, serialize console/UI notifications with `self._output_lock`, and avoid holding `self._lock` across blocking socket I/O.
- **Language**: Keep user-facing logs, CLI prompts, error messages, and UI strings in Vietnamese.
- **Code minimization (`/ponytail`)**: Make the smallest complete change that solves the task. Avoid speculative abstractions or unused config.

## 5. Global Skills Workflow

Verified via `/skill-manager` (`56` healthy skills, `0` conflicts):

| Skill | When to Use |
|---|---|
| `/brainstorming` | Clarify requirements, weigh approaches, and obtain design approval before writing product code for new features. |
| `/ponytail` (and `/ponytail-review`, `/ponytail-audit`) | Keep implementations minimal, remove bloat, and perform focused quality reviews. |
| `/graphify` | Build or query a structural knowledge graph (`graphify-out/graph.html`, `graph.json`, `GRAPH_REPORT.md` are tracked; local caches are gitignored). |
| `/writing-plans` & `/executing-plans` | Produce and execute step-by-step implementation plans after design approval. |
| `/python-anti-patterns`, `/python-code-style` | Follow Python idioms and clean structure. |
| `/systematic-debugging` & `/verification-before-completion` | Trace root causes before fixing bugs and verify behavior after final edits before claiming completion. |
| `/skill-manager` | Inspect, check status, or audit installed global skills via `skill_manager.py list|status|audit`. |
