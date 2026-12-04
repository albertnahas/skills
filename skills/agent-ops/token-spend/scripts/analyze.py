#!/usr/bin/env python3
"""Analyze Claude Code token spend from local transcripts.

Streams every ~/.claude/projects/**/*.jsonl transcript line-by-line, dedupes the
replayed turns that resumed/forked sessions produce, prices each request from a
dated pricing table, and writes a self-contained HTML report with actionable
breakdowns: cost by category and model, spend concentration by session, and the
specific Bash commands and Read patterns that dump the most context.

Two numbers, never multiplied together:
  - cache/usage TOKENS = cost (cache-read already contains re-read/compounding).
  - tool_result CHARS  = attribution (which command/file introduced the bulk).

Privacy: only aggregates leave this script. Commands are truncated to their
leading word plus subcommand (`git diff`), reads are bucketed by file extension.
No prompt text, file paths, full command lines, or session titles are written.
"""
import argparse
import glob
import html
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))

LONG_SESSION_TURNS = 150      # assistant turns beyond which a session is "long"
UNBOUNDED_READ_CHARS = 20_000  # a full-file read bigger than this ~= 5k tokens
BIG_BASH_CHARS = 50_000        # a single command dumping more than this ~= 12k tokens

CMD_WRAPPERS = {"rtk", "command", "sudo", "nohup", "time", "env", "xargs"}
CMD_MULTIWORD = {"git", "npm", "npx", "yarn", "pnpm", "cargo", "docker", "gh",
                 "kubectl", "bundle", "rails", "rake", "brew", "make", "poetry",
                 "pip", "pip3", "terraform"}
# strippable leading tokens inside a segment (control-flow prefixes, wrappers)
CMD_STRIP = CMD_WRAPPERS | {"do", "then", "else"}
# leading tokens that mean "this segment isn't the cost source" (navigation / noise)
CMD_NOISE = {"echo", "printf", ":", "true", "false", "sleep", "wait", "unset",
             "export", "set", "source", ".", "for", "while", "if", "case", "read"}


def load_pricing(path):
    with open(path) as f:
        return json.load(f)


def rate_for(model, pricing):
    if model in pricing.get("skip_models", []):
        return "SKIP", None
    models = pricing["models"]
    if model in models:
        return models[model], model
    low = (model or "").lower()
    for fam, rates in pricing["families"].items():
        if fam in low:
            return rates, f"{fam}*"
    return None, None


def cost_usd(tok, rates):
    return (
        tok["input"] * rates["input"]
        + tok["output"] * rates["output"]
        + tok["cw5"] * rates["cache_write_5m"]
        + tok["cw1h"] * rates["cache_write_1h"]
        + tok["cr"] * rates["cache_read"]
    ) / 1_000_000


def parse_ts(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return v / 1000 if v > 1e12 else v
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def tool_result_len(content):
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        return sum(len(b["text"]) for b in content
                   if isinstance(b, dict) and isinstance(b.get("text"), str))
    return 0


def bash_bucket(cmd):
    """Attribute a (possibly compound) command to its real cost-producing word.

    Splits on shell separators and picks the first segment that isn't navigation
    (`cd ...`) or noise (`echo`, `for`, ...), so `cd x && grep y` buckets as
    `grep`, not `cd`. Output is at most `command subcommand` (e.g. `git diff`) so
    no arguments, paths, or flags leak into the report.
    """
    if not (cmd or "").strip():
        return "unknown"
    fallback = None
    for seg in re.split(r"&&|\|\||;|\|", cmd):
        toks = seg.strip().split()
        while toks and (toks[0] in CMD_STRIP or
                        ("=" in toks[0] and "/" not in toks[0].split("=", 1)[0])):
            toks = toks[1:]
        if not toks:
            continue
        base = toks[0].split("/")[-1]
        if base == "cd":                 # navigation segment: never the cost source
            continue
        if base in CMD_NOISE:
            fallback = fallback or (base, toks)
            continue
        if base in CMD_MULTIWORD and len(toks) > 1:
            sub = toks[1]
            if sub and not sub.startswith("-") and "/" not in sub and "$" not in sub:
                return f"{base} {sub}"
        return base or "unknown"
    if fallback:
        return fallback[0]
    return "unknown"


def analyze(projects_dir, pricing, since_ts=None):
    files = sorted(glob.glob(os.path.join(projects_dir, "**", "*.jsonl"), recursive=True))
    seen = set()
    dup_count = 0

    by_model = defaultdict(lambda: {"requests": 0, "input": 0, "output": 0, "cw5": 0,
                                    "cw1h": 0, "cr": 0, "cost": 0.0, "priced": True, "key": None})
    sessions = defaultdict(lambda: {"turns": 0, "cost": 0.0, "cr": 0, "cw": 0, "tot": 0,
                                    "project": "", "ts": None})
    tool_chars = defaultdict(int)
    tool_calls = defaultdict(int)
    bash_cmd = defaultdict(lambda: {"chars": 0, "calls": 0, "max": 0})
    read_ext = defaultdict(lambda: {"chars": 0, "calls": 0, "unbounded": 0, "unbounded_big": 0})
    skipped_records = 0

    for fi, path in enumerate(files):
        if fi % 200 == 0:
            print(f"  ...{fi}/{len(files)} files", file=sys.stderr)
        # tool_use_id -> (name, bucket_key, unbounded); reset per file
        tmap = {}
        try:
            fh = open(path, "r", encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                msg = r.get("message")
                if not isinstance(msg, dict):
                    continue

                content = msg.get("content")
                if isinstance(content, list):
                    for b in content:
                        if not isinstance(b, dict):
                            continue
                        t = b.get("type")
                        if t == "tool_use":
                            name = b.get("name") or "unknown"
                            inp = b.get("input") or {}
                            bucket, unbounded = None, False
                            if name == "Bash":
                                bucket = bash_bucket(inp.get("command"))
                            elif name == "Read":
                                fp = inp.get("file_path") or ""
                                ext = os.path.splitext(fp)[1].lower() or "(none)"
                                bucket = ext
                                unbounded = inp.get("offset") is None and inp.get("limit") is None
                            tmap[b.get("id")] = (name, bucket, unbounded)
                        elif t == "tool_result":
                            name, bucket, unbounded = tmap.get(b.get("tool_use_id"), ("unknown", None, False))
                            n = tool_result_len(b.get("content"))
                            tool_chars[name] += n
                            tool_calls[name] += 1
                            if name == "Bash" and bucket is not None:
                                bc = bash_cmd[bucket]
                                bc["chars"] += n
                                bc["calls"] += 1
                                bc["max"] = max(bc["max"], n)
                            elif name == "Read" and bucket is not None:
                                rc = read_ext[bucket]
                                rc["chars"] += n
                                rc["calls"] += 1
                                if unbounded:
                                    rc["unbounded"] += 1
                                    if n > UNBOUNDED_READ_CHARS:
                                        rc["unbounded_big"] += 1

                if r.get("type") != "assistant":
                    continue
                usage = msg.get("usage")
                if not isinstance(usage, dict):
                    continue
                if since_ts is not None:
                    ts = parse_ts(r.get("timestamp"))
                    if ts is not None and ts < since_ts:
                        continue

                key = (msg.get("id"), r.get("requestId"))
                if key in seen:
                    dup_count += 1
                    continue
                seen.add(key)

                model = msg.get("model") or "unknown"
                rates, matched = rate_for(model, pricing)
                if rates == "SKIP":
                    skipped_records += 1
                    continue

                cc = usage.get("cache_creation") or {}
                cw5, cw1h = cc.get("ephemeral_5m_input_tokens"), cc.get("ephemeral_1h_input_tokens")
                if cw5 is None and cw1h is None:
                    cw5 = usage.get("cache_creation_input_tokens", 0) or 0
                    cw1h = 0
                tok = {"input": usage.get("input_tokens", 0) or 0,
                       "output": usage.get("output_tokens", 0) or 0,
                       "cw5": cw5 or 0, "cw1h": cw1h or 0,
                       "cr": usage.get("cache_read_input_tokens", 0) or 0}

                m = by_model[model]
                m["requests"] += 1
                for k in ("input", "output", "cw5", "cw1h", "cr"):
                    m[k] += tok[k]
                req_cost = 0.0
                if rates is None:
                    m["priced"] = False
                else:
                    req_cost = cost_usd(tok, rates)
                    m["cost"] += req_cost
                    m["key"] = matched

                sid = r.get("sessionId")
                if sid:
                    s = sessions[sid]
                    s["turns"] += 1
                    s["cost"] += req_cost
                    s["cr"] += tok["cr"]
                    s["cw"] += tok["cw5"] + tok["cw1h"]
                    s["tot"] += sum(tok.values())
                    if not s["project"]:
                        s["project"] = os.path.basename((r.get("cwd") or "").rstrip("/")) or "?"
                    if s["ts"] is None:
                        s["ts"] = parse_ts(r.get("timestamp"))

    return {"by_model": by_model, "sessions": sessions, "dup_count": dup_count,
            "n_files": len(files), "n_sessions": len(sessions),
            "skipped_records": skipped_records, "tool_chars": tool_chars,
            "tool_calls": tool_calls, "bash_cmd": bash_cmd, "read_ext": read_ext}


def fmt_int(n):
    return f"{int(n):,}"


def fmt_usd(x):
    return f"${x:,.2f}" if x >= 0.005 else f"${x:.4f}"


def fmt_mb(chars):
    return f"{chars/1_000_000:.1f} MB" if chars >= 1_000_000 else f"{chars/1000:.0f} KB"


def build_html(data, pricing, since_label):
    bm = data["by_model"]
    total_cost = sum(m["cost"] for m in bm.values())
    total_tok = sum(m["input"] + m["output"] + m["cw5"] + m["cw1h"] + m["cr"] for m in bm.values())

    comp = {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0}
    comp_cost = {"input": 0.0, "output": 0.0, "cache_write": 0.0, "cache_read": 0.0}
    for model, m in bm.items():
        comp["input"] += m["input"]; comp["output"] += m["output"]
        comp["cache_write"] += m["cw5"] + m["cw1h"]; comp["cache_read"] += m["cr"]
        rates, _ = rate_for(model, pricing)
        if isinstance(rates, dict):
            comp_cost["input"] += m["input"] * rates["input"] / 1e6
            comp_cost["output"] += m["output"] * rates["output"] / 1e6
            comp_cost["cache_write"] += (m["cw5"] * rates["cache_write_5m"] + m["cw1h"] * rates["cache_write_1h"]) / 1e6
            comp_cost["cache_read"] += m["cr"] * rates["cache_read"] / 1e6

    def pct(x, tot):
        return (100 * x / tot) if tot else 0

    def bar(p, cls=""):
        return f'<div class="bar {cls}"><span style="width:{min(p,100):.1f}%"></span></div>'

    esc = html.escape

    # ---- composition ----
    labels = {"input": "Input (uncached)", "output": "Output", "cache_write": "Cache write", "cache_read": "Cache read"}
    comp_rows = ""
    for k in ("cache_read", "cache_write", "input", "output"):
        comp_rows += (f"<tr><td>{labels[k]}</td><td class='num'>{fmt_int(comp[k])}</td>"
                      f"<td class='num'>{pct(comp[k], total_tok):.1f}%</td>"
                      f"<td class='num'>{fmt_usd(comp_cost[k])}</td><td class='num'>{pct(comp_cost[k], total_cost):.1f}%</td>"
                      f"<td class='barcell'>{bar(pct(comp_cost[k], total_cost))}</td></tr>")

    # ---- by model ----
    priced = sorted([(mo, m) for mo, m in bm.items() if m["priced"]], key=lambda x: -x[1]["cost"])
    unpriced = [(mo, m) for mo, m in bm.items() if not m["priced"]]
    model_rows = ""
    for model, m in priced:
        mt = m["input"] + m["output"] + m["cw5"] + m["cw1h"] + m["cr"]
        model_rows += (f"<tr><td>{esc(model)}</td><td class='num'>{fmt_int(m['requests'])}</td>"
                       f"<td class='num'>{fmt_int(mt)}</td><td class='num'>{pct(mt, total_tok):.1f}%</td>"
                       f"<td class='num'>{fmt_usd(m['cost'])}</td><td class='num'>{pct(m['cost'], total_cost):.1f}%</td>"
                       f"<td class='barcell'>{bar(pct(m['cost'], total_cost))}</td></tr>")
    unpriced_block = ""
    if unpriced:
        rows = "".join(f"<tr><td>{esc(mo)}</td><td class='num'>{fmt_int(m['requests'])}</td>"
                       f"<td class='num'>{fmt_int(m['input']+m['output']+m['cw5']+m['cw1h']+m['cr'])}</td></tr>"
                       for mo, m in unpriced)
        unpriced_block = ("<h2>Unpriced models <span class='warn'>&#9888; excluded from cost</span></h2>"
                          "<p class='muted'>No pricing entry matched these ids &mdash; tokens counted, cost not. Add them to <code>pricing.json</code>.</p>"
                          "<div class='overflow'><table><thead><tr><th>Model</th><th class='num'>Requests</th><th class='num'>Tokens</th></tr></thead>"
                          f"<tbody>{rows}</tbody></table></div>")

    # ---- session concentration ----
    sess = sorted(data["sessions"].values(), key=lambda s: -s["cost"])
    top10_share = pct(sum(s["cost"] for s in sess[:10]), total_cost)
    long_sessions = [s for s in sess if s["turns"] > LONG_SESSION_TURNS]
    long_cost_share = pct(sum(s["cost"] for s in long_sessions), total_cost)
    sess_rows, cum = "", 0.0
    for s in sess[:15]:
        cum += s["cost"]
        crshare = pct(s["cr"], s["tot"])
        longtag = " <span class='tag'>long</span>" if s["turns"] > LONG_SESSION_TURNS else ""
        sess_rows += (f"<tr><td>{esc(s['project'] or '?')}{longtag}</td>"
                      f"<td class='num'>{fmt_int(s['turns'])}</td>"
                      f"<td class='num'>{fmt_usd(s['cost'])}</td><td class='num'>{pct(s['cost'], total_cost):.1f}%</td>"
                      f"<td class='num'>{pct(cum, total_cost):.0f}%</td>"
                      f"<td class='num'>{crshare:.0f}%</td>"
                      f"<td class='barcell'>{bar(pct(s['cost'], total_cost))}</td></tr>")

    # ---- bash offenders ----
    bash = sorted(data["bash_cmd"].items(), key=lambda kv: -kv[1]["chars"])
    bash_total = sum(v["chars"] for _, v in bash)
    bash_rows = ""
    for name, v in bash[:15]:
        bash_rows += (f"<tr><td><code>{esc(name)}</code></td><td class='num'>{fmt_int(v['calls'])}</td>"
                      f"<td class='num'>{fmt_mb(v['chars'])}</td><td class='num'>~{fmt_int(v['chars']/4)}</td>"
                      f"<td class='num'>{fmt_mb(v['max'])}</td>"
                      f"<td class='barcell'>{bar(pct(v['chars'], bash_total))}</td></tr>")
    big_bash = sorted([(n, v) for n, v in bash if v["max"] > BIG_BASH_CHARS], key=lambda kv: -kv[1]["max"])

    # ---- read offenders ----
    reads = sorted(data["read_ext"].items(), key=lambda kv: -kv[1]["chars"])
    read_total = sum(v["chars"] for _, v in reads)
    unbounded_big = sum(v["unbounded_big"] for _, v in reads)
    read_rows = ""
    for ext, v in reads[:12]:
        read_rows += (f"<tr><td><code>{esc(ext)}</code></td><td class='num'>{fmt_int(v['calls'])}</td>"
                      f"<td class='num'>{fmt_int(v['unbounded'])}</td>"
                      f"<td class='num'>{fmt_mb(v['chars'])}</td><td class='num'>~{fmt_int(v['chars']/4)}</td>"
                      f"<td class='barcell'>{bar(pct(v['chars'], read_total))}</td></tr>")

    # ---- recommendations (each cites its triggering number) ----
    recs = []
    if top10_share >= 30:
        recs.append(f"<b>Spend is concentrated:</b> your top 10 sessions are <b>{top10_share:.0f}%</b> of all cost. "
                    "The cheapest lever is fewer, shorter sessions &mdash; those few are where to start.")
    if long_sessions:
        recs.append(f"<b>{len(long_sessions)} sessions ran past {LONG_SESSION_TURNS} turns</b> "
                    f"({long_cost_share:.0f}% of spend). Long sessions re-read their whole context every turn, which is why "
                    "cache tokens dominate. Run <code>/clear</code> at task boundaries instead of continuing one session across tasks.")
    cr_share = pct(comp_cost['cache_read'], total_cost)
    cw_share = pct(comp_cost['cache_write'], total_cost)
    if cr_share + cw_share >= 50:
        recs.append(f"<b>Cache is {cr_share + cw_share:.0f}% of cost</b> (read {cr_share:.0f}% + write {cw_share:.0f}%). "
                    "This is context size &times; session length, not any single call. Shrinking what enters context "
                    "(below) and clearing more often both attack it directly.")
    if unbounded_big:
        recs.append(f"<b>{fmt_int(unbounded_big)} full-file reads exceeded {UNBOUNDED_READ_CHARS//1000}K chars</b> with no "
                    "<code>offset</code>/<code>limit</code>. Each one lands in context and is re-read on every later turn. "
                    "Read ranges, or grep for the lines you need.")
    if big_bash:
        n, v = big_bash[0]
        recs.append(f"<b>Your biggest single command dump was <code>{esc(n)}</code> at {fmt_mb(v['max'])}</b> "
                    f"({len(big_bash)} command types had calls over {BIG_BASH_CHARS//1000}K chars). Pipe verbose output through "
                    "<code>head</code>/<code>tail</code>, or a token-thinning proxy like rtk, before it enters context.")
    if not recs:
        recs.append("No dominant waste pattern stood out against the thresholds &mdash; spend looks well distributed.")
    rec_html = "".join(f"<li>{r}</li>" for r in recs)

    gen = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M %Z")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Claude Code Token Spend</title>
<style>
  :root {{ color-scheme: light dark; }}
  * {{ box-sizing: border-box; }}
  body {{ font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
    margin: 0 auto; padding: 2rem 1.25rem; max-width: 980px; background: #fbfbfd; color: #1a1a1e; }}
  @media (prefers-color-scheme: dark) {{ body {{ background: #16161a; color: #e7e7ea; }} }}
  h1 {{ font-size: 1.7rem; margin: 0 0 .25rem; }}
  h2 {{ font-size: 1.15rem; margin: 2.2rem 0 .5rem; }}
  .muted, .sub {{ color: #7a7a85; font-size: .85rem; }}
  .cards {{ display: flex; flex-wrap: wrap; gap: .75rem; margin: 1.2rem 0; }}
  .card {{ flex: 1 1 150px; background: rgba(128,128,140,.09); border-radius: 12px; padding: .9rem 1rem; }}
  .card .k {{ font-size: .78rem; color: #7a7a85; text-transform: uppercase; letter-spacing: .04em; }}
  .card .v {{ font-size: 1.5rem; font-weight: 650; margin-top: .15rem; }}
  table {{ width: 100%; border-collapse: collapse; margin: .3rem 0; font-variant-numeric: tabular-nums; }}
  th, td {{ text-align: left; padding: .45rem .6rem; border-bottom: 1px solid rgba(128,128,140,.18); }}
  th.num, td.num {{ text-align: right; }}
  thead th {{ font-size: .76rem; color: #7a7a85; text-transform: uppercase; letter-spacing: .03em; border-bottom-width: 2px; }}
  .barcell {{ width: 18%; }}
  .bar {{ background: rgba(128,128,140,.18); border-radius: 5px; height: 9px; overflow: hidden; }}
  .bar span {{ display: block; height: 100%; background: linear-gradient(90deg,#6d8bff,#9a6dff); border-radius: 5px; }}
  .warn {{ color: #c0392b; font-size: .8rem; font-weight: 600; }}
  .tag {{ font-size: .68rem; background: rgba(230,167,0,.2); color: #b07d00; padding: .05em .4em; border-radius: 4px; vertical-align: middle; }}
  .note {{ background: rgba(255,196,0,.10); border-left: 3px solid #e6a700; padding: .6rem .8rem; border-radius: 6px; font-size: .85rem; margin: 1rem 0; }}
  .recs {{ background: rgba(109,139,255,.09); border: 1px solid rgba(109,139,255,.25); border-radius: 12px; padding: .4rem 1.2rem; margin: 1rem 0; }}
  .recs li {{ margin: .7rem 0; }}
  code {{ background: rgba(128,128,140,.15); padding: .05em .35em; border-radius: 4px; font-size: .85em; }}
  .overflow {{ overflow-x: auto; }}
  footer {{ margin-top: 2.5rem; font-size: .78rem; color: #7a7a85; }}
</style></head>
<body>
  <h1>Claude Code Token Spend</h1>
  <div class="sub">Generated {gen} &middot; {esc(since_label)} &middot; {fmt_int(data['n_sessions'])} sessions across {fmt_int(data['n_files'])} transcript files</div>

  <div class="cards">
    <div class="card"><div class="k">Est. cost</div><div class="v">{fmt_usd(total_cost)}</div></div>
    <div class="card"><div class="k">Total tokens</div><div class="v">{fmt_int(total_tok)}</div></div>
    <div class="card"><div class="k">Top 10 sessions</div><div class="v">{top10_share:.0f}%</div></div>
    <div class="card"><div class="k">Replays deduped</div><div class="v">{fmt_int(data['dup_count'])}</div></div>
  </div>

  <h2>What to change</h2>
  <ul class="recs">{rec_html}</ul>

  <div class="note">Cost is an <b>API-equivalent estimate</b> from published pricing (table dated {pricing['updated']}).
    On a Max/Pro plan it is not an actual charge. Long-context (1M) premium tiers are priced at standard rates.</div>

  <h2>Where the tokens &amp; money go</h2>
  <p class="muted">Cost-% is dollar-weighted; token-% is raw volume. They diverge because output costs 5&times; input and
    cache-read 0.1&times; &mdash; the dollar column answers "what's expensive". Cache-read already includes every re-read of context.</p>
  <div class="overflow"><table>
    <thead><tr><th>Category</th><th class="num">Tokens</th><th class="num">Token %</th><th class="num">Est. cost</th><th class="num">Cost %</th><th>Cost share</th></tr></thead>
    <tbody>{comp_rows}</tbody></table></div>

  <h2>By model</h2>
  <div class="overflow"><table>
    <thead><tr><th>Model</th><th class="num">Requests</th><th class="num">Tokens</th><th class="num">Token %</th><th class="num">Est. cost</th><th class="num">Cost %</th><th>Cost share</th></tr></thead>
    <tbody>{model_rows}</tbody></table></div>
  {unpriced_block}

  <h2>Spend by session</h2>
  <p class="muted">Ranked by cost. "Cum %" is the running share &mdash; watch how few sessions reach the bulk of it.
    "Cache-read %" is that session's re-read share of its own tokens; high + many turns = a long session paying to re-read itself.</p>
  <div class="overflow"><table>
    <thead><tr><th>Project</th><th class="num">Turns</th><th class="num">Est. cost</th><th class="num">Cost %</th><th class="num">Cum %</th><th class="num">Cache-read %</th><th>Cost share</th></tr></thead>
    <tbody>{sess_rows}</tbody></table></div>

  <h2>What Bash dumps into context</h2>
  <p class="muted">Which commands produce the most <code>tool_result</code> output (chars = context volume, the thing that then gets cached and re-read). "Max/call" flags one-shot giant dumps vs many small calls.</p>
  <div class="overflow"><table>
    <thead><tr><th>Command</th><th class="num">Calls</th><th class="num">Output</th><th class="num">~Tokens</th><th class="num">Max/call</th><th>Share</th></tr></thead>
    <tbody>{bash_rows}</tbody></table></div>

  <h2>What Read pulls into context</h2>
  <p class="muted">By file extension. "Unbounded" = reads with no <code>offset</code>/<code>limit</code> (whole file); those are the ones worth turning into ranged reads or greps.</p>
  <div class="overflow"><table>
    <thead><tr><th>Extension</th><th class="num">Reads</th><th class="num">Unbounded</th><th class="num">Output</th><th class="num">~Tokens</th><th>Share</th></tr></thead>
    <tbody>{read_rows}</tbody></table></div>

  <footer>Pricing: {esc(pricing['source'])} ({pricing['updated']}). Deduped on (message.id, requestId).
    Aggregates only &mdash; commands shown as leading word + subcommand, reads bucketed by extension; no paths or content included.</footer>
</body></html>"""


def main():
    ap = argparse.ArgumentParser(description="Analyze Claude Code token spend from local transcripts.")
    ap.add_argument("--projects-dir", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--pricing", default=os.path.join(HERE, "pricing.json"))
    ap.add_argument("--since", default=None, help="ISO date (YYYY-MM-DD) lower bound; default all sessions")
    ap.add_argument("--out", default=os.path.join(os.getcwd(), "token-spend-report.html"))
    ap.add_argument("--json", default=None, help="also write raw aggregates to this JSON path")
    args = ap.parse_args()

    pricing = load_pricing(args.pricing)
    since_ts, since_label = None, "all sessions"
    if args.since:
        since_ts = datetime.fromisoformat(args.since).replace(tzinfo=timezone.utc).timestamp()
        since_label = f"since {args.since}"

    print(f"Scanning {args.projects_dir} ...", file=sys.stderr)
    data = analyze(args.projects_dir, pricing, since_ts)

    # reconciliation: per-command chars must sum to the per-tool Bash total
    bash_attr = sum(v["chars"] for v in data["bash_cmd"].values())
    if data["tool_chars"].get("Bash", 0) != bash_attr:
        print(f"  [warn] Bash attribution {bash_attr} != tool total {data['tool_chars'].get('Bash',0)}", file=sys.stderr)

    with open(args.out, "w", encoding="utf-8") as f:
        f.write(build_html(data, pricing, since_label))

    total_cost = sum(m["cost"] for m in data["by_model"].values())
    total_tok = sum(m["input"] + m["output"] + m["cw5"] + m["cw1h"] + m["cr"] for m in data["by_model"].values())
    print(f"Analyzed {data['n_sessions']} sessions, {fmt_int(total_tok)} tokens, est {fmt_usd(total_cost)} "
          f"(deduped {fmt_int(data['dup_count'])} replays).", file=sys.stderr)
    if args.json:
        with open(args.json, "w") as f:
            json.dump({"by_model": {mo: dict(m) for mo, m in data["by_model"].items()},
                       "meta": {k: data[k] for k in ("dup_count", "n_files", "n_sessions", "skipped_records")}}, f, indent=2)
    print(args.out)


if __name__ == "__main__":
    main()
