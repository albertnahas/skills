# skill-cost

How much does a skill cost to run? Measure it instead of guessing.

The script runs the skill headless (`claude -p "/<skill> <input>" --output-format json`) across several realistic inputs, in parallel, and reports min, max and average `total_cost_usd`, per model if you like. A run counts only if it did not error and hit no permission denial, so a skill that was blocked from its tools cannot pass as cheap. Skills that detach background work are refused up front, because their real cost never reaches the result.

Runs are real: a skill that posts or writes will do so. Read the side-effects section of `SKILL.md` before using `--dangerous`.

Needs Python 3.10+. Try: "how much does the review skill cost on haiku vs sonnet".
