#!/usr/bin/env bash
# StoryForge -- start the local server on 127.0.0.1:7437
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
  ./.venv/bin/pip install -q --upgrade pip
  ./.venv/bin/pip install -q -r requirements.txt
fi

export STORYFORGE_PORT="${STORYFORGE_PORT:-7437}"
exec ./.venv/bin/python server/app.py
