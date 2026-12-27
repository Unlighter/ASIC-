"""Full stdio handshake and tool invocations using the official Python client."""
import asyncio
import sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    path = Path("tools/wirelab.py").resolve()
    proc = StdioServerParameters(command=sys.executable,args=[str(path),"mcp"])
    async with stdio_client(proc) as streams, ClientSession(*streams) as session:
        await session.initialize()
        assert {t.name for t in (await session.list_tools()).tools}=={"ethernet","recognize"}
        for tool,params,key,expected in [
                ("ethernet",{"flip":511},"verdict","bad FCS"),
                ("ethernet",{},"tx_clock",2689),
                ("recognize",{"patterns":{"a5 5a":1}},"states",2)]:
            result = await session.call_tool(tool,params)
            assert not result.isError and result.structuredContent[key]==expected,result
        assert (await session.call_tool("ethernet",{"position":2048})).isError
    print("MCP stdio handshake, two tools, four calls passed")


asyncio.run(main())
