"""Lite Agent - 轻量级本地 AI Agent"""
import os
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from core.router import router as api_router

app = FastAPI(title="Lite Agent", version="0.2.0")

@app.on_event("startup")
async def startup():
    from core.db import init_db
    try:
        init_db()
    except Exception as e:
        print(f"[提示] 数据库初始化跳过: {e}")

app.include_router(api_router, prefix="/api")

web_dir = os.path.join(os.path.dirname(__file__), "web")
app.mount("/static", StaticFiles(directory=web_dir), name="static")

@app.get("/")
async def index():
    return FileResponse(os.path.join(web_dir, "index.html"))

if __name__ == "__main__":
    from core.config import load_config
    cfg = load_config().get("server", {})
    host = os.environ.get("HOST", cfg.get("host", "127.0.0.1"))
    port = int(os.environ.get("PORT", cfg.get("port", 19820)))
    uvicorn.run(app, host=host, port=port)
