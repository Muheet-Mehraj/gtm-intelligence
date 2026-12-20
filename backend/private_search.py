"""Local-only search. The web application never imports this module."""
import json
import os
import re
import sys
from urllib.parse import urlsplit

import httpx

from backend.memory.vector_store import VectorStore, companies

# Use dedicated, read-only MCP servers. Neither tool name nor filter is model-generated.
TOOLS = {"gmail": "search_gmail_messages", "drive": "search_drive_files"}


def configured():
    if os.getenv("GTM_PRIVATE_MCP") != "1":
        raise PermissionError("Private search disabled")


def lookup(source, company, transport=None):
    configured()
    prefix = "GTM_" + source.upper()
    url, token = os.environ[prefix + "_MCP_URL"], os.environ[prefix + "_TOKEN"]
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or not token:
        raise ValueError("Expected an HTTPS MCP endpoint and bearer token")
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json, text/event-stream"}
    with httpx.Client(headers=headers, transport=transport, timeout=15, trust_env=False) as client:
        def rpc(method, params, number=None):
            body = dict(jsonrpc="2.0", method=method, params=params)
            if number is not None:
                body["id"] = number
            with client.stream("POST", url, json=body) as response:
                response.raise_for_status()
                if number is None:
                    return
                if method == "initialize" and "mcp-session-id" in response.headers:
                    client.headers["Mcp-Session-Id"] = response.headers["mcp-session-id"]
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 1000000:
                        raise ValueError("Oversized MCP response")
                    if "text/event-stream" in response.headers.get("content-type", ""):
                        for line in raw.splitlines(keepends=True):
                            if line.startswith(b"data:") and line.endswith(b"\n"):
                                event = json.loads(line[5:])
                                if event.get("id") == number:
                                    return event["result"]
                        continue
                data = json.loads(raw)
                if data.get("id") != number or "error" in data:
                    raise ValueError("Invalid MCP response")
                return data["result"]

        info = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "directory", "version": "1"}}, 1)
        version = info["protocolVersion"]
        if version not in {"2025-06-18", "2025-11-25", "2025-03-26"}:
            raise ValueError("Unsupported MCP version")
        client.headers["MCP-Protocol-Version"] = version
        rpc("notifications/initialized", {})
        term = re.sub(r"[^\w .-]", " ", company).strip()
        query = f'"{term}"' if source == "gmail" else f"name contains '{term}' and trashed = false"
        result = rpc("tools/call", {"name": TOOLS[source], "arguments": {"query": query}}, 2)
        if result.get("isError"):
            raise ValueError("MCP search failed")
        # Only opaque resource IDs survive. Never expose or prompt on returned text.
        key = "messages" if source == "gmail" else "files"
        payload = result.get("structuredContent")
        if payload is None:
            payload = json.loads(result["content"][0]["text"])
        items = payload[key]
        if not isinstance(items, list):
            raise ValueError("Expected a result list")
        return [item["id"] for item in items if isinstance(item, dict)
                and isinstance(item.get("id"), str)
                and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", item["id"])][:5]


def search(query):
    configured()
    store = VectorStore(companies(), os.getenv("GTM_DATA_DIR", ".gtm"))
    rows = store.search(query)
    if len(rows) != 1:
        raise ValueError("Select a single company using its ticker")
    row = rows[0]
    matches = {}
    for source in TOOLS:
        try:
            matches[source] = lookup(source, row["company"])
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, AttributeError):
            matches[source] = {"error": "Unavailable or incompatible MCP source"}
    return dict(company=row["company"], ticker=row["ticker"], private_matches=matches)


if __name__ == "__main__":
    print(json.dumps(search(" ".join(sys.argv[1:]))))
