#!/bin/bash
# qmllint with a folder named "qs", so that qs.Commons and qs.Ui are found. Run on an Omarchy machine.
set -eu
cd "$(dirname "$0")/.."
shell=${OMARCHY_PATH:?is not set. Run this on an Omarchy machine}/shell
[[ -d $shell ]] || { echo "there is no Omarchy shell in $shell" >&2; exit 1; }
at=$(mktemp -d); trap 'rm -rf "$at"' EXIT
ln -s "$shell" "$at/qs"
PATH=$PATH:/usr/lib/qt6/bin qmllint -I "$at" "$@" *.qml
