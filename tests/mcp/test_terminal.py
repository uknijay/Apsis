import sys
import asyncio
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from services.terminal import server


class TerminalTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_discovery(self):
        with TemporaryDirectory() as home:
            (Path(home) / "mcp-env").symlink_to(sys.prefix)
            params = StdioServerParameters(
                command=str(Path("infra/apsis-mcp").resolve()),
                env={"APSIS_HOME": home},
            )
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer) as client:
                    await client.initialize()
                    tools = await client.list_tools()
                    self.assertEqual(
                        {t.name for t in tools.tools},
                        {
                            "list_computers",
                            "open_terminal",
                            "list_terminals",
                            "terminal_io",
                            "close_terminal",
                        },
                    )
                    result = await client.call_tool(
                        "open_terminal", {"computer_id": "local"}
                    )
                    self.assertTrue(result.isError)

    async def test_disabled_never_touches_ssh(self):
        with (
            patch.object(server, "catalog", return_value={}),
            patch.object(server, "transport") as ssh,
        ):
            with self.assertRaises(ValueError):
                await server.open_terminal("local")
            ssh.assert_not_called()

    async def test_generation_change_prevents_input(self):
        proc = await asyncio.create_subprocess_exec(
            "/bin/cat", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE
        )
        self.addAsyncCleanup(server.release, "test")
        server.shells["test"] = server.Shell("local", 1, proc)
        with patch.object(
            server,
            "catalog",
            return_value={"local": {"state": "ready", "generation": 1}},
        ):
            result = await server.terminal_io("test", "hello", enter=True, wait_ms=0)
            for _ in range(20):
                if result["output"]:
                    break
                result = await server.terminal_io("test", wait_ms=50)
                if result["output"]:
                    break
            self.assertEqual(result["output"], "hello\n")
        with patch.object(
            server,
            "catalog",
            return_value={"local": {"state": "ready", "generation": 2}},
        ):
            with self.assertRaises(ValueError):
                await server.terminal_io("test", "blocked")
        self.assertIsNotNone(proc.returncode)
        self.assertFalse(server.shells)
