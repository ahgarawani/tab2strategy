"""Compatibility entry point for service.adapters.strategy_ui."""
import sys
from service.adapters import strategy_ui as implementation

sys.modules[__name__] = implementation
