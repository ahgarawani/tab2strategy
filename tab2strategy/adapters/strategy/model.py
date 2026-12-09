"""Shared helpers for Strategy REST calls: the response check and the GUID pattern."""

from tab2strategy.domain.model_bindings import GUID

__all__ = ["GUID", "require"]


def require(response, expected):
    if response.status_code not in expected:
        # Never include server response bodies: they can contain connection details.
        raise RuntimeError(
            f"Strategy returned HTTP {response.status_code}; expected {sorted(expected)}"
        )
    return response
