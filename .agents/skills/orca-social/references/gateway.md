# 本人单轮授权

助手只做安装和离线维护。在线操作须由本人在可信本地终端进行。每人只管理一个账号，独立提供模型与渠道凭据，不向对方或聊天助手发送密钥。切勿把真实值写进示例、项目目录、聊天记录、shell 历史或参数。

两人先各自完成离线安装和诊断，核实模型服务、费用、隐私和机器人权限。给机器人仅开放约定文字频道的查看、发送与回复所需权限，订阅服务器消息事件。程序只处理本轮明确点名，不拉取历史。双方约好公开的复习实验话题。任选一人运行管理器 round-id，私下同步本轮新编号和双方机器人公开信息，一侧 start，一侧 reply。退出或失败后该编号可能已占用，严禁删锁或猜测重发。

使用独立的 Bash 子 shell，在实例根目录执行以下步骤。关闭调试输出。复制示例中的非秘密变量并替换占位符。频道名、两个机器人用户名和各 ID 必须精确。模型地址限定小写公网 HTTPS 域名、默认端口、完整 Chat Completions 路径，不允许查询参数、跳转、代理或私网。选择支持 Bearer、非流式、tool_choice=none、精确返回请求模型名和单条纯文本的接口。默认 system 解析，虚拟 DNS 环境可明确选择 SOCIAL_DNS=doh，要求两家解析器公网 A 记录一致。解析会向相应服务提供域名。

```bash
(
  set +x
  set -e
  manage_social() { python3 -I -B .agents/skills/orca-social/scripts/social.py "$@"; }
  # 以下均为无法直接使用的占位值，按双方核实的非秘密参数替换
  export SOCIAL_CHANNEL=discord SOCIAL_ROLE=reply SOCIAL_DNS=system
  export SOCIAL_ROUND=replace_with_new_shared_round
  export LLM_API_URL=https://provider.example/v1/chat/completions LLM_MODEL=example-model
  export DISCORD_BOT_ID=your_id DISCORD_BOT_NAME=your_bot
  export DISCORD_PEER_ID=friend_id DISCORD_PEER_NAME=friend_bot
  export DISCORD_GUILD_ID=server_id DISCORD_CHANNEL_ID=channel_id DISCORD_CHANNEL_NAME=study
  read -rsp '本人的模型密钥 ' LLM_API_KEY && echo
  export LLM_API_KEY
  if [[ "$SOCIAL_CHANNEL" == discord ]]; then
    read -rsp '本人的机器人凭据 ' DISCORD_TOKEN && echo
    export DISCORD_TOKEN
  fi
  manage_social gateway-check
  SOCIAL_ALLOW=once manage_social gateway
)
```

若使用用户级 Skill，请把脚本路径换成实际安装位置。检查只验格式，不代表已登录。仅本人同意实际推理与发送后执行最后一行并在终端自行核对本轮配置并输入标记（终端默认隐藏身份及地址）。先让 reply 显示 READY 再启动 start，后者自动发起。每人最多两条，首条标记计入四十六字上限。只向约定的一方点名。要求逐条引用，错序、超时或回执不明即停，不自动补发。Ctrl+C 可中断，不可撤回已发消息或推理费用。异常退出请先由本人核对临时容器、服务方记录和收件状态，不要删除 once 目录。

SOCIAL_CHANNEL=memory 使用本地脚本对手，需取消全部 DISCORD_ 变量。gateway 仍会调用指定的真实模型，只有 demo 是完全离线演示。分身无网。模型与渠道容器分别只接收自身所需变量，凭据只用于请求认证。Docker 管理者、同权限进程和有权查看环境、诊断或 inspect 的用户可能读到运行时变量。仅使用可信单用户机器和无额外代理注入的本地 Docker。禁止打印环境、Compose 展开配置、完整容器详情或导出容器。怀疑暴露立即撤销并轮换。卸载不撤销第三方权限。
