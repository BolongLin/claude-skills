#!/usr/bin/env bash
# cf-expose.sh <本地端口> [存活分钟]
# 把本机某个 TCP 端口经 cloudflared quick tunnel 暴露到公网,得到一个临时 HTTPS URL。
#   <本地端口>     必填。该端口上应已有服务在听(viser/jupyter/gradio/vllm/...)
#   [存活分钟]     选填。给则到点自动停(用 timeout);不给则长期运行直到 kill。
# 退出码:0 成功并打印 URL;非 0 失败。
#
# 详见同目录 SKILL.md。安全策略(鉴权/IP白名单/定时)见 SKILL.md §3 §4。
set -euo pipefail

CF=/usr/local/bin/cloudflared
PORT="${1:?用法: cf-expose.sh <本地端口> [存活分钟]}"
MINS="${2:-}"

# 1. cloudflared 在不在
if [ ! -x "$CF" ]; then
  echo "✗ $CF 不存在。先装:" >&2
  echo "  curl -sL https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o $CF && chmod +x $CF" >&2
  exit 1
fi

# 2. 本地端口有没有服务在听(否则隧道起来也 502)
if ! ss -ltn 2>/dev/null | grep -q ":${PORT} " \
   && ! curl -sS -o /dev/null --max-time 3 "http://localhost:${PORT}/" 2>/dev/null; then
  echo "⚠ 警告:本地 ${PORT} 似乎没服务在听,隧道起来也会 502。先确认服务已起。" >&2
fi

# 3. 已有隧道指向同一端口就别重复起
if pgrep -af "cloudflared tunnel --url http://localhost:${PORT}" >/dev/null 2>&1; then
  echo "⚠ 已有 cloudflared 在转发 localhost:${PORT},先 kill 旧的再起,或复用它。" >&2
  pgrep -af "cloudflared tunnel --url http://localhost:${PORT}" >&2 || true
  exit 2
fi

LOG="/tmp/cloudflared-${PORT}.log"
: > "$LOG"

# 4. 启动(可选 timeout 包一层做自动停)
if [ -n "$MINS" ]; then
  nohup timeout "${MINS}m" "$CF" tunnel --url "http://localhost:${PORT}" --no-autoupdate >> "$LOG" 2>&1 &
else
  nohup "$CF" tunnel --url "http://localhost:${PORT}" --no-autoupdate >> "$LOG" 2>&1 &
fi
PID=$!
disown 2>/dev/null || true

# 5. 等公网 URL(最多 30s)
URL=""
for _ in $(seq 1 30); do
  URL="$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG" 2>/dev/null | head -1 || true)"
  [ -n "$URL" ] && break
  sleep 1
done

if [ -z "$URL" ]; then
  echo "✗ 30s 内没拿到公网 URL。日志 $LOG 末尾:" >&2
  tail -15 "$LOG" >&2 || true
  echo "  (若是 quick tunnel 限流/冷启动,稍等重跑;或检查出网)" >&2
  exit 1
fi

echo "✓ 公网 URL : $URL"
echo "  本地端口 : ${PORT}"
echo "  PID      : $PID   (日志 $LOG)"
if [ -n "$MINS" ]; then
  echo "  自动停   : ${MINS} 分钟后(timeout 到点 SIGTERM)"
fi
echo "  停止     : kill $PID   (本地服务不受影响)"
echo "  ⚠ 无鉴权:URL 即钥匙,勿公开传播。需鉴权见 SKILL.md §4。"
