"""Example link configuration.

Copy this file to `aethernet_link.py` (default lookup location) or
anywhere else and point --link-config at it, then fill in the transport
details for your setup.

This same file is shared with the Aethernet server's own --link-config
flag: the server calls create_link with mode="server", this client always
calls it with mode="client", so both sides of the connection can be
described in one place instead of two.
"""

import logging
from typing import Literal

from aethernet.transport import AggregatingLink


async def create_link(
    mode: Literal["server", "client"], logger: logging.Logger
) -> AggregatingLink:
    """Builds the AggregatingLink used to talk to the remote host.

    `mode` tells you which side of the connection this call is for -
    useful if the transport, address, or role differs between server and
    client (e.g. the server binds/listens while the client dials out).

    `logger` is a standard library logger, already wired to the app's
    logging setup (level, formatting, and the in-app log viewer under
    Settings -> Logs). Pass it into your transport if it accepts one, or
    ignore it entirely - either is fine.
    """
    raise NotImplementedError("Fill in your transport/encryption setup here.")
