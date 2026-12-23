"""Use a local MCP server to revise a project rule and resume in another session."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def run(project: Path) -> None:
    manifest = Path(__file__).resolve().parents[1] / "server.json"
    (package,) = json.loads(manifest.read_text())["packages"]
    server = StdioServerParameters(
        command=package["identifier"],
        args=[arg["value"] for arg in package["packageArguments"]],
        cwd=project,
        env={
            "HOME": str(project),
            "XDG_CONFIG_HOME": str(project / ".config"),
            "XDG_DATA_HOME": str(project / ".local/share"),
            "MEMORYPOINT_CONFIRMATION": "agent",
            "MEMORYPOINT_IDLE_SECONDS": "1",
        },
    )
    original = "Accept returns within 45 days of delivery."
    updated = "Accept returns within 30 days of delivery."
    rule = {
        "kind": "rule",
        "type": "required",
        "title": "Return window",
        "statement": original,
        "scopes": ["."],
    }
    async with stdio_client(server) as streams, ClientSession(*streams) as client:
        await client.initialize()
        saved = await client.call_tool("save_record", {"record": rule})
        receipt = saved.structured_content
        assert (
            receipt and receipt["applied"] is True and receipt["status"] == "saved"
        ), saved
        record_id = receipt["id"]
        current = await client.call_tool(
            "get_record", {"ids": [record_id], "fields": ["/statement"]}
        )
        assert current.structured_content, current
        (record,) = current.structured_content["records"]
        assert record["fields"]["/statement"] == original, record
        edit = {"action": "replace", "id": record_id, "statement": updated}
        changed = await client.call_tool("edit_record", {"edit": edit})
        receipt = changed.structured_content
        assert receipt and receipt["applied"] is True, changed
        assert receipt["status"] == "replaced" and receipt["id"] != record_id, changed

    async with stdio_client(server) as streams, ClientSession(*streams) as client:
        await client.initialize()
        context = await client.call_tool("get_context", {"cwd": "."})
        assert not context.is_error, context
        text = context.content[0].text
        assert updated in text and original not in text, text


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        asyncio.run(run(Path(directory)))
