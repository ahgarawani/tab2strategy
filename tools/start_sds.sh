#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"
image='dgs-sds:m2610-.-11.6.1000.00564'
if ! docker image inspect "$image" >/dev/null 2>&1; then
  docker load --input secrets/sds/runtime/dgs-sds.tar
fi
if [ -n "$(docker ps -a -q --filter 'name=^stc-sds-agent$')" ]; then
  echo "An SDS agent (container stc-sds-agent) already exists on this machine; there is one" >&2
  echo "per Strategy environment. Start it again with: docker start stc-sds-agent" >&2
  echo "To replace it, see docs/sds-setup.md first." >&2
  exit 2
fi
docker compose -f docker-compose.sds.yml create dgs-sds
# Same persistent-volume ownership preparation as the vendor launcher.
docker run --rm --user 0:0 --volumes-from stc-sds-agent --entrypoint sh "$image" -c '
  set -eu
  for path in /opt/mstr/ContainerState /opt/mstr/dgsagent/data /opt/mstr/dgsagent/logs /opt/mstr/dgsagent/certs /opt/mstr/MicroStrategy/log; do
    if [ -e "$path" ]; then chown -R 1000:0 "$path"; fi
  done
'
docker compose -f docker-compose.sds.yml up -d dgs-sds
