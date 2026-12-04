---
name: token-spend
description: >
  Find out what is eating up your Claude Code tokens and cost. Scans your local
  transcripts (~/.claude/projects/**/*.jsonl), dedupes replayed turns, prices every
  request from a dated pricing table, and produces a single self-contained HTML
  report showing total tokens, estimated cost, the token/cost breakdown by category
  (input, output, cache-write, cache-read), the breakdown by model, and how much
  context your tool output consumes. Use this whenever the user asks where their
  Claude Code tokens or cost are going, which model is burning the most, why a bill
  is high, wants a token/spend breakdown or a "what's eating my tokens" report, or
  mentions token usage, cost percentage, or cache spend. This is the lean,
  tokens-and-percentage-of-spend view; reach for claude-cost-analysis only when the
  user wants cost-peak forensics or cross-person team comparison instead.
---

# Token Spend

Answer "what's eating my Claude Code tokens and cost?" from local transcripts, deterministically, with a browser report. Numbers only, no transcript content leaves the machine.

## How it works

`scripts/analyze.py` streams every `~/.claude/projects/**/*.jsonl` line-by-line and aggregates token usage per model, then prices it from `scripts/pricing.json`.

Three facts drive the correctness of this skill. Keep them in mind if you edit the script:

- **Dedupe on `(message.id, requestId)`.** Resumed and forked sessions replay prior turns into the transcript, often 50-60% duplicates. Without dedup the totals inflate 2-3×. This is the single biggest correctness risk.
- **Sum `message.usage` once, never `usage.iterations[]`.** Both describe the same request; iterations is a per-step breakdown of the same totals. Summing both double-counts.
- **`% spend` is dollar-weighted, and differs sharply from token-%.** Output costs 5× input and cache-read costs 0.1× input, so a model can be huge in tokens yet cheap in dollars. The report shows both columns; the dollar one answers "what's expensive".

Pricing rules baked into `pricing.json`: cache-write(5m)=1.25× input, cache-write(1h)=2× input, cache-read=0.1× input. The `cache_creation.ephemeral_5m/1h_input_tokens` split gives the correct multiplier per request.

## Run it

Invoke the analyzer by its skill-relative path so it works regardless of the current directory (`${CLAUDE_SKILL_DIR}` is exported to the tool environment and points at this skill's folder):

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/analyze.py" --out ~/token-spend-report.html
open ~/token-spend-report.html   # macOS; use xdg-open on Linux
```

The analyzer resolves `pricing.json` relative to its own location, so only the invocation path needs `${CLAUDE_SKILL_DIR}`.

Useful flags:
- `--since 2026-07-01` restricts to sessions on/after a date (default: all sessions).
- `--json out.json` also dumps the raw per-model aggregates for further analysis.
- `--projects-dir PATH` if transcripts live somewhere non-default.

The script is stdlib-only (no pip installs) and finishes in seconds over ~1000 transcripts.

## The report

A single self-contained HTML file (inline CSS, theme-aware, no external requests). It leads with the actionable part and puts raw breakdowns below:

1. **Headline cards**: estimated cost, total tokens, top-10-session share, replays deduped.
2. **What to change**: computed recommendations, each citing the number that triggered it (spend concentration, long sessions, cache share, unbounded large reads, biggest single command dump). A recommendation with no number is filler and is omitted.
3. **Where the tokens & money go**: input / output / cache-write / cache-read, token-% and cost-%. Cache tokens usually dominate; cache-read already includes every re-read of context.
4. **By model**: requests, tokens, token-%, estimated cost, cost-%, ranked by spend.
5. **Spend by session**: per session: turns, cost, cost-%, cumulative-%, and that session's own cache-read share. This is the handle on the "shorten sessions" lever; long sessions are tagged.
6. **What Bash dumps into context**: output volume per command (`grep`, `git diff`, `cat`…), with max-per-call to separate one giant dump from many small ones.
7. **What Read pulls into context**: by file extension, splitting unbounded (whole-file) reads from ranged ones.

**Chars vs tokens, do not confuse them.** Sections 6-7 measure `tool_result` **characters** (attribution: which command/file introduced the bulk). Cost is always **tokens** (sections 3-5). Cache-read already contains the compounding from re-reading, so never multiply char volume by turn count, that double-counts. Cost is labeled an **API-equivalent estimate**; on a Max/Pro plan it is not an actual charge.

## Validating a change

After editing pricing or the aggregation, sanity-check the total against `ccusage`:

```bash
npx ccusage@latest --json | python3 -c "import json,sys;print(json.load(sys.stdin)['totals']['totalCost'])"
```

Within ~10% is expected (this skill excludes `<synthetic>` and does not apply long-context premiums). A 2-3× gap means dedup broke.

## Keeping pricing current

`pricing.json` is dated and its date is printed in the report. When Anthropic changes prices, update the `models`/`families` rates and bump `updated`. Unknown model ids fall back to their family (`opus`/`sonnet`/`haiku`/`fable`); anything unmatched shows in a loud "Unpriced models" row so it is never silently costed at zero.
