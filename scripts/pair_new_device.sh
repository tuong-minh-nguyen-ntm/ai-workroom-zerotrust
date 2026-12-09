#!/bin/zsh
# Run ON THE MAC. Prints a one-time 8-digit pairing code (valid 2 minutes, 5 attempts).
code=$(curl -s -X POST http://127.0.0.1:4173/api/v1/security/pair/begin | python3 -c 'import sys,json; print(json.load(sys.stdin)["code"])') \
  || { echo "Backend not reachable on 127.0.0.1:4173"; exit 1; }
echo "Pairing code: $code   (expires in 2 minutes, single use, 5 attempts)"
