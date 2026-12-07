"""Scripted Strategy model adapter: plan plus nonpersistent API contract test.

Authentication/HTTP transport is the official mstrio-py Connection. No UI/LLM.
The contract test never commits a changeset or publishes a model.
"""

from hashlib import sha256
import json
import re
from stc_migration.domain.workbook import normalize
from stc_migration.adapters.tableau.workbook_xml import parse_workbook

from stc_migration.domain.model_bindings import GUID


def model_plan(source_path, folder_id):
    if not GUID.fullmatch(folder_id):
        raise ValueError("Valid target folder ID required")
    wb = normalize(parse_workbook(source_path))
    return {
        "source_sha256": wb.source_sha256,
        "source_key": wb.source_key,
        "scope": "Model authoring contract only; no source tables, metrics, commit or publication",
        "body": {
            "information": {
                "name": "STC_POC_Contract_" + wb.source_sha256[:12],
                "destinationFolderId": folder_id,
                "description": "Uncommitted source-derived adapter contract test; "
                + wb.source_sha256,
            },
            "dataServeMode": "connect_live",
            "autoJoin": False,
            "enableAutoHierarchyRelationships": False,
        },
        "required_next_steps": [
            "Verified warehouse datasource binding",
            "Pipeline and model tables",
            "Attributes and compiled metrics",
            "Commit, publish and reconcile",
        ],
        "plan_sha256": sha256((wb.source_sha256 + folder_id).encode()).hexdigest(),
    }


def require(response, expected):
    if response.status_code not in expected:
        # Never include server response bodies: they can contain connection details.
        raise RuntimeError(
            f"Strategy returned HTTP {response.status_code}; expected {sorted(expected)}"
        )
    return response


def contract_test(conn, plan):
    changeset = None
    result = {
        "plan_sha256": plan["plan_sha256"],
        "committed": False,
        "published": False,
        "scope": plan["scope"],
        "steps": [],
        "cleanup_verified": False,
    }
    try:
        response = require(
            conn.post(endpoint="/api/model/changesets", params={"schemaEdit": "true"}), {201}
        )
        changeset = response.json()["id"]
        if not GUID.fullmatch(changeset):
            raise RuntimeError("Unexpected changeset ID")
        result["steps"].append("created_isolated_changeset")
        headers = {"X-MSTR-MS-Changeset": changeset}
        response = require(
            conn.post(endpoint="/api/model/dataModels", headers=headers, json=plan["body"]), {201}
        )
        model_id = response.json()["information"]["objectId"]
        if not GUID.fullmatch(model_id):
            raise RuntimeError("Unexpected model ID")
        result["temporary_model_id"] = model_id
        response = require(
            conn.get(endpoint=f"/api/model/dataModels/{model_id}", headers=headers), {200}
        )
        if response.json()["information"]["name"] != plan["body"]["information"]["name"]:
            raise RuntimeError("Read-back name mismatch")
        result["steps"].append("created_and_read_back_uncommitted_model")
    finally:
        if changeset:
            require(conn.delete(endpoint=f"/api/model/changesets/{changeset}"), {204})
            result["steps"].append("discarded_changeset")
    if result.get("temporary_model_id"):
        response = conn.get(endpoint=f"/api/model/dataModels/{result['temporary_model_id']}")
        result["outside_changeset_http_status"] = response.status_code
        # 400 can also mean invalid request, so don't treat it as absence evidence.
        result["cleanup_verified"] = response.status_code == 404
        if response.status_code == 200:
            raise RuntimeError("Unexpected persistent model after changeset discard")
    return result
