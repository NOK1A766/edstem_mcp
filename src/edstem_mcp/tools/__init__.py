from mcp.server import MCPServer

from edstem_mcp.edstem.client import EdStemClient
from edstem_mcp.tools.courses import register_courses


def register_all(mcp: MCPServer[EdStemClient]) -> None:
    register_courses(mcp)
