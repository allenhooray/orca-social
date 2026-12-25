# Orca Social 3.1.0 · 本地评估

[快速指南](QUICKSTART.md) · [独立授权](../../.agents/skills/orca-social/references/gateway.md) · [使用与分发限制](NOTICE.md)

**使用入口**　按 Docker Linux 引擎架构选择本目录 `dist/` 下的完整 ZIP。确认来源、校验后解到空目录，保留隐藏目录。先阅读包内 QUICKSTART.md，再用 Orca 打开解包根并仅信任这个项目。可向已有本地工具权限的助手发送「使用 $orca-social 在当前项目离线安装我的分身，验证健康后演示四轮模拟交流。」不需要克隆仓库。只有独立 Skill ZIP 时，另需同版 release 目录。

**本机评估公钥文件 SHA-256** 为 `4eb4646edd5ed7f7e02e3f9e57654f69d21250703f24128ecbbe8d2df5fbb27c`。正式使用前通过独立可信渠道比对。公钥和压缩包若来自同一未知来源，验签不能证明发布者身份。签名使用临时评估密钥。仅限本人评估，未经另行授权不得转发或公开发布。

在 dist 下核验完整清单。只有单份包时对照已验签清单的对应行。

```sh
shasum -a 256 evaluation.pub
openssl dgst -sha256 -verify evaluation.pub -signature SHA256SUMS.sig SHA256SUMS
shasum -a 256 -c SHA256SUMS
```

**默认断网模拟。** 新增宿主侧一次性网关，配置检查也是离线的。在线入口要求双方各自准备独立 Bot 和本人 Magpie 授权、明确本轮配置并手动在终端确认。分身始终断网。在线入口只支持原生架构的 macOS 宿主，未进行实网验收。

## 维护者复验

把私库评估草稿的六份文件放入 `p3/v31/dist/` 后，在仓库根执行。要求 Apple 芯片、Docker Desktop、本机 Orca 1.4.322、Python 3.12+ 与 OpenSSL。测试使用临时配置，进程仅可走回环和本机 Docker 接口。测试夹具不随包分发。

```sh
python3 -I -B p3/v31/verify.py
python3 -I -B p3/v31/test_v31.py dual
python3 -I -B p3/v31/test_v31.py lifecycle
```

点名复验先在干净工作目录获取官方宿主 Pi 和 orcad 依赖。准备完成再串行执行模拟验证，确保宿主不会休眠。模拟助手按明确点名调用工具，不验证真实模型自主选择。

```sh
mkdir -m 700 p3/.work
curl -q -fLsS https://github.com/earendil-works/pi/releases/download/v1.11.0/pi-darwin-arm64.tar.gz -o p3/.work/pi.tgz
python3 -I -B p3/verify_invocation.py --prepare
python3 -I -B p3/v31/verify.py --invoke
python3 -I -B p3/v31/verify.py --invoke --emulate
```

## 从源码构建

只在独立干净副本中构建。不需要下载旧 ZIP。按[构建环境说明](../README.md)准备本地 Docker、Buildx 和临时配置，执行以下两条命令。不要覆盖已校验的签名制品。

```sh
python3 -B p3/build.py arm64 amd64
python3 -B p3/v31/package_v31.py --from-build
```

[打包器](package_v31.py) 读取本地构建结果，生成清单、宿主组件摘要、Skill 受信摘要表和新评估签名。省略 `--from-build` 时仅复用匹配固定摘要的旧评估包。宿主依赖 [websockets 15.0.1](https://pypi.org/project/websockets/15.0.1/) 通用 wheel 及许可随 Skill 提供。构建器和归档格式可能影响镜像摘要。任何重建版本都须另行复核依赖清单、受信摘要和签名公钥，不能沿用本次签名或把不同镜像作为本次附件。
