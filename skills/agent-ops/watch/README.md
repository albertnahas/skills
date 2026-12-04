# watch

Wake a Claude Code session only when something it cares about really changes: a Slack channel, a mention of you or your team anywhere, a DM, a thread, a GitHub PR, a Jira ticket.

A session that polls pays for every look in its own context. `watch` moves the looking out: one launchd job checks on an interval, and only a real change sends the session one `[watch]` message.

- GitHub and Jira checks are plain CLI calls (`gh`, `acli`): no model, no tokens.
- All Slack reads of a tick happen in one headless Haiku run that only copies results; code dedupes, routes and decides. A second run fetches full text only for lines about to be sent.
- Each Slack message goes to exactly one session: the highest-priority source that wants it.
- Outside working hours, or with no watches, a tick exits before any read.
- Delivery follows a session through renames. Anything undeliverable waits in that session's inbox: it rides along with the next message, and the plugin's SessionStart hook shows it when the session resumes.

**Requirements:** macOS, the Claude desktop app (it addresses sessions by title), and `gh`, `acli` or the Slack plugin signed in for the sources you watch.

**Setup:** see [`SKILL.md`](./SKILL.md#set-up-once-per-person), or `/setup-albertnahas-skills`. Pair it with [`mentions-drafts`](../mentions-drafts/) for reply drafts you send yourself.
