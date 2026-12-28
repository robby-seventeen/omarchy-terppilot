#!/bin/bash
# Copies the plugin and tests to a temporary folder on an Omarchy machine, runs a command there, and removes the folder.
# Usage: tests/remote.sh user@host 'command'      The command runs in the plugin's folder with the session's environment.
set -euo pipefail
host=$1; shift
[[ $host != -* ]] || { echo "not a host: $host" >&2; exit 1; }
cd "$(dirname "$0")/.."
dir=$(ssh -o BatchMode=yes "$host" 'mktemp -d /tmp/terp-dev-XXXXXX')
# The name goes into commands that delete. Take only what mktemp makes, whatever else the login there may print.
[[ $dir =~ ^/tmp/terp-dev-[A-Za-z0-9]{6}$ ]] || { echo "unexpected answer from $host, so nothing is removed there: $dir" >&2; exit 1; }
tidy() { ssh -o BatchMode=yes "$host" "rm -rf -- '$dir'"; }
trap tidy EXIT
tar -czf - --exclude=__pycache__ --exclude=./reference --exclude=./shots --exclude=./.git . | ssh -o BatchMode=yes "$host" "tar -xzf - -C '$dir'"
ssh -o BatchMode=yes "$host" "bash -s" <<REMOTE
p=\$(pgrep -f 'quickshell -n -p /usr/share/omarchy/shell' | head -1)
while IFS= read -r -d '' v; do case \$v in PATH=*|OMARCHY_PATH=*|WAYLAND_DISPLAY=*|XDG_*|HYPRLAND_INSTANCE_SIGNATURE=*|DBUS_SESSION_BUS_ADDRESS=*|LANG=*) export "\$v";; esac; done </proc/\$p/environ
cd '$dir'
$*
REMOTE
if ssh -o BatchMode=yes "$host" "ls '$dir'/shots/*.png >/dev/null 2>&1"; then mkdir -p shots; scp -q -o BatchMode=yes "$host:$dir/shots/*.png" shots/; fi
