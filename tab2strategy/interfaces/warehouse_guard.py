"""Refuse to start a warehouse that would take over another copy's warehouse.

Docker Compose identifies containers by project name. Two copies of this project on
one machine with the same WAREHOUSE_DOCKER_PROJECT would share one warehouse container:
starting the second copy would recreate it with that copy's settings and reset the
read-only users' passwords. ./dev warehouse runs this check first.

A container counts as this copy's own when it was started with this .env's
administrator password; folder paths cannot tell, because one folder can be reached
through several paths (for example a bind mount).
"""

import json
from pathlib import Path
import socket
import subprocess
import sys

from tab2strategy.adapters.environment import settings_file as env

SHARE_OR_OWN = (
    "Either share that warehouse: copy its warehouse settings into this .env "
    "(./dev env --review), then use ./init --no-warehouse. Or give this copy its own: "
    "set WAREHOUSE_DOCKER_PROJECT to a new name and PGHOST_PORT to a free port "
    "(./dev env --review). See docs/setup-windows.md, 'Join a team that is already set up'."
)


def _listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


def _docker(args, run):
    return run(["docker", *args], capture_output=True, text=True, check=True).stdout


def problem(root, run=subprocess.run, listening=_listening):
    """A description of the clash, or None when starting the warehouse is safe."""
    values = env.read(Path(root) / ".env")
    project = (
        values.get("WAREHOUSE_DOCKER_PROJECT") or env.BY_KEY["WAREHOUSE_DOCKER_PROJECT"].default
    )
    port = int(values.get("PGHOST_PORT") or env.BY_KEY["PGHOST_PORT"].default)
    ids = _docker(
        [
            "ps",
            "-a",
            "-q",
            "--filter",
            f"label=com.docker.compose.project={project}",
            "--filter",
            "label=com.docker.compose.service=warehouse",
        ],
        run,
    ).split()
    if ids:
        info = json.loads(_docker(["inspect", ids[0]], run))[0]
        started = dict(item.split("=", 1) for item in info["Config"]["Env"] if "=" in item)
        if started.get("POSTGRES_PASSWORD") == values.get("PGADMIN_PASSWORD"):
            return None
        where = (info["Config"].get("Labels") or {}).get(
            "com.docker.compose.project.working_dir", "another folder"
        )
        return (
            f"A warehouse with the Docker project name {project} already exists on this "
            f"machine. It was started from {where} with a different administrator password, "
            "so it belongs to another copy of this project. Starting this copy's warehouse "
            "would take it over and reset its passwords. " + SHARE_OR_OWN + " If it is your "
            "own warehouse and you changed PGADMIN_PASSWORD, see docs/troubleshooting.md, "
            "'Login failures after changing passwords in .env'."
        )
    if listening(port):
        return (
            f"Port {port} on this machine is already in use, probably by another copy's "
            "warehouse. " + SHARE_OR_OWN
        )
    return None


def main():
    try:
        found = problem(Path.cwd())
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        print(f"Could not check for other warehouses on this machine: {error}", file=sys.stderr)
        return 2
    if found:
        print(found, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
