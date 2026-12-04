"""Offline checks for routing, delivery and formatting. Run: /usr/bin/python3 test_watch.py"""
import json, os, tempfile, time
from pathlib import Path

os.environ["WATCH_HOME"] = tempfile.mkdtemp()
import watch as W  # noqa: E402

ME, T0 = "UME", time.time() - 1000


def ts(x):
    return f"{T0 + x:.6f}"


def src(sid, priority, **query):
    q = {"channels": [], "mentions": [], "dms": False, "track_mine": "channels", "include_bots": True, "quiet_days": 7}
    q.update(query)
    return ({"id": sid, "type": "slack", "priority": priority, "query": q,
             "target": {"session_id": f"local_{sid}", "session_name": sid}},
            {"since": ts(0), "seen": set(), "threads": {}})


def msg(x, ch="C1", user="UA", thread=None, hits=("channels",), bot=False, text="hi"):
    m = {"ts": ts(x), "channel_id": ch, "user_id": user, "author": user, "text": text, "bot": bot, "hits": set(hits)}
    if thread is not None:
        m["thread_ts"] = ts(thread)
    return m


def devduty():
    return src("devduty", 10, channels=["C1"], mentions=["SDUTY"])


def mentions():
    return src("mentions", 0, mentions=[ME], dms=True, track_mine="everywhere", include_bots=False)


def kinds(routed, sid):
    return [(k, m["ts"]) for k, m in routed.get(sid, [])]


def route(sources, msgs, claimed=None):
    return W.route(sources, msgs, ME, set() if claimed is None else claimed)


def test_channel_post_and_reply_go_to_devduty_and_track():
    d = devduty()
    r = route([d], [msg(10), msg(20, thread=10)])
    assert kinds(r, "devduty") == [("post", ts(10)), ("reply", ts(20))]
    assert f"C1:{ts(10)}" in d[1]["threads"]


def test_untracked_reply_and_own_messages_do_not_notify():
    d = devduty()
    assert route([d], [msg(10, thread=-50), msg(20, user=ME, thread=-60)]) == {}
    assert f"C1:{ts(-60)}" in d[1]["threads"]  # my reply starts tracking


def test_usergroup_mention_anywhere_tracks_that_thread():
    d = devduty()
    r = route([d], [msg(30, ch="C9", hits=("SDUTY",)), msg(40, ch="C9", thread=30)])
    assert kinds(r, "devduty") == [("mention", ts(30)), ("reply", ts(40))]


def test_shared_message_goes_to_higher_priority_only():
    d, m = devduty(), mentions()
    r = route([d, m], [msg(10, hits=("channels", ME)), msg(20, thread=10)])
    assert kinds(r, "devduty") == [("post", ts(10)), ("reply", ts(20))]
    assert "mentions" not in r and m[1]["threads"] == {}


def test_mentions_gets_what_devduty_does_not_want():
    d, m = devduty(), mentions()
    r = route([d, m], [msg(10, ch="D1", hits=("dm",)), msg(20, ch="C5", hits=(ME,))])
    assert kinds(r, "mentions") == [("dm", ts(10)), ("mention", ts(20))]


def test_bot_dm_dropped_for_mentions():
    assert route([mentions()], [msg(10, ch="D2", hits=("dm",), bot=True)]) == {}


def test_after_removing_devduty_its_threads_do_not_reach_mentions():
    d, m = devduty(), mentions()
    route([d, m], [msg(10), msg(15, user=ME, thread=10)])
    assert route([m], [msg(30, thread=10)]) == {}


def test_claimed_message_is_not_taken_by_a_source_back_from_off_hours():
    d, m = devduty(), mentions()
    claimed = set()
    route([d], [msg(10, hits=("channels", ME))], claimed)  # mentions was outside its schedule
    assert route([m], [msg(10, hits=("channels", ME))], claimed) == {}


def test_messages_before_a_source_was_added_are_ignored():
    d = devduty()
    d[1]["since"] = ts(50)
    assert route([d], [msg(10)]) == {}


def test_lines_group_replies_and_flag_files():
    routed = [("post", msg(10)), ("reply", msg(20, thread=5)), ("reply", msg(21, thread=5, user="UB"))]
    for _, m in routed:
        m["channel_name"] = "#team"
    details = {ts(21): {"ts": ts(21), "text": "> see *screenshot* :eyes:",
                        "files": [{"name": "IMG.png", "type": "image/png", "id": "F1"}]}}
    lines = W.slack_lines("x.slack.com", W.slack_items(routed), details)
    assert lines[0].startswith('  - #team new post by UA: "hi" https://x.slack.com/archives/C1/p')
    assert "2 new replies, latest by UB" in lines[1] and "[file IMG.png image/png id=F1]" in lines[1]


def test_plan_searches_covers_channels_threads_mentions_dms():
    d, m = devduty(), mentions()
    d[1]["threads"] = {"C9:1.0": "1.0"}
    qs = {q["id"]: q for q in W.plan_searches([d, m], "100", ME)}
    assert qs["channels"]["filters"] == "in:<#C1> in:<#C9>"
    assert set(qs) == {"channels", "mention:SDUTY", f"mention:{ME}", "dm", "mine"}


def test_undelivered_goes_to_inbox_then_rides_along_and_hook_drains_it():
    sent = []
    W.send = lambda title, m: (sent.append((title, m)) or (len(sent) > 1), {"cost": 0})
    W.subprocess.run = lambda *a, **k: None  # no banner in tests
    W.SESSIONS = Path(tempfile.mkdtemp())
    rec = W.SESSIONS / "acct" / "org" / "local_x.json"
    rec.parent.mkdir(parents=True)
    rec.write_text(json.dumps({"title": "Renamed title", "cliSessionId": "cli-1"}))
    target, tick, ts_ = {"session_id": "local_x", "session_name": "Old title"}, {"llm": [], "errors": []}, {}
    assert W.deliver(target, ["first"], tick, ts_) == "inbox"
    assert sent[0][0] == "Renamed title"  # current title looked up by id, so a rename loses nothing
    assert W.deliver(target, ["second"], tick, ts_) == "session"
    assert "first" in sent[1][1] and not W.inbox_path("local_x").exists()
    W.append(W.inbox_path("local_x"), {"at": "t", "text": "third"})
    import io, sys
    sys.stdin, out = io.StringIO(json.dumps({"session_id": "cli-1"})), io.StringIO()
    sys.stdout = out
    W.cmd_inbox(type("A", (), {"hook": True, "session_id": None}))
    sys.stdout = sys.__stdout__
    assert "third" in json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]


def test_inbox_carry_is_capped():
    sent = []
    W.send = lambda title, m: (sent.append(m) or True, {"cost": 0})
    for i in range(W.INBOX_CARRY + 3):
        W.append(W.inbox_path("local_y"), {"at": "t", "text": f"old{i}"})
    W.deliver({"session_id": "local_y", "session_name": "y"}, ["new"], {"llm": [], "errors": []}, {})
    assert f"old{W.INBOX_CARRY - 1}" in sent[0] and f"old{W.INBOX_CARRY}" not in sent[0] and "3 more waiting" in sent[0]
    assert len(W.read_inbox("local_y")) == 3


def test_log_keeps_recent_lines_only():
    log = W.DIR / "events-test.log"
    W.append(log, {"at": W.iso(W.datetime.fromtimestamp(time.time() - 8 * 86400, W.timezone.utc)), "line": "old"})
    W.append(log, {"at": W.iso(), "line": "new"})
    W.prune_log(log)
    assert [json.loads(l)["line"] for l in log.read_text().splitlines()] == ["new"]


def test_pause_skips_fetch_and_resume_skips_or_catches_up():
    import io, sys
    W.write_json(W.CONFIG, {"me": ME, "slack_domain": "x.slack.com"})
    cfg, st = mentions()
    W.save(cfg, {**st, "seen": [], "cursor": ts(0)})
    args = type("A", (), {"id": "mentions", "catch_up": False})
    W.cmd_pause(args)
    fetched = []
    W.check_slack = lambda sources, *a: fetched.append([s["id"] for s, _ in sources]) or {}
    os.environ.update(WATCH_DAYS="", WATCH_HOURS="")
    sys.stdout = io.StringIO()
    W.cmd_tick(None)
    W.cmd_list(None)
    listed, sys.stdout = sys.stdout.getvalue(), sys.__stdout__
    assert fetched == [] and "PAUSED" in listed  # a paused source costs no fetch
    W.cmd_resume(args)
    st_now = W.read_json(W.STATES / "mentions.json", {})
    assert float(st_now["cursor"]) > time.time() - 5 and st_now["threads"] == st["threads"]  # backlog skipped, threads kept
    W.cmd_pause(args)
    W.save(W.read_json(W.SOURCES / "mentions.json", {}), {**st_now, "cursor": ts(0)})
    args.catch_up = True
    W.cmd_resume(args)
    assert W.read_json(W.STATES / "mentions.json", {})["cursor"] == ts(0)  # catch-up keeps the old cursor
    assert "paused" not in W.read_json(W.SOURCES / "mentions.json", {})
    W.remove("mentions")


def test_clip_strips_markup_keeps_words():
    assert W.clip("> *Who?*\n> <!subteam^S1> :cat2: <https://a|link> acme_ui") == "Who? link acme_ui"


if __name__ == "__main__":
    tests = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
    print(f"{len(tests)} passed")
