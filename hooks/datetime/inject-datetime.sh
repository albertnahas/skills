#!/bin/bash
# UserPromptSubmit: the current date and time as context on every prompt.
case "${CLAUDE_PLUGIN_OPTION_DATETIME:-}" in true|1) ;; *) exit 0 ;; esac  # off unless switched on in the plugin config
echo "Current date and time: $(date '+%Y-%m-%d %H:%M:%S %Z')"
