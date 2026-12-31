"""Stable output formatting shared by API and web use cases."""

from datetime import UTC, datetime


def iso_z(value: datetime) -> str:
    """ISO-8601 UTC timestamp ending with Z (P2 contract §0)."""
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
