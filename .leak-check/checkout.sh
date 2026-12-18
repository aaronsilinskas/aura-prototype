#!/bin/sh
# The leak check on a checkout's tracked files, default the current one: sh checkout.sh [<checkout>].
# The leak-check skill lists its exit codes and output. Needs python3 3.11 or later.
exec python3 -I "$(dirname "$0")/leak_check.py" checkout "$@"
