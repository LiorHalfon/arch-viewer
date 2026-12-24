#!/usr/bin/env bash
# Builds the hosted viewer's image and runs it the way Railway does: a volume owned by
# root at /data, and no network at all. Run it from the repo's top:
#   bash hosted/scripts/check_image.sh
# It needs Docker and nothing else: no GitHub, no token. With no network, the service's
# calls to GitHub fail at once, which is fine: the pages it serves from disk still answer.
set -euo pipefail

cd "$(dirname "$0")/../.."

suffix="$$"
image="archview-hosted-check:$suffix"
volume="archview-hosted-check-$suffix"
name="archview-hosted-check-$suffix"
port=8000

cleanup() {
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker volume rm "$volume" >/dev/null 2>&1 || true
  docker rmi "$image" >/dev/null 2>&1 || true
}
trap cleanup EXIT

fail() {
  echo "FAIL: $*" >&2
  docker logs --tail 40 "$name" >&2 2>&1 || true
  exit 1
}

# Runs Python inside the running container, reading the program from stdin.
inside() {
  docker exec -i "$name" python - "$@"
}

wait_for_health() {
  for _ in $(seq 1 60); do
    if inside <<PY >/dev/null 2>&1
import urllib.request
urllib.request.urlopen("http://127.0.0.1:$port/-/health", timeout=2)
PY
    then
      return 0
    fi
    sleep 1
  done
  fail "/-/health did not answer within 60 seconds"
}

# Prints the status code of a GET, and the body's first line of text if asked for.
get() {
  inside "$1" <<PY
import sys
import urllib.error
import urllib.request

try:
    reply = urllib.request.urlopen("http://127.0.0.1:$port" + sys.argv[1], timeout=10)
except urllib.error.HTTPError as error:
    reply = error
print(reply.status)
print(reply.read().decode("utf-8", "replace"))
PY
}

expect_status() {
  local path="$1" want="$2" out got
  out="$(get "$path")" || fail "GET $path could not be reached"
  got="${out%%$'\n'*}"
  [ "$got" = "$want" ] || fail "GET $path answered $got, not $want"
  echo "ok: GET $path is $want"
}

expect_viewer() {
  local page
  page="$(get /acme/widgets)" || fail "GET /acme/widgets could not be reached"
  # No pipes into head or grep -q here: they quit early and the writer gets SIGPIPE.
  [ "${page%%$'\n'*}" = 200 ] || fail "GET /acme/widgets is not 200"
  [[ "$page" == *'name="archview-hosted"'* ]] || fail "/acme/widgets is not the viewer"
  if [[ "$page" == *'id="waiting"'* ]]; then
    fail "/acme/widgets shows the waiting page, not the saved map"
  fi
  echo "ok: GET /acme/widgets is the viewer"
}

echo "== build"
docker build --quiet -f hosted/Dockerfile -t "$image" . >/dev/null

echo "== a root-owned volume with one saved map"
docker volume create "$volume" >/dev/null
docker run --rm -i -v "$volume:/data" --network none --entrypoint python "$image" - <<'PY'
import gzip
import json
from pathlib import Path

from archview_hosted.names import Repo
from archview_hosted.store import FORMAT, Saved, Store

saved = Saved(Repo("acme", "widgets"), "pkg", "0" * 40, "1", FORMAT, 1.0, 1.0, 2, 1, ("pkg",))
Store(Path("/data")).put(saved, gzip.compress(json.dumps({"answers": {}}).encode()), True)
PY

echo "== run, with no network"
docker run -d --name "$name" --network none -v "$volume:/data" "$image" >/dev/null
wait_for_health

echo "== the process is not root"
uid="$(inside <<'PY'
import os

for pid in sorted(p for p in os.listdir("/proc") if p.isdigit()):
    try:
        command = open(f"/proc/{pid}/cmdline", "rb").read()
        status = open(f"/proc/{pid}/status").read()
    except OSError:
        continue
    if b"archview-hosted" in command:
        print(next(line for line in status.splitlines() if line.startswith("Uid:")).split()[1])
        break
PY
)" || fail "could not look for the service process"
[ -n "$uid" ] || fail "no archview-hosted process found"
[ "$uid" != 0 ] || fail "the service runs as root"
echo "ok: the service runs as uid $uid"

check_page_and_disk() {
  expect_status / 200
  expect_viewer
  expect_status /-/map/acme/widgets 200
  # Opening the page made the service rewrite repo.json: only a user who can write to
  # /data, and owns what it wrote, gets that done.
  inside "$uid" <<'PY' || fail "the service cannot write to /data"
import json
import os
import sys

path = "/data/acme/widgets/repo.json"
assert os.stat(path).st_uid == int(sys.argv[1]), "repo.json is not owned by the service"
assert json.load(open(path))["opens"] >= 1, "the page open was not recorded"
PY
  echo "ok: the service wrote to /data"
}

echo "== the image can check a certificate"
inside <<'PY' || fail "the image has no CA certificates, so it could not reach GitHub"
import ssl

assert ssl.create_default_context().cert_store_stats()["x509_ca"] > 0
PY
echo "ok: the image holds CA certificates"

echo "== pages and the volume"
check_page_and_disk

echo "== after a restart"
docker restart "$name" >/dev/null
wait_for_health
check_page_and_disk

echo "PASS"
