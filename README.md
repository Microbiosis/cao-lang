# 草语言 Cao 2.5.1

草语言是探索极简语法、自举、原生机器码与标准库扩展的**娱乐性 / 实验性编程语言**。当前编译器以草语言自身实现前端、中端和机器码后端，直接生成 ELF 或 PE，不以 C、LLVM 或 Zig 作为日常编译后端。高级功能通过标准库、ABI 和独立工具链扩展，而不是不断增加专用语法。

## 快速开始

16 个合法字符、36 条基础与复合指令；普通源码使用 `.cao`，允许完整指令之间的 ASCII 空白。最小示例 `草·？艹` 输出 1。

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

两个示例均输出 `20`。带库源码使用 `曹操` 调用原生 ABI 方法，由锁定绑定声明决定调用目标。见 [Cao16 语法](docs/CAO16.md)、[原生库调用](stdlib/link/README.md)。

## 当前能力一览

| 平台 | 原生编译与链接 | 已核验的构建范围 |
|---|---|---|
| Linux x86-64 | ELF64；标准库、静态第三方多对象及原生静态归档选择、受限动态链接 | 空 PATH 双代（83 链接工具产物、24 工作区产物）；2–4 对象支持归档组合锁；最多八个动态导入与八个 DSO |
| Linux ARM64 | ELF64；原生锁定静态链接 | 匹配架构 QEMU；应用、标准库与多个独立包；可写/只读/BSS、跨包数据重定位 |
| Linux RISC-V64 | ELF64；原生锁定静态链接 | 同 ARM64，匹配架构 QEMU 实跑 |
| Windows x64 | PE32+；COFF、标准库与受限第三方多对象 | 2026-12-23 原生 Windows OS 空 PATH 双代重建，2–8 对象可写节、带库构建及升级 |

ARM64/RISC-V64 最新原生管理路径可从 3–16 个明确选择的独立对象片段生成对象及组合锁（同一个锁定包可包含多个片段），无需手工拼对象包。16 个独立包的原生构建、升级、旧锁复建均通过（35 → 36，旧锁 35）。七包以及六包七片段实跑中，只升级数据包即可使结果 89 → 90，旧锁仍复现 89。所有平台均有明确功能边界；不将部分 ABI、QEMU 或字节级重建称为通用链接或整个仓库完全自举。

## 架构

```text
草语言源码
  └─ 原生编译器：解析 Cao16 → 中端降级与优化 → 机器码后端
       ├─ 普通编译 → ELF64 / PE32+
       └─ 带库编译 → ABI 绑定 → 原生链接与镜像写出
库包 / 工作区 → 依赖解析 → 源码、ABI 与对象锁 → 原生构建
                        └─ 标准库及独立第三方提供者
```

目前独立编译器是精简的单体前/中/后端，早期 TypeScript 微内核是历史宿主，并非当前编译器的运行依赖。标准库提供数值、类型、函数、管道、协程、异步、并行、张量及几何等实验能力，具体方法及平台覆盖以契约和实际验证为准。

## 文档与复现

- [当前能力、平台验收与缺口](docs/STATUS.md) · [架构与自举](source/README.md) · [项目演进](docs/HISTORY.md)
- [标准库](stdlib/README.md) · [ABI 数据契约](stdlib/native/SPEC.md) · [原生库管理及一键构建](stdlib/manager/README.md)
- [Linux x86-64 原生构建入口](native-toolchain/driver/README.md) · [ARM64/RISC-V64 原生 SDK](verification/workspace-replay/README-target.md) · [Windows 多对象 COFF](verification/fixtures/win64-coff-provider/MULTI-LINK.md)
- [摆脱外部依赖的验收标准](docs/BOOTSTRAP-DEPENDENCIES.md) · [迁移边界](docs/NO-COMPAT.md) · [CVM2 虚拟机](examples/vm/README.md)

发行包根目录可执行 `./linux-x64/cao verify-dist SHA256SUMS`；Windows 用 `.\win64\cao.exe verify-dist SHA256SUMS`。此处的发行完整性工具区别于 `bootstrap/<target>/cao` 编译器；不需要安装外部哈希工具。

许可证：[MIT](LICENSE)。
