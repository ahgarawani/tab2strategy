"""Compatibility entry point for service.adapters.strategy_deploy."""
import sys
from service.adapters import strategy_deploy as implementation

sys.modules[__name__] = implementation
