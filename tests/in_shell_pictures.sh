#!/bin/bash
# Pictures of the installed widget in the running bar: popup while not running and ready, and a transparent bar.
# Changes the installed copy and shell.json, restarts the shell to load that, then puts both back and restarts it again.
# (Omarchy 4.6.3 rebuilds an edited plugin from Qt's cached code, so only a restart loads the new code.)
# Run on the Omarchy machine.
set -euo pipefail
dir=~/.config/omarchy/plugins/io.github.robby-seventeen.terppilot; conf=~/.config/omarchy/shell.json; out=${1:?folder}
state=0; terppilot status >/dev/null 2>&1 || state=$?
[[ $state == 2 ]] || { echo "TerpPilot already runs"; exit 1; }
mkdir -p "$out"
width=$(hyprctl monitors -j | jq '.[0]|.width/.scale|floor')
grep -q 'property bool popupOpen: false' "$dir/TerpWidget.qml" || { echo "the installed widget is not as expected, so nothing is changed"; exit 1; }
# Fresh copies to put back, made and compared before anything is changed, and outside of folders that get cleared.
keep=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/terp-bar-keep-XXXXXX")
cp "$conf" "$keep/shell.json"; cp "$dir/TerpWidget.qml" "$keep/TerpWidget.qml"
cmp -s "$conf" "$keep/shell.json" && cmp -s "$dir/TerpWidget.qml" "$keep/TerpWidget.qml" || { echo "could not keep copies, so nothing is changed"; exit 1; }
started=0
back() {
  set +e
  cmp -s "$keep/shell.json" "$conf" || cp "$keep/shell.json" "$conf"
  # Only reached with a changed widget when something went wrong on the way: the shell then still runs the changed one.
  if ! cmp -s "$keep/TerpWidget.qml" "$dir/TerpWidget.qml"; then cp "$keep/TerpWidget.qml" "$dir/TerpWidget.qml"; omarchy restart shell; fi
  (( started )) && terppilot quit >/dev/null 2>&1
  if cmp -s "$keep/shell.json" "$conf" && cmp -s "$keep/TerpWidget.qml" "$dir/TerpWidget.qml"; then rm -rf "$keep"; else echo "NOT PUT BACK. The copies are in $keep"; fi
}
trap back EXIT
shot() { grim -g "$((width - 640)),0 640x$2" "$out/$1.png"; }
sed -i 's/property bool popupOpen: false/property bool popupOpen: true/' "$dir/TerpWidget.qml"; omarchy restart shell; sleep 5; shot popup-not-running 260
started=1; setsid terppilot --quiet >/dev/null 2>&1 & sleep 5; shot popup-ready 260
cp "$keep/TerpWidget.qml" "$dir/TerpWidget.qml"; omarchy restart shell; sleep 5
jq '.bar.transparent = true' "$keep/shell.json" >"$keep/t.json" && cat "$keep/t.json" >"$conf"; sleep 4; shot bar-transparent 26
