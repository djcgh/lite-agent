"""Agent 核心 - 对话+工具循环，会话持久化，MCP集成"""
import json, uuid, logging
from core.config import load_config
from core.llm import chat_completion, extract_reply
from core.skill_loader import get_skills_as_tools, execute_skill
from core.mcp_client import get_mcp_tools, call_mcp_tool
from core.builtin_tools import BUILTIN_TOOL_DEFINITIONS, DANGEROUS_TOOLS, execute_builtin_tool
from core import db
from core.env_detect import detect_env

logger = logging.getLogger("agent")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
BUILTIN_TOOL_NAMES = {t["function"]["name"] for t in BUILTIN_TOOL_DEFINITIONS}


class Agent:
    def __init__(self):
        config = load_config()
        env_info = detect_env()
        base_prompt = config["agent"]["system_prompt"]
        skills_prompt = self._load_skills_prompt()
        self.system_prompt = f"## 当前系统环境\n{env_info}\n\n{base_prompt}"
        if skills_prompt:
            self.system_prompt += f"\n\n## 已配置的 Skills\n{skills_prompt}"
        self.max_history = config["agent"].get("max_history", 20)
        self.history = []
        self.pending_confirmations = []
        self._pending_messages = []
        self._aborted = False
        self.session_id = None

    def abort(self):
        self._aborted = True

    def get_all_tools(self):
        tools = BUILTIN_TOOL_DEFINITIONS + get_skills_as_tools()
        try:
            tools += get_mcp_tools()
        except Exception as e:
            logger.error(f"MCP tools load fail: {e}")
        return tools

    def switch_session(self, session_id):
        self.session_id = session_id
        self.pending_confirmations = []
        self._pending_messages = []
        self._aborted = False
        try:
            rows = db.get_messages(session_id)
            self.history = [{"role": r["role"], "content": r["content"]} for r in rows]
        except Exception:
            self.history = []

    def new_session(self):
        sid = str(uuid.uuid4())
        try:
            db.create_session(sid)
        except Exception as e:
            logger.error(f"create session fail: {e}")
        self.switch_session(sid)
        return sid

    async def chat_stream(self, user_message):
        if not self.session_id:
            self.new_session()
        self.history.append({"role": "user", "content": user_message})
        self._trim_history()
        self._save_msg("user", user_message)
        messages = [{"role": "system", "content": self.system_prompt}] + list(self.history)
        tools = self.get_all_tools()
        for rnd in range(10):
            if self._aborted:
                self._aborted = False
                yield {"type": "done", "reply": "已中止。", "pending_tools": []}
                return
            yield {"type": "thinking", "content": "正在思考..."}
            response = await chat_completion(messages, tools if tools else None)
            reply = extract_reply(response)
            if not reply["tool_calls"]:
                content = reply["content"] or ""
                self.history.append({"role": "assistant", "content": content})
                self._save_msg("assistant", content)
                self._auto_title(user_message, content)
                yield {"type": "done", "reply": content, "pending_tools": []}
                return
            messages.append({"role": "assistant", "content": reply["content"] or "", "tool_calls": reply["tool_calls"]})
            dangerous = [tc for tc in reply["tool_calls"] if tc["function"]["name"] in DANGEROUS_TOOLS]
            safe = [tc for tc in reply["tool_calls"] if tc["function"]["name"] not in DANGEROUS_TOOLS]
            for tc in safe:
                fn = tc["function"]["name"]
                args = json.loads(tc["function"]["arguments"])
                yield {"type": "tool_call", "name": fn, "args": args}
                result = self._exec(tc)
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
                yield {"type": "tool_result", "name": fn, "result": result[:200]}
            if dangerous:
                pending = [{"id": tc["id"], "name": tc["function"]["name"],
                            "arguments": json.loads(tc["function"]["arguments"]),
                            "description": self._desc(tc["function"]["name"], json.loads(tc["function"]["arguments"]))}
                           for tc in dangerous]
                self.pending_confirmations = dangerous
                self._pending_messages = messages
                yield {"type": "done", "reply": reply["content"] or "需要确认以下操作：", "pending_tools": pending}
                return
        yield {"type": "done", "reply": "轮次过多，请简化请求。", "pending_tools": []}

    async def confirm_stream(self, approved_ids):
        if not self.pending_confirmations or not self._pending_messages:
            yield {"type": "done", "reply": "没有待确认的操作。", "pending_tools": []}
            return
        messages = self._pending_messages
        for tc in self.pending_confirmations:
            fn = tc["function"]["name"]
            if tc["id"] in approved_ids:
                yield {"type": "tool_call", "name": fn, "args": json.loads(tc["function"]["arguments"])}
                result = self._exec(tc)
                yield {"type": "tool_result", "name": fn, "result": result[:200]}
            else:
                result = json.dumps({"status": "rejected"})
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
        self.pending_confirmations = []
        self._pending_messages = []
        tools = self.get_all_tools()
        for rnd in range(5):
            if self._aborted:
                self._aborted = False
                yield {"type": "done", "reply": "已中止。", "pending_tools": []}
                return
            yield {"type": "thinking", "content": "继续思考..."}
            response = await chat_completion(messages, tools if tools else None)
            reply = extract_reply(response)
            if not reply["tool_calls"]:
                content = reply["content"] or ""
                self.history.append({"role": "assistant", "content": content})
                self._save_msg("assistant", content)
                yield {"type": "done", "reply": content, "pending_tools": []}
                return
            messages.append({"role": "assistant", "content": reply["content"] or "", "tool_calls": reply["tool_calls"]})
            dangerous = [tc for tc in reply["tool_calls"] if tc["function"]["name"] in DANGEROUS_TOOLS]
            safe = [tc for tc in reply["tool_calls"] if tc["function"]["name"] not in DANGEROUS_TOOLS]
            for tc in safe:
                fn = tc["function"]["name"]
                args = json.loads(tc["function"]["arguments"])
                yield {"type": "tool_call", "name": fn, "args": args}
                result = self._exec(tc)
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
                yield {"type": "tool_result", "name": fn, "result": result[:200]}
            if dangerous:
                pending = [{"id": tc["id"], "name": tc["function"]["name"],
                            "arguments": json.loads(tc["function"]["arguments"]),
                            "description": self._desc(tc["function"]["name"], json.loads(tc["function"]["arguments"]))}
                           for tc in dangerous]
                self.pending_confirmations = dangerous
                self._pending_messages = messages
                yield {"type": "done", "reply": reply["content"] or "还需确认：", "pending_tools": pending}
                return
        yield {"type": "done", "reply": "处理完成。", "pending_tools": []}

    @staticmethod
    def _load_skills_prompt():
        import os
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills_config.json")
        if not os.path.exists(path):
            return ""
        try:
            with open(path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            parts = []
            for s in cfg.get("skills", []):
                line = f"- {s['name']}"
                if s.get("prompt"):
                    line += f": {s['prompt']}"
                if s.get("tools"):
                    line += f" (可用工具: {', '.join(s['tools'])})"
                parts.append(line)
            return "\n".join(parts)
        except Exception:
            return ""

    def _exec(self, tc):
        fn = tc["function"]["name"]
        args = json.loads(tc["function"]["arguments"])
        if fn in BUILTIN_TOOL_NAMES:
            return execute_builtin_tool(fn, args)
        if fn.startswith("mcp__"):
            return call_mcp_tool(fn, args)
        return execute_skill(fn, args)

    def _save_msg(self, role, content):
        if self.session_id:
            try:
                db.save_message(self.session_id, role, content)
            except Exception:
                pass

    def _auto_title(self, user_msg, ai_reply):
        if self.session_id and len(self.history) <= 2:
            try:
                db.update_session_title(self.session_id, user_msg[:20].replace("\n", " "))
            except Exception:
                pass

    def _desc(self, name, args):
        m = {"run_command": lambda a: f"执行: {a.get('command','')}",
             "write_file": lambda a: f"写入: {a.get('path','')}",
             "delete_file": lambda a: f"删除: {a.get('path','')}",
             "run_python": lambda a: "执行Python代码",
             "create_skill": lambda a: f"创建Skill: {a.get('name','')}"}
        fn = m.get(name)
        return fn(args) if fn else f"{name}({json.dumps(args, ensure_ascii=False)[:80]})"

    def _trim_history(self):
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]

    def clear_history(self):
        self.history = []
        self.pending_confirmations = []
        self._pending_messages = []
        self._aborted = False
        self.session_id = None
