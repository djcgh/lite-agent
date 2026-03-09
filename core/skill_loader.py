"""Skills 插件加载器 - 支持热加载"""
import os
import json
import importlib.util
from typing import Any

SKILLS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills")

# 缓存
_skills_cache: dict[str, Any] | None = None


def reload_skills():
    """清除缓存，强制下次重新加载"""
    global _skills_cache
    _skills_cache = None


def load_skills() -> dict[str, Any]:
    """扫描 skills 目录，加载所有插件"""
    global _skills_cache
    if _skills_cache is not None:
        return _skills_cache

    skills = {}
    if not os.path.exists(SKILLS_DIR):
        os.makedirs(SKILLS_DIR, exist_ok=True)
        _skills_cache = skills
        return skills

    for fname in os.listdir(SKILLS_DIR):
        if fname.endswith(".py") and not fname.startswith("_"):
            path = os.path.join(SKILLS_DIR, fname)
            name = fname[:-3]
            try:
                spec = importlib.util.spec_from_file_location(name, path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                skills[name] = mod
            except Exception:
                pass  # 跳过加载失败的 skill
    _skills_cache = skills
    return skills


def get_skills_as_tools() -> list[dict]:
    """将所有 skill 转换为 OpenAI function calling 格式"""
    tools = []
    skills = load_skills()
    for name, mod in skills.items():
        if hasattr(mod, "TOOL_DEFINITION"):
            td = mod.TOOL_DEFINITION
            # 确保 parameters 是有效的 object schema，DeepSeek 要求必须是 type: object
            params = td.get("function", {}).get("parameters")
            if not params or not isinstance(params, dict) or params.get("type") != "object":
                td.setdefault("function", {})["parameters"] = {"type": "object", "properties": {}}
            tools.append(td)
    return tools


def execute_skill(name: str, arguments: dict) -> str:
    """执行指定 skill"""
    # 每次执行前刷新缓存，确保新创建的 skill 可用
    reload_skills()
    skills = load_skills()
    if name not in skills:
        return json.dumps({"error": f"Skill '{name}' not found"})
    mod = skills[name]
    if hasattr(mod, "run"):
        try:
            result = mod.run(**arguments)
            return json.dumps(result, ensure_ascii=False) if isinstance(result, (dict, list)) else str(result)
        except Exception as e:
            return json.dumps({"error": f"Skill 执行出错: {str(e)}"}, ensure_ascii=False)
    return json.dumps({"error": f"Skill '{name}' has no run() function"})
