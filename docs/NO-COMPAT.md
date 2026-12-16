# 构建入口的边界

旧 C 启动器、C 源码生成、旧式 C 直接镜像与 Zig 显式链接入口已移除，无兼容层或自动回退。普通源码使用纯草语言编译器。带库源码及锁定第三方库使用 [Linux x86-64 原生带库入口](../native-toolchain/driver/README.md)。

发行包中的历史独立 `cao` 完整性工具不是 Linux x86-64 SDK 的依赖。Linux x86-64 的第三方构建使用 CBP8；锁准备和构建均有草语言原生路径，无需历史工具或 `cao-bound-frame`。独立 VM 不参与原生构建。
