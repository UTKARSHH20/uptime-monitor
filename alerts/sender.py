"""Alert sender.

Logs outgoing alerts locally so the full alert lifecycle (state change commit,
alert row insertion, delivery attempt, sent_at stamp) runs end-to-end without
external email credentials. Swap send_alert() for SMTP/Resend/API delivery when
configuring production notifications.
"""

from __future__ import annotations

import logging

logger = logging.getLogger("uptime_monitor.alerts")


async def send_alert(*, site_name: str, url: str, kind: str, error: str | None) -> bool:
    """Deliver a single alert notification. Returns True if delivery succeeded."""
    detail = f" ({error})" if error else ""
    logger.warning("ALERT [%s] %s <%s>%s", kind.upper(), site_name, url, detail)
    return True
