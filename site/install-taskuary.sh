#!/usr/bin/env bash
# Install the published Taskuary package in a private environment and launch it.
set -eu
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "Install Python 3.10 or newer, then run this script again." >&2
  exit 1
fi
env_dir="$HOME/.local/share/taskuary-venv"
if ! python3 -m venv "$env_dir"; then
  echo "Could not create the environment. Check that Python venv is installed and your home folder is writable." >&2
  exit 1
fi
"$env_dir/bin/python" -m pip install --upgrade taskuary
echo "To start Taskuary again, run ~/.local/share/taskuary-venv/bin/taskuary"
exec "$env_dir/bin/taskuary"
