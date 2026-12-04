"""Pro rejim uchun MCP server: Tizim vositalarini Claude Code'ga beradi.

Claude Code uni o'zi ishga tushiradi: python mcp_server.py <telegram_user_id>
"""
import os
import sys

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from ai import build_tools
from db import Store

load_dotenv()


def main() -> None:
    user_id = int(sys.argv[1])
    store = Store(os.getenv("DB_PATH", "solo.db"))
    server = FastMCP("tizim")
    for tool in build_tools(store, user_id):
        server.add_tool(tool.func, name=tool.name, description=tool.description)
    server.run()  # stdio


if __name__ == "__main__":
    main()
