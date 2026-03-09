"""启动时自动探测系统环境，生成环境信息注入 system prompt"""
import subprocess, platform, os, shutil

def _run(cmd):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=5)
        return r.stdout.strip()
    except Exception:
        return ""

def detect_env() -> str:
    info = []
    info.append(f"操作系统: {platform.system()} {platform.release()} ({platform.machine()})")
    mac_ver = platform.mac_ver()[0]
    if mac_ver: info.append(f"macOS 版本: {mac_ver}")
    info.append(f"用户名: {os.getenv('USER', os.getenv('USERNAME', 'unknown'))}")
    hostname = _run("hostname")
    if hostname: info.append(f"主机名: {hostname}")
    info.append(f"Shell: {os.getenv('SHELL', os.getenv('COMSPEC', '/bin/bash'))}")
    py = shutil.which("python3") or shutil.which("python") or ""
    if py: info.append(f"Python: {py} ({_run(f'{py} --version')})")
    pip = shutil.which("pip3") or shutil.which("pip") or ""
    if pip: info.append(f"pip: {pip}")
    node = shutil.which("node")
    if node: info.append(f"Node.js: {node} ({_run('node --version')})")
    brew = shutil.which("brew")
    if brew: info.append(f"Homebrew: {brew}")
    docker = shutil.which("docker")
    if docker: info.append(f"Docker: 已安装")
    git = shutil.which("git")
    if git: info.append(f"Git: {_run('git --version')}")
    info.append(f"PATH: {os.getenv('PATH', '')}")
    info.append(f"工作目录: {os.getcwd()}")
    if platform.system() == "Darwin":
        mem = _run("sysctl -n hw.memsize")
        if mem:
            try: info.append(f"内存: {int(mem)//(1024**3)}GB")
            except: pass
    return "\n".join(info)
