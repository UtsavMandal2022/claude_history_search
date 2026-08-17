#!/usr/bin/env python3
"""Search and dump Claude Code session history stored under ~/.claude/projects."""

import argparse
import json
import re
import sys
from pathlib import Path

PROJECTS_DIR = Path.home() / ".claude" / "projects"

SKIP_TYPES = {"mode", "worktree-state", "file-history-snapshot", "last-prompt", "attachment"}


def decode_project_dir(dirname):
    """Best-effort reverse of the cwd -> dirname encoding (- separators, dashes in real
    paths become ambiguous, so this is a readable approximation, not a perfect inverse)."""
    if dirname.startswith("-"):
        return dirname.replace("-", "/")
    return dirname


def iter_session_files():
    if not PROJECTS_DIR.exists():
        return
    for project_dir in sorted(PROJECTS_DIR.iterdir()):
        if not project_dir.is_dir():
            continue
        for f in sorted(project_dir.glob("*.jsonl")):
            yield project_dir, f


def block_text(block):
    """Render a single content block (text/tool_use/tool_result/thinking) as a short
    searchable/printable string, or None to skip it entirely."""
    if isinstance(block, str):
        return block
    if not isinstance(block, dict):
        return None
    btype = block.get("type")
    if btype == "text":
        return block.get("text", "")
    if btype == "thinking":
        return None
    if btype == "tool_use":
        name = block.get("name", "?")
        inp = block.get("input", {})
        summary = json.dumps(inp, ensure_ascii=False)
        if len(summary) > 120:
            summary = summary[:120] + "..."
        return f"[tool: {name}] {summary}"
    if btype == "tool_result":
        content = block.get("content", "")
        if isinstance(content, list):
            parts = [block_text(c) for c in content]
            content = " ".join(p for p in parts if p)
        text = str(content)
        if len(text) > 200:
            text = text[:200] + "..."
        return f"[tool result] {text}"
    return None


def message_text(record):
    """Flatten a user/assistant/system record's message content into one string."""
    msg = record.get("message")
    if isinstance(msg, dict):
        content = msg.get("content")
    else:
        content = record.get("content")
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [block_text(b) for b in content]
        return "\n".join(p for p in parts if p)
    return ""


def load_session_records(path):
    records = []
    with open(path, "r", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def session_meta(records, path, project_dir):
    """Pull out session id, title, and first/last timestamp from a session's records."""
    session_id = path.stem
    title = None
    first_ts = None
    last_ts = None
    cwd = None
    for r in records:
        ts = r.get("timestamp")
        if ts:
            if first_ts is None:
                first_ts = ts
            last_ts = ts
        if r.get("type") == "ai-title" and r.get("aiTitle"):
            title = r["aiTitle"]
        sid = r.get("sessionId")
        if sid:
            session_id = sid
        if cwd is None and r.get("cwd"):
            cwd = r["cwd"]
    return {
        "session_id": session_id,
        "title": title,
        "first_ts": first_ts,
        "last_ts": last_ts,
        # Prefer the real cwd recorded in the transcript over the lossy dirname decode.
        "project": cwd or decode_project_dir(project_dir.name),
        "path": path,
    }


def cmd_list(args):
    sessions = []
    for project_dir, path in iter_session_files():
        if args.project and args.project.lower() not in decode_project_dir(project_dir.name).lower():
            continue
        records = load_session_records(path)
        if not records:
            continue
        sessions.append(session_meta(records, path, project_dir))

    sessions.sort(key=lambda s: s["last_ts"] or "", reverse=True)
    sessions = sessions[: args.limit]

    if not sessions:
        print("No sessions found.")
        return

    for s in sessions:
        title = s["title"] or "(no title)"
        print(f"{s['last_ts'] or '?':<25} {s['session_id'][:8]}  {s['project']}")
        print(f"  {title}")


def cmd_search(args):
    if args.regex:
        flags = re.IGNORECASE if args.ignore_case else 0
        pattern = re.compile(args.query, flags)
        matches = lambda text: pattern.search(text)
    else:
        needle = args.query.lower() if args.ignore_case else args.query

        def matches(text):
            haystack = text.lower() if args.ignore_case else text
            return needle in haystack

    results = []  # list of session dicts with snippets

    for project_dir, path in iter_session_files():
        project_name = decode_project_dir(project_dir.name)
        if args.project and args.project.lower() not in project_name.lower():
            continue

        records = load_session_records(path)
        if not records:
            continue

        meta = session_meta(records, path, project_dir)

        if args.since and meta["last_ts"] and meta["last_ts"] < args.since:
            continue

        snippets = []
        last_match_ts = None
        for r in records:
            rtype = r.get("type")
            if rtype in SKIP_TYPES:
                continue
            if r.get("isMeta"):
                continue
            text = message_text(r) if rtype in ("user", "assistant", "system") else (
                r.get("aiTitle", "") if rtype == "ai-title" else ""
            )
            if not text:
                continue
            if matches(text):
                last_match_ts = r.get("timestamp") or last_match_ts
                snippet = text.strip().replace("\n", " ")
                if len(snippet) > 220:
                    idx = snippet.lower().find(args.query.lower()) if not args.regex else 0
                    idx = max(idx, 0)
                    start = max(0, idx - 60)
                    snippet = ("..." if start > 0 else "") + snippet[start:start + 220] + "..."
                snippets.append((rtype, r.get("timestamp"), snippet))

        if snippets:
            results.append((meta, last_match_ts, snippets))

    results.sort(key=lambda x: x[1] or "", reverse=True)
    results = results[: args.limit]

    if not results:
        print("No matches.")
        return

    for meta, _, snippets in results:
        title = meta["title"] or "(no title)"
        print("=" * 70)
        print(f"{meta['session_id']}  |  {meta['project']}  |  {meta['last_ts']}")
        print(f"Title: {title}")
        for rtype, ts, snippet in snippets[: args.snippets_per_session]:
            print(f"  [{rtype}] {snippet}")
        if len(snippets) > args.snippets_per_session:
            print(f"  ... and {len(snippets) - args.snippets_per_session} more match(es) in this session")
    print("=" * 70)
    print(f"{len(results)} session(s) matched. Use: search.py dump <session-id-prefix>")


def find_session_file(session_id_prefix):
    candidates = []
    for project_dir, path in iter_session_files():
        if path.stem.startswith(session_id_prefix):
            candidates.append((project_dir, path))
    return candidates


def cmd_dump(args):
    candidates = find_session_file(args.session_id)
    if not candidates:
        print(f"No session found matching id prefix '{args.session_id}'", file=sys.stderr)
        sys.exit(1)
    if len(candidates) > 1:
        print(f"Ambiguous session id prefix '{args.session_id}', matches:", file=sys.stderr)
        for project_dir, path in candidates:
            print(f"  {path.stem}  ({decode_project_dir(project_dir.name)})", file=sys.stderr)
        sys.exit(1)

    project_dir, path = candidates[0]
    records = load_session_records(path)
    meta = session_meta(records, path, project_dir)

    out = []
    out.append(f"# Session {meta['session_id']}")
    out.append(f"Project: {meta['project']}")
    if meta["title"]:
        out.append(f"Title: {meta['title']}")
    out.append(f"Time range: {meta['first_ts']} -> {meta['last_ts']}")
    out.append("")

    for r in records:
        rtype = r.get("type")
        if rtype not in ("user", "assistant", "system"):
            continue
        if r.get("isMeta"):
            continue
        text = message_text(r)
        if not text.strip():
            continue
        heading = {"user": "User", "assistant": "Assistant", "system": "System"}[rtype]
        ts = r.get("timestamp", "")
        out.append(f"## {heading} ({ts})")
        out.append(text.strip())
        out.append("")

    transcript = "\n".join(out)

    if args.out:
        Path(args.out).write_text(transcript)
        print(f"Wrote transcript to {args.out}")
    else:
        print(transcript)


def cmd_resume(args):
    candidates = find_session_file(args.session_id)
    if not candidates:
        print(f"No session found matching id prefix '{args.session_id}'", file=sys.stderr)
        sys.exit(1)
    if len(candidates) > 1:
        print(f"Ambiguous session id prefix '{args.session_id}', matches:", file=sys.stderr)
        for project_dir, path in candidates:
            print(f"  {path.stem}  ({decode_project_dir(project_dir.name)})", file=sys.stderr)
        sys.exit(1)

    project_dir, path = candidates[0]
    records = load_session_records(path)
    meta = session_meta(records, path, project_dir)

    print(f"Session: {meta['session_id']}")
    print(f"Title:   {meta['title'] or '(no title)'}")
    print(f"Project: {meta['project']}")
    print(f"Last activity: {meta['last_ts']}")
    print()
    print("This resumes the real session (full history/tool state), not a summary.")
    print("Run this in your terminal (it will replace/end the current session):")
    print()
    print(f"  cd {meta['project']} && claude --resume {meta['session_id']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search", help="Search session history for a keyword or regex")
    p_search.add_argument("query")
    p_search.add_argument("--regex", action="store_true", help="Treat query as a regex")
    p_search.add_argument("-i", "--ignore-case", action="store_true", default=True,
                           help="Case-insensitive match (default on)")
    p_search.add_argument("--project", help="Filter by substring of the project path")
    p_search.add_argument("--since", help="Only sessions with activity on/after this ISO date")
    p_search.add_argument("--limit", type=int, default=15, help="Max sessions to show")
    p_search.add_argument("--snippets-per-session", type=int, default=3)
    p_search.set_defaults(func=cmd_search)

    p_list = sub.add_parser("list", help="List sessions by recency")
    p_list.add_argument("--project", help="Filter by substring of the project path")
    p_list.add_argument("--limit", type=int, default=20)
    p_list.set_defaults(func=cmd_list)

    p_dump = sub.add_parser("dump", help="Dump a full session transcript")
    p_dump.add_argument("session_id", help="Full session id or a unique prefix")
    p_dump.add_argument("--out", help="Write transcript to this file instead of stdout")
    p_dump.set_defaults(func=cmd_dump)

    p_resume = sub.add_parser("resume", help="Print the command to actually resume a session")
    p_resume.add_argument("session_id", help="Full session id or a unique prefix")
    p_resume.set_defaults(func=cmd_resume)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
