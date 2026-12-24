#!/bin/sh
# Runs as root. A volume arrives owned by root, so give what is in it to `app`, then
# become `app` and replace this shell with the service.
set -eu

data="${HOSTED_DATA:-/data}"
mkdir -p "$data"
find "$data" \( ! -user app -o ! -group app \) -exec chown -h app:app {} +

exec setpriv --reuid=app --regid=app --init-groups archview-hosted serve
