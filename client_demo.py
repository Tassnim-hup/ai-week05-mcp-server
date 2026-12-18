"""Drive server.py from an MCP client over STDIO and save the transcript.

Spawns `python server.py` as a subprocess with the official `mcp` Python SDK, lists the
tools, calls each tool with good and bad input, and writes everything it received to
transcript.txt next to this file.

Run (from starter/):  python client_demo.py
"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
TRANSCRIPT = HERE / "transcript.txt"

CALLS = [
    ("search_countries", {"query": "switz"}),
    ("search_countries", {"query": "   "}),                     # bad input
    ("get_country_details", {"name": "Germany"}),
    ("get_country_details", {"name": "DEU"}),                   # by ISO code
    ("get_country_details", {"name": "Atlantis"}),              # no result
    ("get_country_details", {"name": ""}),                      # bad input
]


def _text(result) -> str:
    """Return the text of a tool result (FastMCP serialises return values as text)."""
    return "\n".join(block.text for block in result.content if hasattr(block, "text"))


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(HERE / "server.py")],
        cwd=str(HERE),
    )
    lines: list[str] = []

    def log(line: str = "") -> None:
        print(line)
        lines.append(line)

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            log("== tools/list ==")
            for tool in tools.tools:
                log(f"- {tool.name}: {tool.description.splitlines()[0]}")
            log()

            for name, args in CALLS:
                log(f"== tools/call {name} {json.dumps(args, ensure_ascii=False)} ==")
                result = await session.call_tool(name, args)
                log(f"isError={result.isError}")
                log(_text(result))
                log()

    TRANSCRIPT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"[saved transcript to {TRANSCRIPT}]")


if __name__ == "__main__":
    asyncio.run(main())
