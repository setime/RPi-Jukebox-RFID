#!/usr/bin/env bash

# Runner script to ensure
# - correct venv activation
# - independent from working directory

# Change working directory to project root
SOURCE=${BASH_SOURCE[0]}
SCRIPT_DIR="$(dirname "$SOURCE")"
PROJECT_ROOT="$SCRIPT_DIR"
cd "$PROJECT_ROOT" || { echo "Could not change directory"; exit 1; }

if [ -f .venv/bin/activate ]; then
  source .venv/bin/activate || { echo "ERROR: Failed to activate virtual environment for python"; exit 1; }
elif [ -x .venv/bin/python ]; then
  # Some environments (e.g. upgraded with `python -m venv --upgrade`) have no
  # activate script; the interpreter and packages are all that is needed.
  export VIRTUAL_ENV="$PWD/.venv"
  export PATH="$VIRTUAL_ENV/bin:$PATH"
else
  echo "ERROR: No virtual environment found in $PWD/.venv"; exit 1
fi

cd src/jukebox || { echo "Could not change directory"; exit 1; }
python run_jukebox.py $@
