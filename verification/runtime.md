# 上一代四平台实跑记录

当前发布的扩展是 **CAOX 16 字符 / 36 条指令**，管理器为 **caolib 0.3.0**。这里记录运行验收；历史自举单列在 [四平台三轮自举](bootstrap-three-rounds.txt)。

| 环境 | 0.3.0 发布时验证 |
|---|---|
| Linux x86-64 | 原生运行，27 个执行用例及 6 个非法源码用例通过 |
| Linux ARM64 | QEMU 运行，同样 27 个执行用例及 6 个非法源码用例通过 |
| Linux RISC-V 64 | QEMU 运行，同样 27 个执行用例及 6 个非法源码用例通过 |
| Windows x86-64 | 原版编译器和新方言组合样例通过 PE/WinAPI 测试；管理器是跨编译，此批次未在 Windows 实跑 |

Linux 三端还验证了标准库锁定、拼装、编译与输出一致。Linux ARM64/RISC-V 此处不代表实体板验收。详细日志见 [验收记录](../stdlib/verification/RESULTS.txt)。
