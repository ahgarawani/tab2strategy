"""Parse reconciliation commands and connect use cases to their live adapters."""

import argparse
from functools import partial
import json
from pathlib import Path

from service.adapters.settings import load_settings
from service.adapters.strategy_sdk import connect
from service.adapters.strategy import DashboardStrategyAdapter, fetch_model
from service.adapters.warehouse import query_warehouse_reference
from service.application.reconcile_dashboard import reconcile_dashboard
from service.application.reconcile_mosaic import reconcile_mosaic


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
