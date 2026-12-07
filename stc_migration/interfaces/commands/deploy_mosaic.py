"""Deploy a source-derived semantic subset; all exceptions remain in the journal."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.deploy_mosaic import deploy_mosaic


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--path", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--serve-mode", choices=["connect_live", "in_memory"], default="connect_live"
    )
    p.add_argument("--pipeline-cache", type=Path)
    p.add_argument("--commit", action="store_true")
    p.add_argument("--publish", action="store_true")
    p.add_argument("--review-overlay", type=Path)
    p.add_argument(
        "--experimental-numeric",
        action="store_true",
        help="Opt-in live numeric aggregates; require independent vendor reconciliation before acceptance",
    )
    p.add_argument(
        "--require-existing-model",
        action="store_true",
        help="Verify and reuse an existing model without bootstrapping one",
    )
    p.add_argument(
        "--publish-timeout",
        type=int,
        default=1800,
        help="Publication polling deadline in seconds",
    )
    args = p.parse_args()
    if args.publish_timeout <= 0:
        p.error("--publish-timeout must be positive")
    if args.publish and not args.commit:
        p.error("--publish requires --commit")
    return deploy_mosaic(
        review_overlay=args.review_overlay,
        path=args.path,
        serve_mode=args.serve_mode,
        experimental_numeric=args.experimental_numeric,
        commit=args.commit,
        output=args.output,
        require_existing_model=args.require_existing_model,
        pipeline_cache=args.pipeline_cache,
        publish=args.publish,
        publish_timeout=args.publish_timeout,
    )


if __name__ == "__main__":
    main()
