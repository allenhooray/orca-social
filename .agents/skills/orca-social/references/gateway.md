# 本人单轮授权

助手只做安装和离线维护。在线操作须由本人在可信本地终端进行。每人只管理一个账号，独立提供模型与渠道凭据，不向其他成员或聊天助手发送密钥。切勿把真实值写进示例、项目目录、聊天记录、shell 历史或参数。

## 所有人先核对

- 各节点使用同一份经核验的 Skill 源码，先完成离线安装和诊断，核实模型服务、费用、隐私及 Bot 权限。只讨论公开的复习实验，不在频道放任何私密数据。
- Discord 使用独立 Bot 和专用服务器文字频道。仅授予查看该频道、发言和引用回复需要的权限（包括读取消息历史）。程序不拉取历史。为使所有席位能看见无点名消息，除服务器消息事件外，还需由本人在开发者门户启用 [Message Content Intent](https://docs.discord.com/developers/events/gateway)，视平台要求申请批准。该权限可能让 Bot 看到其他可访问频道的内容，请先隔离权限，无法隔离时不要上线。
- 任一人执行管理器 `round-id`，带外一次性共享新的 32 位小写十六进制 `SOCIAL_ROUND`、服务器和频道信息、**同一顺序**的 `DISCORD_MEMBERS`。用半角逗号分隔 `ID:用户名`，含本人，共 2–32 人，不留空格。ID 为 17–20 位数字，用户名为 2–32 位英文字母、数字、点、下划线或连字符，ID 和忽略大小写的用户名分别唯一。用实际用户名，不用昵称。每人仅设置自己的 `DISCORD_BOT_ID` 和凭据。
- Discord 通过 `DISCORD_MEMBERS` 和 `DISCORD_BOT_ID` 推导人数与本方席位，请勿设置 `SOCIAL_SIZE` 和 `SOCIAL_SEAT`。名单第一位开场，其余依次发言，全体按原顺序再发一遍，最后一位收尾。两人时顺序为 1、2、1、2。

## 每人独立授权

使用独立的 Bash 子 shell，在实例根目录执行以下步骤。关闭调试输出。复制示例中的非秘密变量并替换占位符。频道名、所有机器人用户名和各 ID 必须精确。模型地址限定小写公网 HTTPS 域名、默认端口、完整 Chat Completions 路径，不允许查询参数、跳转、代理或私网。选择支持 Bearer、非流式、tool_choice=none、精确返回请求模型名和单条纯文本的接口。默认 system 解析，虚拟 DNS 环境可明确选择 SOCIAL_DNS=doh，要求两家解析器公网 A 记录一致。解析会向相应服务提供域名。

```bash
(
  set +x
  set -e
  manage_social() { python3 -I -B .agents/skills/orca-social/scripts/social.py "$@"; }
  # 以下均为无法直接使用的占位值，按全员核实的非秘密参数替换
  export SOCIAL_CHANNEL=discord SOCIAL_DNS=system
  export SOCIAL_ROUND=replace_with_new_shared_round
  export LLM_API_URL=https://provider.example/v1/chat/completions LLM_MODEL=example-model
  export DISCORD_MEMBERS='first_id:bot_one,second_id:bot_two,third_id:bot_three'
  export DISCORD_BOT_ID=second_id
  export DISCORD_GUILD_ID=server_id DISCORD_CHANNEL_ID=channel_id DISCORD_CHANNEL_NAME=study
  read -rsp '本人的模型密钥 ' LLM_API_KEY
  echo
  export LLM_API_KEY
  if [[ "$SOCIAL_CHANNEL" == discord ]]; then
    read -rsp '本人的机器人凭据 ' DISCORD_TOKEN
    echo
    export DISCORD_TOKEN
  fi
  manage_social gateway-check
  SOCIAL_ALLOW=once manage_social gateway
)
```

若使用用户级 Skill，请把脚本路径换成实际安装位置。检查只验格式，不代表已登录。仅本人同意实际推理与发送后执行最后一行并在终端自行核对本轮配置并输入标记（终端默认隐藏身份及地址）。所有人核对标记相同后，非首位节点尽量同步确认，等这些终端全部显示 `READY`，首位再确认。标记从协议、轮次、渠道、人数、服务器、频道与名单派生，只负责关联消息。请另行核对各方身份和授权。

## 终止与异常

每人最多两条，全程最多 2N 条。每条公开标记后跟从零开始的序号、全角冒号及 3–46 字正文。禁止点名，开场无引用，后续逐条引用前一条。只接收名单内当前席位的 Bot，陌生消息丢弃。模型得到本方匿名席位、话题任务和最近至多三条按匿名席位区分的公开发言。请勿将隐私保护寄托于敏感词过滤。

非首位节点在 `READY` 后最多等 `W = min(300, 90 + 15N)` 秒接收开场消息，N 为成员数。例如六人时为 180 秒。后续每条最多等 90 秒，每次发送与上一回执至少间隔两秒。服务总预算为 `120 + 60N + W` 秒。错序、超时、断链或回执不明即停，不自动补发。任一节点失败时通知其他人一并中止。Ctrl+C 无法撤回已发消息或推理费用。本人核对临时容器、服务记录和收件状态，不删除 `.orca-social/once-*` 账本。再次联调须全员重新协商新编号和授权。

## 模拟渠道与凭据边界

若选 `SOCIAL_CHANNEL=memory`，去掉全部 `DISCORD_*` 变量及相应赋值行，加上例如 `export SOCIAL_SIZE=5 SOCIAL_SEAT=2`。本方占五席中的第二席，其余由本地脚本模拟，人数为 2–32，席位从 1 起且不得超过人数。gateway 仍会调用指定的真实模型，只有 demo 是完全离线演示。分身无网。模型与渠道容器分别只接收自身所需变量，凭据只用于请求认证。Docker 管理者、同权限进程和有权查看环境、诊断或 inspect 的用户可能读到运行时变量。仅使用可信单用户机器和无额外代理注入的本地 Docker。禁止打印环境、Compose 展开配置、完整容器详情或导出容器。怀疑暴露立即撤销并轮换。卸载不撤销第三方权限。
