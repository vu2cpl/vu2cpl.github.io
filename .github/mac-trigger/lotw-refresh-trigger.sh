#!/bin/bash
# Starts the LoTW refresh workflow (refresh-vu-dxcc.yml) from the Mac mini.
#
# Why: GitHub starts its own scheduled runs hours late (21 h late on
# 2026-12-01), so the monthly list did not come on the 1st. launchd on this
# Mac runs this script at 08:15 UTC (13:45 IST) on the 1st, with a few later
# tries. It uses the gh login already on this Mac; no token is stored here.
#
# It starts the workflow only if the published list is not yet from this
# month, so the later tries, and a run after the Mac was asleep, do nothing
# once the list is out. (A manual start always publishes a new "as on" date,
# because ARRL's lists change during the month.)
#
#   lotw-refresh-trigger.sh            start the workflow if needed
#   lotw-refresh-trigger.sh --check    say what it would do, start nothing
#
# Installed by: .github/mac-trigger/install.sh    Log: ~/Library/Logs/lotw-refresh-trigger.log

set -u
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin

REPO=vu2cpl/vu2cpl.github.io
WORKFLOW=refresh-vu-dxcc.yml
MODE=${1:-run}
TRIES=${LOTW_TRIES:-6}            # network may be down at the minute launchd fires
WAIT=${LOTW_WAIT:-600}            # seconds between tries
MONTH_NOW=${LOTW_MONTH_NOW:-$(date -u +%Y%m)}   # override is for testing only

log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }

if [ "$MODE" = "--check" ]; then TRIES=1; fi

try=1
while :; do
  if token=$(gh api "repos/$REPO/contents/dxcc/data.json" \
               -H "Accept: application/vnd.github.raw" --jq .date_token 2>&1) \
     && [[ "$token" =~ ^[0-9]{8}$ ]]; then
    if [ "${token:0:6}" = "$MONTH_NOW" ]; then
      log "The $MONTH_NOW list is already published (date_token $token): nothing to do."
      exit 0
    fi
    if [ "$MODE" = "--check" ]; then
      log "CHECK: published list is from ${token:0:6}, month is $MONTH_NOW: would start $WORKFLOW."
      exit 0
    fi
    if out=$(gh workflow run "$WORKFLOW" -R "$REPO" 2>&1); then
      log "Started $WORKFLOW (published list was from ${token:0:6}). $out"
      exit 0
    fi
    log "Could not start $WORKFLOW (try $try of $TRIES): $out"
  else
    log "Could not read the published list (try $try of $TRIES): $token"
  fi
  [ "$try" -ge "$TRIES" ] && { log "Giving up; the next launchd run or GitHub's own schedule will try again."; exit 1; }
  try=$((try + 1))
  sleep "$WAIT"
done
