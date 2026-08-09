"""Example link configuration.

Copy this file to `aethernet_link.py` (default lookup location) or
anywhere else and point --link-config at it, then fill in the transport
details for your setup.
"""

import logging

from aethernet.transport import AggregatingLink


async def create_link(logger: logging.Logger) -> AggregatingLink:
    """Builds the AggregatingLink used to talk to the remote host.

    `logger` is a standard library logger, already wired to the app's
    logging setup (level, formatting, and the in-app log viewer, once
    added). Pass it into your transport if it accepts one, or ignore it
    entirely - either is fine.
    """
    raise NotImplementedError("Fill in your transport/encryption setup here.")