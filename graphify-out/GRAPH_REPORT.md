# Graph Report - LAN_CHAT  (2026-11-29)

## Corpus Check
- Corpus is ~17,199 words - fits in a single context window. You may not need a graph.

## Summary
- 212 nodes · 521 edges · 11 communities (5 shown, 6 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 27 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- CLI Entry & Commands
- Web UI Frontend (ui.html)
- Subnet Broadcast Detection
- Protocol Framing & Validation
- LanChat Core & Sessions
- Protocol Framing & Validation
- HTTP Request Handlers
- Module Cluster 10

## God Nodes (most connected - your core abstractions)
1. `LanChat` - 70 edges
2. `ProtocolError` - 21 edges
3. `GuiBridge` - 13 edges
4. `run_gui()` - 10 edges
5. `detect_broadcast_address()` - 10 edges
6. `peer_id()` - 10 edges
7. `README.md Project Overview & Guide` - 10 edges
8. `main()` - 9 edges
9. `parse_broadcast_arg()` - 9 edges
10. `safe_display()` - 9 edges

## Surprising Connections (you probably didn't know these)
- `GuiBridge` --uses--> `LanChat`  [INFERRED]
  gui.py → peer.py
- `GuiServer` --uses--> `LanChat`  [INFERRED]
  gui.py → peer.py
- `Non-Blocking I/O & Multi-Lock Synchronization` --semantically_similar_to--> `LanChat Thread Safety Model (_lock, _send_locks, _output_lock)`  [INFERRED] [semantically similar]
  giai_thich_he_thong.md → AGENTS.md
- `ui.html Single-File Web Frontend` --conceptually_related_to--> `Vietnamese User-Facing Language Convention`  [INFERRED]
  ui.html → AGENTS.md
- `detect_broadcast_address() Subnet Broadcast Detection` --semantically_similar_to--> `Auto Subnet UDP Broadcast Discovery (--bcast auto)`  [INFERRED] [semantically similar]
  giai_thich_he_thong.md → README.md

## Import Cycles
- None detected.

## Communities (11 total, 6 thin omitted)

### Community 0 - "CLI Entry & Commands"
Cohesion: 0.07
Nodes (13): _broadcast_address(), GuiBridge, GuiServer, main(), _port_number(), _QuietThreadingHTTPServer, run_gui(), _broadcast_address() (+5 more)

### Community 1 - "Web UI Frontend (ui.html)"
Cohesion: 0.06
Nodes (36): AGENTS.md Coding Agent Guidance, Global Skills Workflow, P2P IPv4 LAN Chat Architecture, Multi-Window Local Testing on 127.0.0.1, LanChat Thread Safety Model (_lock, _send_locks, _output_lock), detect_broadcast_address() Subnet Broadcast Detection, giai_thich_he_thong.md System Walkthrough, Independent TCP File Transfer Flow (FILE -> Chunks -> SAVED) (+28 more)

### Community 2 - "Subnet Broadcast Detection"
Cohesion: 0.13
Nodes (7): detect_broadcast_address(), _is_usable_lan_ip(), Peer, _posix_ipv4_interfaces(), _primary_local_ipv4(), select_broadcast_address(), _windows_ipv4_interfaces()

### Community 3 - "Protocol Framing & Validation"
Cohesion: 0.22
Nodes (11): decode_object(), decode_presence(), encode_presence(), group_id(), group_name(), peer_id(), peer_name(), ProtocolError (+3 more)

### Community 9 - "HTTP Request Handlers"
Cohesion: 0.38
Nodes (8): do_GET(), do_POST(), _handle_download(), _handle_send_file(), _handle_sse(), _read_json(), _require_app(), _send_json()

## Knowledge Gaps
- **11 isolated node(s):** `prompt_toolkit>=3.0.43,<4`, `Multi-Window Local Testing on 127.0.0.1`, `Global Skills Workflow`, `Console CLI Slash Commands`, `CLI Startup Arguments` (+6 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 50 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `LanChat` connect `LanChat Core & Sessions` to `CLI Entry & Commands`, `Subnet Broadcast Detection`, `Protocol Framing & Validation`, `Module Cluster 4`, `Module Cluster 6`, `Module Cluster 7`, `Protocol Framing & Validation`?**
  _High betweenness centrality (0.361) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `LanChat` (e.g. with `GuiBridge` and `GuiServer`) actually correct?**
  _`LanChat` has 2 INFERRED edges - model-reasoned connections that need verification._
- **What connects `prompt_toolkit>=3.0.43,<4`, `Multi-Window Local Testing on 127.0.0.1`, `Global Skills Workflow` to the rest of the system?**
  _11 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CLI Entry & Commands` be split into smaller, more focused modules?**
  _Cohesion score 0.06887755102040816 - nodes in this community are weakly interconnected._
- **Why does `GuiServer` connect `CLI Entry & Commands` to `HTTP Request Handlers`, `LanChat Core & Sessions`?**
  _High betweenness centrality (0.068) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `run_gui()` (e.g. with `.close()` and `.start_app()`) actually correct?**
  _`run_gui()` has 4 INFERRED edges - model-reasoned connections that need verification._
- **Should `Web UI Frontend (ui.html)` be split into smaller, more focused modules?**
  _Cohesion score 0.06423034330011074 - nodes in this community are weakly interconnected._