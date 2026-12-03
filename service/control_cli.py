"""Compatibility entry point for service.interfaces.control_cli."""
import sys
from service.interfaces import control_cli as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())
else:
    sys.modules[__name__] = implementation
