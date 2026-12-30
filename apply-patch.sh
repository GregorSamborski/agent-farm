#!/usr/bin/env bash
set -euo pipefail
dir="$(cd "$(dirname "$0")" && pwd)"
root="${1:-$PWD}"
if [[ $# == 0 && ! -f "$root/visual_qa.py" ]]; then root="$HOME/agent-farm"; fi
python3 "$dir/install.py" "$root"
