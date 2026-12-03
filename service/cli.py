"""Compatibility entry point for service.interfaces.cli."""
import sys
from service.interfaces import cli as implementation

if __name__ == "__main__":
    implementation.main()
else:
    sys.modules[__name__] = implementation
