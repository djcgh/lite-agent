"""API 路由 - SSE流式 + 会话管理 + Skills/Tools CRUD"""
import os, json
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from core.agent import Agent
from core.config import load_config, save_config
from core.skill_loader import load_skills, reload_skills, SKILLS_DIR
from core.mcp_client import load_mcp_config, save_mcp_config, reload_mcp_tools
from core import db

router = APIRouter()
agent = Agent()

class ChatRequest(BaseModel):
    message: str
class ConfirmRequest(BaseModel):
    approved_ids: list[str]
class ConfigUpdate(BaseModel):
    config: dict
class McpConfigUpdate(BaseModel):
    config: dict

async def _sse(gen):
    async for evt in gen:
        yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"

@router.post("/chat")
async def chat(req: ChatRequest):
    return StreamingResponse(_sse(agent.chat_stream(req.message)),
        media_type="text/event-stream",
        headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@router.post("/chat/confirm")
async def confirm(req: ConfirmRequest):
    return StreamingResponse(_sse(agent.confirm_stream(req.approved_ids)),
        media_type="text/event-stream",
        headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@router.post("/chat/abort")
async def abort_chat():
    agent.abort()
    return {"status": "ok"}

# ---- 会话管理 ----
@router.get("/sessions")
async def list_sessions():
    try: sessions = db.list_sessions()
    except Exception: sessions = []
    return {"sessions": sessions, "current": agent.session_id}

@router.post("/sessions/new")
async def new_session():
    return {"session_id": agent.new_session()}

@router.post("/sessions/switch/{session_id}")
async def switch_session(session_id: str):
    agent.switch_session(session_id)
    return {"status": "ok"}

@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    try: db.delete_session(session_id)
    except Exception: pass
    if agent.session_id == session_id: agent.clear_history()
    return {"status": "ok"}

@router.post("/chat/clear")
async def clear_chat():
    agent.clear_history()
    return {"status": "ok"}

# ---- 配置 ----
@router.get("/config")
async def get_config():
    return load_config()

@router.post("/config")
async def update_config(req: ConfigUpdate):
    save_config(req.config)
    global agent
    agent = Agent()
    return {"status": "ok"}

@router.get("/mcp")
async def get_mcp():
    return load_mcp_config()

@router.post("/mcp")
async def update_mcp(req: McpConfigUpdate):
    save_mcp_config(req.config)
    reload_mcp_tools()
    return {"status": "ok"}

# ---- Tools CRUD (Python 工具文件) ----
@router.get("/tools")
async def list_tools():
    """列出所有自定义 tool 文件，返回名称、描述、代码"""
    reload_skills()
    skills = load_skills()
    tools = []
    for name, mod in skills.items():
        td = getattr(mod, "TOOL_DEFINITION", {})
        func = td.get("function", {})
        # 读源码
        path = os.path.join(SKILLS_DIR, f"{name}.py")
        code = ""
        try:
            with open(path, "r", encoding="utf-8") as f: code = f.read()
        except Exception: pass
        tools.append({
            "name": name,
            "description": func.get("description", ""),
            "parameters": func.get("parameters", {}),
            "code": code,
        })
    return {"tools": tools}

class ToolSave(BaseModel):
    name: str
    code: str

@router.post("/tools")
async def save_tool(req: ToolSave):
    """保存/创建 tool 文件"""
    os.makedirs(SKILLS_DIR, exist_ok=True)
    path = os.path.join(SKILLS_DIR, f"{req.name}.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write(req.code)
    # 验证能否加载
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(req.name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if not hasattr(mod, "run"):
            return {"status": "error", "message": "缺少 run() 函数"}
        if not hasattr(mod, "TOOL_DEFINITION"):
            return {"status": "error", "message": "缺少 TOOL_DEFINITION"}
    except Exception as e:
        return {"status": "error", "message": f"加载失败: {e}"}
    reload_skills()
    return {"status": "ok"}

@router.delete("/tools/{name}")
async def delete_tool(name: str):
    path = os.path.join(SKILLS_DIR, f"{name}.py")
    if os.path.exists(path): os.remove(path)
    # 清理 pyc
    pyc = os.path.join(SKILLS_DIR, "__pycache__")
    if os.path.isdir(pyc):
        for f in os.listdir(pyc):
            if f.startswith(name): os.remove(os.path.join(pyc, f))
    reload_skills()
    return {"status": "ok"}

# ---- Skills CRUD (提示词+工具组合) ----
SKILLS_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills_config.json")

def _load_skills_config():
    if not os.path.exists(SKILLS_CONFIG_PATH):
        return {"skills": []}
    with open(SKILLS_CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def _save_skills_config(data):
    with open(SKILLS_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

@router.get("/skills")
async def list_skills():
    cfg = _load_skills_config()
    # 同时返回可用的 tool 名称列表
    reload_skills()
    available_tools = list(load_skills().keys())
    return {"skills": cfg.get("skills", []), "available_tools": available_tools}

class SkillSave(BaseModel):
    id: str = ""
    name: str
    prompt: str = ""
    tools: list[str] = []

@router.post("/skills")
async def save_skill(req: SkillSave):
    cfg = _load_skills_config()
    skills = cfg.get("skills", [])
    skill_data = {"id": req.id or str(__import__("uuid").uuid4())[:8],
                  "name": req.name, "prompt": req.prompt, "tools": req.tools}
    # 更新或新增
    found = False
    for i, s in enumerate(skills):
        if s["id"] == skill_data["id"]:
            skills[i] = skill_data
            found = True
            break
    if not found:
        skills.append(skill_data)
    cfg["skills"] = skills
    _save_skills_config(cfg)
    return {"status": "ok", "skill": skill_data}

@router.delete("/skills/{skill_id}")
async def delete_skill(skill_id: str):
    cfg = _load_skills_config()
    cfg["skills"] = [s for s in cfg.get("skills", []) if s["id"] != skill_id]
    _save_skills_config(cfg)
    return {"status": "ok"}

# ---- 飞书 Webhook ----
from fastapi import Request
from core import feishu

_feishu_seen = set()  # 去重

@router.post("/webhook/feishu")
async def feishu_webhook(request: Request):
    body = await request.json()
    # URL 验证挑战
    challenge = feishu.verify_request(body)
    if challenge:
        return challenge
    if not feishu.is_enabled():
        return {"status": "feishu not enabled"}
    # 去重
    event_id = body.get("header", {}).get("event_id", "")
    if event_id in _feishu_seen:
        return {"status": "duplicate"}
    _feishu_seen.add(event_id)
    if len(_feishu_seen) > 1000:
        _feishu_seen.clear()
    # 提取消息
    parsed = feishu.extract_message(body)
    if not parsed:
        return {"status": "ignored"}
    text, msg_id = parsed
    # 调用 Agent（非流式，收集完整回复）
    reply_parts = []
    async for evt in agent.chat_stream(text):
        if evt.get("type") == "done":
            reply_parts.append(evt.get("reply", ""))
    reply_text = "\n".join(reply_parts) or "处理完成"
    # 回复飞书
    feishu.reply_message(msg_id, reply_text)
    return {"status": "ok"}
