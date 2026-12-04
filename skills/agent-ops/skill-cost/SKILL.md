---
name: skill-cost
description: This skill should be used when the user asks to "estimate the cost of a skill", "how much does skill X cost", "cost-analyze a skill", "profile a skill's cost", or wants min/max/average USD cost of running another Claude Code skill across parameter variations.
version: 0.1.0
---

# skill-cost

Estimate what it costs to run another Claude Code skill. Run the target skill in
dedicated headless agents across several parameter variations, capture the
`total_cost_usd` of each run, and report **min / max / average** cost.

## How it works

Each variation runs as an isolated headless process:

```bash
claude -p "/<target-skill> <variation>" --output-format json
```

The `total_cost_usd` field in the result JSON is the source of truth for that
run. `scripts/measure_skill_cost.py` fans these out in parallel, filters to
representative runs, and aggregates.

**A run counts only if `is_error` is false AND `permission_denials` is empty.**
A skill that *attempted* a tool and was denied is discarded and flagged (verified:
a Bash-using probe under default permissions shows a denial and is excluded).

Limitation: this gate cannot prove a skill *ran fully*. A skill that silently
completes without the tool it would normally use produces no denial and is
counted valid with an understated cost. So for any tool-using skill, prefer
`--dangerous` (below) over trusting a clean default-mode number.

## Usage

Run the harness with the target skill and one or more variations:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/measure_skill_cost.py" \
  --skill commit \
  --variation "stage and commit the current diff" \
  --variation "amend the last commit message" \
  --runs 2 \
  --json-out /tmp/commit-cost.json
```

Key flags:
- `--skill NAME`: target skill, invoked as `/NAME`.
- `--variation STR`: argument string appended after `/NAME`. Repeatable. Each is a distinct scenario.
- `--variations-file FILE`: one variation per line (alternative to repeating `--variation`).
- `--runs N`: repeat each variation N times to average run-to-run noise (default 1).
- `--parallel N`: max concurrent runs (default 4).
- `--model M`: `haiku|sonnet|opus` (default **sonnet**, cost-preserving), a raw model id, `all` (compare the same variations across all three, printed as a by-model table), or `native` (pass no model so the skill/config picks; this is the only mode that reflects real-world cost, and it is not cost-controlled). Forcing a model gives apples-to-apples comparison but will not override a sub-agent that pins its own model, and under-/over-states skills that natively run on a different tier.
- `--cwd DIR`: run from DIR (default: current directory). Set this to the repo whose project- or plugin-local skills you're measuring, so `/NAME` resolves (see below).
- `--json-out FILE`: write the full per-run breakdown.
- `--write-frontmatter PATH/SKILL.md`: record the result into the target skill's frontmatter (see below).

## Deriving variations (do this before running)

The average is only as honest as the variations fed in, so infer them rather than
asking the user to hand-write every case. Before running:

1. Read the target skill's `SKILL.md` (frontmatter `description` + body) to learn
   what input it expects, arguments, a subject, a file, a ticket id, a diff.
2. **Check for detached execution FIRST.** If the SKILL.md launches a
   `run_in_background: true` agent or shells out to a nested `claude -p`, STOP:
   the skill is **not measurable** (see Sub-agents below): report that instead of
   running it. Note: *foreground* sub-agents and even *parallel foreground*
   sub-agents are fine and fully measured; only detached children are not.
3. Synthesize 2-4 realistic variations spanning the usual spread (small vs. large
   input, simple vs. complex request): give a real subject, not a bare
   invocation. A bare/empty run prices the skill's no-op or bail-out path
   (e.g. "no PR here", "what would you like?"), not real usage. Prefer inputs
   that need no side effects.
4. **Ask the user only when the subject is genuinely unknowable**: e.g. the skill
   needs a specific ticket, repo, person, or document that cannot be inferred or
   safely stubbed. Ask for the concrete subject and any required parameters, then
   proceed. Do not ask when a sensible representative input can be synthesized.
5. Pass the target's SKILL.md path via `--skill-md` so the harness also enforces
   the background check as a backstop.

## Resolving the skill name

The harness resolves the exact skill on disk **before any paid run** and prints
what it resolved to. Pass either a bare name (`--skill report`) or a namespaced
one (`--skill my-plugin:report`):

- Plugin skills resolve to the reliable namespaced invocation `/plugin:skill`
  (the bare `/skill` form is "Unknown command" for many plugins).
- Personal (`~/.claude/skills`) and project (`<cwd>/.claude/skills`) skills resolve
  to their bare name.
- An **unknown** name aborts before spending anything; an **ambiguous** bare name
  (same skill in multiple plugins) aborts and lists the exact options to pick from.

Resolution also locates the target SKILL.md automatically, feeding the background
check and saving a separate `--skill-md` (still accepted as an override).

Always log exactly what was run (`--json-out`) so the number is auditable, never
presented as authoritative from a single case.

Example (measuring a code-review skill, Sonnet default):

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/measure_skill_cost.py" --skill review \
  --variation "review the staged diff" \
  --variation "review a large multi-file refactor" \
  --runs 2 --json-out /tmp/review-cost.json
```

Compare cost across model tiers with `--model all`:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/measure_skill_cost.py" --skill review --variation "review the staged diff" --model all
```

## Skill must resolve from the run directory

`/NAME` only triggers if the target skill is discoverable from `--cwd`. Global
skills (`~/.claude/skills`) and installed-plugin skills resolve anywhere;
**project-local skills (`<repo>/.claude/skills`) resolve only when `--cwd` is
inside that repo.** If the skill does not resolve, `claude -p "/NAME …"` treats
the text literally and reports a misleadingly cheap "success", so confirm the
target is reachable from the chosen cwd before trusting the number.

## Sub-agents: what is and isn't measured

**Foreground (in-session) sub-agents ARE measured.** A skill that spawns sub-agents
via the Task/Agent tool and waits for them runs entirely inside the one `claude -p`
session: `-p` waits for them and their cost rolls into `total_cost_usd`
(empirically confirmed, a skill spawning an essay-writing sub-agent measured
$0.44 vs a $0.03 no-op baseline, with the sub-agent's work included). This is the
common case, so most sub-agent skills measure correctly with no special handling.

**Detached children are NOT measurable.** If a skill launches a
`run_in_background: true` agent or shells out to a nested `claude -p`, the parent
returns at *launch*, the detached child's cost (often the bulk of the work) never
lands in the result JSON, giving a confidently-wrong launch-only number. The
harness refuses these up front via the `--skill-md` pre-flight (matching
`run_in_background`, `claude -p`, cloud routines) and warns on the runtime
"running in the background" signal. No `--dangerous` workaround exists, it stays
detached. Measure these another way (e.g. OTel `claude_code.cost.usage` aggregated
by `session.id` from a real run).

## Authentication

Each run is a plain `claude -p` with your environment, so it uses your normal
login. Where headless runs need a token (CI, a managed setup), export
`CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`) first. The script never
prints or writes it.

## Tool-using skills and side effects (read before using --dangerous)

By default the harness runs with **normal permissions**. A skill that only reads
and reasons (analysis, search, summarize) measures cleanly. A skill that uses
tools (Bash, Edit, MCP writes) will hit permission denials headless and be
flagged NOT representative, because in default headless mode those tools are
denied.

To measure a tool-using skill for real, pass `--dangerous`, which adds
`--permission-mode bypassPermissions`. This is genuinely dangerous:

- Each variation runs the skill's tools **for real, once per run**.
- Filesystem/git effects are partially contained (each run gets a throwaway cwd).
- **External effects are NOT contained**: a skill that posts to Slack, writes
  Jira/Confluence, sends email, or calls an API will do so on every run. Such
  skills are not safely measurable this way; do not use `--dangerous` on them.

`--dangerous` spawns unsandboxed agents, so the auto-mode permission classifier
will block it unless the user has explicitly authorized it (e.g. an allowlist
Bash rule in settings). Confirm with the user before every `--dangerous` run.

## Optional: record the estimate on the skill

`--write-frontmatter <target SKILL.md>` adds a `cost_estimate` block to the
target skill so the number is recorded and reusable without re-measuring:

```yaml
cost_estimate:
  currency: usd
  min: 0.03
  max: 0.19
  avg: 0.09
  samples: 6
  model: session-default
  measured_at: 2026-07-02T14:00:00Z
```

`model` and `measured_at` are mandatory context: a cost estimate is meaningless
once the model or the skill body changes, so treat a stale block as invalid and
re-measure. Claude Code ignores unknown frontmatter keys, so this is safe but
non-standard.

## Caveat on the numbers

On a Max/Pro subscription `total_cost_usd` is an **estimated equivalent API
cost**, not a real charge. It is reliable for the **relative** comparison this
skill exists to make (which variation or skill is cheaper), which is exactly
what matters here.

Each variation runs in a fresh subprocess with a **cold prompt cache**
(`cache_read_input_tokens: 0`), so every run pays full price to load the system
prompt, a fixed per-run overhead that dominates cheap skills and scales with the
model (a few cents on Haiku, roughly 10x on Opus). That overhead is constant
across variations, so relative comparisons still hold; treat the absolute floor
as this cold-start cost, not the skill's marginal work.
