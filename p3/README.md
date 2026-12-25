# Orca Social 3.0.0 · 本地离线评估

[中文快速指南](QUICKSTART.md) · [许可与分发限制](NOTICE.md) · [项目 Skill](skill-3.0.0/SKILL.md)

完整包包含项目级 Skill、使用指南、锁版清单、Compose、Docker 镜像归档、系统包名录和声明。下载或解包后无需重新构建。实际交付文件只在本机 dist 下。当前验收范围是独立部署和断网模拟。线上授权及双机互聊保留为独立阶段。

新版见 [3.1.0 单侧网关和离线验收](v31/README.md)。本页保留 3.0.0 的使用及复现步骤。

## 先核验制品

测试公钥 PEM 文件 SHA-256 应由可信的独立渠道核对，值为 `4f7f2ad6cdbe98370ba0e4126565746175e790e476b5e4400041aba658a18dce`。本次使用内存中临时生成的本地评估签名，不代表正式发布者身份，不保留私钥。未取得独立可信指纹时，仅凭同一目录内的签名不能证明来源。

在本地 dist 目录执行。仅持有一个包时单独对照签名清单中的对应摘要。先核验再解压到空目录。不要从未核验的包加载 Skill。

```sh
shasum -a 256 evaluation.pub
openssl dgst -sha256 -verify evaluation.pub -signature SHA256SUMS.sig SHA256SUMS
shasum -a 256 -c SHA256SUMS
```

完整包打开成项目后可以直接说「使用 $orca-social 在当前项目离线安装我的分身并演示四轮模拟交流」。宿主 Skill 能操作本地 Docker。只在用户信任的独立项目中使用，不在群消息、容器或模型输出中执行。调用和维护步骤见快速指南。

## 本地构建与再验收

只在干净的源码副本和本地 Docker 引擎运行。需要标准 Python 3.10+、curl、Docker Buildx 和 Compose。构建需要访问官方来源。按平台下载并校验指定版本的 [Orca Server](https://github.com/stablyai/orca/releases/tag/v1.4.322) 和 [Pi](https://github.com/earendil-works/pi/releases/tag/v1.11.0)，Debian 采用平台清单摘要。复用 P1/P2 独立会话与通信适配器。Docker 只接收白名单文件，构建步骤无网络，使用服务端随附 Node，不额外安装开发工具。amd64 构建保留原生时限，仅在显式跨架构模拟时放宽等待。

在仓库根运行，设置临时 Docker 配置以隔离本机账号。以下插件位置适用于本机 Docker Desktop，Linux 使用已安装的系统插件。已有同名标签时先检查归属，不自动覆盖。已有正式交付目录不要原地重打包。两次重建可核对输入及层摘要，不保证不同 Docker 版本的归档字节或一次性签名完全相同。

```sh
mkdir -p p3/.work/docker/cli-plugins
export DOCKER_CONFIG="$PWD/p3/.work/docker"
for plugin in docker-buildx docker-compose; do
  ln -s "/Applications/Docker.app/Contents/Resources/cli-plugins/$plugin" "$DOCKER_CONFIG/cli-plugins/$plugin"
done
python3 -B p3/build.py arm64 amd64
python3 -B p3/package.py
python3 -B p3/seal.py
python3 -B p3/accept.py
```

[构建器](build.py) 锁定输入，[打包器](package.py) 生成版本清单和 Skill 的受信摘要表，zip 时间及权限固定。锁版快照见 [arm64](locks/arm64.json) 和 [amd64](locks/amd64.json)。更改上游版本时重新生成系统包清单和许可、复核依赖，不复用旧声明。维护脚本只接受已知清单，校验文件集合、常规文件、长度、逐项摘要、镜像 ID、层和架构。若需下一个版本，先核验同时认可旧版与新版的维护 Skill，再运行升级。当前只支持状态和协议格式 1。

[维护验收](accept.py) 需原生 arm64，使用本地生成的兼容候选版和最终包。将各完整 ZIP 解到独立空目录后可用 `python3 -B p3/audit.py 解包目录` 做基础隐私扫描，安装前执行。正式分发前还需单独完成完整安全和许可审计。
