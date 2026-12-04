"""Render, but never install, the single private 8443 listener for CT105."""

from ipaddress import IPv4Address, IPv4Network

_SITE_NETWORKS = tuple(IPv4Network(s) for s in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def render(configured_bind: str, observed_listener: str, observed_upstream: str) -> str:
    """Require agreement of three separately attested inputs, not default values."""
    values = (configured_bind, observed_listener, observed_upstream)
    if not all(isinstance(value, str) for value in values):
        raise ValueError("the three observations must be text")
    try:
        addr, listener, upstream = (IPv4Address(value) for value in values)
    except ValueError as exc:
        raise ValueError("the three observations must contain bare IPv4 addresses") from exc
    if not any(addr in subnet for subnet in _SITE_NETWORKS):
        raise ValueError("listener must use a private site address")
    if addr != listener or addr != upstream:
        raise ValueError("configured bind, current listener and Nginx upstream disagree")
    return f"[Socket]\nListenStream=\nListenStream={addr}:8443\n"
