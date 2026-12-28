#!/bin/bash
# Checks the installed, enabled widget inside the running Omarchy shell. Run on the Omarchy machine.
# Starts, quits, kills and restarts TerpPilot, and takes pictures of the bar. Refuses if TerpPilot already runs.
set -u
id=io.github.robby-seventeen.terppilot; dir=~/.config/omarchy/plugins/$id; out=${1:?folder for pictures}
sock=$XDG_RUNTIME_DIR/terppilot/terppilot.sock
shell=$(pgrep -f 'quickshell -n -p /usr/share/omarchy/shell' | head -1); log=$XDG_RUNTIME_DIR/quickshell/by-pid/$shell/log.log
terppilot status >/dev/null 2>&1; [[ $? == 2 ]] || { echo "TerpPilot already runs"; exit 1; }
mkdir -p "$out" || exit 1
begin=$(wc -l <"$log")
width=$(hyprctl monitors -j | jq '.[0]|.width/.scale|floor')
bar() { grim -g "$((width - 640)),0 640x26" "$out/bar-$1.png"; }
linked() { ss -xp 2>/dev/null | grep -F "$sock" | wc -l; }
start() { setsid terppilot --quiet >/dev/null 2>&1 & for _ in {1..60}; do sleep .25; terppilot status >/dev/null 2>&1 && return; done; echo "TerpPilot did not start"; }
report() { echo "$1: $(linked) connection(s), shell pid $(pgrep -f 'quickshell -n -p /usr/share/omarchy/shell' | head -1) (was $shell)"; bar "$1"; }
sleep 1; report not-running
start; sleep 16; report ready
terppilot quit; sleep 2; report quit
start; sleep 16; report started-again
pid=$(terppilot status --json </dev/null | jq -r .pid)
# Only ever a process of TerpPilot's: 0 and -1 stand for whole groups of processes.
[[ $pid =~ ^[0-9]+$ ]] && (( pid > 1 )) && grep -qai terp "/proc/$pid/cmdline" || { echo "no usable pid from TerpPilot: $pid"; terppilot quit; exit 1; }
kill -9 "$pid"; sleep 2; report crashed
start; sleep 16; report recovered
terppilot quit
echo "--- shell log lines about the widget or its socket"
tail -n +$((begin + 1)) "$log" | grep -aE "$id|Terp|Protocol.js|io.socket|WARN|ERROR" | sort | uniq -c | cut -c1-220
