# eval-loop

Structured **generate → evaluate → improve** loop for [Claude Code](https://claude.ai/code). Auto-generates rubrics, self-evaluates output, and iterates until quality thresholds are met.

```
/eval-loop "Write a marketing plan for my SaaS" --threshold 8 --max-iterations 4
```

## How it works

```
You provide a task
  ↓
eval-loop auto-detects task type (research, content, engineering, strategy, design, audit)
  ↓
Generates a weighted rubric with 5 scored dimensions
  ↓
You approve or tweak the rubric
  ↓
Claude executes the task fully
  ↓
Stop hook intercepts exit → forces self-evaluation against rubric
  ↓
Score < threshold? → ITERATE with specific feedback → fix → re-evaluate
Score ≥ threshold? → PASS → exit
```

The loop runs automatically via a Stop hook. No manual intervention needed after starting.

## Install

Part of [albertnahas/skills](https://github.com/albertnahas/skills#install). Install that plugin. The Stop hook is idle until a loop is started, so there is nothing to switch on.

## Usage

### Basic

```bash
/eval-loop "Research competitors in the AI pet space and produce a report"
```

Auto-generates a Research rubric, threshold defaults to 7.0/10, max 5 iterations.

### With custom rubric focus

```bash
/eval-loop "Write 5 ad hooks for my product" --rubric "focus on curiosity gaps and emotional resonance"
```

Boosts weights for the dimensions you care about.

### With custom threshold and iterations

```bash
/eval-loop "Build a REST API for user management" --threshold 8.5 --max-iterations 3
```

Higher threshold = stricter quality gate. Fewer iterations = tighter cost control.

### Cancel mid-loop

Say "cancel eval loop" at any point. The state file is deleted and you get the last scores.

## Task type detection

The rubric auto-adapts based on what you're doing:

| Signal Words | Type | Dimensions |
|-------------|------|------------|
| research, scout, analyze | Research | Source quality, Coverage, Insight depth, Actionability, Structure |
| write, copy, script, ad | Content | Hook quality, Message clarity, Emotional resonance, Brand voice, CTA |
| build, implement, code | Engineering | Correctness, Code quality, Edge cases, Test coverage, Performance |
| plan, strategy, roadmap | Strategy | Market grounding, Completeness, Prioritization, Feasibility, KPIs |
| design, UX, layout | Design | Usability, Visual hierarchy, Consistency, Accessibility, Responsiveness |
| review, audit, check | Audit | Coverage, Accuracy, Severity calibration, Actionability, False positive rate |

## How evaluation works

Each iteration, Claude self-evaluates against the rubric using structured tags:

```
<eval-scores>
| Dimension | Score | Weight | Weighted | Notes |
|-----------|-------|--------|----------|-------|
| Source quality | 8/10 | 25% | 2.0 | All sources verified |
| Coverage | 6/10 | 20% | 1.2 | Missing competitor X |
| **TOTAL** | | | **7.2/10** | |
</eval-scores>

<eval-verdict>ITERATE</eval-verdict>

<eval-feedback>
- Add competitor X analysis
- Rewrite hook #3 as a curiosity gap
</eval-feedback>
```

The Stop hook parses these tags to decide: block and fix, or allow exit.

## Anti-inflation safeguards

The rubric skill includes calibration rules to prevent generous self-scoring:

- 7/10 is "good", most competent work lands here
- Never give 10/10 without articulating what's exceptional
- A single dimension below its threshold triggers ITERATE even if the overall score passes
- Scores must be justified with one-line reasons

## Architecture

```
commands/eval-loop.md              # /albertnahas-skills:eval-loop
skills/engineering/eval-rubric/    # scoring method and calibration
hooks/eval-loop/eval-stop-hook.sh  # two-phase evaluate-improve engine (Stop hook)
```

### State management

The loop state lives in `.claude/eval-loop.local.md` (gitignored). It tracks:

```yaml
---
iteration: 2
max_iterations: 5
phase: evaluate    # work | evaluate
pass_threshold: 7.5
session_id: auto
---
```

The Stop hook reads/writes this file to manage the work → evaluate → fix cycle.

## FAQ

**Does it work in `--print` mode?**
Yes. Stop hooks fire in both interactive and `--print` mode.

**Can I use it with sub-agents?**
Sub-agents are not affected by the eval loop. Only the main session's exit triggers evaluation.

**What if the rubric is too strict?**
After iteration 4 with no PASS, the system flags potential miscalibration and suggests lowering thresholds.

**Does it cost extra?**
The evaluation itself uses the same Claude session, no additional API calls beyond the iteration tokens. Typically adds 2-3 extra turns per iteration.

## License

MIT
