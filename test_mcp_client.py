
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


BASE_DIR = Path(__file__).resolve().parent


async def main():
    print("=== TEST CLIENT MCP MAINTIDOC ===")

    server = StdioServerParameters(
        command=sys.executable,
        args=[
            "-u",
            str(BASE_DIR / "mcp_server.py"),
        ],
        cwd=str(BASE_DIR),
    )

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            print("\n1. OUTILS DISPONIBLES")

            tools = await session.list_tools()

            for tool in tools.tools:
                print("-", tool.name)

            print("\n2. TEST ALARME AL-03")

            result = await session.call_tool(
                "get_alarm_info",
                arguments={"alarm_code": "AL-03"},
            )

            print(
                json.dumps(
                    result.model_dump(mode="json"),
                    ensure_ascii=False,
                    indent=2,
                )
            )

            print("\n3. TEST RECHERCHE PROCEDURE")

            result = await session.call_tool(
                "search_san_procedure",
                arguments={"query": "AL-01"},
            )

            print(
                json.dumps(
                    result.model_dump(mode="json"),
                    ensure_ascii=False,
                    indent=2,
                )
            )

            print("\n4. TEST ETAT SAN SIMULE")

            result = await session.call_tool(
                "get_simulated_san_status",
                arguments={},
            )

            print(
                json.dumps(
                    result.model_dump(mode="json"),
                    ensure_ascii=False,
                    indent=2,
                )
            )

    print("\n=== TEST MCP TERMINE ===")


if __name__ == "__main__":
    asyncio.run(main())
