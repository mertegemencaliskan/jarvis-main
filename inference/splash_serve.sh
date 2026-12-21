#!/usr/bin/env bash
set -euo pipefail
volume="${VOLUME:-/Volumes/YOUR_EXTERNAL_SSD}"
[[ "${volume%/*}" = /Volumes && -d "$volume" && ! -L "$volume" &&
   "$(stat -f %d "$volume")" != "$(stat -f %d /Volumes)" ]] || {
  echo 'Mount the external cache volume first.' >&2
  exit 1
}
cache="$volume/prompt-cache"
[[ ! -L "$cache" ]] || exit 1
umask 077
mkdir -p "$cache"
model="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["profile"]["model"])' "${STATE:-state/splash_model_profile.json}")"
[[ -n "$model" && "$model" != YOUR_* ]] || exit 1
exec splash serve --offline --model "$model" --host 127.0.0.1 --port 8000 \
  --cache-dir "$cache" --max-cache-disk 8G --max-cache-disk-writes 12G
