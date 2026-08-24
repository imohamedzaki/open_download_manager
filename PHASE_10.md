# Phase 10 — Complete Desktop Download Experience

Phase 10 turns the Phase 9 engine into a much richer IDM-style desktop workflow.

## Implemented

- redesigned Download Progress window
- live transfer-rate graph
- per-connection activity map
- detailed segment table with byte ranges, progress and retries
- Open File
- Open Folder
- Copy URL
- Redownload
- filename collision handling retained from Phase 9
- configurable automatic category folders
- manual per-download category-routing override
- browser captures can automatically use category destinations
- scheduler queue-completion actions
  - do nothing
  - exit ODM
  - sleep computer with confirmation
  - shut down computer with confirmation
- richer right-click download menu
- completion actions disabled by default

## Category routing

ODM can route files after the server filename is known:

```text
Video       -> Downloads/Video
Music       -> Downloads/Music
Documents   -> Downloads/Documents
Programs    -> Downloads/Programs
Compressed  -> Downloads/Compressed
Other       -> Downloads/Other
```

The paths are configurable from **Options > Categories**.

## Queue-completion actions

Open **Scheduler** and configure the Queue Completion section.

Sleep and shutdown are never enabled by default and require confirmation at the moment the queue finishes.
