# 构建入口的边界

旧 C 启动器、C 源码生成、旧式 C 直接镜像与 Zig 显式链接入口已移除，无兼容层或自动回退。普通源码使用纯草语言编译器。带库源码及锁定第三方库使用各目标的原生入口：[Linux x86-64](../native-toolchain/driver/README.md)、[ARM64/RISC-V64](../verification/workspace-replay/README-target.md)、[Windows x64](../verification/fixtures/win64-coff-provider/MULTI-LINK.md)。超出所支持 ABI 或重定位范围则拒绝，不回退。

发行包中的历史独立 `cao` 完整性工具不是 Linux x86-64 SDK 的依赖。Linux x86-64 的第三方构建使用 CBP8；锁准备和构建均有草语言原生路径，无需历史工具或 `cao-bound-frame`。独立 VM 不参与原生构建。

现存可读 C/汇编参考、Zig caolib 与测试脚本不等于兼容层：原生路径独立运行和重建；完整 caolib 自举仍待完成。见 [平台状态](STATUS.md)。
