# token-spend

A skill that analyzes your local transcripts and reports what's driving your token usage and cost, with an actionable HTML report.

Correctness and privacy notes are in [`SKILL.md`](./SKILL.md). Part of [albertnahas/skills](https://github.com/albertnahas/skills#install).

## Use

Start a task such as "what's eating my Claude Code tokens?", or run the analyzer directly:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/analyze.py" --out ~/token-spend-report.html
open ~/token-spend-report.html
```

Flags: `--since YYYY-MM-DD` (window, default all), `--json PATH` (raw aggregates), `--projects-dir PATH` (non-default transcript location).

## Contents

- `SKILL.md`: the skill definition and workflow.
- `scripts/analyze.py`: the streaming, deduped, model-priced analyzer (stdlib only).
- `scripts/pricing.json`: dated pricing table; update and bump `updated` when prices change.

## License

MIT.
