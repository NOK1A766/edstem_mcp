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
            help="verify and save an API key on macOS or Windows, and register Codex",
        )
        parser.add_argument(
            "--skip-codex-config",
            action="store_true",
            help="save the API key without modifying Codex's config.toml",
        )
        args = parser.parse_args()
        try:
            setup(skip_codex_config=args.skip_codex_config)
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
