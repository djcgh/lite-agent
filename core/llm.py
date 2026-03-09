"""LLM 统一接口 - 支持任何 OpenAI 兼容 API"""
import httpx
from core.config import get_llm_config


async def chat_completion(messages: list[dict], tools: list[dict] | None = None) -> dict:
    cfg = get_llm_config()
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {"model": cfg["model"], "messages": messages}
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    base_url = cfg["base_url"].rstrip("/")
    url = f"{base_url}/chat/completions"

    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code != 200:
            raise Exception(f"LLM API 错误 [{resp.status_code}]: {resp.text[:500]}")
        return resp.json()


def extract_reply(response: dict) -> dict:
    choice = response["choices"][0]["message"]
    return {
        "content": choice.get("content", ""),
        "tool_calls": choice.get("tool_calls"),
    }
