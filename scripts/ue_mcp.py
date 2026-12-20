"""Pure-Python Unreal Engine 5.8 MCP HTTP JSON-RPC client (stdlib only).

Usage:
    from ue_mcp import UeMcp
    mcp = UeMcp()
    print(mcp.scene("get_current_level"))
"""
import json
import urllib.error
import urllib.request


class UeMcpError(RuntimeError):
    """Raised when an Unreal MCP JSON-RPC or tool invocation fails."""


class UeMcp:
    """Lightweight JSON-RPC client for UE5 ModelContextProtocol plugin."""

    def __init__(self, url: str = "http://127.0.0.1:8000/mcp", timeout: float = 120.0):
        self.url = url
        self.timeout = timeout
        self.session_id = None
        self._next_id = 1
        self._initialize()

    def _rpc(self, method: str, params=None, timeout: float | None = None):
        req_id = self._next_id
        self._next_id += 1
        body = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            body["params"] = params
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(
            self.url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                self.session_id = resp.headers.get("Mcp-Session-Id") or self.session_id
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            raise UeMcpError(f"HTTP {e.code} on {method}: {err_body}") from e
        except Exception as e:
            raise UeMcpError(f"MCP request failed on {method}: {e}") from e

        data = json.loads(raw)
        if "error" in data:
            raise UeMcpError(f"JSON-RPC error on {method}: {data['error']}")
        return data.get("result", {})

    def _initialize(self):
        self._rpc(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "openworldseoul", "version": "1.0"},
            },
        )

    def call(self, toolset_name: str, tool_name: str, arguments: dict | None = None, timeout: float | None = None):
        """Call an Unreal MCP toolset tool and parse JSON returnValue if present."""
        res = self._rpc(
            "tools/call",
            {
                "name": "call_tool",
                "arguments": {
                    "toolset_name": toolset_name,
                    "tool_name": tool_name,
                    "arguments": arguments or {},
                },
            },
            timeout=timeout,
        )
        if res.get("isError"):
            raise UeMcpError(f"Tool error {toolset_name}.{tool_name}: {res}")
        content = res.get("content", [])
        text = "\n".join(c.get("text", "") for c in content if c.get("type") == "text").strip()
        if not text:
            return None
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict) and list(parsed.keys()) == ["returnValue"]:
                return parsed["returnValue"]
            return parsed
        except json.JSONDecodeError:
            return text

    def scene(self, tool: str, **kwargs):
        return self.call("editor_toolset.toolsets.scene.SceneTools", tool, kwargs)

    def actor(self, tool: str, **kwargs):
        return self.call("editor_toolset.toolsets.actor.ActorTools", tool, kwargs)

    def asset(self, tool: str, **kwargs):
        return self.call("editor_toolset.toolsets.asset.AssetTools", tool, kwargs)

    def static_mesh(self, tool: str, **kwargs):
        return self.call("editor_toolset.toolsets.static_mesh.StaticMeshTools", tool, kwargs)

    def material(self, tool: str, **kwargs):
        return self.call("editor_toolset.toolsets.material.MaterialTools", tool, kwargs)

    def material_instance(self, tool: str, **kwargs):
        return self.call("editor_toolset.toolsets.material_instance.MaterialInstanceTools", tool, kwargs)

    def obj(self, tool: str, **kwargs):
        return self.call("editor_toolset.toolsets.object.ObjectTools", tool, kwargs)

    def editor(self, tool: str, **kwargs):
        return self.call("EditorToolset.EditorAppToolset", tool, kwargs)

    def config(self, tool: str, **kwargs):
        return self.call("ConfigSettingsToolset.ConfigSettingsToolset", tool, kwargs)


if __name__ == "__main__":
    mcp = UeMcp()
    print("Current level:", mcp.scene("get_current_level"))
    print("Folders:", mcp.scene("get_folders"))
