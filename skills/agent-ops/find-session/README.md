# find-session

"Which session was the one about the invite flow?" Get the exact `cd <project> && claude --resume <id>` back.

A local script indexes `~/.claude/projects/**/*.jsonl` into a compact cache (`~/.cache/find-session/`), ranks by keywords, recency and project, and hands the model a short candidate list. The model picks, or asks you to choose between 3 to 5 with the arc of each session. Raw transcripts never enter the conversation.

Needs Python 3. Try: "find the session where I set up the release workflow".
