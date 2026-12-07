"""The MCP server starts over stdio, lists its tools and answers guide/citation calls."""
import asyncio
import shutil
import sys

import pytest

mcp = pytest.importorskip("mcp")
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

EXPECTED = {"calipro_guide", "calipro_config_template", "calipro_init_project", "calipro_validate_config",
            "calipro_start_calibration", "calipro_status", "calipro_start_coverage_check", "calipro_start_stability_check", "calipro_report",
            "calipro_sample_calibrated", "calipro_passing_parameter_sets", "calipro_citation"}


def _text(result):
    return "".join(getattr(c, "text", "") for c in result.content)


async def _session_check():
    params = StdioServerParameters(command=sys.executable, args=["-m", "calipro.mcp_server"])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            init = await s.initialize()
            assert "CaliPro" in (init.instructions or "")
            names = {t.name for t in (await s.list_tools()).tools}
            assert EXPECTED <= names, EXPECTED - names
            for topic in ("workflow", "method", "config", "pass-set-design", "model-adapters",
                          "interpreting-results", "troubleshooting"):
                assert len(_text(await s.call_tool("calipro_guide", {"topic": topic}))) > 500, topic
            assert "Joslyn" in _text(await s.call_tool("calipro_citation", {}))
            assert "pass_set" in _text(await s.call_tool("calipro_config_template", {}))


def test_mcp_server_over_stdio():
    asyncio.run(_session_check())
