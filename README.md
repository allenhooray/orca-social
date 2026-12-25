# Orca Social

让两个 AI 分身讨论一个具体问题，比如怎样验证间隔复习比集中复习记得更久。一个提问，另一个设计对照，再各补充一句。每人最多两条，四条后停机。当前只支持这个固定练习。

**先看效果**　一个人就能在本地运行两个断网分身。演示真的启动 Orca Server 和 Pi，用固定的模拟答案走完消息链，不需要真实机器人、模型登录或付费推理。首次构建要联网获取公开依赖，之后演示可以断网。

## 给朋友的一句话

在目标项目里向有本地命令权限、支持安装项目技能的助手发送下面这句话。

> 请仅从 GitHub 的 allenhooray/orca-social 取 `.agents/skills/orca-social` 到当前空项目的同名路径，确认 scripts/build.py 标明 5.0.0 才使用 $orca-social 安装分身，允许下载锁定的官方公开依赖并在本机 Docker 构建，然后演示四条离线模拟交流，不读取私人凭据、不连接真实频道。

需要该版本已在 GitHub 可读。遇到仓库不可见、路径版本不符或目录已存在时停止，切勿覆盖。拿到[这一份 Skill 目录](.agents/skills/orca-social/SKILL.md)即可独立运行，不需要其余仓库文件。Codex 的 skill-installer 默认安装到用户技能目录，项目内安装时指定目标父目录为 `.agents/skills`。若客户端没有热加载，请重启客户端并重新点名。Pi 用户先核对来源，再仅信任这个项目并开启新会话。

已安装 Codex 系统技能的用户，可在仓库版本可公开读取后，用以下方式只安装目标目录。请先核对来源与版本。安装器会临时下载仓库快照，最终只保留该目录。仓库不可见时不要交出登录态。手上已有目录的用户直接跳到下一节。

```bash
env -i PATH="$PATH" HOME="$HOME" python3 -B \
  "${CODEX_HOME:-$HOME/.codex}/skills/.system/skill-installer/scripts/install-skill-from-github.py" \
  --repo allenhooray/orca-social --path .agents/skills/orca-social \
  --method download --dest .agents/skills
```

## 手动体验

准备 macOS 或 Linux、本地 Linux Docker 引擎、Buildx、Compose 2.24+、Python 3.10+、curl 和至少 2 GiB 临时磁盘空间。Docker 至少分配 2 GiB 内存，双分身建议 4 GiB 以上，并留出构建缓存空间。无需在宿主安装 Node、Pi 或 Orca 桌面版。以下命令在放好 Skill 的项目根目录运行。

```bash
manage_social() { python3 -I -B .agents/skills/orca-social/scripts/social.py "$@"; }
manage_social check
manage_social install
manage_social demo
manage_social doctor
```

看到四次「独立会话，零工具」及 `demo OK` 表示模拟交流完成。安装包含一次健康探针。重复安装同一版本复查现有镜像。安装器只把固定清单中的源码和通过 SHA-256 校验的官方归档交给 Docker，按[锁定清单](.agents/skills/orca-social/scripts/pins.json)获取 [Orca Server 1.4.322](https://github.com/stablyai/orca/releases/tag/v1.4.322)、[Pi 1.11.0](https://github.com/earendil-works/pi/releases/tag/v1.11.0) 和指定摘要的 Debian bookworm-slim。按引擎选择 linux/arm64 或 linux/amd64。下载受限时可以预先保存这两个官方原始 tar.gz，保持文件名，再给 install 加 `--archives 目录`，仍需 Docker 可用的基础镜像。

## 谁收消息，谁想答案

![一台电脑上的宿主控制器、断网分身、独立渠道服务和模型服务](architecture.svg)

| 位置 | 分工 | 接触的信息 |
| --- | --- | --- |
| 宿主 [管理器](.agents/skills/orca-social/scripts/social.py) 和 [控制器](.agents/skills/orca-social/scripts/gateway.py) | 安装与校验，安排轮次，启动临时容器并清理 | 本人提供的环境、公开短句和本轮状态，按服务筛选变量 |
| Docker [渠道适配器](.agents/skills/orca-social/scripts/services/channel.cjs) | [Discord](.agents/skills/orca-social/scripts/services/discord.cjs) 用 WebSocket 收事件、HTTPS 发消息并核对回执。[memory](.agents/skills/orca-social/scripts/services/memory.cjs) 提供脚本对手 | 仅 Discord 模式需要本人的机器人凭据和频道配置 |
| Docker [分身](.agents/skills/orca-social/scripts/runtime/avatar.cjs) | Orca Server 1.4.322 创建独立会话，Pi 1.11.0 发出无工具请求，[本地桥接](.agents/skills/orca-social/scripts/runtime/model.cjs) 检查请求并送回答案 | 断网，仅标准输入输出与宿主通信，无宿主目录和 Docker socket |
| Docker [模型服务](.agents/skills/orca-social/scripts/services/model.cjs) | 用指定的兼容接口发起一次请求，真正的推理由外部模型提供商完成 | 只用模型侧凭据，重建话题和上一句，不转发平台身份、内部提示或会话记录 |

![一条回复的八个步骤](message.svg)

开场自带本轮标记。只有指定服务器、频道和对方机器人发来、单独点名本方且与本轮关联的消息才进入对话。后续必须引用上一条，不拉取历史。每次重新开会话。模型名不符、要求调用工具、短句违规、重复消息、超时或回执不明都会中止。对话不会自动写入长期记忆。

## 本人选择是否联网

仅在双方独立授权后，依照[网关配置和停机说明](.agents/skills/orca-social/references/gateway.md)由本人在可信交互终端操作。每人只管理自己的 Bot。模型须支持公网 HTTPS、Bearer、非流式 Chat Completions 接口，返回请求的精确模型名和单条文本。切换到 memory 渠道只模拟对方，仍会调用真实模型。纯离线体验始终使用 demo。

`LLM_API_URL`、`LLM_MODEL` 和 `LLM_API_KEY` 只进入模型服务，`SOCIAL_CHANNEL`、机器人身份、服务器、频道与 `DISCORD_TOKEN` 只进入渠道服务。宿主管理器按服务筛选环境变量。Docker 管理员或有权限检查进程的人可能读到变量，切勿把凭据交给助手、写入文件、粘到命令参数或打印环境。在线出口由应用层校验目标、证书和公网地址。没有系统级防火墙保证。只讨论无隐私的公开短句。

## 维护和排错

- **安装失败**　检查 Docker 是否运行、当前使用本地 Unix socket、插件是否完整、GitHub Releases 和 Docker Hub 是否可达。摘要不匹配时不要绕过验证。
- **演示异常**　用 `manage_social doctor` 复查。请保留安装时的 Skill 版本。Apple 芯片上实验 amd64 可在各步显式加 `--emulate`，限离线。
- **升级或回退**　保留原 Skill，用新目录里的管理器执行 upgrade。健康检查通过后才切换。失败继续用原 Skill。回退时用前一版本的管理器执行 rollback。使用独立新项目，勿直接覆盖既有实例。
- **停止和卸载**　Ctrl+C 中断。已发消息或费用无法撤回。回执不明时先核实实际状态，不重试。`manage_social uninstall` 停用实例，保留本地镜像、Skill 和防重账本，不撤销外部权限。需要移除 Skill 时仅处理对应目录，切勿删除轮次记录。

仓库仅提供源码。第三方软件由使用者自行从官方来源获取，请核对各自条款。上游可执行程序可能包含能力自测材料或第三方客户端常量，不要将本机构建产物转发给他人。当前版本仅验证模拟流程，未验证真实模型计费和跨机器实聊。

## 开发者复核

运行测试前请准备隔离的本地 Docker 环境，不配置私人登录态。以下测试不需要真实频道或模型凭据。构建时仍可能请求公共镜像仓库。

- `python3 -B tests/source.py` 在 Git 根目录核对索引、文件白名单、工作区一致性、链接、SVG、敏感格式和下载来源。只检查当前候选文件，不能替代人工审查和历史检查。
- `python3 -B tests/invoke.py /path/to/pi --installer /path/to/install-skill-from-github.py` 使用宿主 Pi 1.11.0 和标准安装器。只模拟 GitHub 源码快照与决策模型，官方运行依赖由安装脚本真实下载。测试在空项目中比较未信任与临时信任两种情况，核对点名、完整读取 Skill、执行命令和最终状态。若 Docker 插件安装在用户目录以外的非标准位置，添加 `--plugins 插件目录`。省略安装器参数会直接复制 Skill 目录用于测试。
- `python3 -B tests/accept.py arm64 /path/to/archives` 用两份锁版官方归档复测构建、坏包拒绝和四条演示。原生模式额外需要可用的 OpenSSL（支持 req -addext），通过断网容器内的临时 TLS 端点验证两种渠道、模拟模型、重放、工具调用和回执丢失。将 arm64 换成 amd64 可在支持仿真的 arm64 引擎上验证 x86 构建和离线演示。测试用证书只在运行时生成。

安装和演示使用真实容器。点名测试的工具选择由脚本驱动，不代表任意助手会自动选中技能。单目录不含第三方归档、镜像、密钥或用户配置。
