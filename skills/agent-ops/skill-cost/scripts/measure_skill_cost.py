#!/usr/bin/env python3
"""Measure the cost of a Claude Code skill by running it headless with parameter
variations, then report min / max / average cost.

Each variation is run as `claude -p "/<skill> <variation>" --output-format json`
in an isolated temp cwd. The `total_cost_usd` field is the source of truth.

Safety: by default runs with normal permissions. A skill that needs tools will
show non-empty `permission_denials` and its cost is flagged NOT representative.
`--dangerous` drops the permission gate (bypassPermissions) so tool-using skills
run for real, this can cause side effects (file/git AND external: Slack, Jira,
email, API calls) once per variation. Only use it on skills you trust.
"""
import argparse, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median

# Friendly aliases → canonical model ids. Sonnet is the cost-preserving default.
MODELS = {"haiku": "claude-haiku-4-5-20251001", "sonnet": "claude-sonnet-5", "opus": "claude-opus-4-8"}
ALL_MODELS = ["haiku", "sonnet", "opus"]

# Foreground (in-session) sub-agents ARE waited-for and billed into total_cost_usd
# (empirically confirmed), so skills that use them measure correctly. The ONLY
# unmeasurable case is a DETACHED child: `run_in_background: true` agents or a
# shell-out to a nested `claude -p`, where the parent returns at launch and the
# child's cost never lands in the result. Detect only that and refuse.
BG_MARKERS = re.compile(r"run_in_background|claude\s+-p\b|cloud routine|detached (process|agent)", re.I)
# Secondary runtime signal (warn only) that a run returned at background launch.
BG_RESULT = re.compile(r"now running in the background|running in the background|I've launched", re.I)


def _version_key(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)) or (0,)


def resolve_skill(name: str, cwd: str) -> tuple:
    """Resolve a skill name to (invocation_token, skill_md_path) from disk, before spending
    any API calls. Plugin skills resolve to the reliable namespaced form `plugin:skill`;
    personal/project skills to their bare name. Exits on unknown or ambiguous names."""
    want_plugin, skill = name.split(":", 1) if ":" in name else (None, name)
    home = Path.home()
    matches = {}  # invocation_token -> (skill_md_path, version_key)
    for base in (home / ".claude/skills", Path(cwd) / ".claude/skills"):
        p = base / skill / "SKILL.md"
        if p.is_file():
            matches.setdefault(skill, (p, (10**9,)))  # local skill, bare token
    for p in home.glob(f".claude/plugins/cache/*/*/*/**/skills/{skill}/SKILL.md"):
        parts = p.parts
        plugin, ver = parts[parts.index("cache") + 2], parts[parts.index("cache") + 3]
        token, vk = f"{plugin}:{skill}", _version_key(ver)
        if token not in matches or vk > matches[token][1]:
            matches[token] = (p, vk)
    if want_plugin:
        token = f"{want_plugin}:{skill}"
        if token in matches:
            return token, str(matches[token][0])
        sys.exit(f"Cannot resolve '{name}': no installed plugin '{want_plugin}' provides skill '{skill}'.")
    if not matches:
        sys.exit(f"Cannot resolve skill '{skill}' on disk (personal, project, or installed plugins). "
                 "Pass the exact name, e.g. --skill plugin-name:skill-name.")
    if len(matches) > 1:
        sys.exit(f"'{skill}' is ambiguous, provided by: {', '.join(sorted(matches))}. Re-run with the exact one.")
    token, (path, _) = next(iter(matches.items()))
    return token, str(path)


def preflight_background(skill_md: str) -> None:
    hit = BG_MARKERS.search(Path(skill_md).read_text())
    if hit:
        sys.exit(f"REFUSING: {skill_md} spawns a DETACHED child (matched '{hit.group(0)}': "
                 "run_in_background agent or nested `claude -p`). The parent returns at launch, so its "
                 "cost never includes the child, not measurable by this harness. Foreground/in-session "
                 "sub-agents ARE measured; only detached ones are not. See 'Background skills' in SKILL.md.")


def run_once(skill: str, variation: str, model: str | None, dangerous: bool, cwd: str) -> dict:
    prompt = f"/{skill}" + (f" {variation}" if variation else "")
    cmd = ["claude", "-p", prompt, "--output-format", "json"]
    if model:
        cmd += ["--model", model]
    if dangerous:
        cmd += ["--permission-mode", "bypassPermissions"]
    # Isolate nothing here: run in the caller's cwd so project/plugin-local skills resolve.
    # One failed run must never discard the others, so every failure returns a dict.
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=1200)
        r = json.loads(proc.stdout)
    except subprocess.TimeoutExpired:
        return {"variation": variation, "valid": False, "error": "timeout (1200s)", "cost": None}
    except FileNotFoundError:
        return {"variation": variation, "valid": False, "error": "`claude` not on PATH", "cost": None}
    except json.JSONDecodeError:
        return {"variation": variation, "valid": False, "error": "non-JSON output",
                "cost": None, "stderr": proc.stderr[-400:]}
    denials = len(r.get("permission_denials") or [])
    turns = r.get("num_turns") or 0
    model = list((r.get("modelUsage") or {}).keys())
    result_txt = (r.get("result") or "")[:300]
    # A real run made at least one model call. turns==0 / empty model = the skill never
    # ran (e.g. "Unknown command: /skill" for an unresolved plugin skill): reject it.
    valid = not r.get("is_error") and denials == 0 and turns >= 1 and bool(model)
    bg_suspect = bool(BG_RESULT.search(result_txt))
    return {
        "variation": variation,
        "valid": valid,
        "cost": r.get("total_cost_usd"),
        "denials": denials,
        "is_error": bool(r.get("is_error")),
        "turns": turns,
        "duration_ms": r.get("duration_ms"),
        "result": result_txt,
        "bg_suspect": bg_suspect,
        "model": model,
        "usage": {
            "input": r.get("usage", {}).get("input_tokens"),
            "output": r.get("usage", {}).get("output_tokens"),
            "cache_read": r.get("usage", {}).get("cache_read_input_tokens"),
        },
    }


def write_frontmatter(skill_md: Path, summary: dict) -> None:
    text = skill_md.read_text()
    if not text.startswith("---\n") or "\n---" not in text[4:]:
        sys.exit(f"{skill_md} has no complete YAML frontmatter, refusing to write.")
    end = text.index("\n---", 4)
    fm, body = text[4:end], text[end + 4:]
    fm = re.sub(r"\ncost_estimate:.*?(?=\n\S|\Z)", "", fm, flags=re.S).rstrip("\n")
    block = (
        "\ncost_estimate:\n"
        f"  currency: usd\n"
        f"  min: {summary['min']}\n"
        f"  max: {summary['max']}\n"
        f"  avg: {summary['avg']}\n"
        f"  samples: {summary['valid_runs']}\n"
        f"  model: {summary['model']}\n"
        f"  measured_at: {summary['measured_at']}\n"
    )
    skill_md.write_text(f"---\n{fm}{block}---{body}")
    print(f"Wrote cost_estimate to {skill_md}")


def summarize(skill: str, runs: list) -> dict | None:
    valid = [r for r in runs if r["valid"] and r["cost"] is not None]
    costs = [r["cost"] for r in valid]
    if not costs:
        return None
    models = sorted({m for r in valid for m in (r.get("model") or [])})
    return {
        "skill": skill, "total_runs": len(runs), "valid_runs": len(valid),
        "min": round(min(costs), 4), "max": round(max(costs), 4),
        "avg": round(mean(costs), 4), "median": round(median(costs), 4),
        "model": ", ".join(models) or "unknown",
        "measured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Cost-analyze a Claude Code skill headless.")
    ap.add_argument("--skill", required=True, help="Target skill name (invoked as /skill).")
    ap.add_argument("--variation", action="append", default=[], help="Arg string appended after /skill. Repeatable.")
    ap.add_argument("--variations-file", help="File with one variation per line.")
    ap.add_argument("--runs", type=int, default=1, help="Repeat each variation N times (averages noise).")
    ap.add_argument("--model", default="sonnet",
                    help="haiku|sonnet|opus (default sonnet, cost-preserving), a raw model id, "
                         "'all' to compare across haiku+sonnet+opus, or 'native' to let the skill/config "
                         "pick (real cost, not cost-controlled).")
    ap.add_argument("--parallel", type=int, default=4, help="Max concurrent headless runs.")
    ap.add_argument("--cwd", help="Directory to run from. Default: current dir. Set to a repo so its project/plugin skills resolve.")
    ap.add_argument("--skill-md", help="Path to the target SKILL.md. Pre-flight aborts if it forks background/parallel agents (unmeasurable).")
    ap.add_argument("--dangerous", action="store_true", help="Drop permission gate so tool-using skills run for real (side effects!).")
    ap.add_argument("--json-out", help="Write full per-run results here.")
    ap.add_argument("--write-frontmatter", help="Path to target SKILL.md to record cost_estimate into.")
    args = ap.parse_args()

    variations = list(args.variation)
    if args.variations_file:
        variations += [l for l in Path(args.variations_file).read_text().splitlines() if l.strip()]
    if not variations:
        variations = [""]  # single bare invocation

    if args.model == "all":
        model_labels = ALL_MODELS
    elif args.model == "native":
        model_labels = ["native"]
    else:
        model_labels = [args.model]
    jobs = [(v, ml) for v in variations for ml in model_labels for _ in range(args.runs)]

    cwd = args.cwd or os.getcwd()

    # Resolve the exact skill name + SKILL.md from disk BEFORE any paid runs, and
    # gate on the background check. Fails loudly on unknown/ambiguous names.
    invocation, resolved_md = resolve_skill(args.skill, cwd)
    preflight_background(args.skill_md or resolved_md)
    print(f"Resolved '{args.skill}' → /{invocation}   ({resolved_md})")

    if args.dangerous:
        print("⚠️  --dangerous: permission gate dropped. Tool-using skills WILL cause real side "
              "effects (incl. external: Slack/Jira/email), once per run.", file=sys.stderr)

    def run_job(job: tuple) -> dict:
        variation, label = job
        model_id = None if label == "native" else MODELS.get(label, label)
        r = run_once(invocation, variation, model_id, args.dangerous, cwd)
        r["model_req"] = label
        if label != "native" and r.get("model"):
            observed = [m.split("[")[0] for m in r["model"]]  # strip fast-mode "[1m]"
            r["model_mismatch"] = MODELS.get(label, label) not in observed
        return r

    with ThreadPoolExecutor(max_workers=args.parallel) as ex:
        results = list(ex.map(run_job, jobs))

    multi = len(model_labels) > 1
    print(f"\n{'variation':<30} {'model':<26} {'cost':>10}  {'ok':>4}  turns")
    print("-" * 82)
    for r in results:
        label = (r["variation"] or "(bare)")[:28]
        obs = (", ".join(r.get("model") or []) or r.get("model_req") or "?")[:24]
        c = f"${r['cost']:.4f}" if r["cost"] is not None else "n/a"
        ok = "yes" if r["valid"] else ("DENY" if r.get("denials") else "ERR")
        print(f"{label:<30} {obs:<26} {c:>10}  {ok:>4}  {r.get('turns','?')}")

    overall = summarize(args.skill, results)
    if overall is None:
        print("\nNo representative runs (all errored or hit permission denials).")
        if not args.dangerous:
            print("If the skill uses tools, it needs --dangerous to run for real (see safety note).")
        sys.exit(2)

    per_model = {}
    if multi:
        print(f"\n=== {args.skill}: cost by model ===")
        for ml in model_labels:
            s = summarize(args.skill, [r for r in results if r["model_req"] == ml])
            if s:
                per_model[ml] = s
                print(f"  {ml:<8} min ${s['min']:<8} avg ${s['avg']:<8} max ${s['max']:<8} ({s['valid_runs']}/{s['total_runs']})")
            else:
                print(f"  {ml:<8} no representative runs")
    else:
        print(f"\n=== {args.skill}: {overall['valid_runs']}/{overall['total_runs']} representative runs ({overall['model']}) ===")
        print(f"min ${overall['min']}   avg ${overall['avg']}   max ${overall['max']}   (median ${overall['median']})")
    if overall["valid_runs"] < overall["total_runs"]:
        print(f"⚠️  {overall['total_runs'] - overall['valid_runs']} run(s) excluded (error, denial, or non-execution): coverage incomplete.")
    if any(r.get("bg_suspect") for r in results):
        print("⚠️  A run's output suggests the skill launched a background/parallel agent. If so, the cost "
              "above is LAUNCH-ONLY, not the real total. Re-check the target SKILL.md and pass --skill-md.")
    mism = [r for r in results if r.get("model_mismatch")]
    if mism:
        obs = sorted({m for r in mism for m in (r.get("model") or [])})
        print(f"⚠️  Requested model did not take effect for {len(mism)} run(s): the skill pins its own model "
              f"(frontmatter `model:` or sub-agents). Observed: {', '.join(obs)}. A forced-model or "
              "--model all comparison is meaningless here, use --model native for this skill.")

    if args.json_out:
        payload = {"summary": overall, "runs": results}
        if per_model:
            payload["by_model"] = per_model
        Path(args.json_out).write_text(json.dumps(payload, indent=2))
        print(f"Full results: {args.json_out}")
    if args.write_frontmatter:
        if multi:
            print("Frontmatter write skipped: run a single --model to record one canonical cost_estimate.")
        else:
            write_frontmatter(Path(args.write_frontmatter), overall)


if __name__ == "__main__":
    main()
