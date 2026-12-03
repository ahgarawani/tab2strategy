"""Compatibility entry point for service.domain.strategy_authoring_contract."""
import sys
from service.domain import strategy_authoring_contract as implementation

sys.modules[__name__] = implementation
