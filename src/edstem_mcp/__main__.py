import logging

from pydantic import ValidationError

from edstem_mcp.errors import AuthError
from edstem_mcp.server import mcp

logger = logging.getLogger(__name__)


def main() -> None:
    try:
        mcp.run()
    except (AuthError, ValidationError) as exc:
        logger.error("EdStem MCP startup failed: %s", exc)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
