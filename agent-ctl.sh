#!/bin/bash
# Lite Agent - 服务管理脚本

SCRIPT_PATH="$0"
while [ -L "$SCRIPT_PATH" ]; do
  SCRIPT_DIR="$(dirname "$SCRIPT_PATH")"
  SCRIPT_PATH="$(readlink "$SCRIPT_PATH")"
  [[ "$SCRIPT_PATH" != /* ]] && SCRIPT_PATH="$SCRIPT_DIR/$SCRIPT_PATH"
done
PROJECT_DIR="$(dirname "$SCRIPT_PATH")"

PLIST_NAME="com.lite-agent"
PLIST_SRC="$PROJECT_DIR/com.lite-agent.plist"
PLIST_DST="$HOME/Library/LaunchAgents/$PLIST_NAME.plist"
LOG_DIR="$PROJECT_DIR/logs"
PORT=19820

mkdir -p "$LOG_DIR"

show_help() {
  echo ""
  echo "  ✦ Lite Agent"
  echo "  ─────────────────────────────"
  echo ""
  echo "  用法: lite-agent <命令>"
  echo ""
  echo "  命令:"
  echo "    install     安装为系统服务（开机自启）"
  echo "    uninstall   卸载系统服务"
  echo "    start       启动服务"
  echo "    stop        停止服务"
  echo "    restart     重启服务"
  echo "    status      查看运行状态"
  echo "    logs        查看最近日志"
  echo "    help        显示此帮助"
  echo ""
  echo "  访问地址: http://127.0.0.1:$PORT"
  echo ""
}

case "$1" in
  install)
    # 生成 plist（自动适配当前路径）
    PYTHON_BIN=$(which python3 || which python)
    cat > "$PLIST_SRC" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>com.lite-agent</string>
    <key>ProgramArguments</key><array>
        <string>$PYTHON_BIN</string>
        <string>$PROJECT_DIR/main.py</string>
    </array>
    <key>WorkingDirectory</key><string>$PROJECT_DIR</string>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><true/>
    <key>StandardOutPath</key><string>$LOG_DIR/agent.log</string>
    <key>StandardErrorPath</key><string>$LOG_DIR/agent.err</string>
    <key>EnvironmentVariables</key><dict>
        <key>PATH</key><string>/usr/local/bin:/usr/bin:/bin:/sbin:/usr/sbin:/opt/homebrew/bin</string>
    </dict>
</dict>
</plist>
EOF
    cp "$PLIST_SRC" "$PLIST_DST"
    launchctl load "$PLIST_DST"
    echo "✅ 已安装并启动 Lite Agent"
    echo "   访问 http://127.0.0.1:$PORT"
    ;;
  uninstall)
    launchctl unload "$PLIST_DST" 2>/dev/null
    rm -f "$PLIST_DST"
    echo "✅ 已卸载"
    ;;
  start) launchctl start "$PLIST_NAME"; echo "✅ 已启动" ;;
  stop) launchctl stop "$PLIST_NAME"; echo "✅ 已停止" ;;
  restart) launchctl stop "$PLIST_NAME"; sleep 1; launchctl start "$PLIST_NAME"; echo "✅ 已重启" ;;
  status)
    if launchctl list | grep -q "$PLIST_NAME"; then
      PID=$(launchctl list | grep "$PLIST_NAME" | awk '{print $1}')
      echo "🟢 运行中 (PID: $PID)  http://127.0.0.1:$PORT"
    else echo "🔴 未运行"; fi
    ;;
  logs)
    echo "=== 最近日志 ===" && tail -50 "$LOG_DIR/agent.log" 2>/dev/null
    echo "" && echo "=== 最近错误 ===" && tail -20 "$LOG_DIR/agent.err" 2>/dev/null
    ;;
  --help|-h|help|"") show_help ;;
  *) echo "未知命令: $1"; show_help ;;
esac
