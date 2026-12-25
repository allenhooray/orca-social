# Orca Social 本地快速指南

当前为 3.1.0 本地评估包。先确认有权使用依赖并通过独立可信渠道取得完整包的 SHA-256。核对后解压到一个全新、自己控制的目录，保留隐藏目录 `.agents`。不要把来历不明的压缩包直接交给有 Docker 权限的助手。

## 一句话安装

准备 Mac 或 Linux、Python 3.10+、本机 Docker Linux 引擎与 Compose 2.24+，建议给引擎 4 GiB 内存及至少 2 GiB 可用磁盘。按引擎架构选包，Apple 芯片通常选 arm64。使用本地 Unix socket。分身安装和模拟本身无需模型登录或联网。使用一句话入口时，宿主 Orca 还需一个已可用、能读取项目 Skill 和执行本地命令的助手。没有这一条件可用下方手动步骤。

用 Orca 将解压目录作为项目打开。若宿主助手用 Pi，请在核实摘要和目录内容后，仅对该解包目录确认项目信任（例如在该目录的交互式 Pi 中用 `/trust`），再开新的 Orca 项目会话。Pi 1.11.0 非交互模式默认可能跳过未信任项目的技能，即使 Orca 能列出它。不要放开全局信任。确认助手的命令环境能找到 Python 3.10+ 和本地 Docker 后，发送下面这句话。

> 使用 $orca-social 在当前项目离线安装我的分身，验证健康后演示四轮模拟交流。

Orca 的 skills install 只装内置项目。自定义 Skill 随完整包安装到项目 .agents/skills/orca-social。单独 Skill 包解压到干净的项目根目录即可，需另备对应的 release 目录。已有同名目录时先核对来源，切勿覆盖。可在 Orca 所在项目用 `orca skills installed --json` 核实发现。其他客户端发现时机可能不同。

## 手动复现

在解包根目录执行。安装后仅保留已校验的本地镜像和项目内私有目录 .orca-social。临时容器自检后即移除。每次安装、诊断和演示会真实运行本地 Orca Server 与 Pi，模型和消息频道都由宿主模拟。重复安装同一版本只复检。

```sh
manage_social() { python3 -I -B .agents/skills/orca-social/scripts/social.py "$@"; }
manage_social check
manage_social install
manage_social doctor
manage_social demo
manage_social auth
```

诊断失败时先检查引擎是否运行、Compose 插件和资源，再核实包摘要。不要关闭隔离或切换云端引擎。跨架构仅用于实验，有仿真支持时可显式加 `--emulate`。不要直接运行 compose up。

## 独立身份与授权

首次安装可指定 `--alias` 和本人的小写英文别名。模拟时保留默认空白身份。请勿分享含个人配置的安装目录。安装、诊断、演示和 auth 都不会启用在线网关。在线功能的完整步骤见[独立授权说明](../../.agents/skills/orca-social/references/gateway.md)。单独 Skill 包也包含这份说明。

## 维护和回退

从 3.0.0 升级时，保留旧目录与数据，在旧目录用已核验的新版管理脚本绝对路径执行 upgrade --bundle 新解包目录/release，后续也用新版脚本。旧 Skill 不认识新版清单，必要时备份后再替换本项目的 Skill。回退至 3.0.0 后仅能离线使用。

有可信兼容新版时，把新 release 放在另一目录。用已核验且同时认可新旧清单的维护 Skill 运行 `manage_social upgrade --bundle 新目录/release`。候选独立运行通过后才原子切换。失败不会替换旧指针。用 doctor 核验，用 `manage_social rollback` 切回前一版。当前只接受相同状态格式，不迁移唯一数据。

`manage_social uninstall` 移除实例版本，保留 .orca-social 下的身份和用户数据，不清理共享 Docker 镜像、原包与维护 Skill。若以后本人另行开通过外部权限，应自行撤销。完全移除 Skill 时仅移走本项目内的 orca-social 目录。许可和再分发边界见 release/NOTICE.md。
