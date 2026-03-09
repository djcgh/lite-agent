"""内置系统工具 - 给 Agent 足够的自由度"""
import os
import subprocess
import httpx
import json
import tempfile

# 需要用户确认的工具
DANGEROUS_TOOLS = {"run_command", "write_file", "run_python", "delete_file", "create_skill"}

BUILTIN_TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "在系统上执行 shell 命令（Windows cmd）。可以安装软件、管理文件、运行脚本等。",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "要执行的命令"},
                    "cwd": {"type": "string", "description": "工作目录（可选）"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "读取文件内容",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "文件路径"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "写入内容到文件，可以创建新文件或覆盖已有文件",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "文件路径"},
                    "content": {"type": "string", "description": "文件内容"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_file",
            "description": "删除文件或目录",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "文件或目录路径"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_directory",
            "description": "列出目录下的文件和文件夹",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "目录路径，默认当前目录"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "http_request",
            "description": "发送 HTTP 请求，可以调用 API、抓取网页等",
            "parameters": {
                "type": "object",
                "properties": {
                    "method": {"type": "string", "enum": ["GET", "POST", "PUT", "DELETE"], "description": "HTTP 方法"},
                    "url": {"type": "string", "description": "请求 URL"},
                    "headers": {"type": "object", "description": "请求头（可选）"},
                    "body": {"type": "string", "description": "请求体（可选）"},
                },
                "required": ["method", "url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "执行一段 Python 代码并返回输出结果",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "要执行的 Python 代码"},
                },
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_skill",
            "description": "创建一个新的 Skill 工具插件。Skill 会被自动注册，后续对话中可直接调用。当你发现现有工具无法完成某个任务时，应该主动创建新 Skill。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Skill 名称（英文，下划线分隔，如 weather_query）"},
                    "description": {"type": "string", "description": "Skill 功能描述"},
                    "parameters_schema": {
                        "type": "object",
                        "description": "参数定义，OpenAI function parameters 格式，如 {\"type\":\"object\",\"properties\":{\"city\":{\"type\":\"string\"}},\"required\":[\"city\"]}",
                    },
                    "code": {"type": "string", "description": "Skill 的 Python 实现代码。必须包含一个 run(**kwargs) 函数作为入口。可以 import 标准库和已安装的第三方库。"},
                    "dependencies": {"type": "string", "description": "需要 pip install 的依赖包，逗号分隔（可选）"},
                },
                "required": ["name", "description", "parameters_schema", "code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_skills",
            "description": "列出当前所有已注册的 Skill 工具，包括名称和描述",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
]


def execute_builtin_tool(name: str, arguments: dict) -> str:
    """执行内置工具，返回结果字符串"""
    try:
        if name == "run_command":
            return _run_command(arguments["command"], arguments.get("cwd"))
        elif name == "read_file":
            return _read_file(arguments["path"])
        elif name == "write_file":
            return _write_file(arguments["path"], arguments["content"])
        elif name == "delete_file":
            return _delete_file(arguments["path"])
        elif name == "list_directory":
            return _list_directory(arguments.get("path", "."))
        elif name == "http_request":
            return _http_request(arguments)
        elif name == "run_python":
            return _run_python(arguments["code"])
        elif name == "create_skill":
            return _create_skill(arguments)
        elif name == "list_skills":
            return _list_skills()
        else:
            return json.dumps({"error": f"Unknown tool: {name}"})
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


def _run_command(command: str, cwd: str | None = None) -> str:
    result = subprocess.run(
        command, shell=True, capture_output=True, text=True,
        timeout=60, cwd=cwd, encoding="utf-8", errors="replace"
    )
    output = ""
    if result.stdout:
        output += result.stdout
    if result.stderr:
        output += "\n[STDERR]\n" + result.stderr
    if result.returncode != 0:
        output += f"\n[退出码: {result.returncode}]"
    return output.strip() or "(无输出)"


def _read_file(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    if len(content) > 50000:
        content = content[:50000] + "\n...(文件过大，已截断)"
    return content


def _write_file(path: str, content: str) -> str:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return f"已写入 {path} ({len(content)} 字符)"


def _delete_file(path: str) -> str:
    import shutil
    if os.path.isdir(path):
        shutil.rmtree(path)
        return f"已删除目录 {path}"
    elif os.path.isfile(path):
        os.remove(path)
        return f"已删除文件 {path}"
    return f"路径不存在: {path}"


def _list_directory(path: str) -> str:
    entries = []
    for item in sorted(os.listdir(path)):
        full = os.path.join(path, item)
        t = "📁" if os.path.isdir(full) else "📄"
        size = os.path.getsize(full) if os.path.isfile(full) else ""
        entries.append(f"{t} {item}" + (f"  ({size} bytes)" if size else ""))
    return "\n".join(entries) or "(空目录)"


def _http_request(args: dict) -> str:
    import httpx
    method = args["method"]
    url = args["url"]
    headers = args.get("headers", {})
    body = args.get("body")
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        resp = client.request(method, url, headers=headers, content=body)
        result = f"[{resp.status_code}]\n"
        content = resp.text
        if len(content) > 20000:
            content = content[:20000] + "\n...(已截断)"
        result += content
        return result


def _run_python(code: str) -> str:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write(code)
        tmp_path = f.name
    try:
        result = subprocess.run(
            ["python3", tmp_path], capture_output=True, text=True,
            timeout=30, encoding="utf-8", errors="replace"
        )
        output = result.stdout
        if result.stderr:
            output += "\n[STDERR]\n" + result.stderr
        return output.strip() or "(无输出)"
    finally:
        os.unlink(tmp_path)


SKILLS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills")


def _create_skill(args: dict) -> str:
    """创建 Skill 文件并验证"""
    name = args["name"]
    description = args["description"]
    params_schema = args["parameters_schema"]
    if not params_schema or not isinstance(params_schema, dict) or params_schema.get("type") != "object":
        params_schema = {"type": "object", "properties": {}}
    code = args["code"]
    dependencies = args.get("dependencies", "")

    # 安装依赖
    if dependencies:
        deps = [d.strip() for d in dependencies.split(",") if d.strip()]
        for dep in deps:
            result = subprocess.run(
                [PIP_BIN, "install", dep], capture_output=True, text=True,
                timeout=60, encoding="utf-8", errors="replace"
            )
            if result.returncode != 0:
                return json.dumps({
                    "error": f"安装依赖 {dep} 失败: {result.stderr}"
                }, ensure_ascii=False)

    # 生成 skill 文件内容
    tool_def = {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": params_schema,
        },
    }
    file_content = f'"""自动生成的 Skill: {description}"""\n'
    file_content += f"import json\n\n"
    file_content += f"TOOL_DEFINITION = {json.dumps(tool_def, indent=4, ensure_ascii=False)}\n\n"
    file_content += code + "\n"

    # 写入文件
    os.makedirs(SKILLS_DIR, exist_ok=True)
    skill_path = os.path.join(SKILLS_DIR, f"{name}.py")
    with open(skill_path, "w", encoding="utf-8") as f:
        f.write(file_content)

    # 验证：尝试加载
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(name, skill_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if not hasattr(mod, "run"):
            os.unlink(skill_path)
            return json.dumps({"error": "Skill 代码中缺少 run() 函数"}, ensure_ascii=False)
        if not hasattr(mod, "TOOL_DEFINITION"):
            os.unlink(skill_path)
            return json.dumps({"error": "Skill 缺少 TOOL_DEFINITION"}, ensure_ascii=False)
    except Exception as e:
        os.unlink(skill_path)
        return json.dumps({"error": f"Skill 加载验证失败: {str(e)}"}, ensure_ascii=False)

    # 清除 skill_loader 缓存，让下次调用时重新加载
    from core.skill_loader import reload_skills
    reload_skills()

    return json.dumps({
        "status": "success",
        "message": f"Skill '{name}' 已创建并注册，可以立即使用",
        "path": skill_path,
    }, ensure_ascii=False)


def _list_skills() -> str:
    from core.skill_loader import load_skills
    skills = load_skills()
    result = []
    for name, mod in skills.items():
        desc = ""
        if hasattr(mod, "TOOL_DEFINITION"):
            desc = mod.TOOL_DEFINITION.get("function", {}).get("description", "")
        result.append({"name": name, "description": desc})
    return json.dumps(result, ensure_ascii=False) if result else "暂无自定义 Skill"
