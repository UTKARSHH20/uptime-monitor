"""The worker: one loop, every site, every 60 seconds.

    python -m worker.check_sites

THIS FILE IS A STUB ON PURPOSE.

You write it yourself on nights 2 and 3, and you have to be able to explain it
in an interview, so there is no implementation here to copy. The contract below
is the part that has to be right; the code is the easy half.

What it has to do (build spec, "The worker, and the rules it has to keep"):
  - One loop for every site, not one process per site, scheduled off the clock so
    a slow run does not push the next one late.
  - A 10-second timeout on every request. A dead site must not hold up the rest.
  - All sites checked at the same time (asyncio.gather), so five slow sites take
    10 seconds, not 50.
  - Each check inside its own try block, recording the kind of failure
    (dns, timeout, tls, connection, status). A 403 from Cloudflare is not a dead
    server, and the dashboard should say which one it was.
  - A Postgres advisory lock at startup, exiting if it cannot take it, so two
    workers cannot run at once during a redeploy.
  - It writes what it saw into `checks` and nothing else. It does not decide
    whether to email. That decision belongs to alerts/state_machine.py.

TODO(night 2): implement run_once(): read the active sites, check each one once,
    insert one row per site into `checks`. Run it by hand. Done when one run
    writes five rows.
TODO(night 3): turn run_once() into the 60-second loop, with the 10-second
    timeout and the concurrent checks. Done when ten minutes of running gives
    ten rows per site.
TODO(night 3): take the advisory lock at startup.
TODO(night 5): pass each result to alerts.state_machine.decide(), save the new
    state, and hand any alert to the sender.
"""

from __future__ import annotations

import asyncio


async def run_once() -> int:
    """Check every active site once. Returns the number of checks written.

    TODO(night 2): implement.
    """
    raise NotImplementedError("night 2: check every active site once and write one row per site into checks")


async def main() -> None:
    """The forever loop.

    TODO(night 3): implement.
    """
    raise NotImplementedError("night 3: loop every 60 seconds, 10s timeout per request, all sites at once")


if __name__ == "__main__":
    asyncio.run(main())
