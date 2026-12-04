---
description: Start a structured generate → evaluate → improve loop. Runs a task, auto-generates a rubric, evaluates output, and iterates until quality thresholds are met. Usage - /eval-loop <task description> [--rubric "custom criteria"] [--max-iterations N] [--threshold N]
---

# /eval-loop, Structured Quality Loop

You are starting an eval loop. This is an all-in-one flow: generate a rubric, execute the task, and the stop hook will handle the evaluation/iteration cycle automatically.

## Step 1: Parse Arguments

Extract from user input:

- **Task prompt**: The main task description (everything not a flag)
- **--rubric** (optional): Custom evaluation criteria from the user. Can be a description like "focus on hook quality and data accuracy" or structured dimensions.
- **--max-iterations N** (optional, default: 5): Maximum evaluate→fix cycles before stopping
- **--threshold N** (optional, default: 7.0): Overall weighted score needed to PASS (1-10 scale)

If no task prompt is provided, ask the user what task to run.

## Step 2: Detect Task Type & Generate Rubric

Analyze the task prompt to determine what type of output is expected.

### 2.1 Auto-detect task type

Look for signal words:

| Signal Words | Task Type |
|-------------|-----------|
| research, find, scout, analyze, trends, market | **Research** |
| write, copy, content, script, ad, caption, email | **Content** |
| build, implement, create, code, fix, refactor | **Engineering** |
| plan, strategy, roadmap, marketing plan, GTM | **Strategy** |
| design, UX, layout, wireframe, mockup | **Design** |
| review, audit, check, validate, test | **Audit** |

### 2.2 Generate rubric dimensions

Based on the detected type, create 5 evaluation dimensions using the templates from the `eval-rubric` skill. Each dimension needs: name, weight (summing to 100%), threshold, and criteria descriptions.

If the user provided --rubric criteria, incorporate them:
- If they specified dimensions → use those dimensions with default weights
- If they specified focus areas → boost weights for those areas, reduce others
- If they specified quality concerns → add as custom dimensions or adjust thresholds

### 2.3 Present rubric for confirmation

Show the user the generated rubric:

```
📋 Eval Loop Rubric (auto-generated for: Research task)

  Dimension                    Weight  Threshold
  ──────────────────────────────────────────────
  Source quality & verification  25%    8/10
  Coverage breadth               20%    7/10
  Insight depth & originality    20%    7/10
  Actionability                  20%    7/10
  Structure & clarity            15%    6/10
  ──────────────────────────────────────────────
  Overall pass threshold: 7.0/10
  Max iterations: 5

  Adjust? (say "looks good" to proceed, or specify changes)
```

Wait for user confirmation or adjustments. If the user says proceed / yes / go / looks good, continue. If they request changes, adjust and re-present.

## Step 3: Write State File

Create `.claude/eval-loop.local.md` with the following structure:

```markdown
---
iteration: 0
max_iterations: {max_iterations}
phase: work
pass_threshold: {threshold}
session_id: auto
---

## Rubric

| Dimension | Weight | Threshold | Poor (1-3) | Acceptable (4-6) | Good (7-8) | Excellent (9-10) |
|-----------|--------|-----------|------------|-------------------|------------|------------------|
| {dim1} | {w1}% | {t1} | {desc} | {desc} | {desc} | {desc} |
| {dim2} | {w2}% | {t2} | {desc} | {desc} | {desc} | {desc} |
| ... | ... | ... | ... | ... | ... | ... |

## Task

{original task prompt}

## Score History

(updated by evaluator each iteration)

## User Rubric Notes

{any custom criteria from --rubric flag}
```

Make sure the `.claude/` directory exists before writing.

## Step 4: Execute the Task

Now execute the original task prompt. Do the work fully, write files, run commands, generate output, whatever the task requires.

**Important**: Do the task to the best of your ability on the FIRST pass. Don't sandbag to "improve later." The eval loop exists to catch what you genuinely miss, not to enable lazy first attempts.

When you finish the task, indicate you are done. The stop hook will automatically intercept your exit and trigger the evaluation phase.

## How the Loop Works (for reference)

After you complete the task:

```
You finish work → try to exit
  ↓
Stop hook intercepts (phase: work)
  ↓
Injects eval prompt with rubric
  ↓
You score each dimension (1-10)
You output <eval-verdict>PASS or ITERATE</eval-verdict>
You output <eval-feedback>specific issues</eval-feedback>
  ↓
Stop hook intercepts (phase: evaluate)
  ↓
If PASS → exit allowed ✅
If ITERATE → injects fix prompt with your feedback
  ↓
You fix the issues → try to exit
  ↓
Stop hook intercepts (phase: work) → back to eval
  ↓
... repeat until PASS or max iterations
```

## Evaluation Format (used during eval phase)

When the stop hook asks you to evaluate, output EXACTLY:

```
<eval-scores>
| Dimension | Score | Weight | Weighted | Notes |
|-----------|-------|--------|----------|-------|
| Source quality | 8/10 | 25% | 2.0 | All sources verified, tier-1 |
| Coverage | 6/10 | 20% | 1.2 | Missing competitor X |
| ... | ... | ... | ... | ... |
| **TOTAL** | | | **7.2/10** | |
</eval-scores>

<eval-verdict>ITERATE</eval-verdict>

<eval-feedback>
- Coverage: Add competitor X analysis (search for "competitor X 2026 updates")
- Hook #3 in output.json is declarative, rewrite as curiosity gap
- Missing infographic suitability ratings in entries 4, 7, 11
</eval-feedback>
```

## Canceling the Loop

If the user says "cancel eval loop" or "stop eval loop" at any point:
1. Delete `.claude/eval-loop.local.md`
2. Report the current iteration and last scores
3. Allow normal exit

## Edge Cases

- **Task requires user input mid-way**: Ask the user, then continue. The loop only triggers on exit.
- **Task spawns sub-agents**: Sub-agents are not affected by the eval loop. Only the main session's exit triggers evaluation.
- **Rubric seems miscalibrated after iteration 4**: Flag it to the user, suggest lowering thresholds or adjusting dimensions rather than continuing to iterate.
