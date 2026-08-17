# claude_history_search

A full-text search tool for Claude Code's local session history, plus a
`/history-search` skill that wires it into Claude Code itself.

Claude Code's built-in `--resume`/`/resume` picker only fuzzy-matches session
titles. Every session is actually stored as a JSONL transcript under
`~/.claude/projects/<encoded-cwd>/<session-id>.jsonl`, with the full message
content available to search. This tool searches that content directly, then
hands off to Claude Code's native resume mechanism so you get the real
session back — full history and tool state, not a summary.

## `search.py`

Dependency-free Python 3 script (stdlib only).

```
search.py search <query> [--regex] [--project SUBSTR] [--since YYYY-MM-DD] [--limit N]
```
Full-text search across every session's message content. Groups hits by
session, sorted by recency, with matching snippets.

```
search.py list [--project SUBSTR] [--limit N]
```
Browse sessions by recency and title when you don't remember the exact
wording.

```
search.py resume <session-id-or-prefix>
```
Resolves a session id/prefix and prints the exact command to actually resume
it (`cd <project> && claude --resume <full-id>`). This is the real "load" —
running it starts a fresh `claude` process attached to that session's full
history and state. It has to be run in your terminal yourself; a running
session can't hand off to another one invisibly.

```
search.py dump <session-id-or-prefix> [--out FILE]
```
Renders a session as a readable Markdown transcript (thinking blocks
stripped, tool calls/results summarized) — useful if you just want to peek
at a session's content without switching to it.

## The `/history-search` skill

`skills/history-search/SKILL.md` wires the above into Claude Code as a
`/history-search <query>` command: search → show results → resolve to one
session → print the resume command (or dump the transcript if you'd rather
not leave the current session).

### Setup

1. Clone this repo somewhere, e.g. `~/tools/claude_history_search`.
2. Copy (or symlink) `skills/history-search/` into `~/.claude/skills/` (a
   personal skill available in every project) or into a project's
   `.claude/skills/` directory.
3. Edit `SKILL.md` and replace every `<REPO_PATH>` with the actual path from
   step 1.
4. In a Claude Code session, run `/history-search <query>`.

No external dependencies, no index/database — every run scans the JSONL
files fresh, so results always reflect current history.
