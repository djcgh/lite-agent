"""示例 Skill - 获取当前时间"""
from datetime import datetime

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "get_time",
        "description": "获取当前系统时间",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
}


def run(**kwargs) -> dict:
    now = datetime.now()
    return {
        "time": now.strftime("%Y-%m-%d %H:%M:%S"),
        "weekday": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now.weekday()],
    }
