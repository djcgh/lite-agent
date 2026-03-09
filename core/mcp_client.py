"""MCP Client - 通过 HTTP 协议连接 MCP Server，发现和调用工具"""
import os
import json
import httpx
import logging
from typing import Any

logger = logging.getLogger("mcp_client")

MCP_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "mcp.json")

# 缓存已发现的工具
_mcp_tools_cache: dict[str, list[dict]] | None = None


def load_mcp_config() -> dict:
    if not os.path.exists(MCP_CONFIG_PATH):
        default = {"mcpServers": {}}
        save_mcp_config(default)
        return default
    with open(MCP_CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_mcp_config(config: dict):
    with open(MCP_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)


def reload_mcp_tools():
    """清除缓存，强制重新发现工具"""
    global _mcp_tools_cache
    _mcp_tools_cache = None


def _jsonrpc_request(method: str, params: dict | None = None, req_id: int = 1) -> dict:
    """构造 JSON-RPC 2.0 请求"""
    req = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params:
        req["params"] = params
    return req


def _call_mcp_server(url: str, method: str, params: dict | None = None) -> dict:
    """向 MCP Server 发送 JSON-RPC 请求（HTTP transport）"""
    payload = _jsonrpc_request(method, params)
    headers = {"Content-Type": "application/json"}
    with httpx.Client(timeout=30) as client:
        resp = client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    if "error" in data:
        raise Exception(f"MCP error: {data['error']}")
    return data.get("result", {})


def _discover_server_tools(server_name: str, server_cfg: dict) -> list[dict]:
    """从单个 MCP Server 发现工具列表"""
    url = server_cfg.get("url", "")
    if not url:
        logger.warning(f"MCP server '{server_name}' 没有配置 url")
        return []
    try:
        # 先初始化
        _call_mcp_server(url, "initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "lite-agent", "version": "0.1.0"}
        })
        # 发送 initialized 通知（无 id）
        try:
            headers = {"Content-Type": "application/json"}
            notify = {"jsonrpc": "2.0", "method": "notifications/initialized"}
            with httpx.Client(timeout=10) as client:
                client.post(url, json=notify, headers=headers)
        except Exception:
            pass
        # 获取工具列表
        result = _call_mcp_server(url, "tools/list")
        tools = result.get("tools", [])
        logger.info(f"MCP server '{server_name}' 发现 {len(tools)} 个工具")
        return tools
    except Exception as e:
        logger.error(f"MCP server '{server_name}' 工具发现失败: {e}")
        return []


def get_mcp_tools() -> list[dict]:
    """获取所有 MCP Server 的工具，转换为 OpenAI function calling 格式"""
    global _mcp_tools_cache
    if _mcp_tools_cache is not None:
        # 从缓存返回
        all_tools = []
        for tools in _mcp_tools_cache.values():
            all_tools.extend(tools)
        return all_tools

    config = load_mcp_config()
    servers = config.get("mcpServers", {})
    _mcp_tools_cache = {}
    all_tools = []

    for name, cfg in servers.items():
        raw_tools = _discover_server_tools(name, cfg)
        openai_tools = []
        for t in raw_tools:
            tool_def = {
                "type": "function",
                "function": {
                    "name": f"mcp__{name}__{t['name']}",
                    "description": f"[MCP:{name}] {t.get('description', t['name'])}",
                    "parameters": t.get("inputSchema") or {"type": "object", "properties": {}},
                },
            }
            openai_tools.append(tool_def)
        _mcp_tools_cache[name] = openai_tools
        all_tools.extend(openai_tools)

    logger.info(f"MCP 工具总计: {len(all_tools)} 个")
    return all_tools


def call_mcp_tool(tool_name: str, arguments: dict) -> str:
    """调用 MCP 工具。tool_name 格式: mcp__{server}__{tool}"""
    parts = tool_name.split("__", 2)
    if len(parts) != 3 or parts[0] != "mcp":
        return json.dumps({"error": f"无效的 MCP 工具名: {tool_name}"}, ensure_ascii=False)

    server_name = parts[1]
    real_tool_name = parts[2]

    config = load_mcp_config()
    servers = config.get("mcpServers", {})
    if server_name not in servers:
        return json.dumps({"error": f"MCP server '{server_name}' 不存在"}, ensure_ascii=False)

    url = servers[server_name].get("url", "")
    try:
        result = _call_mcp_server(url, "tools/call", {
            "name": real_tool_name,
            "arguments": arguments,
        })
        # MCP 返回 content 数组
        contents = result.get("content", [])
        texts = []
        for c in contents:
            if c.get("type") == "text":
                texts.append(c.get("text", ""))
            else:
                texts.append(json.dumps(c, ensure_ascii=False))
        return "\n".join(texts) if texts else json.dumps(result, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"MCP 调用失败: {str(e)}"}, ensure_ascii=False)


def list_mcp_servers() -> dict:
    return load_mcp_config().get("mcpServers", {})
