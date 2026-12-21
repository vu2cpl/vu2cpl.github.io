#!/bin/bash
# Installs (or reinstalls) the launchd job that starts the LoTW refresh from
# this Mac. macOS only: it is a launchd agent and uses this Mac's gh login.
#   install.sh            install and load
#   install.sh --remove   unload and delete
set -eu
[ "$(uname -s)" = "Darwin" ] || { echo "This is a macOS launchd job; run it on the Mac."; exit 1; }
command -v gh >/dev/null || { echo "gh is not installed. Install it with: brew install gh   then: gh auth login"; exit 1; }

LABEL=com.vu2cpl.lotw-refresh-trigger
HERE=$(cd "$(dirname "$0")" && pwd)
DEST=~/Library/LaunchAgents/$LABEL.plist

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [ "${1:-}" = "--remove" ]; then rm -f "$DEST"; echo "Removed $LABEL."; exit 0; fi

sed "s|/Users/manoj/projects/vu2cpl.github.io/.github/mac-trigger|$HERE|; s|/Users/manoj/Library|$HOME/Library|g" \
  "$HERE/$LABEL.plist" > "$DEST"
plutil -lint "$DEST"
launchctl bootstrap "gui/$(id -u)" "$DEST"
echo "Loaded $LABEL. Check without starting anything:  bash $HERE/lotw-refresh-trigger.sh --check"
