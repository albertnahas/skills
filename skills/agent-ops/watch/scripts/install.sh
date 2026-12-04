#!/bin/bash
# Installs (or updates) the watch ticker as a launchd agent. Re-run after updating the skill.
#   install.sh [interval-seconds]      default 600
# Env: WATCH_DIR (default ~/.claude/watch), WATCH_LABEL (default com.claude.watch),
#      WATCH_DAYS ("1 2 3 4 5"), WATCH_HOURS ("9-19"); empty days/hours = always.
set -euo pipefail
interval="${1:-600}"
dir="${WATCH_DIR:-$HOME/.claude/watch}"
label="${WATCH_LABEL:-com.claude.watch}"
plist="$HOME/Library/LaunchAgents/$label.plist"
command -v claude >/dev/null || { echo "claude CLI not on PATH" >&2; exit 1; }

mkdir -p "$dir/bin"
cp "$(dirname "$0")/watch.py" "$(dirname "$0")/tick.sh" "$dir/bin/"
[ -f "$dir/config.env" ] || cat > "$dir/config.env" <<'CONF'
# KEY=value, read by watch.py on every run.
# WATCH_JIRA_SITE=https://yourco.atlassian.net
# WATCH_SLACK_USER_ID=U0123456789
CONF

cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key><string>$label</string>
	<key>ProgramArguments</key><array><string>/bin/bash</string><string>$dir/bin/tick.sh</string></array>
	<key>EnvironmentVariables</key>
	<dict>
		<key>PATH</key><string>$PATH</string>
		<key>WATCH_DIR</key><string>$dir</string>
		<key>WATCH_DAYS</key><string>${WATCH_DAYS:-}</string>
		<key>WATCH_HOURS</key><string>${WATCH_HOURS:-}</string>
	</dict>
	<key>StartInterval</key><integer>$interval</integer>
	<key>StandardOutPath</key><string>$dir/tick.out</string>
	<key>StandardErrorPath</key><string>$dir/tick.err</string>
</dict>
</plist>
PLIST
launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$plist"
echo "installed $label: every ${interval}s, state in $dir, config in $dir/config.env"
