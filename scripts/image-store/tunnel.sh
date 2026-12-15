#!/usr/bin/env bash
# Keeps the SSH tunnel to the storage/GPU PC alive: reconnects a few seconds after any drop (Wi-Fi change,
# laptop sleep...). It forwards what the `market-gpu` entry of ~/.ssh/config declares (Ollama 11434, image store 9000).
#
#   ./scripts/image-store/tunnel.sh            # Ctrl-C to stop        (HOST=market-gpu to use another entry)
HOST="${HOST:-market-gpu}"
trap 'exit 0' INT TERM
while true; do
  ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 "$HOST"
  echo "$(date '+%H:%M:%S') tunnel to $HOST dropped, reconnecting in 3 s" >&2
  sleep 3
done
