---
name: eval-rubric
description: Evaluation rubric generation and scoring methodology for the eval-loop plugin. Triggers when generating rubrics for quality evaluation, scoring output against criteria, or calibrating evaluation thresholds.
---

# Eval Rubric, Scoring Methodology

## Auto-Rubric Generation

When no rubric is provided, generate one from the task description using these heuristics:

### Task Type Detection

| Task Signal | Detected Type | Default Dimensions |
|------------|--------------|-------------------|
| "research", "find", "scout", "analyze" | Research | Source quality, Coverage breadth, Fact verification, Actionability, Insight depth |
| "write", "copy", "content", "script" | Content | Hook quality, Emotional resonance, Brand alignment, Platform fit, CTA strength |
| "build", "implement", "create", "code" | Engineering | Correctness, Code quality, Test coverage, Edge cases, Performance |
| "plan", "strategy", "roadmap" | Strategy | Market grounding, Completeness, Prioritization, Feasibility, Measurability |
| "design", "UX", "layout" | Design | Usability, Visual hierarchy, Consistency, Accessibility, Responsiveness |
| "review", "audit", "check" | Audit | Coverage, Accuracy, Severity calibration, Actionability, False positive rate |

### Dimension Template

Each dimension must specify:

```yaml
- name: "Dimension Name"
  weight: 20          # Percentage (all weights must sum to 100)
  threshold: 7        # Minimum acceptable score (1-10)
  criteria:           # What each score level means
    poor: "1-3: Description of failing quality"
    acceptable: "4-6: Description of minimum viable quality"
    good: "7-8: Description of expected quality"
    excellent: "9-10: Description of exceptional quality"
```

### Default Weights by Type

**Research tasks:**
| Dimension | Weight | Threshold |
|-----------|--------|-----------|
| Source quality & verification | 25% | 8 |
| Coverage breadth | 20% | 7 |
| Insight depth & originality | 20% | 7 |
| Actionability | 20% | 7 |
| Structure & clarity | 15% | 6 |

**Content tasks:**
| Dimension | Weight | Threshold |
|-----------|--------|-----------|
| Hook / attention quality | 25% | 7 |
| Core message clarity | 20% | 7 |
| Emotional resonance | 20% | 7 |
| Brand / voice alignment | 20% | 7 |
| CTA effectiveness | 15% | 6 |

**Engineering tasks:**
| Dimension | Weight | Threshold |
|-----------|--------|-----------|
| Correctness | 30% | 8 |
| Code quality & patterns | 20% | 7 |
| Edge case handling | 20% | 7 |
| Test coverage | 15% | 7 |
| Performance | 15% | 6 |

**Strategy tasks:**
| Dimension | Weight | Threshold |
|-----------|--------|-----------|
| Market grounding (data-backed) | 25% | 7 |
| Completeness (all stages covered) | 20% | 7 |
| Prioritization (sequencing logic) | 20% | 7 |
| Feasibility (realistic constraints) | 20% | 7 |
| Measurability (KPIs defined) | 15% | 6 |

## Scoring Calibration

### Anchor Points

To prevent score inflation, calibrate against these anchors:

| Score | Meaning | Analog |
|-------|---------|--------|
| 1-2 | Fundamentally broken, missing, or wrong | Would be rejected in first review |
| 3-4 | Present but weak, vague, or superficial | "Needs significant rework" |
| 5-6 | Adequate, meets minimum bar but unremarkable | "Ship it if deadline is today" |
| 7-8 | Good, clear quality, few issues, professional | "Would approve in code review" |
| 9-10 | Exceptional, surprising quality, insightful, polished | "Would share as an example" |

### Anti-Inflation Rules

1. **Never give 10/10** unless you can articulate what makes it exceptional
2. **7 is the default "good"**: most competent work lands here
3. **If you scored everything ≥7, you're not looking hard enough**: re-read with adversarial intent
4. **Scores must be justified**: every score needs a one-line reason
5. **Score dimensions independently**: a great hook doesn't lift a weak CTA

## Verdict Logic

```
weighted_total = sum(score_i * weight_i) for all dimensions
any_critical_fail = any(score_i < dimension_threshold_i)

if weighted_total >= pass_threshold AND NOT any_critical_fail:
    verdict = PASS
else:
    verdict = ITERATE
```

A single dimension below its threshold triggers ITERATE even if the overall score passes. This prevents strong dimensions from masking weak ones.

## Feedback Quality

When verdict is ITERATE, feedback must be:

1. **Specific**: "Hook #3 is declarative, not curiosity-driven" not "some hooks are weak"
2. **Located**: "In trend-scout-output.json, entry 5" not "somewhere in the output"
3. **Actionable**: "Rewrite as a question: 'Why did MIT...'" not "make it better"
4. **Prioritized**: List most impactful fixes first
5. **Bounded**: Max 7 items per iteration (prevent overwhelm)

## Iteration Convergence

Expect convergence in 2-4 iterations for most tasks:
- **Iteration 1**: Initial output (usually 5-7/10)
- **Iteration 2**: Major fixes applied (usually 6.5-8/10)
- **Iteration 3**: Polish and edge cases (usually 7.5-9/10)
- **Iteration 4**: Final refinements (should pass or the rubric is miscalibrated)

If iteration 4 still fails, the rubric thresholds may be too aggressive. The system should flag this.
