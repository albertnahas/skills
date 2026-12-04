#!/usr/bin/env python3
"""Find the most relevant previous Claude Code session for a query.

Local-only: parses ~/.claude/projects/*/*.jsonl into a cached compact index,
then ranks by keyword overlap + recency + project match. Emits a small set of
high-recall candidates as JSON for Claude to narrow semantically. Never prints
full sessions or raw JSONL.
"""
import argparse
import json
import os
import re
import sys
import time

PROJECTS_DIR = os.path.expanduser("~/.claude/projects")
CACHE_PATH = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "find-session", "index.json")
CACHE_VERSION = 3
SEARCH_TEXT_CAP = 2000  # per-session searchable text cap (cost rule)

# Noise wrappers whose entire content is harness/hook chatter, not user intent.
_NOISE_BLOCK = re.compile(
    r"<(system-reminder|local-command-caveat|command-message|command-args|"
    r"local-command-stdout|local-command-stderr)\b[^>]*>.*?</\1>",
    re.DOTALL,
)
_TAG = re.compile(r"</?[a-zA-Z][\w-]*[^>]*>")
_NOISE_LINE = re.compile(
    r"^\s*(UserPromptSubmit hook|SessionStart hook|.*hook success:|Caveat:|"
    r"Quality reminder:|Core values reminder:|Current date and time:).*$",
    re.MULTILINE,
)
# Tool/runtime artifacts that aren't user intent.
_ARTIFACT = re.compile(r"toolu_[A-Za-z0-9_]+|/private/tmp/\S+|/\S*/tasks/\S+\.output")
# Background-task status lines are runtime chatter, not a real final exchange.
_STATUS_NOISE = re.compile(r"Background command|was stopped|toolu_|\.output", re.IGNORECASE)


def is_prose(text):
    """True if text reads like a human/assistant message, not runtime noise."""
    if _STATUS_NOISE.search(text):
        return False
    return len(re.findall(r"\b[a-zA-Z]{3,}\b", text)) >= 4
STOPWORDS = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "with",
    "is", "it", "this", "that", "my", "me", "i", "we", "do", "how", "was",
    "were", "are", "be", "can", "you", "about", "find", "session",
}


def clean_text(s):
    """Strip harness/hook noise from a message body, leaving user intent."""
    if not isinstance(s, str):
        return ""
    s = _NOISE_BLOCK.sub(" ", s)
    s = _NOISE_LINE.sub(" ", s)
    s = _TAG.sub(" ", s)
    s = _ARTIFACT.sub(" ", s)
    s = s.replace("[Image #1]", " ").replace("[Image #2]", " ")
    return re.sub(r"\s+", " ", s).strip()


def msg_text(content):
    """Flatten a message `content` (str or block list) to plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, dict) and isinstance(b.get("text"), str):
                parts.append(b["text"])
        return " ".join(parts)
    return ""


def parse_session(path):
    """Extract a compact record from one session JSONL file."""
    session_id = cwd = git_branch = ai_title = None
    first_ts = last_ts = None
    first_goal = last_state = None
    user_blobs = []  # cleaned user prompts, for searchable text
    msg_count = 0

    with open(path, "r", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = o.get("type")
            if o.get("sessionId") and not session_id:
                session_id = o["sessionId"]
            if o.get("cwd") and not cwd:
                cwd = o["cwd"]
            if o.get("gitBranch") and not git_branch:
                git_branch = o["gitBranch"]
            if t == "ai-title" and o.get("aiTitle"):
                ai_title = o["aiTitle"]
            if str(o.get("isSidechain")) == "True":
                continue  # subagent traffic: never a resume target
            ts = o.get("timestamp")
            if ts:
                first_ts = first_ts or ts
                last_ts = ts
            if t in ("user", "assistant"):
                msg_count += 1
                text = clean_text(msg_text(o.get("message", {}).get("content")))
                if len(text) < 12:
                    continue
                if t == "user":
                    user_blobs.append(text)
                    if first_goal is None and is_prose(text):
                        first_goal = text
                # last substantive, prose-like exchange from either role
                if is_prose(text):
                    last_state = text

    if not session_id:
        return None
    return {
        "session_id": session_id,
        "project_path": cwd or "",
        "encoded_dir": os.path.basename(os.path.dirname(path)),
        "git_branch": git_branch or "",
        "title": ai_title or "",
        "first_goal": (first_goal or "")[:280],
        "last_state": (last_state or "")[:280],
        "started": first_ts or "",
        "modified": last_ts or "",
        "msg_count": msg_count,
        "search_text": (
            " ".join([ai_title or ""] + user_blobs + [last_state or ""])
        ).lower()[:SEARCH_TEXT_CAP],
    }


def build_index(verbose=False):
    """Incrementally (re)build the compact index, reusing unchanged files."""
    cache = {"version": CACHE_VERSION, "files": {}}
    if os.path.exists(CACHE_PATH):
        try:
            old = json.load(open(CACHE_PATH))
            if old.get("version") == CACHE_VERSION:
                cache = old
        except (json.JSONDecodeError, OSError):
            pass

    seen = set()
    records = []
    if os.path.isdir(PROJECTS_DIR):
        for proj in os.listdir(PROJECTS_DIR):
            pdir = os.path.join(PROJECTS_DIR, proj)
            if not os.path.isdir(pdir):
                continue
            for name in os.listdir(pdir):
                if not name.endswith(".jsonl"):
                    continue
                path = os.path.join(pdir, name)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                seen.add(path)
                ent = cache["files"].get(path)
                if ent and ent.get("mtime") == st.st_mtime and ent.get("size") == st.st_size:
                    if ent.get("record"):
                        records.append(ent["record"])
                    continue
                rec = parse_session(path)
                cache["files"][path] = {"mtime": st.st_mtime, "size": st.st_size, "record": rec}
                if rec:
                    records.append(rec)

    # Drop cache entries for deleted files.
    for path in list(cache["files"]):
        if path not in seen:
            del cache["files"][path]

    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    with open(CACHE_PATH, "w") as fh:
        json.dump(cache, fh)
    if verbose:
        print(f"indexed {len(records)} sessions", file=sys.stderr)
    return records


def recency_bonus(modified, now):
    """Gentle decay: ~3 pts today, ~0 after a few months."""
    if not modified:
        return 0.0
    try:
        t = time.mktime(time.strptime(modified[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0.0
    days = max(0.0, (now - t) / 86400.0)
    return 3.0 * (0.5 ** (days / 21.0))  # 21-day half-life


def score(rec, tokens, now):
    text = rec["search_text"]
    title = rec["title"].lower()
    s = 0.0
    matched = 0
    for tok in tokens:
        in_title = tok in title
        occ = text.count(tok)
        if in_title:
            s += 5.0
            matched += 1
        elif occ:
            s += min(occ, 3) * 1.5
            matched += 1
        elif any(tok in w for w in text.split()):  # partial fallback
            s += 0.5
            matched += 1
    if not matched:
        return 0.0, 0
    s += recency_bonus(rec["modified"], now)
    return s, matched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="*", help="natural-language search query")
    ap.add_argument("--project", help="filter to project dir/path substring")
    ap.add_argument("--limit", type=int, default=8, help="max candidates to emit")
    ap.add_argument("--rebuild", action="store_true", help="ignore cache")
    args = ap.parse_args()

    if args.rebuild and os.path.exists(CACHE_PATH):
        os.remove(CACHE_PATH)

    records = build_index(verbose=True)

    if args.project:
        p = args.project.lower()
        records = [r for r in records if p in r["project_path"].lower() or p in r["encoded_dir"].lower()]

    query = " ".join(args.query)
    tokens = [t for t in re.findall(r"[a-z0-9]{2,}", query.lower()) if t not in STOPWORDS]
    now = time.time()

    fallback = None
    if tokens:
        scored = []
        for r in records:
            sc, matched = score(r, tokens, now)
            if sc > 0:
                scored.append((sc, r))
        if not scored:
            fallback = "recency"  # no keyword hit at all (spec step 4)
    else:
        fallback = "recency"
        scored = []

    if fallback == "recency":
        scored = [(recency_bonus(r["modified"], now), r) for r in records]

    scored.sort(key=lambda x: (x[0], x[1]["modified"]), reverse=True)
    top = scored[: args.limit]

    out = {
        "query": query,
        "project_filter": args.project,
        "fallback": fallback,
        "total_indexed": len(records),
        "candidates": [
            {
                "rank": i + 1,
                "session_id": r["session_id"],
                "project_path": r["project_path"],
                "title": r["title"],
                "first_goal": r["first_goal"],
                "last_state": r["last_state"],
                "started": r["started"],
                "modified": r["modified"],
                "git_branch": r["git_branch"],
                "msg_count": r["msg_count"],
                "score": round(sc, 2),
                "resume_cmd": f"cd {json.dumps(r['project_path'])} && claude --resume {r['session_id']}",
            }
            for i, (sc, r) in enumerate(top)
        ],
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
