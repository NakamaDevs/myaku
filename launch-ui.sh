#!/bin/sh
set -eu
cd "$(dirname "$0")"
host="${ALFRED_APP_PATH:-/Applications/Alfred 6.app}/Contents/Alfred UI/Alfred UI.app/Contents/MacOS/Alfred UI"
if [ ! -x "$host" ]; then
  echo 'Alfred 6 UI host was not found. Install Alfred 6 or set ALFRED_APP_PATH to its .app path.' >&2
  exit 1
fi
exec "$host" "$PWD/MacScope.alfredui"
