#!/usr/bin/env bash
# Install the published Taskuary package in a private environment and launch it. `uninstall` as its argument removes all of it.
set -eu
env_dir="$HOME/.local/share/taskuary-venv"
if [ "${1:-}" = uninstall ]; then
  if [ "${2:-}" != --yes ]; then
    printf 'Remove Taskuary and all its data (tasks, connections, sign-ins and settings)? [y/N] '
    read -r answer </dev/tty
    case "$answer" in y|Y|yes|Yes) ;; *) echo "Nothing was removed."; exit 0 ;; esac
  fi
  pkill -f "$env_dir/bin/" 2>/dev/null || true
  sleep 2
  rm -rf "$env_dir" "$HOME/.taskuary" "$HOME/.taskuary-agent"
  echo "Taskuary is removed."
  exit 0
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "Install Python 3.10 or newer, then run this script again." >&2
  exit 1
fi
if ! python3 -m venv "$env_dir"; then
  echo "Could not create the environment. Check that Python venv is installed and your home folder is writable." >&2
  exit 1
fi
"$env_dir/bin/python" -m pip install --upgrade "${TASKUARY_PACKAGE:-taskuary}"
echo "To start Taskuary again, run ~/.local/share/taskuary-venv/bin/taskuary"
echo "To remove it, run this script again with: uninstall"
[ -z "${TASKUARY_NO_START:-}" ] || exit 0
exec "$env_dir/bin/taskuary"
