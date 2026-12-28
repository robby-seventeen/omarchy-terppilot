#!/bin/bash
# Run on the Omarchy machine: start, quit, crash and restart TerpPilot while the probe watches.
# Usage: lifecycle.sh <folder with probe/shell.qml>. Refuses if TerpPilot already runs. Never sends talk.
set -u
dir=$1; sock=$XDG_RUNTIME_DIR/terppilot/terppilot.sock; log=$dir/probe.log
say() { echo "STEP $(date -u +%H:%M:%S.%3N) $*" | tee -a "$log"; }
terppilot status >/dev/null 2>&1; [[ $? == 2 ]] || { echo "TerpPilot already runs or did not answer cleanly, leaving it alone"; exit 1; }
start() { setsid terppilot --quiet >>"$dir/terp.log" 2>&1 & terp=$!; for _ in {1..60}; do sleep .25; terppilot status >/dev/null 2>&1 && return; done; say "did not start"; }
binds() { hyprctl binds -j | jq -cS 'map({modmask,key,dispatcher,arg})|sort' | md5sum; }
before=$(binds)
qs -p "$dir/probe" --no-color >>"$log" 2>&1 & probe=$!
trap 'kill $probe 2>/dev/null; terppilot quit >/dev/null 2>&1' EXIT
sleep 3; say "start"; start; sleep 6
terppilot status --json </dev/null >"$dir/real-ready.json"
say "quit"; terppilot quit; sleep 4; say "socket file present: $([[ -e $sock ]] && echo yes || echo no)"
say "start"; start; sleep 4
real=$(terppilot status --json </dev/null | jq -r .pid)
# Only ever a process of TerpPilot's: 0 and -1 stand for whole groups of processes.
[[ $real =~ ^[0-9]+$ ]] && (( real > 1 )) && grep -qai terp "/proc/$real/cmdline" || { say "no usable pid from TerpPilot: $real"; exit 1; }
say "crash pid $real"; kill -9 "$real"; sleep 4; say "socket file present: $([[ -e $sock ]] && echo yes || echo no)"
say "restart"; start; sleep 5; say "quit"; terppilot quit; sleep 4
say "probe alive: $(kill -0 $probe 2>/dev/null && echo yes || echo no)"
[[ $before == "$(binds)" ]] && say "key bindings unchanged" || say "KEY BINDINGS DIFFER"
