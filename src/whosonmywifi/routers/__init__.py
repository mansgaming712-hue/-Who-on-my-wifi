"""Router plugins: read extra data (DHCP names, per-device traffic) from your router.

Built in: ``mikrotik``. Third-party packages can add more through the
``whosonmywifi.routers`` entry-point group; see docs/ROUTER_PLUGINS.md.
"""

from __future__ import annotations

from .base import RouterData, RouterSource, available, get

__all__ = ["RouterData", "RouterSource", "available", "get"]
