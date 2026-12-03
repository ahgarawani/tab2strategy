"""Compatibility launcher for the validate_zoned_dashboard migration command."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from service.interfaces.commands import validate_zoned_dashboard as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())
else:
    sys.modules[__name__] = implementation
