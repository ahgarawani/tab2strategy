"""Compatibility entry point for service.adapters.dashboard_translation."""
import sys
from service.adapters import dashboard_translation as implementation

sys.modules[__name__] = implementation
