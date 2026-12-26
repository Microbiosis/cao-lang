# 草语言 Cao 2.5.1

草语言是一门实验性、娱乐性的极简编程语言，使用 16 个字符、36 条核心指令及 1 条通用 ABI 调用指令。它以自举、直接生成机器码和标准库扩展为设计目标。

## 快速开始

`草·？艹` 输出 `1`。源码扩展名为 `.cao`，完整指令之间允许 ASCII 空白。

Linux x86-64：

```sh
./bootstrap/linux-x64/cao linux-x64 examples/sixteen.cao ./hello
./hello
```

Windows x64（PowerShell）：

```powershell
.\bootstrap\win64\cao.exe win64 .\examples\sixteen.cao .\hello.exe
.\hello.exe
```

示例均输出 `20`。完整语法见 [Cao16 语言规范](docs/CAO16.md)及 [EBNF 形式文法](docs/cao16.ebnf)。

## 架构

```text
草语言源码 → 前端 → 中端 → 机器码后端 → ELF / PE
                                 ↑
库包 → 依赖解析 → ABI 与对象锁 → 原生链接器
```

编译器由草语言实现，采用精简的单体架构：前端解析源码，中端降级与优化，原生后端编码机器指令并封装 ELF64 或 PE32+。标准库通过统一 ABI 扩展数值、类型、函数、并发、张量和几何等能力。

| 目标 | 当前能力 | 验收环境 |
|---|---|---|
| Linux x86-64 | 原生编译、锁定静态多对象及受限动态链接 | Linux 实机 |
| Linux ARM64 | 原生编译、锁定静态多对象 | QEMU |
| Linux RISC-V64 | 原生编译、锁定静态多对象 | QEMU |
| Windows x64 | 原生编译、COFF 多对象、命名 DLL 导入及 DIR64 | 旧版 Windows 实机；新版 Linux Win64 ABI |

各平台的自举范围、能力边界与验收证据见 [当前状态](docs/STATUS.md)。

## 仓库结构

| 目录 | 职责 |
|---|---|
| `source/` | 编译器、原生工具源码及可读开发参考 |
| `bootstrap/`、`seed/` | 初始编译器与种子 |
| `native-toolchain/` | 原生链接、库管理及 SDK 工具 |
| `stdlib/` | 标准库、ABI 契约与包格式 |
| `examples/` | 示例程序、虚拟机 |
| `verification/` | 测试、参考生成器与验收回执 |

GitHub 的语言统计尚未识别 `.cao`。Python 用于开发与验收，Zig 用于构建现有 `caolib`。

## 文档

- [语言规范](docs/CAO16.md) · [EBNF](docs/cao16.ebnf) · [架构与自举](source/README.md) · [当前状态](docs/STATUS.md) · [历史](docs/HISTORY.md)
- [标准库](stdlib/README.md) · [ABI](stdlib/native/SPEC.md) · [库管理](stdlib/manager/README.md)
- [Linux x86-64](native-toolchain/driver/README.md) · [ARM64/RISC-V64](verification/workspace-replay/README-target.md) · [Windows x64](verification/fixtures/win64-coff-provider/MULTI-LINK.md)

发行文件校验：`./linux-x64/cao verify-dist SHA256SUMS`，Windows 使用 `.\win64\cao.exe verify-dist SHA256SUMS`。

许可证：[MIT](LICENSE)。
