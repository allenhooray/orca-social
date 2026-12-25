# 本地评估包使用范围

2026-12-25。仅供本机私有评估，不包含任何账号、模型服务授权或分享链接。当前没有对外分发授权，不公开上传或转发。以下是物料核对记录，未完成全部第三方再分发审查。

| 组件 | 版本和来源 | 声明与限制 |
| --- | --- | --- |
| Orca Server | [1.4.322](https://github.com/stablyai/orca/releases/tag/v1.4.322) | 对应标签的 MIT 文件随附为 Orca-MIT，保留版权和许可。镜像中保留服务端 LICENSE、runtimes/NODE-LICENSE 及 ripgrep 的声明 |
| Pi | [1.11.0](https://github.com/earendil-works/pi/releases/tag/v1.11.0) | 对应标签的 MIT 文件随附为 Pi-MIT，保留版权和许可。尚未独立穷举打包运行时和所有传递依赖 |
| Debian | [bookworm-slim](https://hub.docker.com/_/debian) | 按目标架构钉住清单摘要。随包 sbom 文件列出 dpkg 包与版本，镜像保留系统许可材料。按各包 copyright 及 [Debian 许可说明](https://www.debian.org/legal/licenses/) 逐项复核，含 GPL、LGPL 等组件须核对对应源码提供、修改和通知义务。未附完整源码包 |
| 宿主依赖 | Docker Engine / Desktop、Compose、Python、Orca 客户端 | 不随包分发，各自安装并确认使用条款。Docker Desktop 是否收费由使用者依据自身情况判断 |
| 线上能力 | Discord、Magpie、模型提供方 | 本包不附服务或登录资料。后续须独立核对服务条款、机器人权限、模型输出展示、隐私及费用，不以项目许可推定线上权利 |

未进行完整 CVE、地域或商业分发审计。对外提供镜像、Skill 或源码前需取得项目所有者许可，复核各上游的具体制品和附带版权，按要求提供完整对应源码或适用的书面要约。无法确认二进制分发权时，改由各方从官方来源核验并自行构建。本项目没有授予额外的转授权。

## 3.1.0 宿主网关

仅宿主使用 [websockets 15.0.1](https://pypi.org/project/websockets/15.0.1/) 纯 Python wheel，未修改。随附的 wheel 内含 BSD 三条款声明，另见 Skill 的 scripts/vendor/websockets-LICENSE。网关不含 Discord 或 Magpie 账户、授权及应用程序。MAGPIE 必须由本人独立安装。镜像与 3.0.0 相同，原审查范围和分发限制不变。
