"""Parse reconciliation commands and connect use cases to their live adapters."""

import argparse
from functools import partial
import json
from pathlib import Path

from stc_migration.adapters.strategy.settings import load_settings
from stc_migration.adapters.strategy.sdk import connect
from stc_migration.adapters.strategy.gateway import DashboardStrategyAdapter, fetch_model
from stc_migration.adapters.warehouse.postgres import query_warehouse_reference
from stc_migration.application.reconcile_dashboard import reconcile_dashboard
from stc_migration.application.reconcile_mosaic import reconcile_mosaic


def mosaic_command(root):
    p = argparse.ArgumentParser()
    p.add_argument("--deployment", type=Path, required=True)
    p.add_argument("--config", type=Path, required=True)
    args = p.parse_args()

    def open_ports():
        settings = load_settings(root)
        conn = connect(settings)
        return partial(fetch_model, conn), partial(query_warehouse_reference, settings)

    report = reconcile_mosaic(
        deployment_dir=args.deployment,
        config_path=args.config,
        open_ports=open_ports,
        root_dir=root,
    )

    print(json.dumps(report, indent=2))
    if not report["passed"]:
        raise SystemExit(2)


def dashboard_command(root):
    parser = argparse.ArgumentParser()
    parser.add_argument("--dashboard", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--publish-to-own-library", action="store_true")
    parser.add_argument(
        "--charts",
        action="store_true",
        help="Validate the two persisted bar visualizations",
    )
    args = parser.parse_args()

    def open_ports():
        settings = load_settings(root)
        return DashboardStrategyAdapter(partial(connect, settings), settings), partial(
            query_warehouse_reference, settings
        )

    report = reconcile_dashboard(
        dashboard_dir=args.dashboard,
        config_path=args.config,
        open_ports=open_ports,
        charts=args.charts,
        publish_to_own_library=args.publish_to_own_library,
        root_dir=root,
    )

    print(json.dumps(report, indent=2))
    if not report["passed"]:
        raise SystemExit(2)
