#!/bin/sh
# Puts the game on Fly Sprites: one for him, one for each board.
# Usage: FLY_ORG=personal ./deploy.sh sl-brain sl-board [sl-board-2]
set -eu
: "${FLY_ORG:?set FLY_ORG to your Fly.io organization}"
brain=$1; shift
boards=$(echo "$*" | tr ' ' ',')
sp() { fly sprites "$@"; }
in_sprite() { s=$1; shift; sp exec -o "$FLY_ORG" -s "$s" -- "$@"; }
have=$(sp list -o "$FLY_ORG")

make() { echo "$have" | grep -qx "$1" || sp create "$1" -o "$FLY_ORG" --label "$2" --max-cpus 1 --max-ram-gb 1 --skip-console; }
send() { tar -C "$(dirname "$0")" --no-xattrs --exclude __pycache__ -czf - $2 | in_sprite "$1" sh -c 'mkdir -p /home/sprite/app && tar -C /home/sprite/app -xzf -'; }
serve() { s=$1; shift; in_sprite "$s" sh -lc 'sprite-env service register http --port 8080 --protocol http --restart always -- "$@" >/dev/null && sprite-env services restart http >/dev/null' - "$@"; }

make "$brain" sl-brain
for b in "$@"; do
  make "$b" sl-board
  send "$b" board
  serve "$b" python3 /home/sprite/app/board/board.py
done

# What he may do to a board: talk to it, save it, rewind it. Nothing else.
granted=$(sp grants list -o "$FLY_ORG")
for service in http sprite.checkpoint sprite.restore; do
  id="sore-loser-$(echo "$service" | tr . -)"
  echo "$granted" | grep -q "$id" || sp grants create "$id" -o "$FLY_ORG" --service "$service" \
    --source-label sl-brain --target-label sl-board --description "Sore Loser: $service on a board" >/dev/null
done

send "$brain" "brain web tests"
serve "$brain" env PYTHONUNBUFFERED=1 SL_BOARDS="$boards" SL_LOCKER="${SL_LOCKER:-Sore Loser evidence locker}" python3 /home/sprite/app/brain/server.py
sp url -o "$FLY_ORG" "$brain"
