"""Compatibility entry point for service.adapters.zoned_strategy_ui."""
import sys
from service.adapters import zoned_strategy_ui as implementation

sys.modules[__name__] = implementation
