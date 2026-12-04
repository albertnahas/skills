#!/bin/bash
# launchd entry for the watch ticker. Skips outside working hours (WATCH_DAYS / WATCH_HOURS, empty = always).
[ -n "$WATCH_DAYS" ] && [[ ! " $WATCH_DAYS " == *" $(date +%u) "* ]] && exit 0
if [ -n "$WATCH_HOURS" ]; then h=$((10#$(date +%H))); [ "$h" -lt "${WATCH_HOURS%-*}" ] || [ "$h" -ge "${WATCH_HOURS#*-}" ] && exit 0; fi
dir="${WATCH_DIR:-$HOME/.claude/watch}"
[ -s "$dir/watches.json" ] && grep -q '"id"' "$dir/watches.json" || exit 0
exec /usr/bin/python3 -I "$(dirname "$0")/watch.py" tick
