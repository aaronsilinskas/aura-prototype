#!/bin/sh
# The leak check on issue, PR or comment text from the files named, or stdin: sh text.sh [<file>...].
# The leak-check skill lists its exit codes and output. Needs python3 3.11 or later.
exec python3 -I "$(dirname "$0")/leak_check.py" text "$@"
