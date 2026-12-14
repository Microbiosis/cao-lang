# 平台实跑记录

本轮测试对象是 [caolib 0.3.0 / CAOX 16 字符版](https://github.com/Microbiosis/cao-lang/commit/34f9b3ce6b62b95ee5b3b9b11ae6fb1089fee843)。Linux 使用文档更新后的归档，测试用编译器、管理器和库文件均未发生变化。Windows 和 Linux 的仓库归档均通过 `SHA256SUMS` 核验。

| 环境 | 运行方式 | 原版输出用例 | 扩展输出用例 | 7 个库工具用例 | 库管理器 | 草语言虚拟机 |
|---|---|---:|---:|---:|---|---|
| Windows x86-64 | 实际 Windows 系统 | 11 | 139 | 1,081 | 通过 | 输出 `321` |
| Linux x86-64 | 原生运行 | 11 | 139 | 1,081 | 通过 | 输出 `321` |
| Linux ARM64 | QEMU 用户态运行 | 11 | 139 | 1,081 | 通过 | 输出 `321` |
| Linux RISC-V 64 | QEMU 用户态运行 | 11 | 139 | 1,081 | 通过 | 输出 `321` |

每平台 1,231 个输出用例覆盖原版全部 10 条、扩展全部 26 条指令，但不等同于穷尽所有输入。库管理器另外实测 `list`、`verify`、`pack`、`install`、`lock`、`build`、`expand`，包含拒绝覆盖、哈希不符和非法源码等失败路径。Linux x86-64 还枚举了全部 256 种双字符组合：36 种已定义，220 种保留组合均被拒绝。

## 交叉编译

四种主机分别把同一个库组合样例编译为四个目标，共 16 组。**同一目标由不同主机生成的机器码文件 SHA-256 一致**。各目标产物在对应系统或 QEMU 上执行，组合样例输出 `20`。

| 目标 | SHA-256 |
|---|---|
| linux-x64 | `4cabcb895a8a68ce2be431a65a0d329cba2888a7820a77d177caa20f8147dcde` |
| linux-arm64 | `2a824598ffdb7a9c8b6ba5e01d9f7e9b7d90f92524d262e85a3ba4f2d671f284` |
| linux-riscv64 | `0a6505c1d9ec6a8c239edb11b26acf1bc6d6b1f03fb67cc4c7a23512f786df71` |
| win64 | `54eb13aa6c4090bb1a4a07b73a21d291746821f1df9e1231c36b07acfc864845` |

## 自举区分

本轮重新运行了原生 Linux x86-64 的 G0 → G1，两代字节一致。四平台 G0 → G3 是[历史自举记录](bootstrap-three-rounds.txt)，其中 Windows 采用 PE/WinAPI 验证环境；本轮 Windows 实机功能验收不等于重新做了三轮 Windows 自举。ARM64 和 RISC-V 的仿真也不等于实体板实测。
