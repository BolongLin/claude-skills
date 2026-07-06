---
name: cloudflare-public-access
description: Expose any local TCP service (HTTP/WebSocket port) on this Aliyun server to the public internet via a Cloudflare Tunnel (cloudflared) — without opening security-group ports. Use when the user asks to publicly share / expose / publish / 外网访问 / 公网访问 / 穿透 a local port or web service (viser viewer, Jupyter, Gradio, Streamlit, vLLM endpoint, tensorboard, etc.) so it's reachable from any device/browser, or wants time-limited or auth-protected public access, a stable URL, or an alternative to opening the Aliyun security group. Covers quick-tunnel (ephemeral URL, no account), named-tunnel (stable URL, needs account), security policies (shared-secret URL, Cloudflare Access login, IP allowlist, app-level auth proxy, SSH-tunnel fallback), and auto-stop timers.
---

# Cloudflare 公网访问(本机任意本地端口暴露到公网)

本机是阿里云 `47.101.174.157`,SSH 端口 `31406`(非标,**刻意收紧公网入口**)。阿里云安全组默认不放行业务端口(如 8080),系统也无 firewalld/ufw。**用 cloudflared 隧道把本地端口暴露到公网,全程无需改安全组、无需开入站端口。**

`cloudflared` 已装在 `/usr/local/bin/cloudflared`(v2026.6.1)。

**原理**:`cloudflared` 进程向 Cloudflare 建立**出站**长连接(quic);公网用户访问 `https://<随机>.trycloudflare.com` → Cloudflare 边缘节点 → 出站连接 → 本机 `localhost:<PORT>`。纯出站,不开任何入站端口,所以与"收紧入口"的策略一致。

## 0. 核心权衡(先读)

| | quick tunnel(默认) | named tunnel |
|---|---|---|
| 账号 | 不需要 | 需要 Cloudflare 账号 + 域名 |
| URL | 临时随机,重启即变 | 固定子域名 |
| 鉴权 | 无(URL 即钥匙) | 可叠加 Cloudflare Access |
| 适用 | 临时演示 / 自己跨设备看 | 长期 / 团队 / 敏感 |

默认 quick tunnel = **临时随机 URL + 无鉴权**。URL 本身就是钥匙,不公开传播即安全。**别为了图方便去开阿里云安全组 8080** —— 那是把无鉴权服务固定挂在公网 IP 上,比临时隧道危险得多。

## 1. 最快:暴露一个本地端口(临时 URL,无需账号)

用本 skill 自带脚本(支持指定端口 + 可选存活时长自动停):

```bash
bash ~/.claude/skills/cloudflare-public-access/cf-expose.sh <本地端口> [存活分钟]
# 例 1:暴露 8080,长期(直到 kill)
bash ~/.claude/skills/cloudflare-public-access/cf-expose.sh 8080
# 例 2:暴露 6006(tensorboard),2 小时后自动停
bash ~/.claude/skills/cloudflare-public-access/cf-expose.sh 6006 120
```

脚本会启动 cloudflared、等公网 URL 出现,然后打印:**公网 HTTPS URL + cloudflared PID + 日志路径**(给分钟数则用 `timeout` 到点自动停)。给访问者的就是那个 `https://*.trycloudflare.com` URL。

等价手动命令(脚本本质上就是这个):
```bash
nohup cloudflared tunnel --url http://localhost:<PORT> --no-autoupdate \
  > /tmp/cloudflared-<PORT>.log 2>&1 &
sleep 10
grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' /tmp/cloudflared-<PORT>.log | head -1
```

## 2. 验证 + 停止

```bash
# 验证(返回 200 即通;WebSocket 服务也原生支持)
curl -sS -o /dev/null -w "%{http_code}\n" --max-time 20 https://<url>/

# 停止(按 PID;cf-expose.sh 会打印 PID,或自行 pgrep)
pgrep -af 'cloudflared tunnel --url http://localhost:<PORT>'
kill <PID>
```
停 cloudflared 后,本地服务仍在跑(只是公网入口断了)。**重启 cloudflared 会得到新的随机 URL。**

## 3. 启用时间 / 自动停(满足"指定启用时间")

- **运行 N 分钟后自动停(最常用)**:`cf-expose.sh <PORT> <分钟>`(内部 `timeout`),或手动:
  ```bash
  nohup timeout 120m cloudflared tunnel --url http://localhost:8080 --no-autoupdate \
    > /tmp/cf.log 2>&1 &
  ```
- **定时窗口开/关**(如每天 9–18 点才开),用 cron:
  ```cron
  0  9 * * * root nohup cloudflared tunnel --url http://localhost:8080 --no-autoupdate > /tmp/cf.log 2>&1 &
  0 18 * * * root pkill -f 'cloudflared tunnel --url http://localhost:8080'
  ```
- **即用即停**:`kill <PID>`。

## 4. 安全策略(从弱到强,按需选)

| 策略 | 鉴权 | 成本 | 适用 |
|---|---|---|---|
| **A** 默认临时 URL 当密钥 | 无(URL 即钥匙) | 0 | 临时演示 |
| **B** + 自动停计时 | 无 | 0 | 限定窗口演示 |
| **C** Cloudflare Access(邮箱/OAuth 登录) | 强 | 注册 CF 账号 + 域名 | 长期 / 团队 |
| **D** IP 白名单(Cloudflare WAF) | 按 IP | CF 账号 | 只放行指定 IP/段 |
| **E** 应用前加鉴权代理(caddy/oauth2-proxy) | 强 | 跑个容器 | 服务本身无鉴权(viser 等) |
| **F** SSH 端口转发(不开公网) | SSH 凭证 | 0 | 只自己、最安全 |

**C. Cloudflare Access(长期推荐)**:`cloudflared login` 浏览器授权 → `cloudflared tunnel create <名字>` 得到 UUID + 凭证 json → 配置隧道指向 `localhost:<PORT>`,并把子域名(如 `app.yourdomain.com`)DNS CNAME 到 `<UUID>.cfargotunnel.com` → 在 Cloudflare Zero Trust → Access 给该域名加策略(邮箱白名单 / Google / GitHub 登录 / IP 段)。效果:访问 `app.yourdomain.com` 先跳 CF 登录页,通过后才进服务。URL 固定 + 有鉴权。

**D. IP 白名单**:CF 账号下,域名加 WAF 规则 `(ip.src in {1.2.3.0/24})` 放行,其余 block。

**E. 应用级鉴权代理**(服务无鉴权又不想注册 CF):在 cloudflared 和服务之间塞一层 caddy/nginx 带 Basic Auth 或 oauth2-proxy:
```
公网 → cloudflared → caddy(:9000, Basic Auth) → localhost:8080(目标服务)
```
caddy 配置(Caddyfile):
```
:9000 {
  basicauth /* { admin <bcrypt-hash> }
  reverse_proxy localhost:8080
}
```
然后 `cloudflared tunnel --url http://localhost:9000`。

**F. SSH 端口转发(最安全,不开公网)**:
```bash
# 在访问端机器上跑(本机 SSH 端口 31406)
ssh -L 8080:localhost:8080 -p 31406 root@47.101.174.157
# 然后访问端本地浏览器开 http://localhost:8080
```
零公网暴露。代价:每个访问设备都要能 SSH 并各起一条隧道,不能分享 URL。适合只自己访问。

## 5. 常见坑

- **URL 重启即变**:quick tunnel 每次启动给新随机域名。要固定 → named tunnel(§4C)。
- **应用硬编码 localhost**(空白页经典坑):少数应用把 `ws://localhost:PORT` 写死,公网访问时浏览器去连访问者本机的 localhost → 连不上 → 空白。多数现代前端会从 `window.location` 自动推导 ws/wss 地址。**排查:浏览器 F12 控制台看 ws 连接目标**。本仓库的 viser fork 客户端会自动推导,但若个别情况下仍空白,可用 URL 查询参数覆盖:`https://<url>/?websocket=wss://<url>/`。
- **不要擅自换展示内容**:排查"空白页"时若临时把后端模型/服务换成轻量版,**务必先告知用户并事后还原** —— 否则用户会看到"内容不对"。隔离测试优先用不影响产出的手段(换端口/换隧道,而不是换主服务)。
- **WebSocket**:cloudflared 原生支持 ws/wss(viser 实时画面、Jupyter kernel 都正常)。
- **重服务首屏慢**:服务端渲染的服务(如 8.5M 高斯的 viser viewer)首帧要等模型加载 + 首渲染,可能 1–3 分钟才出画面,**不是隧道问题**。先 `curl` 确认 HTTP 200 + ws 握手通,再耐心等首帧。
- **隧道冷启动**:刚创建的 quick tunnel 官方提示"may take some time to be reachable",前 1–2 分钟可能不稳。创建后等 ~15s 再发 URL 给人。
- **免费层无 SLA**:偶尔断,重启 cloudflared 即可(会给新 URL)。

## 6. 查看本机在跑的隧道

```bash
pgrep -af cloudflared           # 列出当前 cloudflared 进程及其转发的端口
```

(本 skill 安装到你机器后,以你机器上 `cloudflared` 的实际路径与在跑状态为准。)

## 附录:依赖与安装

若 `/usr/local/bin/cloudflared` 不见了,一条命令装回(linux amd64):
```bash
curl -sL https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 \
  -o /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared
cloudflared --version
```
辅助脚本 `cf-expose.sh` 与本文件同目录,源码自带安装提示。
