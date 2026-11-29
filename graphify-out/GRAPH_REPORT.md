# Graph Report - LAN_CHAT  (2026-11-29)

## Corpus Check
- Corpus is ~16,230 words - fits in a single context window. You may not need a graph.

## Summary
- 231 nodes · 543 edges · 12 communities (6 shown, 6 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 23 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- CLI Entry & Commands
- Web UI Frontend (ui.html)
- Subnet Broadcast Detection
- Architecture & Docs
- Protocol Framing & Validation
- LanChat Core & Sessions
- Protocol Framing & Validation
- HTTP Request Handlers
- Module Cluster 11

## God Nodes (most connected - your core abstractions)
1. `LanChat` - 72 edges
2. `ProtocolError` - 19 edges
3. `GuiBridge` - 13 edges
4. `run_gui()` - 10 edges
5. `detect_broadcast_address()` - 10 edges
6. `README.md Project Overview & Guide` - 10 edges
7. `main()` - 9 edges
8. `parse_broadcast_arg()` - 9 edges
9. `peer_id()` - 9 edges
10. `safe_display()` - 9 edges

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

## Communities (12 total, 6 thin omitted)

### Community 0 - "CLI Entry & Commands"
Cohesion: 0.07
Nodes (13): _broadcast_address(), GuiBridge, GuiServer, main(), _port_number(), _QuietThreadingHTTPServer, run_gui(), _broadcast_address() (+5 more)

### Community 1 - "Web UI Frontend (ui.html)"
Cohesion: 0.08
Nodes (28): detect_broadcast_address() Auto-Detection, Dedicated TCP File Transfer (_send_file, CHUNK_SIZE=64 KiB), Group Chat & Membership Sync (GROUP_SYNC/GROUP_MSG/GROUP_LEAVE), GuiServer Local HTTP & SSE (/api/events), UDP HELLO Presence Protocol, Chunked TCP HISTORY_SYNC Protocol (<=56 KiB), Peer Expiry (_expire_peers, PEER_TIMEOUT=10s), Smart Same-IP Peer Matching (_find_stale_peer_ids_locked) (+20 more)

### Community 2 - "Subnet Broadcast Detection"
Cohesion: 0.12
Nodes (8): detect_broadcast_address(), _is_usable_lan_ip(), parse_broadcast_arg(), Peer, _posix_ipv4_interfaces(), _primary_local_ipv4(), select_broadcast_address(), _windows_ipv4_interfaces()

### Community 3 - "Architecture & Docs"
Cohesion: 0.09
Nodes (20): AGENTS.md Coding Agent Guidance, Global Skills Workflow, P2P IPv4 LAN Chat Architecture, Multi-Window Local Testing on 127.0.0.1, LanChat Thread Safety Model (_lock, _send_locks, _output_lock), 1-1 TCP Chat Handshake (CHAT/WELCOME/MSG), System Architecture Explanation (giai_thich_he_thong.md), LanChat Core Class (peer.py) (+12 more)

### Community 4 - "Protocol Framing & Validation"
Cohesion: 0.19
Nodes (13): decode_object(), decode_presence(), _display_name(), encode_presence(), group_id(), group_name(), peer_id(), peer_name() (+5 more)

### Community 8 - "HTTP Request Handlers"
Cohesion: 0.38
Nodes (8): do_GET(), do_POST(), _handle_download(), _handle_send_file(), _handle_sse(), _read_json(), _require_app(), _send_json()

## Knowledge Gaps
- **16 isolated node(s):** `LanChat Thread Safety Model (_lock, _send_locks, _output_lock)`, `Multi-Window Local Testing on 127.0.0.1`, `Global Skills Workflow`, `Group Chat Lifecycle & History Replay`, `Dedicated TCP File Transfer (.part & Auto-Rename)` (+11 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 59 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `LanChat` connect `LanChat Core & Sessions` to `CLI Entry & Commands`, `Subnet Broadcast Detection`, `Protocol Framing & Validation`, `Protocol Framing & Validation`, `Module Cluster 7`, `Module Cluster 9`, `Module Cluster 10`?**
  _High betweenness centrality (0.323) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `LanChat` (e.g. with `GuiBridge` and `GuiServer`) actually correct?**
  _`LanChat` has 2 INFERRED edges - model-reasoned connections that need verification._
- **What connects `LanChat Thread Safety Model (_lock, _send_locks, _output_lock)`, `Multi-Window Local Testing on 127.0.0.1`, `Global Skills Workflow` to the rest of the system?**
  _16 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CLI Entry & Commands` be split into smaller, more focused modules?**
  _Cohesion score 0.06802721088435375 - nodes in this community are weakly interconnected._
- **Why does `GuiServer` connect `CLI Entry & Commands` to `HTTP Request Handlers`, `LanChat Core & Sessions`?**
  _High betweenness centrality (0.059) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `run_gui()` (e.g. with `.close()` and `.start_app()`) actually correct?**
  _`run_gui()` has 4 INFERRED edges - model-reasoned connections that need verification._
- **Should `Web UI Frontend (ui.html)` be split into smaller, more focused modules?**
  _Cohesion score 0.08275862068965517 - nodes in this community are weakly interconnected._