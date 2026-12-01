import argparse
import logging
import sys
from collections.abc import Iterator

from pydantic import ValidationError

from edstem_mcp.errors import AuthError, NotFoundError, UpstreamError
from edstem_mcp.setup import setup

logger = logging.getLogger(__name__)


def _error_messages(error: BaseException) -> Iterator[str]:
    if isinstance(error, BaseExceptionGroup):
        for child in error.exceptions:
            yield from _error_messages(child)
    else:
        yield str(error)


def main() -> None:
    if sys.argv[1:]:
        parser = argparse.ArgumentParser(
            description="Run the EdStem MCP server or set up an API key."
        )
        parser.add_argument(
            "command",
            choices=["setup"],
            help="verify and save an API key on macOS or Windows",
        )
        parser.add_argument(
            "--base-url",
            help="use this HTTPS Ed API URL for setup and include it in the launch settings",
        )
        args = parser.parse_args()
        try:
            setup(base_url=args.base_url)
        except KeyboardInterrupt:
            logger.error("EdStem setup cancelled.")
            raise SystemExit(130) from None
        except (AuthError, NotFoundError, UpstreamError, ValidationError) as exc:
            logger.error("EdStem setup failed: %s", exc)
            raise SystemExit(1) from None
        return

    from edstem_mcp.server import mcp

    try:
        mcp.run()
    except* (AuthError, ValidationError) as errors:
        for message in _error_messages(errors):
            logger.error("EdStem MCP startup failed: %s", message)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
