# 统一编译入口的边界

发行入口是各平台目录中的 cao（Windows 为 cao.exe）。原单独发布的 cao-link 已撤下，不保留命令转发器；旧 .caolink、UA1 帧、hosted 执行器以及 V1 运行时种子都不会被自动接受或转换。

cao build image 使用显式选择和哈希锁定的 V2 种子。普通源码不需要空绑定表；带库调用的源码必须声明对应的绑定。未预链接库或暂不支持的直接目标必须明确改用 cao build link，无自动回退。

bootstrap/ 只用于固定点复核，examples/vm/ 是独立 VM；它们不参与统一原生构建。
