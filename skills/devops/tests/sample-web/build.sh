#!/bin/sh
# A web app as a builder makes one: finished files, with the addresses of its environment fixed into them.
set -e
test -n "$VITE_API_URL"
mkdir -p dist/assets
printf '<!doctype html><title>sample</title><script src="/assets/app.js"></script><p>%s</p>\n' "$(cat src/word.txt)" > dist/index.html
printf 'const api = "%s", login = "%s";\n' "$VITE_API_URL" "$VITE_AUTH_MODE" > dist/assets/app.js
