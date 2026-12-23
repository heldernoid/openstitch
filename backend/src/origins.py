"""Who may talk to this server from a browser: pages on this computer or network, not any website."""

from __future__ import annotations

import re
from urllib.parse import urlparse

LOCAL = r"https?://(localhost|127\.0\.0\.1|\[::1\]|host\.docker\.internal|10\.[\d.]+|192\.168\.[\d.]+|172\.(1[6-9]|2\d|3[01])\.[\d.]+|[\w-]+\.local)(:\d+)?"


def may_connect(origin: str | None, host: str | None) -> bool:
    """No origin means it isn't a browser. The same host means it's our own page, wherever that is."""
    if not origin:
        return True
    return bool(re.fullmatch(LOCAL, origin)) or (
        host is not None and urlparse(origin).hostname == host.rsplit(":", 1)[0]
    )
