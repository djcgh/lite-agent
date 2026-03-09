"""飞书机器人 Webhook 对接"""
import json, hashlib, logging, httpx
from core.config import load_config

logger = logging.getLogger("feishu")

def get_feishu_config():
    return load_config().get("feishu", {})

def is_enabled():
    cfg = get_feishu_config()
    return cfg.get("enabled", False) and cfg.get("app_id")

def verify_request(body: dict) -> dict | None:
    """验证飞书请求，处理 URL 验证挑战"""
    if "challenge" in body:
        return {"challenge": body["challenge"]}
    return None

def get_tenant_token() -> str:
    """获取飞书 tenant_access_token"""
    cfg = get_feishu_config()
    resp = httpx.post("https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        json={"app_id": cfg["app_id"], "app_secret": cfg["app_secret"]})
    return resp.json().get("tenant_access_token", "")

def extract_message(body: dict) -> tuple[str, str] | None:
    """从飞书事件中提取消息内容和 message_id，返回 (text, message_id)"""
    try:
        event = body.get("event", {})
        msg = event.get("message", {})
        msg_type = msg.get("message_type", "")
        msg_id = msg.get("message_id", "")
        if msg_type != "text":
            return None
        content = json.loads(msg.get("content", "{}"))
        text = content.get("text", "").strip()
        # 去掉 @机器人 的部分
        if text.startswith("@"):
            parts = text.split(" ", 1)
            text = parts[1] if len(parts) > 1 else ""
        return (text, msg_id) if text else None
    except Exception as e:
        logger.error(f"解析飞书消息失败: {e}")
        return None

def reply_message(message_id: str, text: str):
    """回复飞书消息"""
    token = get_tenant_token()
    url = f"https://open.feishu.cn/open-apis/im/v1/messages/{message_id}/reply"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    body = {"content": json.dumps({"text": text}), "msg_type": "text"}
    try:
        resp = httpx.post(url, headers=headers, json=body, timeout=10)
        if resp.status_code != 200:
            logger.error(f"飞书回复失败: {resp.text[:200]}")
    except Exception as e:
        logger.error(f"飞书回复异常: {e}")

def send_message(chat_id: str, text: str):
    """主动发送消息到群/用户"""
    token = get_tenant_token()
    url = "https://open.feishu.cn/open-apis/im/v1/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    body = {
        "receive_id": chat_id,
        "content": json.dumps({"text": text}),
        "msg_type": "text",
    }
    params = {"receive_id_type": "chat_id"}
    try:
        resp = httpx.post(url, headers=headers, json=body, params=params, timeout=10)
        if resp.status_code != 200:
            logger.error(f"飞书发送失败: {resp.text[:200]}")
    except Exception as e:
        logger.error(f"飞书发送异常: {e}")
