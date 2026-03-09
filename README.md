# ✦ Lite Agent

轻量级本地 AI Agent。零依赖部署，极低 Token 消耗，自我进化。

## 特点

- **极简部署** — 纯 Python，无 Docker，一键启动
- **Token 省** — 精简历史管理，只保留 user/assistant 纯文本，tool 消息不进上下文
- **自我进化** — Agent 遇到做不到的事会自己写工具（Skills），下次直接用
- **模型通吃** — 支持任何 OpenAI 兼容 API：DeepSeek / Qwen / Ollama / LM Studio / vLLM
- **环境感知** — 启动时自动探测系统环境（OS、Python、Node、Git 等），注入提示词
- **MCP 支持** — 通过 MCP 协议扩展工具能力
- **飞书对接** — 配置后可通过飞书机器人与 Agent 对话
- **零配置存储** — SQLite 本地文件存储，无需数据库，开箱即用

## 快速开始

```bash
# 1. 安装依赖
pip3 install -r requirements.txt

# 2. 配置模型（编辑 config.yaml，填入你的 API Key）
vim config.yaml

# 3. 启动
python3 main.py

# 4. 访问 http://127.0.0.1:19820
```

### Docker 部署

```bash
# 方式一：docker-compose（推荐）
docker-compose up -d

# 方式二：手动 build
docker build -t lite-agent .
docker run -d --name lite-agent \
  -p 19820:19820 \
  -v $(pwd)/config.yaml:/app/config.yaml \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/skills:/app/skills \
  lite-agent
```

数据（SQLite）、配置、自定义工具都通过 volume 挂载，容器重建不丢数据。

### macOS 后台服务（可选）

```bash
# 安装为系统服务（开机自启 + 崩溃自动重启）
./agent-ctl.sh install

# 创建全局命令
sudo ln -sf $(pwd)/agent-ctl.sh /usr/local/bin/lite-agent

# 之后可以用
lite-agent start / stop / restart / status / logs
```

## 模型配置

编辑 `config.yaml`，支持多个模型配置自由切换：

```yaml
llm:
  provider: deepseek  # 当前使用的配置名

  deepseek:
    api_key: "sk-xxx"
    base_url: "https://api.deepseek.com"
    model: "deepseek-chat"

  qwen:
    api_key: "sk-xxx"
    base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"
    model: "qwen3-plus"

  ollama:
    api_key: "ollama"
    base_url: "http://localhost:11434/v1"
    model: "qwen2.5:7b"
```

前端顶栏也可以快速切换模型。

## 飞书对接

1. 在[飞书开放平台](https://open.feishu.cn)创建应用，添加机器人能力
2. 配置事件订阅 URL：`http://你的IP:19820/api/webhook/feishu`
3. 编辑 `config.yaml`：

```yaml
feishu:
  enabled: true
  app_id: "cli_xxx"
  app_secret: "xxx"
```

4. 在飞书群里 @机器人 即可对话

## 内置工具

| 工具 | 说明 |
|------|------|
| run_command | 执行系统命令 |
| read_file / write_file / delete_file | 文件操作 |
| list_directory | 浏览目录 |
| http_request | HTTP 请求 |
| run_python | 执行 Python 代码 |
| create_skill | 创建新工具（自我进化） |
| list_skills | 查看已有工具 |

## 架构

```
lite-agent/
├── main.py              # 入口
├── config.yaml          # 配置
├── core/
│   ├── agent.py         # Agent 核心循环
│   ├── llm.py           # LLM 统一接口
│   ├── router.py        # API 路由
│   ├── builtin_tools.py # 内置工具
│   ├── skill_loader.py  # Skills 热加载
│   ├── mcp_client.py    # MCP 协议客户端
│   ├── env_detect.py    # 环境探测
│   ├── feishu.py        # 飞书对接
│   └── db.py            # SQLite 本地存储
├── skills/              # 自定义工具（Agent 会自动创建）
├── web/                 # 前端
└── agent-ctl.sh         # macOS 服务管理
```

## License

MIT
