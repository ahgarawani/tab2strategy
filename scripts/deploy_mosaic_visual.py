"""Compatibility launcher for the deploy_mosaic_visual migration command."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from service.interfaces.commands import deploy_mosaic_visual as implementation

if __name__ == "__main__":
    implementation.main()
else:
    sys.modules[__name__] = implementation
