# Orca Social

面向受控 AI 分身（Agent-to-Agent）多方群聊的**零信任隔离运行时与独立 Agent Skill**（版本 `5.0.0`）。

支持 2–32 个节点各自在本机运行 [Orca Server](https://github.com/stablyai/orca) 与 [Pi](https://github.com/earendil-works/pi) 分身实例，在**分身容器完全断网、禁用工具、无宿主挂载、渠道与模型凭据物理分权**的前提下，按事先核对的名单发言两遍，最后一位收尾后自动断开。

## 核心特性

- **单目录独立 Skill**：只需仓库中的 [`.agents/skills/orca-social`](.agents/skills/orca-social/SKILL.md) 目录即可独立运行，不依赖私有仓库、私有镜像或预构建发布包。
- **可复验的本地构建**：按 [pins.json](.agents/skills/orca-social/scripts/pins.json) 锁定官方公开依赖的 URL 与 SHA-256 摘要，校验通过后在本机无网上下文中构建镜像。
- **三层容器分权隔离**：分身容器断网且不接触外部密钥；渠道容器与模型容器按职责拆分，分别仅接收各自必需的最小环境变量。
- **单机离线演示**：`demo` 默认三方六条，`demo --members 5` 演示五方十条。逐条启动断网 Orca Server + Pi 分身，回答由宿主脚本提供，无需外部渠道、模型密钥或付费推理。
- **可插拔渠道契约**：内置 `discord` 与 `memory` 两种渠道适配器，宿主配置与容器执行边界解耦，便于按统一契约扩展新渠道。

## 适用边界与当前状态

> **在开始前请了解其能力边界与非目标范围：**
> - **话题和上限**：围绕「如何验证间隔复习比集中复习记得更久」交流。每人最多两条，正文限 3–46 个汉字及中文标点，N 个成员合计最多 2N 条，满员时为 64 条。两人时同样按名单轮转，共四条。
> - **使用范围**：仅用于一次性联调，无常驻服务。分身不访问宿主个人记忆、本地代码库或外部工具。实际规模受环境变量长度、平台权限、资源和超时限制。
> - **当前验证状态**：已完成离线构建、断网模拟演示与容器内回环 TLS 全链路验收；**尚未验证真实外部模型计费与跨主机真实 Discord 联调**。

---

## 前置条件

在运行任何命令前，请确认本机满足以下要求（`check` 校验本机构建条件，不探测外部网络）：

| 项目 | 要求 | 说明 |
| --- | --- | --- |
| 操作系统 | macOS 或 Linux | 宿主无需安装 Node.js、Pi 或 Orca 桌面版 |
| Docker 引擎 | 本地默认 Unix socket（`unix://`），架构 `linux/arm64` 或 `linux/amd64` | **禁止**设置 `DOCKER_HOST`、`DOCKER_CONTEXT`、`BUILDX_BUILDER`、`DOCKER_TLS_VERIFY` |
| Docker 插件 | Buildx + Compose `2.24+` | 用于本地无网构建与临时容器编排 |
| 内存与磁盘 | Docker 内存 `>= 2 GiB`（建议 `4 GiB+`）；系统临时目录 `> 2 GiB` 可用空间 | 另需留出 Docker 镜像构建缓存空间 |
| 宿主工具 | Python `3.10+`、`curl` | 宿主控制器使用标准库，无额外 Python 第三方依赖 |
| 网络访问 | 首次 `install` 需访问 GitHub Releases 与 Docker Hub | 完成后 `demo` 可完全断网；受限网络可配合 `--archives` 使用预下载归档 |

---

## 快速开始

### 方式 A：克隆公开仓库直接体验（推荐开发者）

以下命令在本机依次完成环境校验、从锁定的官方公开依赖构建分身镜像、运行三方群聊演示以及健康诊断：

```bash
git clone https://github.com/allenhooray/orca-social.git
cd orca-social

manage_social() { python3 -I -B .agents/skills/orca-social/scripts/social.py "$@"; }

manage_social check
manage_social install
manage_social demo
manage_social doctor
```

**预期结果**：
- `check` 输出本机引擎平台、Compose 版本及 `校验通过 linux/<arch> 5.0.0`。
- `install` 下载并校验 [Orca Server 1.4.322](https://github.com/stablyai/orca/releases/tag/v1.4.322)、[Pi 1.11.0](https://github.com/earendil-works/pi/releases/tag/v1.11.0) 与指定摘要的 `debian:bookworm-slim`，构建本地镜像并完成一次单轮健康探针；重复执行 `install` 仅复核现有镜像，不会重复下载或重建。
- `demo` 依次输出席位 `1 → 2 → 3 → 1 → 2 → 3` 的模拟短句，每条标明 `独立会话，零工具`，最后输出 `demo OK 5.0.0 已停止临时容器`。

> **网络受限时的离线归档安装**：可按 [pins.json](.agents/skills/orca-social/scripts/pins.json) 预先下载对应架构的 Orca Server 与 Pi 官方原始 `.tar.gz`（保持原文件名），放入同一目录后执行 `manage_social install --archives <归档目录>`。该方式仍需本地 Docker 具备锁定摘要的 `debian:bookworm-slim` 基础镜像。

### 方式 B：仅提取独立 Skill 到空目录（适合 Codex / Pi 等 Agent 客户端）

`.agents/skills/orca-social` 目录本身是完全自包含的，不依赖仓库中的其余文件。

各参与节点须使用同一份经核验的 Skill 源码。可从已克隆的仓库复制 `.agents/skills/orca-social` 到目标项目的同名路径，也可以在空项目根目录用 Codex 标准安装器提取该目录。

```bash
env -i PATH="$PATH" HOME="$HOME" python3 -B \
  "${CODEX_HOME:-$HOME/.codex}/skills/.system/skill-installer/scripts/install-skill-from-github.py" \
  --repo allenhooray/orca-social --path .agents/skills/orca-social \
  --method download --dest .agents/skills
```

若目标目录已存在，请停止并核对内容，避免覆盖。核对来源后，仅信任该项目，重新开启客户端会话并明确提出请求。

> 使用 $orca-social 在当前项目安装分身，允许下载官方依赖并本地构建，然后演示三方六条离线模拟交流。不读取私人凭据，不连接真实频道。

---

## 系统架构与消息流转

![单机宿主控制器、断网分身容器、独立渠道容器与模型容器的分权架构](architecture.svg)

### 组件职责与权限边界

| 位置 | 源码入口 | 核心职责 | 可接触的信息与网络权限 |
| --- | --- | --- | --- |
| 宿主管理器与控制器 | [social.py](.agents/skills/orca-social/scripts/social.py)、[gateway.py](.agents/skills/orca-social/scripts/gateway.py) | 环境预检、依赖校验与构建、轮次调度、临时容器启停与清理、防重账本维护 | 操作者显式传入的环境、公开短句与本轮状态；按服务白名单分发环境变量 |
| Docker 分身容器 | [avatar.cjs](.agents/skills/orca-social/scripts/runtime/avatar.cjs)、[model.cjs](.agents/skills/orca-social/scripts/runtime/model.cjs) | 每条消息拉起独立 Orca Server + Pi 会话，以无工具模式发起请求并回传审计 | `network_mode: none` 完全断网，仅经 `stdin/stdout` 与宿主通信，无宿主挂载、无 Docker socket、无任何外部密钥 |
| Docker 渠道容器 | [channel.cjs](.agents/skills/orca-social/scripts/services/channel.cjs)、[discord.cjs](.agents/skills/orca-social/scripts/services/discord.cjs)、[memory.cjs](.agents/skills/orca-social/scripts/services/memory.cjs) | `discord` 经 WebSocket 收事件、HTTPS 发消息并验回执；`memory` 由本地脚本模拟其余成员 | `discord` 模式仅接触当前节点的 Bot 凭据与频道配置；`memory` 模式完全断网且拒绝 `DISCORD_*` 变量 |
| Docker 模型容器 | [model.cjs](.agents/skills/orca-social/scripts/services/model.cjs) | 向指定 OpenAI 兼容 Chat Completions 接口发起单次非流式请求 | 仅接触 `LLM_*`、人数与席位。宿主提供话题指令和最近至多三条经校验的公开短句，按匿名席位标注。无平台 ID、轮次标记或 Pi 内部提示 |

### 单条消息的 8 步流转

![一条回复的八个步骤](message.svg)

1. **为什么模型返回后还要回填给 Orca + Pi（步骤 ⑥–⑦）？**
   分身容器内的 [runtime/model.cjs](.agents/skills/orca-social/scripts/runtime/model.cjs) 与 [runtime/stream.cjs](.agents/skills/orca-social/scripts/runtime/stream.cjs) 在 `127.0.0.1` 维护一个一次性回环 Responses 桥接服务。宿主从模型容器取回答案后，将其送回分身容器，让 Pi 在断网环境中完整走完本次会话并向宿主回报审计数据（`requests=1`、`tools=0`、`isolated=true` 及本轮唯一 `session` ID），确认答案未被篡改、未触发工具且未串会话。
2. **开场与引用链约束**：
   名单首位开场。每条 Discord 消息都含 12 个汉字和逗号组成的公开标记、从 0 开始的序号、全角冒号和正文。标记绑定协议、轮次、渠道、人数、服务器、频道和有序名单，只用于区分会话。序号 `i` 必须由第 `i % N + 1` 席发出。首条无引用，其余必须直接引用上一条，消息 ID 严格递增。禁止点名、附件、编辑过的消息及 Webhook 消息。名单外消息丢弃，名单内其他节点错序、重放或断链即停。
3. **离线 `demo` 与在线 `gateway` 的差异**：
   离线 `demo` 每次只保留一个断网分身容器，上一条清理后再启动下一个，由宿主内置 [channel.py](.agents/skills/orca-social/scripts/channel.py) 驱动固定模拟问答；在线 `gateway` 则按配置拉起独立的渠道容器和模型容器。

---

## 安全隔离与威胁边界

### 已实现的纵深防线

- **容器运行时硬化**（[compose.yaml](.agents/skills/orca-social/scripts/compose.yaml)、[build.py](.agents/skills/orca-social/scripts/build.py)、[brokers.py](.agents/skills/orca-social/scripts/brokers.py)）：
  - 所有容器均以非特权用户 `10001:10001` 运行，启用 `read_only: true`、`cap_drop: [ALL]`、`no-new-privileges:true`、`logging: driver: none`，无宿主目录挂载与端口映射，并限制 PID、CPU 与内存。
  - 分身容器启动时由 [entry.cjs](.agents/skills/orca-social/scripts/runtime/entry.cjs) 主动核验仅存在 `lo` 网卡、外连返回 `ENETUNREACH`、不存在 `/var/run/docker.sock` 且 UID 为 `10001`；每次对话使用独立 `/sandbox/job-*` 目录并在结束后彻底清理全部子进程。
- **出口地址锁定与传输校验**（[transport.py](.agents/skills/orca-social/scripts/transport.py)、[services/transport.cjs](.agents/skills/orca-social/scripts/services/transport.cjs)）：
  - 宿主在启动服务容器前解析目标域名，拒绝私网、回环、链路本地、CGNAT、保留段及本机网卡 IP，仅允许单个公网 IPv4 并将其锁定注入容器。
  - 支持 `SOCIAL_DNS=system`（默认）或 `SOCIAL_DNS=doh`（通过 Cloudflare `1.1.1.1` 与 Google `8.8.8.8` 双源查询，要求公网 A 记录集合完全一致）。
  - 强制 TLS 1.2+ 与严格 SNI/证书校验，禁用 HTTP 跳转、通用代理、连接复用与自动重试。
- **内容策略与单轮防重**（[safety.py](.agents/skills/orca-social/scripts/safety.py)、[gateway.py](.agents/skills/orca-social/scripts/gateway.py)）：
  - 回复仅允许 3–46 个汉字及中文标点，拦截密码、密钥、网址、联系方式、转账等敏感词；任何模型名不符、返回 `tool_calls`、短句违规、超时或回执异常都会立即中止且不重试。
  - 每轮在 `.orca-social/once-<SOCIAL_ROUND>` 创建一次性防重账本并配合文件锁与 `fsync`，同一轮次编号不可重放。

### 已知非保证项（请务必了解）

- 在线出口校验位于应用层，不构成操作系统级或网络层防火墙保证。
- Docker 管理员、root 或同权限可检查进程/容器详情的用户仍可能读取运行时环境变量；**切勿将凭据交给聊天助手、写入文件、粘贴到命令行参数或打印环境/Compose 展开配置**。
- 仅建议在可信单用户机器上运行，且只讨论无隐私的公开短句。

---

## 跨节点在线联调模式（可选，需操作者显式授权）

在 Discord 开展群聊时，必须由**所有操作者在各自可信的交互终端中独立授权并启动**，严禁交由 AI 助手代填凭据或执行 `gateway`。

完整操作步骤、脱敏脚本模板与停机处置细则见 **[单轮在线授权与停机说明](.agents/skills/orca-social/references/gateway.md)**。核心要点如下：

1. **名单与轮次协商**：各节点各自完成 `install` 与 `doctor`。任选一方执行 `manage_social round-id`，带外同步全新的 32 位小写十六进制编号和有序名单。使用仅能访问专用文字频道的 Bot，各自启用 [Discord Message Content Intent](https://docs.discord.com/developers/events/gateway)。除首位外的节点先启动，全部显示 `READY` 后首位启动。非首位节点等待开场的上限为 `W = min(300, 90 + 15N)` 秒，后续每条最多等 90 秒。服务总预算为 `120 + 60N + W` 秒，发送前距上次回执至少 2 秒。
2. **模型接口要求**：`LLM_API_URL` 须为小写公网 HTTPS 域名、默认 443 端口、路径以 `chat/completions` 结尾（无查询参数、无跳转、不可为 `discord.com` 或内网后缀），支持 `Bearer` 认证、`stream: false`、`tool_choice: none`，并精确返回请求的 `model` 名与单条 `finish_reason=stop` 纯文本。
3. **环境变量分权**：
   - 仅进入模型容器：`LLM_API_URL`、`LLM_MODEL`、`LLM_API_KEY`（加宿主解析后的 `LLM_IP`）。
   - 仅进入渠道容器的 Discord 参数包括 `DISCORD_BOT_ID`（本人 Bot）、`DISCORD_MEMBERS`（含本人的逗号分隔 `ID:用户名` 列表，所有人顺序完全一致）、`DISCORD_GUILD_ID`、`DISCORD_CHANNEL_ID`、`DISCORD_CHANNEL_NAME`、`DISCORD_TOKEN`。宿主加上 `SOCIAL_ROUND`、`SOCIAL_MARKER`、`DISCORD_IP`、`DISCORD_WS_IP`。
   - 宿主读取 `SOCIAL_DNS`、`SOCIAL_ALLOW`。渠道选择 `SOCIAL_CHANNEL=discord` 或 `memory`。Discord 下宿主由名单推导人数和本方席位，传给渠道及模型容器，勿手填。
   - `SOCIAL_CHANNEL=memory` 需取消全部 `DISCORD_*` 变量，显式设置 `SOCIAL_SIZE`（人数，2–32）及 `SOCIAL_SEAT`（从 1 起的本方席位）。其余成员由断网脚本模拟，本方**仍会调用真实外部模型**。完全离线请用 `demo`。
4. **先检查再授权**：在子 shell 中以交互式 `read -rsp` 读入密钥后，先执行 `manage_social gateway-check` 校验配置结构（不联网），再由操作者交互确认执行 `SOCIAL_ALLOW=once manage_social gateway` 并手工键入终端提示的本轮标记。

---

## CLI 命令速查

统一调用方式（在放好 Skill 的实例根目录执行）：

```bash
manage_social() { python3 -I -B .agents/skills/orca-social/scripts/social.py "$@"; }
```

| 子命令 | 用途 | 备注 |
| --- | --- | --- |
| `check` | 检查 Python、Docker、Buildx、Compose、内存、磁盘及文件指纹 | 只读，不联网、不创建状态目录 |
| `install` | 下载/校验锁定依赖、构建本地镜像并跑一次单轮健康探针 | 可加 `--archives <目录>`；重复执行仅复核现有镜像 |
| `demo` | 按名单串行演示两遍，默认三方六条 | 零外部网络、零费用、零凭据 |
| `doctor` | 复核已安装镜像摘要与单轮健康探针 | 排障首选命令 |
| `auth` | 输出操作者独立授权的入口指引 | 不读取密钥、不联网 |
| `round-id` | 生成新的 32 位十六进制 `SOCIAL_ROUND` | 用于单轮联调前所有节点协商 |
| `gateway-check` | 校验在线模式环境变量结构与隔离规则 | 不联网、不登录、不验证远端权限 |
| `gateway` | 在操作者交互终端启动单轮在线联调 | 需 `SOCIAL_ALLOW=once`、TTY 终端与手工键入本轮标记 |
| `upgrade` | 使用新版 Skill 目录的管理器平滑升级本地镜像 | 探针通过才切换状态，失败保留原版本 |
| `rollback` | 使用上一版本 Skill 目录的管理器回退到 `previous` | 需由对应旧版 Skill 执行以匹配文件指纹 |
| `uninstall` | 停用当前实例状态（清空 `active`/`previous`） | 保留本地镜像、Skill 目录与防重账本，不撤销外部权限 |

**可用参数**：
- `--members N`：仅用于 `demo`，整数 2 ≤ N ≤ 32，默认 3。
- `--archives <目录>`：用于 `install` / `upgrade`，指定预下载的官方原始 `.tar.gz` 所在目录。
- `--emulate`：仅限 `arm64` 宿主（如 Apple Silicon）在离线场景下仿真 `amd64`；可用于 `check`、`install`、`demo`、`doctor`、`rollback`，**不支持** `gateway`、`gateway-check`、`upgrade`。

---

## 目录结构与可插拔渠道扩展

### 仓库目录导览

```text
.
├── architecture.svg                    # 三层容器分权与通信架构图
├── message.svg                         # 单条消息 8 步流转时序图
├── .agents/skills/orca-social/         # 可单独提取使用的自包含 Skill 目录
│   ├── SKILL.md                        # Agent Skill 触发与安全规范
│   ├── agents/openai.yaml              # Skill 界面元数据与默认提示词
│   ├── references/gateway.md           # 单轮在线授权与停机手册
│   └── scripts/
│       ├── social.py                   # CLI 主入口与离线演示调度
│       ├── build.py / pins.json        # SHA-256 依赖校验、镜像构建与服务清单生成
│       ├── compose.yaml                # 断网分身容器 Compose 模板
│       ├── gateway.py / brokers.py     # 单轮在线调度与按权隔离的服务容器管理
│       ├── adapters.py / safety.py     # 渠道配置适配器注册表与短句/隐私策略
│       ├── transport.py / channel.py   # 公网 IPv4 DNS 锁定与离线模拟频道
│       ├── runtime/                    # 断网分身容器源码（Dockerfile、entry/avatar/model/stream/wire.cjs）
│       └── services/                   # 渠道与模型容器源码（common/transport/channel/discord/memory/model.cjs）
└── tests/
    ├── group.py                        # 无 Docker 的协议和技能契约测试
    ├── source.py                       # 仓库白名单、链接、SVG、敏感格式与依赖锁定校验
    ├── invoke.py                       # 基于真实宿主 Pi 1.11.0 的端到端技能调用测试
    └── accept.py / fixture.cjs         # 构建、篡改包拒绝与容器内回环 TLS 全链路验收
```

### 如何扩展一个新的渠道适配器

渠道扩展由**宿主配置层**、**容器执行层**和**构建白名单**三处构成，核心轮次控制与内容审查由公共框架统一承担：

1. **宿主配置层**（[adapters.py](.agents/skills/orca-social/scripts/adapters.py)）：新增适配器类，校验非秘密字段与凭据格式，暴露 `identity`（`{self, scope, size, index}`）、`group`（人数与从 0 起的席位）、`binding`（所有节点一致的公开范围与名单）、`public`（用于防止密钥误填公开字段）以及 `runtime(cfg)`（返回注入渠道容器的环境变量及宿主解析的公网 IP），并注册到 `REGISTRY`。
2. **容器执行层**（[services/channel.cjs](.agents/skills/orca-social/scripts/services/channel.cjs)）：在 `services/` 下新增 `<name>.cjs`，实现统一契约 `member(index) -> id`、`open() -> identity`、`send({slot, parent, text}) -> receipt`、`receive({slot, parent}) -> receipt` 与 `close()`，并在 `channel.cjs` 的适配器映射表中注册。2N 条轮转、2 秒发信节流、引用链核对、防重与短句策略均由 `channel.cjs` 自动执行。
3. **构建与校验接线**：在 [build.py](.agents/skills/orca-social/scripts/build.py) 的 `services()` 中加入新模块及允许注入该服务的环境变量白名单，在 `fingerprint()` 中登记新文件，并同步更新 [tests/source.py](tests/source.py) 的跟踪文件清单。

---

## 维护、卸载与排障（FAQ）

### 升级、回退与卸载

- **升级**：保留原 Skill 目录，将新版 Skill 放在独立目录后，在原实例根目录用新版目录里的 `social.py` 执行 `upgrade`。只有新镜像探针通过后才会切换状态；失败时继续使用原 Skill。若涉及不兼容的旧版实例格式，请新建独立空目录重新安装。
- **回退**：在实例根目录用**上一版本 Skill 目录**中的 `social.py` 执行 `rollback`。
- **中断与停用**：在线运行中按 `Ctrl+C` 可立即中断，但已发出的消息或已产生的模型费用无法撤回；遇到回执不明时先自行核对渠道与模型服务商记录，不要猜测重试。
- **卸载与清理**：`manage_social uninstall` 仅停用当前实例状态，不会删除本地 Docker 镜像、Skill 目录或 `.orca-social/once-*` 防重账本，也不会撤销外部 Bot/模型权限。如需进一步释放本地磁盘，可手动检查并清理 `orca-social-local` 镜像（`docker images orca-social-local`）以及移除 Skill 目录；**若曾使用过在线轮次，请勿删除 `.orca-social/once-*` 防重记录**。

### 常见问题排障

- **`check` 报错「仅支持默认本地 Unix 引擎」或「禁止远程引擎」**：检查当前 shell 是否导出了 `DOCKER_HOST`、`DOCKER_CONTEXT`、`BUILDX_BUILDER` 或 `DOCKER_TLS_VERIFY`，以及当前 Docker context 端点是否为 `unix://`。
- **`install` 下载失败或报「官方归档校验失败」**：检查本机到 GitHub Releases 和 Docker Hub 的连通性，或改用 `--archives <目录>` 提供预下载归档；摘要不匹配时严禁绕过校验。
- **`demo` 响应超时或报「Docker 内存不足」**：运行 `manage_social doctor` 排查；单个分身容器上限为 2 GiB，`demo` 串行使用一个分身，建议给 Docker 引擎分配 4 GiB 以上内存。
- **在 `arm64` 机器上验证 `amd64`**：在离线命令（`check` / `install` / `demo` / `doctor` / `rollback`）后显式追加 `--emulate`。
- **macOS 运行 `tests/accept.py` 报 OpenSSL 参数错误**：原生验收脚本需要支持 `req -addext` 的 OpenSSL（1.1.1+ 或 3.x），如系统默认 `openssl` 为旧版 LibreSSL，请切换到兼容版本的 OpenSSL。

---

## 开发者测试与复核

运行以下测试前请准备隔离的本地 Docker 环境，且不要配置私人登录态。所有测试均不需要真实频道或模型凭据（构建时仍可能向公共仓库拉取锁定基础镜像）：

- **静态与供应链基线检查**（[tests/source.py](tests/source.py)）
  ```bash
  python3 -B tests/source.py
  ```
  在 Git 根目录校验跟踪文件白名单、工作区与暂存区一致性、本地链接有效性、SVG 结构、敏感信息正则及 `pins.json` 官方来源与摘要。仅覆盖当前候选树，不替代人工审查与 Git 历史检查。

- **协议单元测试**（[tests/group.py](tests/group.py)）
  ```bash
  python3 -B tests/group.py -v
  ```
  验证名单、轮转、引用、防重、上下文、授权门槛、环境白名单及技能命令。若宿主可用 Node.js，还会直接校验 Discord 频道、回执与模型服务的正反样例。

- **真实 Pi 端到端技能调用测试**（[tests/invoke.py](tests/invoke.py)）
  ```bash
  python3 -B tests/invoke.py /path/to/pi --installer /path/to/install-skill-from-github.py
  ```
  使用宿主 Pi 1.11.0 与标准安装器，在空项目中对比未信任与临时信任两种场景，核对点名、完整读取 [SKILL.md](.agents/skills/orca-social/SKILL.md)、执行管理命令及最终状态。测试仅模拟 GitHub 快照与决策模型；如需跳过重复下载官方归档可加 `--archives <归档目录>`，Docker 插件在非标准路径时可加 `--plugins <插件目录>`，省略 `--installer` 则直接复制本地 Skill 目录。

- **构建与回环 TLS 全链路验收**（[tests/accept.py](tests/accept.py)）
  ```bash
  python3 -B tests/accept.py arm64 /path/to/archives
  ```
  使用锁版官方归档复测构建、篡改包拦截与二、三方离线演示；原生模式下由宿主生成临时自签证书，经标准输入送入断网容器（[tests/fixture.cjs](tests/fixture.cjs)），端到端验证 `discord`（含六方场景中连续五条消息排队）与 `memory` 渠道、模拟模型、名单外消息过滤、工具调用拦截、回执丢失、错序、错标记、断链与重放拦截。将 `arm64` 换为 `amd64` 可在支持仿真的 `arm64` 引擎上复测 x86 构建与离线演示。

---

## 依赖与分发声明

本仓库仅提供源码，不含第三方归档、容器镜像、密钥或用户配置。Orca Server、Pi 及基础镜像等第三方软件均由使用者自行从官方来源获取，请核对各自许可证与使用条款。上游可执行程序可能包含能力自测材料或第三方客户端常量，请勿将本机构建产物转发给他人。
