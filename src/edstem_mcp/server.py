from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp.server import MCPServer

from edstem_mcp.config import Settings
from edstem_mcp.edstem.client import EdStemClient


@asynccontextmanager
async def lifespan(_server: MCPServer[EdStemClient]) -> AsyncIterator[EdStemClient]:
    async with EdStemClient.open(Settings()) as client:
        yield client


mcp = MCPServer("edstem-mcp", lifespan=lifespan, log_level="WARNING")
