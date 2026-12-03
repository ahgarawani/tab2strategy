"""Compatibility entry point for service.adapters.strategy_dashboard."""
import sys
from service.adapters import strategy_dashboard as implementation

sys.modules[__name__] = implementation
