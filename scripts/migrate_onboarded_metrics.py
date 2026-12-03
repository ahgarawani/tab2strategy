"""Compatibility launcher for the migrate_onboarded_metrics migration command."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from service.interfaces.commands import migrate_onboarded_metrics as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())
else:
    sys.modules[__name__] = implementation
