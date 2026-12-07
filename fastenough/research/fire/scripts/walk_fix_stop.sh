#!/usr/bin/env bash
# Dec 2 (A125): touch the marker, then stop every process still playing flood, people, burst or combo with the old
# walking code, and Opus's burst and combo rows of experiment 1. Run from the repository's top, right after the fix is copied.
touch logs/walk_fix_marker
for p in $(pgrep -u "$USER" -f "fastenough[.]"); do
  if tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q -E -- "--task (flood|people|burst|combo)( |$)|think_(burst|combo)_"; then kill $p; fi
done
sleep 3
echo "stopped; left on those tasks: $(for p in $(pgrep -u "$USER" -f "fastenough[.]"); do tr '\0' ' ' < /proc/$p/cmdline | grep -c -E -- "--task (flood|people|burst|combo)( |$)"; done | grep -c 1)"
