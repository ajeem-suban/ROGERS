"""URL & SSRF validation helpers for user-configured provider endpoints."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeEndpointError(ValueError):
    """Raised when a URL targets a disallowed internal, loopback, or metadata address."""


def validate_external_https_url(url: str) -> str:
    """Validates that a user-supplied provider endpoint uses HTTPS and is not private/loopback."""
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.hostname:
        raise UnsafeEndpointError("Provider endpoint must be a valid https:// URL.")
    host = parsed.hostname.strip().lower()
    if host in ("localhost", "metadata.google.internal") or host.endswith(".local"):
        raise UnsafeEndpointError(f"Disallowed internal hostname '{host}'.")

    # Reject literal private/loopback/link-local/unspecified/multicast IPs
    try:
        addr = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        addr = None

    if addr is not None and (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_unspecified
        or addr.is_multicast
        or addr.is_reserved
    ):
        raise UnsafeEndpointError(f"Disallowed private or reserved IP address '{host}'.")

    return cleaned
