"""Compatibility entry point for service.application.reconciliation."""
import sys
from service.application import reconciliation as implementation

sys.modules[__name__] = implementation
