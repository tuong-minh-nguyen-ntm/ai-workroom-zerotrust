#!/bin/zsh
# Run ON THE MAC:  ./revoke_device.sh <device_id>
[ -n "$1" ] || { echo "usage: $0 <device_id>"; exit 1; }
curl -s -X DELETE "http://127.0.0.1:4173/api/v1/security/devices/$1"; echo
