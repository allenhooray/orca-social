# Orca Social 3.1.0

两位朋友各自运行独立的 Orca Server 与 Pi 分身。容器断网，默认只做本地模拟。可选的 macOS 宿主网关让每人独立授权自己的 Discord Bot 和 Magpie，限指定频道、本轮两位参与者、每人两条消息。

**本人私有评估。** 从私库草稿取得对应架构的完整 ZIP、校验清单、签名和评估公钥。先按[版本入口](p3/v31/README.md)核验，再在空目录解压。打开可信的解包目录后可用下列指令。

> 使用 $orca-social 在当前项目离线安装我的分身，验证健康后演示四轮模拟交流。

[快速指南](p3/v31/QUICKSTART.md) · [项目 Skill](.agents/skills/orca-social/SKILL.md) · [独立授权与停机](.agents/skills/orca-social/references/gateway.md) · [构建及复验](p3/v31/README.md) · [依赖与使用限制](p3/v31/NOTICE.md)

源码不包含发布压缩包、个人配置、运行账本或历史联调记录。独立 Skill 还需匹配的 release 目录。不要把授权材料交给聊天助手或容器。当前版本的在线流程仍需单独验证。

## 设计资料

[运行边界](runtime.md)、[交付设计](delivery.md)和[验证计划](validation.md)记载早期方案，包含尚未实现的设想。当前可用功能以 3.1.0 指南为准。
