"""Deterministic offline semantic compiler. No LLM, UI control, or vendor writes.

Only fully matched rules are emitted. Unknown expressions and source models are
reported explicitly. Schema-valid output is NOT a verified Mosaic import.
"""

from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
import os
import yaml
from stc_migration.adapters.translation.ossie import validate_candidate
from stc_migration.adapters.tableau.workbook_xml import parse_workbook

from stc_migration.domain.formulas import (
    IDENTIFIER,
    REFERENCE,
    AGGREGATE,
    CONDITIONAL_RATIO,
    NUMERIC,
)


from stc_migration.domain.workbook import (
    Field,
    Source,
    Workbook,
    normalize,
    sql_identifier,
    stable_id,
    compile_workbook as compile_semantics,
)


def compile_workbook(workbook, target_source):
    return compile_semantics(workbook, target_source, validate_candidate)


def run(source_path, output, target_source):
    workbook = normalize(parse_workbook(source_path))
    model, mappings, report = compile_workbook(workbook, target_source)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    artifacts = {
        "workbook_ir.json": json.dumps(asdict(workbook), indent=2) + "\n",
        "object_mappings.json": json.dumps(mappings, indent=2) + "\n",
        "migration_report.json": json.dumps(report, indent=2) + "\n",
        "exceptions.json": json.dumps(
            [m for m in mappings if m["status"] != "candidate"] + report["operations"], indent=2
        )
        + "\n",
    }
    if model:
        artifacts["candidate_ossie.yaml"] = yaml.safe_dump(model, sort_keys=False)
    for name, content in artifacts.items():
        temp = output / (name + ".tmp")
        temp.write_text(content, encoding="utf-8")
        os.replace(temp, output / name)
    if not model:
        (output / "candidate_ossie.yaml").unlink(missing_ok=True)
    manifest = {
        "source_sha256": workbook.source_sha256,
        "target_source_alias": target_source,
        "artifacts": {
            name: sha256(content.encode()).hexdigest() for name, content in artifacts.items()
        },
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return report
