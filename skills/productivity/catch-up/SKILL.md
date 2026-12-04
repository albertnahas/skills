---
name: catch-up
description: >
  Aggregate updates from multiple sources (Jira, Confluence, Slack, Gmail, GitHub)
  around a specific goal or topic since a given date. Synthesizes a unified brief
  with decisions, PRs, blockers, and open questions. Use when user says "catch up on",
  "what happened with", "updates on", "status of", or wants a cross-source summary.
argument-hint: "<goal> --since <date> [--sources jira,slack,confluence,gmail,github]"
allowed-tools:
  - Agent
  - Read
  - Write
  - AskUserQuestion
  - Bash(gh:*)
  - Bash(mkdir:*)
  - Bash(date:*)
---

# Catch-Up: Goal-Oriented Cross-Source Search

You are gathering and synthesizing updates about a specific goal/topic across all available sources.

## Step 0: Parse Arguments & Check History

Parse the user's input to extract:
- **Goal**: the topic to catch up on (e.g., "remote agents", "Postgres upgrade")
- **`--since` date**: lookback start. Accept ISO dates, relative phrases, quarter labels. Convert to absolute date with the cross-platform pattern (GNU first, BSD fallback): `date -d 'N days ago' +%F 2>/dev/null || date -v-Nd +%F`.
- **`--sources`** (optional): comma-separated subset of `jira,confluence,slack,gmail,github`. Default: all five.
- **Keywords**: 2-5 search terms including alternate phrasings and acronyms.

### Check catch-up history

Read the log at `~/.claude/state/catch-up-log.json` (use the Read tool). If the file doesn't exist, there is no history, skip to date resolution. The log is created in Step 5. If the file exists but cannot be parsed as JSON, treat it as empty.

Log format:
```json
{
  "version": 1,
  "entries": [{
    "topic": "remote agents",
    "keywords": ["remote", "agents", "initiative"],
    "slug": "remote-agents",
    "date": "2026-04-16",
    "since": "2026-04-01",
    "discovered_sources": {
      "slack_channels": [{ "name": "#platform", "last_seen": "2026-04-16" }],
      "confluence_spaces": [{ "key": "ENG", "last_seen": "2026-04-16" }],
      "github_repos": [{ "name": "acme/api", "last_seen": "2026-04-16" }],
      "jira_projects": [{ "key": "PLAT", "last_seen": "2026-04-16" }]
    }
  }]
}
```

### Topic matching

Match the current goal against stored entries. **Match** if any of:
- Slug is identical.
- All tokens of the shorter topic appear in the longer one (token-set containment).
- Significant keyword overlap exists (for topics with ≥ 3 tokens, require ≥ 50% overlap; for shorter topics, any shared content token is sufficient).

If multiple entries match, pick the most recent by `date`. Store the matched entry's index as `matched_index` for use in Step 5.

### Offer resume or fresh start

If a matching entry is found and `--since` was **not** explicitly provided, use AskUserQuestion:

- Question: "Found a previous catch-up on **'{matched_topic}'** from {date}. Where should I start?"
- Option 1: **"Since last catch-up ({date})"** (Recommended): use the matched entry's `date` as `--since`. Pre-load discovered sources.
- Option 2: **"Custom date"**: user types a date.
- Option 3: **"Fresh start"**: use 6 months before today (compute via `date -d '6 months ago' +%F 2>/dev/null || date -v-6m +%F`).

If `--since` was explicitly provided, skip this prompt. If no match exists and `--since` is missing, ask: "Since when should I look? (e.g., 2026-03-01, 2 weeks ago, Q1 2026)"

## Step 1: Plan Source-Specific Queries

Translate keywords into source-specific query syntax.

**If discovered sources are available from Step 0**, incorporate them as additive scopes in the relevant queries below (in addition to broad queries). Only include sources with `last_seen` within the last 90 days.

**Keyword enrichment:** If the goal is broad, do a quick Jira search on the primary keyword first, scan results for related project keys, epic names, and team terminology, then enrich queries.

**Jira (JQL)**:
```
text ~ "keyword1" AND text ~ "keyword2" AND updated >= "YYYY-MM-DD" ORDER BY updated DESC
```
- If project keys are known (from goal or discovered sources): add `AND project IN (KEY1, KEY2)`
- If an epic key is mentioned: add `AND "Epic Link" = KEY`
- Fields: `summary, status, issuetype, priority, assignee, updated, resolution`: maxResults: 50

**Confluence (CQL)**:
```
text ~ "keyword1 keyword2" AND lastModified >= "YYYY-MM-DD" AND type = page ORDER BY lastModified DESC
```
- If spaces are known: add `AND space IN ("SPACE1", "SPACE2")`
- limit: 20

**Slack** (2-3 variant queries to work around 20-result limit):
1. Primary: `"keyword1 keyword2" after:YYYY-MM-DD`
2. Alternate phrasing/acronym: `"keyword-variant" after:YYYY-MM-DD`
3. Channel-scoped if known: `"keyword1" in:#channel-name after:YYYY-MM-DD`
- Use `slack_search_public_and_private` by default, in most companies the real discussion happens in private team and incident channels. Fall back to `slack_search_public` only when the user explicitly asks for shareable links. Deduplicate across queries by permalink.

**Gmail**:
```
subject:(keyword1 keyword2) after:YYYY/M/D
```
- Also body search: `{keyword1 keyword2} after:YYYY/M/D`: maxResults: 30

**GitHub**:
```bash
gh search issues "keyword1 keyword2" --owner <org> --updated ">YYYY-MM-DD" --json number,title,url,repository,state,updatedAt --limit 30
gh search prs "keyword1 keyword2" --owner <org> --updated ">YYYY-MM-DD" --json number,title,url,repository,state,createdAt,closedAt --limit 30
```
- `<org>` is the GitHub org the goal belongs to (ask once if unclear, drop `--owner` for personal work). If repos are known: add `--repo owner/repo` variants alongside the broad search.

## Step 2: Fan-Out Gathering

Launch sub-agents **in parallel** (one per enabled source) using the Agent tool.

Each sub-agent receives: the goal description, the planned queries, and these instructions:
- Summarize aggressively, do not dump raw data.
- **Return two things**: (1) a narrative synthesis (2-3 sentences + structured list), and (2) a `sources` object listing the specific source identifiers that returned relevant results (a source is relevant if it contributed at least one item used in the synthesis).

Source-specific behavior:

| Source     | Group by   | Classify as                          | Read top N | Return in `sources` |
|------------|-----------|--------------------------------------|-----------|---------------------|
| Jira       | Status    | Done / In Progress / Blocked / Other | 50        | `jira_projects`: project keys |
| Confluence | Space     |, (summarize content per page)       | top 5 pages | `confluence_spaces`: space keys |
| Slack      | Thread    | decision / question / blocker / FYI  | top 5-10 threads | `slack_channels`: channel names |
| Gmail      | Thread    |, (extract action items)             | top 5 threads |, |
| GitHub     | Repo+type | merged / open / closed               | 30        | `github_repos`: `owner/repo` |

For Jira: flag any ticket with status "Blocked" or blocker-type links.
For Slack: read threads via `slack_read_thread`, deduplicate by permalink.
For Confluence: read top pages via `getConfluencePage`, extract 1-2 sentence summary each.
For GitHub: note what merged PRs shipped and review status of open PRs.

## Step 3: Synthesize

Produce a unified brief from all sub-agent results. This is the core value, synthesize, don't list.

**Sections** (omit any section that has no data, never write placeholder text):

### TL;DR
2-3 sentences: current state, most important development since `--since`, biggest open question.

### Decisions Made
Concrete decisions from any source. Each with source attribution and link.

### Code Shipped
Table: PR link, repo, what it does (1 sentence), merge date.

### In Progress
Open PRs and In Progress Jira tickets with assignee and status.

### Blockers & Risks
Blocked items, stale items (no updates in 7+ days), unanswered questions.

### Open Questions
Unresolved questions from Slack/email/Jira.

### Source Details
Collapsible per-source tables with all items found. Use `<details>` tags.

## Step 4: Save Brief

1. `mkdir -p ~/Documents/catch-up`
2. Slugify the goal (lowercase, hyphens, no special chars).
3. Get today's date: `date +%F`
4. Write the full brief to `~/Documents/catch-up/<slug>-<YYYY-MM-DD>.md`

## Step 5: Update Catch-Up Log

Update `~/.claude/state/catch-up-log.json`:

0. `mkdir -p ~/.claude/state`: the directory is not guaranteed to exist on a fresh machine.
1. Read the existing log (or start with `{ "version": 1, "entries": [] }` if it doesn't exist or is unparseable).
2. Collect discovered sources from sub-agent `sources` objects (the structured field, not parsed from prose). Set `last_seen` to today's date for each.
3. Collect the final keyword list used (cap at 7, keep only discriminative terms, drop generic org-wide vocabulary).
4. **If `matched_index` exists from Step 0**: update that entry, merge new sources into `discovered_sources` (union by name/key, update `last_seen`), update `date` to today, update `since` to the date used, update `keywords` (union, capped at 7).
5. **If no match**: append a new entry with topic, keywords, slug, date, since, and discovered_sources.
6. Write the updated log using the Write tool.

## Step 6: Present and Follow Up

1. Present **inline** only: TL;DR, Decisions Made, Blockers & Risks.
2. Tell the user where the full brief is saved.
3. Suggest 3-4 drill-down actions based on findings, e.g.:
   - "Tell me more about [specific Slack decision thread]"
   - "Show the full Confluence page on [topic]"
   - "What did [person] say about [subtopic]?"
   - "Drill into the [N] Jira blockers"

## Principles

- **Graceful degradation.** If a source returns no results or errors, note it and move on. Never fail the whole catch-up because one source is down.
- **Read-only (except its own state).** Never create tickets, send messages, or modify external systems. The only files written are the brief and the log.
