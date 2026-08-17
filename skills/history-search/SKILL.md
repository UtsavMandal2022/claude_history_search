---
name: history-search
description: Search past Claude Code session history across all projects on this machine and load a matching session. Use when the user asks to find, recall, or reload something from a previous Claude Code session/conversation.
---

# History Search

Searches `~/.claude/projects/**/*.jsonl` (every past Claude Code session across every
project on this machine) and resolves a matching session so it can actually be
resumed, not just summarized.

The tool: `<REPO_PATH>/search.py` — replace `<REPO_PATH>` throughout this file with
wherever you cloned this repo (see the main README for setup).

## Invocation: `/history-search <args>`

Parse `$ARGUMENTS`:

1. **No arguments, or the literal word `list`** (optionally followed by a project
   substring): run
   `python3 <REPO_PATH>/search.py list [--project SUBSTR]`
   and show the recent-sessions list so the user can browse by title.

2. **Argument looks like a session id or id-prefix** (a bare hex/UUID-ish token, no
   spaces): skip straight to step 4 with that id.

3. **Otherwise, treat the argument as a search query**: run
   `python3 <REPO_PATH>/search.py search "<query>"` via Bash.
   - Present the grouped results to the user: for each session show its title,
     project, session id, last-activity timestamp, and the matching snippets.
   - If exactly one session matched, proceed to load it automatically.
   - If multiple sessions matched, ask the user which session id to load (or refine
     the search) before continuing.
   - If nothing matched, suggest a broader/alternate query rather than giving up
     immediately (e.g. fewer words, a synonym, dropping `--project`).

4. **Resume the chosen session** (this is what "load" means — the real, continuable
   conversation, not a summary): run
   `python3 <REPO_PATH>/search.py resume <session-id>`
   and show the user the exact `cd ... && claude --resume ...` command it prints.
   Tell them clearly that running it will end/replace the current session (or they
   can run it in a new terminal tab) — this hand-off can't happen invisibly from
   inside a running session, since resuming is a fresh top-level `claude` process
   attaching to that session's full history and state.

5. If the user just wants to peek at the content without leaving the current
   session, offer the fallback: run
   `python3 <REPO_PATH>/search.py dump <session-id>`
   and summarize/show the transcript instead. This is the non-disruptive option, not
   the default.

## Notes

- Matching is plain substring search by default (case-insensitive). Pass `--regex` to
  the underlying script for regex search, `--project <substr>` to scope to one
  project, `--since YYYY-MM-DD` to scope by recency.
- There's no index — every run scans the JSONL files fresh, so results always reflect
  the current state of `~/.claude/projects`.
