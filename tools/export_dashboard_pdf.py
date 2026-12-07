"""Export a persisted native Strategy dashboard through the public REST API."""

import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stc_migration.adapters.strategy.model import GUID, require
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dashboard", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--overview-only", action="store_true")
    args = parser.parse_args()
    state = json.loads((args.dashboard / "dashboard.json").read_text())
    did = state["dashboard_id"]
    if not GUID.fullmatch(did):
        raise ValueError("Invalid dashboard ID")
    conn = connection(load_settings())
    try:
        instance = require(
            conn.post(endpoint=f"/api/dossiers/{did}/instances", json={}, timeout=180), {201}
        ).json()["mid"]
        path = f"/api/documents/{did}/instances/{instance}/pdf"
        options = {"pageOption": "ALL", "includeOverview": True}
        if args.overview_only:
            options["includeDetailedPages"] = False
        response = require(
            conn.post(
                endpoint=path, json=options, headers={"Prefer": "respond-async"}, timeout=180
            ),
            {200, 202},
        )
        deadline = time.monotonic() + 300
        if response.status_code == 202:
            path += "/results/" + response.json()["id"]
        while response.status_code == 202:
            if time.monotonic() >= deadline:
                raise TimeoutError("Dashboard PDF export timed out")
            time.sleep(2)
            response = require(conn.get(endpoint=path, timeout=60), {200, 202})
        data = response.content
        if not data.startswith(b"%PDF"):
            encoded = response.json()["data"]
            if isinstance(encoded, str):
                encoded = [encoded]
            data = b"".join(base64.b64decode(part, validate=True) for part in encoded)
        if not data.startswith(b"%PDF"):
            raise ValueError("Vendor export did not return PDF data")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temp = args.output.with_suffix(".pdf.tmp")
        temp.write_bytes(data)
        temp.replace(args.output)
        args.output.with_suffix(".json").write_text(
            json.dumps(
                {
                    "dashboard_id": did,
                    "plan_sha256": state["plan_sha256"],
                    "artifact_sha256": sha256(data).hexdigest(),
                    "bytes": len(data),
                    "origin": "Native Strategy REST PDF export",
                },
                indent=2,
            )
            + "\n"
        )
        print(json.dumps({"dashboard_id": did, "pdf": str(args.output), "bytes": len(data)}))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
