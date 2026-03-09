"""配置管理"""
import os
import yaml

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")

def load_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def save_config(config: dict):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.dump(config, f, allow_unicode=True, default_flow_style=False, sort_keys=False)

def get_llm_config() -> dict:
    """获取当前 LLM 配置，支持任意 provider 名"""
    cfg = load_config()
    llm = cfg.get("llm", {})
    provider = llm.get("provider", "default")
    provider_cfg = llm.get(provider, {})
    if not provider_cfg.get("api_key"):
        raise ValueError(f"LLM provider '{provider}' 未配置 api_key，请编辑 config.yaml")
    return provider_cfg
