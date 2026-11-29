# Graph Report - LAN_CHAT  (2026-11-29)

## Corpus Check
- Corpus is ~20,225 words - fits in a single context window. You may not need a graph.

## Summary
- 261 nodes · 597 edges · 15 communities (10 shown, 5 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 29 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- LanChat Core & Discovery
- Broadcast & Stdlib Modules
- Project Report & Architecture
- TCP Framing & History Sync
- Web UI Frontend (ui.html)
- Console CLI & Entrypoints
- GuiBridge State & Lifecycle
- HTTP & SSE Request Handlers
- Protocol Guardrails & Matching
- P2P Architecture & File Transfer
- Multi-Window Port Allocation
- UDP Broadcast Addressing
- Thread Safety & Lock Discipline
- Console CLI Commands
- External CLI Dependency

## God Nodes (most connected - your core abstractions)
1. `LanChat` - 72 edges
2. `ProtocolError` - 19 edges
3. `GuiBridge` - 14 edges
4. `LAN Chat & File Sharing Assignment Brief` - 11 edges
5. `run_gui()` - 10 edges
6. `detect_broadcast_address()` - 10 edges
7. `renderSnapshot()` - 10 edges
8. `main()` - 9 edges
9. `parse_broadcast_arg()` - 9 edges
10. `peer_id()` - 9 edges

## Surprising Connections (you probably didn't know these)
- `GuiBridge` --uses--> `LanChat`  [INFERRED]
  gui.py → peer.py
- `GuiServer` --uses--> `LanChat`  [INFERRED]
  gui.py → peer.py
- `_broadcast_address()` --calls--> `parse_broadcast_arg()`  [EXTRACTED]
  gui.py → peer.py
- `_broadcast_address()` --calls--> `parse_broadcast_arg()`  [EXTRACTED]
  lanchat.py → peer.py
- `main()` --calls--> `LanChat`  [EXTRACTED]
  lanchat.py → peer.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **RAM-Only Peer Reconnect & History Recovery Flow** — agents_ram_only_state, giai_thich_he_thong_smart_ip_reconnect_matching, giai_thich_he_thong_chunked_history_sync, giai_thich_he_thong_group_chat_lifecycle [EXTRACTED 1.00]
- **Web GUI SSE State-to-DOM Render Pipeline** — ui_sse_bootstrap, ui_rendersnapshot, ui_renderall, ui_rendersidebar, ui_renderactivechat, ui_renderlogs [EXTRACTED 1.00]

## Communities (15 total, 5 thin omitted)

### Community 0 - "LanChat Core & Discovery"
Cohesion: 0.11
Nodes (3): LanChat, Peer, safe_display()

### Community 1 - "Broadcast & Stdlib Modules"
Cohesion: 0.08
Nodes (8): detect_broadcast_address(), Group, _is_usable_lan_ip(), parse_broadcast_arg(), _posix_ipv4_interfaces(), _primary_local_ipv4(), select_broadcast_address(), _windows_ipv4_interfaces()

### Community 2 - "Project Report & Architecture"
Cohesion: 0.08
Nodes (19): gui.py (HTTP + SSE Server at 127.0.0.1), lanchat.py (prompt_toolkit CLI & --gui), peer.py (LanChat), Báo cáo đồ án LAN Chat và Chia sẻ File, TCP Chat & History Sync Channel (--port 5000), UDP Presence Channel (--udp-port 9999), ui.html (Web GUI), LAN Chat & File Sharing Assignment Brief (+11 more)

### Community 3 - "TCP Framing & History Sync"
Cohesion: 0.16
Nodes (13): decode_object(), decode_presence(), _display_name(), encode_presence(), group_id(), group_name(), peer_id(), peer_name() (+5 more)

### Community 4 - "Web UI Frontend (ui.html)"
Cohesion: 0.13
Nodes (25): GuiBridge SSE Pub/Sub, Reconfig Rollback & Clean Shutdown, LAN Network & Firewall Requirements, Web GUI Connection & Usage Workflow, api(), closeModal(), detectUnread(), el(), leaveGroup() (+17 more)

### Community 5 - "Console CLI & Entrypoints"
Cohesion: 0.20
Nodes (9): _broadcast_address(), main(), _port_number(), _broadcast_address(), _handle_group_command(), handle_line(), main(), port_number() (+1 more)

### Community 6 - "GuiBridge State & Lifecycle"
Cohesion: 0.16
Nodes (3): GuiBridge, GuiServer, run_gui()

### Community 7 - "HTTP & SSE Request Handlers"
Cohesion: 0.26
Nodes (9): do_GET(), do_POST(), _handle_download(), _handle_send_file(), _handle_sse(), _read_json(), _require_app(), _send_json() (+1 more)

### Community 8 - "Protocol Guardrails & Matching"
Cohesion: 0.33
Nodes (4): Chunked HISTORY_SYNC & Deduplication Merge, Group Chat Lifecycle (Sync, Dedup, Leave, Re-add Replay), 4-Byte Length-Prefixed Framing & Boundary Validation, Smart Same-IP Reconnect Identity Matching

### Community 9 - "P2P Architecture & File Transfer"
Cohesion: 0.29
Nodes (4): LAN Chat P2P Architecture, Protocol Message Catalog (HELLO, CHAT, MSG, GROUP_*, HISTORY_SYNC, FILE), Three-Tier P2P Architecture (UI, LanChat Core, Protocol), LAN Chat User Guide & Feature Overview

## Knowledge Gaps
- **21 isolated node(s):** `prompt_toolkit>=3.0.43,<4`, `LanChat Thread Safety & Lock Discipline`, `LAN Chat User Guide & Feature Overview`, `LAN Network & Firewall Requirements`, `Group Testing Scenarios (Multi-Host, Multi-Window, Hybrid)` (+16 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 68 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **5 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `LanChat` connect `LanChat Core & Discovery` to `Broadcast & Stdlib Modules`, `TCP Framing & History Sync`, `Console CLI & Entrypoints`, `GuiBridge State & Lifecycle`?**
  _High betweenness centrality (0.287) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `LanChat` (e.g. with `GuiBridge` and `GuiServer`) actually correct?**
  _`LanChat` has 2 INFERRED edges - model-reasoned connections that need verification._
- **What connects `prompt_toolkit>=3.0.43,<4`, `LanChat Thread Safety & Lock Discipline`, `LAN Chat User Guide & Feature Overview` to the rest of the system?**
  _21 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `LanChat Core & Discovery` be split into smaller, more focused modules?**
  _Cohesion score 0.10779220779220779 - nodes in this community are weakly interconnected._
- **Why does `UDP Broadcast Auto-Detection & HELLO Discovery` connect `Project Report & Architecture` to `TCP Framing & History Sync`?**
  _High betweenness centrality (0.133) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `run_gui()` (e.g. with `.close()` and `.start_app()`) actually correct?**
  _`run_gui()` has 4 INFERRED edges - model-reasoned connections that need verification._
- **Should `Broadcast & Stdlib Modules` be split into smaller, more focused modules?**
  _Cohesion score 0.08097165991902834 - nodes in this community are weakly interconnected._