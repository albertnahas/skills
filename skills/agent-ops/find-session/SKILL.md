---
name: find-session
description: Find a previous Claude Code session by topic and output the exact command to resume it. Use when the user wants to find, resume, or reopen a past session, asks "which session was about X", "what was I working on", "resume the session where I…", or references earlier work they can't locate.
argument-hint: "<query> [--project <name>] [--limit <n>]"
---

# Find Session

Locate the most relevant previous Claude Code session for a natural-language query and output the exact `claude --resume` command. All parsing, indexing, and keyword ranking happen locally in the bundled script; only the final semantic narrowing and one-line descriptions use the model.

## Run the search

Invoke the indexer with the user's query verbatim, passing through `--project` / `--limit` if the user gave them:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/find_session.py" "<query>" [--project <name>] [--limit <n>]
```

The script prints JSON: `query`, `project_filter`, `fallback` (null, or `"recency"` when no keyword matched), `total_indexed`, and a high-recall list of `candidates`. Each candidate carries `session_id`, `project_path`, `title`, `first_goal`, `last_state`, `started`, `modified`, `git_branch`, `score`, and a ready `resume_cmd`. The candidates are pre-ranked by keyword overlap, recency, and project match. Your job is the precision step: pick the right one.

## Decide

Read the candidates and judge relevance to the query semantically (the script is deliberately high-recall, so the top hit is not always the best match).

**One clear winner** (a candidate is an obvious topical match and the rest are unrelated, or only one candidate exists): output its resume command directly:

```bash
cd <project-path> && claude --resume <session-id>
```

**Several plausible matches**: call **AskUserQuestion** with 3 to 5 of them. For each option, set the `label` to the session topic and the `description` to its arc, e.g. "Started with admin/member role design, ended with invite-flow validation." Derive the arc from `title` + `first_goal` (start) and `last_state` (end). After the user picks, output that candidate's resume command.

**`fallback` is `"recency"`** (no keyword hit at all): tell the user no session matched the keywords, then present the closest candidates by recency the same way, so they can still pick conceptually.

**No candidates at all**: report that nothing matched and suggest broadening the query or dropping `--project`.

## Notes

- The script caches a compact index under `~/.cache/find-session/` and updates only changed sessions, so repeat runs are fast. Pass `--rebuild` if results look stale.
- The resume command must `cd` into the original project path first; sessions are stored per project directory.
- Never paste raw session content or JSONL into the conversation. Work only from the compact candidate fields the script returns.
