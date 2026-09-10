# Capacitor Android WebView Origin 与 Hermes Gateway WebSocket 调研

调研日期：2026-09-10

范围：GitHub PR #49834 及其评论、提交和关联移动端讨论；Hermes 当前
WebSocket Host/Origin guard；Capacitor 官方文档、Android 源码和官方 issue/PR。

## 核心结论

1. **PR #49834 没有直接讨论 `Origin: http://localhost` 被 Hermes gateway
   Host/Origin guard 拒绝的问题。** PR 正文和全部 issue/review 评论中没有
   `Origin`、`Host`、`androidScheme` 或 `localhost` 这一故障链的讨论。PR 的
   移动端 WebSocket 相关内容主要是 Wi-Fi 省电导致的连接掉线、token/OAuth
   认证和 ws-ticket 生命周期。
2. **该故障机制在当前 Hermes 代码中成立。** Android Capacitor WebView
   以 `androidScheme: 'http'` 加默认 hostname `localhost` 加载应用时，浏览器
   WebSocket 握手可带 `Origin: http://localhost`。Hermes 的 WS guard 对
   HTTP(S) Origin 做同 Host 校验；在远程 gateway 的非 loopback bind（例如
   LAN/Tailscale 地址）上，`localhost` 与 gateway Host 不相同，因此会以
   `origin_mismatch` 拒绝。
3. **`CapacitorHttp` 不能解决 WebSocket Origin guard。** 官方定义是替换
   `fetch`/`XMLHttpRequest`，或提供 native HTTP helper；源码中没有 WebSocket
   API，也没有把浏览器 WebSocket 升级改成 native HTTP 请求的机制。PR #49834
   的“CapacitorHttp carries gateway REST/WS auth”应理解为 REST 走
   `CapacitorHttp`、WebSocket 仍由浏览器 `WebSocket` 发起，而不是
   `CapacitorHttp` 代理 WebSocket 握手。
4. **没有找到已合并的、专门修复 Capacitor Android `http://localhost`
   Origin 与远程 Hermes gateway 不匹配的现成修复。** Hermes 已合并的 PR
   #31685 是通用 Host/Origin DNS-rebinding 防护，反而确立了该校验边界；针对
     反向代理/隧道的精确 host allowlist 方案 #75053 仍开放。#75019 的环境变量
     方案已关闭，#50886 的 Origin allowlist 方案也仍开放。
5. **Capacitor 官方建议 Android 使用 `http`/`https`，不建议 custom scheme。**
   Capacitor 官方文档明确警告 Android WebView 117 对非 `http`/`https` scheme
   的 URL path 行为有兼容性问题；这与本问题不同：本仓库使用 `http`，所以
   `androidScheme` 本身不是 Origin mismatch 的修复点。若切到 `https`，只会
   把本地页面 Origin 变成 `https://localhost`，仍然不是远程 gateway Host，
   不能单独绕过 Hermes 的 Host/Origin guard。

## PR #49834：评论与提交证据

目标 PR：
[`NousResearch/hermes-agent#49834`](https://github.com/NousResearch/hermes-agent/pull/49834)

### PR 正文

PR 标题为 `feat(mobile): Hermes Agent Android app — Capacitor thin client
(concept / draft)`，状态为 **open**，不是 merge-ready feature。正文描述：

- Capacitor Android shell 复用 desktop renderer，连接远程 Hermes gateway。
- REST/WS auth 由 bridge 处理，并写道“`CapacitorHttp` carries the gateway
  REST/WS auth (bypasses the localhost-only CORS)” 。
- 已验证 basic auth -> cookies -> WS ticket -> live chat。
- 已知传输是 cleartext `http://`/`ws://`，面向 LAN/Tailscale。

正文没有记录 WebView 发送的 Origin，也没有记录 gateway 因 Host/Origin
guard 返回 4403、`origin_mismatch` 或 HTTP 403。

来源：
[`PR #49834` 正文](https://github.com/NousResearch/hermes-agent/pull/49834)

### 全部 issue/review 评论

使用 `gh pr view 49834 --repo NousResearch/hermes-agent` 及 GitHub REST
接口读取了 issue comments、review comments 和 reviews。结果如下：

- `phantomic12`：支持合并。
- `Pebrd`：支持 thin-client 方向，提及 #11911、#50745、#35966、#40327，
  没有 Origin/Host guard 讨论。
- `teknium1` review：指出 token-mode 空 token、OAuth-only password login、
  `WAKE_LOCK` 和 profile routing 四个正确性问题；没有 Origin/Host 问题。
- PR 作者后续评论：说明已通过 commit `15112dcea6c1a6b57ea0a507616e4ab7129fc6cb`
  修复 token/OAuth/profile，并通过 commit
  `f228c420f18e08fbab431d05d8cb7c470cc3f1ec` 增加 29 个 bridge 测试；没有
  Origin/Host 修复。
- `alt-glitch`：指出该大 PR 与 #64962、#52673 的移动端路线存在竞争，要求
  maintainer 决定平台和实现方向；没有 Origin/Host 讨论。

来源：
[`PR #49834 issue comments`](https://github.com/NousResearch/hermes-agent/issues?q=repo%3ANousResearch%2Fhermes-agent%20is%3Aissue%20in%3Acomments%20%2349834)
、
[`PR #49834 review comments`](https://github.com/NousResearch/hermes-agent/pull/49834/files)

### 与 WebSocket 稳定性有关、但不是 Origin 修复的提交

PR 内有两类容易混淆的 WS 相关变更：

- `ff4e8ab4b8fad4f074160e33613a3da4367d9ead`：增加 Android Wi-Fi lock，解决
  Wi-Fi power-save 导致的高延迟和连接中途掉线。
- `7f6c3ae9d84044f02034c345cda934613382b11d`：补 `WAKE_LOCK` manifest permission，
  让上述 Wi-Fi lock 实际生效。

这两次提交处理的是无线电休眠/权限，不改变 WebSocket 握手中的 Host 或
Origin，也不改变 Hermes gateway 的 guard。

来源：
[`ff4e8ab4`](https://github.com/NousResearch/hermes-agent/commit/ff4e8ab4b8fad4f074160e33613a3da4367d9ead)
、
[`7f6c3ae9`](https://github.com/NousResearch/hermes-agent/commit/7f6c3ae9d84044f02034c345cda934613382b11d)

认证 bridge 的提交也没有改变 Origin：

- [`15112dce`](https://github.com/NousResearch/hermes-agent/commit/15112dcea6c1a6b57ea0a507616e4ab7129fc6cb)：token header、WS `?token=`、OAuth-only
  限制、profile query。
- [`f228c420`](https://github.com/NousResearch/hermes-agent/commit/f228c420f18e08fbab431d05d8cb7c470cc3f1ec)：token/password/oauth/ws-ticket/profile
  bridge tests。

## Hermes 当前 Host/Origin guard

当前实现位于 `hermes_cli/web_server.py`：

- `_ws_host_origin_reason()` 先检查 WebSocket `Host`，然后读取 `Origin`。
- 没有 Origin 时允许继续。
- `file://`、`null`、`app://` 等非 HTTP(S) Origin 被视为非浏览器 DNS
  rebinding 来源，交给 credential check 作为实际认证边界。
- HTTP(S) Origin 必须有 authority，并把其 `netloc` 传给
  `_is_accepted_host()`；不匹配时返回
  `origin_mismatch origin=<origin> bound=<bound_host>`。

来源：
[`web_server.py#L14608-L14639`](https://github.com/NousResearch/hermes-agent/blob/main/hermes_cli/web_server.py#L14608-L14639)
、
[`web_server.py#L14642-L14651`](https://github.com/NousResearch/hermes-agent/blob/main/hermes_cli/web_server.py#L14642-L14651)

loopback 分支的 `_is_accepted_host()` 只接受 loopback alias；测试明确覆盖了
`localhost`、`127.0.0.1` 和 `::1`，并确认跨站 HTTP Origin 会被拒绝。对显式
非 loopback bind，未配置额外信任 host 时，同样要求 Host/Origin 与绑定地址
匹配。

来源：
[`web_server.py#L524-L548`](https://github.com/NousResearch/hermes-agent/blob/main/hermes_cli/web_server.py#L524-L548)
、
[`test_web_server_host_header.py#L151-L217`](https://github.com/NousResearch/hermes-agent/blob/main/tests/hermes_cli/test_web_server_host_header.py#L151-L217)
、
[`test_dashboard_auth_ws_auth.py#L453-L545`](https://github.com/NousResearch/hermes-agent/blob/main/tests/hermes_cli/test_dashboard_auth_ws_auth.py#L453-L545)

实际的 `/api/pty` 路由在认证后调用该 guard；拒绝使用 4403 和
`origin_mismatch` 日志。`/api/ws`、`/api/pub`、`/api/events` 复用同一类
Host/Origin 检查路径。

来源：
[`web_server.py#L15659-L15696`](https://github.com/NousResearch/hermes-agent/blob/main/hermes_cli/web_server.py#L15659-L15696)

### 与 Capacitor 场景的对应关系

本仓库移动端配置为：

```ts
server: {
  androidScheme: 'http',
  iosScheme: 'http',
  cleartext: true,
}
```

配置注释明确说明：WebView 自身页面是 `http://localhost`，远程聊天连接是
`ws://`，使用 `http` 是为了避免 `https` 页面发起 cleartext WebSocket 时的
mixed-content 限制。

来源：
[`apps/mobile/capacitor.config.ts#L36-L51`](https://github.com/NousResearch/hermes-agent/blob/main/apps/mobile/capacitor.config.ts#L36-L51)

因此，当远程 gateway 绑定为 `100.x.y.z`、LAN IP 或其他非 loopback host 时，
握手可能呈现如下不匹配：

```text
Host: 100.x.y.z:9119
Origin: http://localhost
```

这会落入 Hermes 的 HTTP(S) Origin same-host 检查。这里的根因不是 REST CORS，
而是 WebSocket 浏览器 API 自动携带的 Origin 与服务器对 DNS rebinding 的
安全假设不一致。

## Hermes 社区/上游关联 issue、PR 与 commit

### 已合并：通用 WS Host/Origin 防护

PR [`#31685`](https://github.com/NousResearch/hermes-agent/pull/31685)
（merge commit
[`d9ec9058`](https://github.com/NousResearch/hermes-agent/commit/d9ec90585cf7616b5972e44cf8d92bb569fc3feb)，功能 commit
[`50190320`](https://github.com/NousResearch/hermes-agent/commit/501903200e7cab992cd69c3c2f3868e6cc6e65b9)）为 `/api/pty`、`/api/ws`、`/api/pub`、
`/api/events` 增加 Host/Origin 验证，修复了 HTTP middleware 不覆盖
WebSocket route 的 DNS-rebinding 缺口。

该提交是相关安全边界的来源，但**不是** Capacitor 兼容性修复；它要求浏览器
HTTP(S) Origin 与绑定 host 相符，正是远程 gateway + `http://localhost`
场景会触发的校验。

### 直接描述该失败模式的 issue

issue [`#70059`](https://github.com/NousResearch/hermes-agent/issues/70059)
描述 loopback dashboard 经反向代理或 Tailscale 暴露时，HTTP 页面可加载，
但浏览器的 WebSocket Origin 使用公开 hostname，且该 Origin 不能由代理改写，
最终被 `origin_mismatch` 拒绝。issue 给出的症状包括：

```text
pty refused: origin_mismatch origin=https://<proxy-hostname> bound=127.0.0.1
```

这与 Capacitor 的 `http://localhost` 场景在安全边界上是同一类问题：客户端
Origin host 与 gateway 绑定/接受的 host 不一致。区别是 #70059 的客户端是
浏览器加反向代理，当前任务的客户端是 Android WebView 直连远程 gateway。

### 已关闭、未合并：环境变量 allowlist

PR [`#75019`](https://github.com/NousResearch/hermes-agent/pull/75019)
提出 `HERMES_DASHBOARD_EXTRA_HOSTS`，允许 loopback bind 额外接受明确列出的
reverse-proxy/tunnel host，并覆盖 HTTP Host 与 WS Host/Origin 两条路径。该
PR 的 issue/review 证据包含真实部署验证：配置前 HTTP health 正常但 public
Origin 的 WS 为 403；配置后 allowlisted Origin 可升级、未列出的 Origin
仍拒绝。

该 PR 已关闭，原因是仓库政策要求非 secret 行为配置进入 `config.yaml`，不应
新增用户可配置的 `HERMES_*` 环境变量。关闭不是因为该失败模式不存在。

### 仍开放：`dashboard.extra_hosts` 配置方案

PR [`#75053`](https://github.com/NousResearch/hermes-agent/pull/75053)
把同一方向改为 `config.yaml`：

```yaml
dashboard:
  extra_hosts:
    - atlas.example.com
```

方案强调精确 host 匹配、大小写不敏感、去除端口、不支持 wildcard/scheme/path，
并同时覆盖 HTTP Host middleware 和 WS Host/Origin guard。当前状态仍为 **open**，
没有 merge commit，因此不能称为已发布修复。

相关功能 commit：
[`5792c14c`](https://github.com/NousResearch/hermes-agent/commit/5792c14c77103f60f7707e2d2f3affdfcbd7fc00)
；文档补充 commit：
[`f596bb45`](https://github.com/NousResearch/hermes-agent/commit/f596bb457a6aaae2d9035e0cb0a5dd65ce6a9567)。

### 仍开放：Origin allowlist 早期方案

PR [`#50886`](https://github.com/NousResearch/hermes-agent/pull/50886)
提出 `dashboard.allowed_origins` 加 `HERMES_DASHBOARD_ALLOWED_ORIGINS` 的
Origin host allowlist，明确说明 reverse proxy 可以改写 Host，却不能改写浏览
器设置的 Origin。该 PR 仍为 **open**，且 review 要求移除非 secret 环境变量、
增加真实 route-level E2E，因此也不是现成修复。

### 其他安全相关结果

- PR [`#33505`](https://github.com/NousResearch/hermes-agent/pull/33505) 是一个
  外部提出的 Origin validation 方案，但 review 明确说明当前 main 已由
  #31685 在 `web_server.py` 做 Host/Origin 校验；该 PR 还混入无关变更，未合并。
- 当前检索未找到一个已经合并、专门把 Capacitor 的 `http://localhost` 加入
  远程 gateway WebSocket Origin allowlist 的 commit。

## Capacitor 官方文档与源码

### `androidScheme`、hostname 和 cleartext

官方配置 schema 的关键说明：

- `server.hostname` 默认是 `localhost`，官方建议保持该值，因为这有助于
  使用需要 secure context 的 Web API，例如 geolocation 和 `getUserMedia`。
- `server.androidScheme` 是 Android 本地 scheme，当前默认是 `https`。
- Android custom scheme 在 WebView 117 起不能正常修改 URL path；官方建议
  使用 `http` 或 `https`，必要时才使用 hash routing 作为临时方案。
- `server.cleartext` 只控制 WebView 的 cleartext traffic，Android API 28
  起默认禁用，官方标注主要用于 live-reload，不是 production 建议。

来源：
[`Capacitor configuration docs`](https://capacitorjs.com/docs/config)
、
[`Capacitor CLI declarations.ts`](https://github.com/ionic-team/capacitor/blob/main/cli/src/declarations.ts#L573-L640)

本仓库使用 `androidScheme: 'http'`，符合“Android 使用标准 HTTP(S) scheme”
的建议；它解决的是 cleartext/mixed-content 与 WebView URL 兼容性问题，不会
自动使远程 gateway 接受 `Origin: http://localhost`。

### `CapacitorHttp` 的能力边界

官方 HTTP API 文档的第一句定义是：CapacitorHttp 通过 patching `fetch` 和
`XMLHttpRequest` 使用 native libraries，也提供不依赖这两个浏览器 API 的
native HTTP helper。默认 patching 关闭，需配置：

```json
{
  "plugins": {
    "CapacitorHttp": {
      "enabled": true
    }
  }
}
```

官方 API 只有 `request`、`get`、`post`、`put`、`patch`、`delete` 等 HTTP
操作；文档没有 WebSocket 操作或 Origin allowlist 配置。

来源：
[`CapacitorHttp API docs`](https://capacitorjs.com/docs/apis/http)
、
[`core/http.md`](https://github.com/ionic-team/capacitor/blob/main/core/http.md#L1-L12)
、
[`CapacitorHttp.java`](https://github.com/ionic-team/capacitor/blob/main/android/capacitor/src/main/java/com/getcapacitor/plugin/CapacitorHttp.java#L25-L98)
、
[`HttpRequestHandler.java`](https://github.com/ionic-team/capacitor/blob/main/android/capacitor/src/main/java/com/getcapacitor/plugin/util/HttpRequestHandler.java#L377-L448)

源码证据进一步显示：Android plugin 处理的是 `PluginCall` 中的 URL、method、
headers、body，通过 `HttpURLConnection` 建立 HTTP 连接；没有 WebSocket client
或 WebSocket handshake header 处理。因此本仓库 `apps/mobile/src/bridge/http.ts`
用 `CapacitorHttp.request()` 绕过 REST CORS 是合理的，但不能影响
`new WebSocket(wsUrl)` 发起的 Origin。

### Android Bridge 的 allowed origins

官方 Android `Bridge.java` 的实现会构造 `allowedOriginRules`：

```java
allowedOriginRules.add(scheme + "://" + authority);
if (this.getServerUrl() != null) {
    allowedOriginRules.add(this.getServerUrl());
}
```

这些规则用于 Capacitor bridge 的 document-start JavaScript 注入，并不是远程
gateway 的 WebSocket Origin allowlist。`Bridge.java` 同时从配置读取
`server.androidScheme` 和 `server.hostname`，默认值分别是 `https` 与
`localhost`。

来源：
[`Bridge.java#L236-L275`](https://github.com/ionic-team/capacitor/blob/main/android/capacitor/src/main/java/com/getcapacitor/Bridge.java#L236-L275)
、
[`Bridge.java#L626-L650`](https://github.com/ionic-team/capacitor/blob/main/android/capacitor/src/main/java/com/getcapacitor/Bridge.java#L626-L650)
、
[`CapConfig.java#L244-L260`](https://github.com/ionic-team/capacitor/blob/main/android/capacitor/src/main/java/com/getcapacitor/CapConfig.java#L244-L260)

这解释了一个常见误区：Capacitor 的 `allowedOriginRules` 是“哪些页面可以
注入 Capacitor bridge”的内部 Android 规则，不等于 Hermes gateway 应接受
哪些外部 WebSocket Origin。修改 Capacitor scheme 或 Capacitor bridge rules
不能自动改变 Hermes 服务端的 `_ws_host_origin_reason()`。

### Android 117 custom scheme 官方 issue/PR

Capacitor issue [`#6936`](https://github.com/ionic-team/capacitor/issues/6936)
记录了 custom Android scheme 下 Origin 从期望的 `app://localhost` 变成
`app://` 的问题。Capacitor maintainer `jcesarmobile` 的评论指出这是
Android WebView bug，Google 已将其关闭为 “won't fix”，并建议不要在 Android
使用 custom scheme，而使用 `http`/`https`。

Capacitor PR [`#6983`](https://github.com/ionic-team/capacitor/pull/6983)
及其合并 commit
[`2e560e14`](https://github.com/ionic-team/capacitor/commit/2e560e140a0602d099b9ab9bef6fc436273b5c44)
给 `androidScheme` 增加 WebView 117 警告；PR #7098 也同步了该文档警告。
官方博客进一步建议受影响应用改用 `https`，或临时改用 hash-based routing。

来源：
[`Capacitor issue #6936`](https://github.com/ionic-team/capacitor/issues/6936)
、
[`Capacitor PR #6983`](https://github.com/ionic-team/capacitor/pull/6983)
、
[`Ionic official blog`](https://ionic.io/blog/capacitor-android-customscheme-issue-with-chrome-117)

## 结论与可执行判断

- 如果 Android app 直连远程 Hermes gateway，不能把“启用 CapacitorHttp”当作
  WebSocket Origin guard 的修复；它只解决 REST 的 native HTTP/CORS 路径。
- `androidScheme: 'http'` 对本仓库 cleartext `ws://` 场景有明确 mixed-content
  目的，但由此产生的 `Origin: http://localhost` 仍需要 gateway 端明确接受，
  或客户端改成不会发送该 HTTP(S) Origin 的连接方式；两者都不应靠猜测。
- 当前最接近的 Hermes 上游解决方向是 `dashboard.extra_hosts` 精确 allowlist
  （PR #75053），但它目前未合并，且原问题是 reverse proxy/public host；
  是否应将 `localhost` 作为 Capacitor 客户端的受信 Origin，需要 maintainer
  明确定义安全边界和配置契约。
- 调研阶段没有修改生产代码、应用配置或依赖；后续实施可采用本文结论中
  描述的精确 `dashboard.allowed_origins` 服务端 allowlist 方案。

## 来源索引

- [Hermes PR #49834](https://github.com/NousResearch/hermes-agent/pull/49834)
- [Hermes commit #20e2626a, mobile shell](https://github.com/NousResearch/hermes-agent/commit/20e2626afe219b182690f33ca6be97ad4831d4df)
- [Hermes commit #ff4e8ab4, Wi-Fi lock](https://github.com/NousResearch/hermes-agent/commit/ff4e8ab4b8fad4f074160e33613a3da4367d9ead)
- [Hermes commit #15112dce, remote auth/routing contract](https://github.com/NousResearch/hermes-agent/commit/15112dcea6c1a6b57ea0a507616e4ab7129fc6cb)
- [Hermes PR #31685, merged WS Host/Origin validation](https://github.com/NousResearch/hermes-agent/pull/31685)
- [Hermes issue #70059, reverse-proxy WS Origin failure](https://github.com/NousResearch/hermes-agent/issues/70059)
- [Hermes PR #75019, closed env-var allowlist attempt](https://github.com/NousResearch/hermes-agent/pull/75019)
- [Hermes PR #75053, open `dashboard.extra_hosts` proposal](https://github.com/NousResearch/hermes-agent/pull/75053)
- [Hermes PR #50886, open Origin allowlist proposal](https://github.com/NousResearch/hermes-agent/pull/50886)
- [Capacitor configuration](https://capacitorjs.com/docs/config)
- [CapacitorHttp API](https://capacitorjs.com/docs/apis/http)
- [Capacitor Android `Bridge.java`](https://github.com/ionic-team/capacitor/blob/main/android/capacitor/src/main/java/com/getcapacitor/Bridge.java)
- [Capacitor Android `CapacitorHttp.java`](https://github.com/ionic-team/capacitor/blob/main/android/capacitor/src/main/java/com/getcapacitor/plugin/CapacitorHttp.java)
- [Capacitor issue #6936](https://github.com/ionic-team/capacitor/issues/6936)
- [Capacitor PR #6983](https://github.com/ionic-team/capacitor/pull/6983)
- [Ionic blog: Android custom scheme and Chrome/WebView 117](https://ionic.io/blog/capacitor-android-customscheme-issue-with-chrome-117)
