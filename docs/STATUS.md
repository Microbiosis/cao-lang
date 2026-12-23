# 草语言：当前实现与验收范围

更新：2026-12-23。对应原生工具链基线 [3441126](https://github.com/Microbiosis/cao-lang/commit/34411264725d3e8cfebc763fbc0cb01054ff4b2d)。语言名称是“草语言（Cao）”。本项目仍是娱乐性研究项目，不承诺生产级通用编译器或操作系统兼容。

## 1. 架构与自举

- 源码：`source/compiler.cao` 是现行编译器主源码，`source/runtime/*.cao` 是原生 SDK 工具/种子的构建源码，`bootstrap/<target>/cao[.exe]` 是可执行首代编译器，`examples/vm/` 是独立虚拟机。
- 编译器内部统一完成前端解析、中端降级/优化、原生后端编码；不使用 C 输出、LLVM 或外部汇编器作为普通编译路径。原生工具按 ABI、锁、对象解析、链接和构建调度分工。
- 编译器自举、SDK 工具字节重建、依赖管理与带库应用端到端复现是不同验收项。部分原生工具的草语言源码是机器码 emitters；可读的 C/汇编开发参考仍存在，但不参与受验收的原生重建和应用构建。不能据此声称所有高层实现都已用草语言改写。

## 2. 平台矩阵

| 能力 | Linux x86-64 | Linux ARM64 / RISC-V64 | Windows x64 |
|---|---|---|---|
| 普通编译 | ELF64，原生 | ELF64，匹配架构 QEMU | PE32+，原生 Windows |
| SDK 双代重建 | 83 项链接目录、24 项工作区产物双代一致；组合工作区实跑 | 原生编译器及十工具的静态 SDK 验收；最新两代链接器逐字节一致（QEMU） | 2026-12-23 实机，G1/G2 各 12 产物一致 |
| 静态多对象 | 同提供者 ABI，2–4 对象；总载荷 16 KiB | 应用、标准库和 provider 固定角色；总计 3–16 ELF | 2–8 COFF，对象组合 CMX1 |
| 数据节 | RX、RO、RW、BSS，受限重定位 | RO/RW/BSS、独立纯数据包、跨节及跨对象 PREL32 | 独立 RW/NX 与 BSS，受限 .text/.rdata/.data/.bss |
| 动态链接 | 最多 8 导入与 8 DSO，含数据/GNU 版本；使用宿主 ELF 装载器 | 未支持通用动态链接 | 未支持通用 DLL 导入 |
| 一键锁定构建 | 原生解析、锁定工作区、带库构建入口；caolib 可作为调用方 | 原生 SDK 直接解析、锁定、分别编译包、组合对象和链接 | 已核验原生依赖解析、工作区构建及带库锁重放；固定标量对 ABI |
| 实机证据 | Linux x86-64 原生 | QEMU 实跑，不是实体板卡 | Windows 10.0.26300 AMD64 实机；[独立验收回执](../verification/windows-x64-coff-acceptance-20261223.json) |

Windows 回执的 G1/G2 12 个 SHA-256 均与当前发行中的对应工具相符。它不代表之后更新的所有仓库文件都在 Windows 上重新验证。

## 3. 原生库管理与 ABI

当前有两层：

1. `caolib` 是现有完整离线源码包管理命令，发行版仍由 Zig 构建。它的部分能力可以调用独立的原生工具。
2. 原生 SDK 的工作区路径可以自己解析依赖、验证源文件、编制锁并构建应用。ARM64/RISC-V64 可分别编译独立包的 emitter，再自动构造 CMR1 对象组合；CMS1 记录经过验证的每个源片段长度与哈希，CBL3 锁定源账本、ABI 和组合对象。选择顺序仍为显式 `use`：应用、标准库、provider、补充包。包纯数据也可参与，无须伪造函数。同一包版本可提供多个独立命名片段，包只锁一次，各片段分别哈希、编译和验锁，拒绝重复的包名/片段名组合。

七包验收：两个架构均从独立版本化包构建，输出 89；只更新可写数据包，输出 90；按旧锁重建仍为 89；改对象字节、缺符号、重复选择、改顺序均拒绝且不发布产物。同包多片段用例也在两个架构实跑通过（六包七片段，89 → 90，旧锁复现 89），并拒绝同包片段的重复选择及顺序篡改。此前五包用例也通过，24 → 25。当前两个架构的 16 独立包通过真实跨对象调用链、升级（35 → 36）、精确重放及旧锁（35）验收；17 对象拒绝，CMR1 仍限 64 KiB。详见 [原生目标工作区](../verification/workspace-replay/README-target.md)。

Linux x86-64 的动态和静态链接是两个不同配置。静态路径支持受限 PC8/PC16/PC32/PC64、绝对值固定地址重定位、弱符号、COMMON、SIZE32/64、ABS 及 HIDDEN/PROTECTED；并非每个组合都适用于所有镜像。原生静态带库入口可从 GNU/BSD ELF 归档按明确成员名或实际定义符号提取对象，复用原对象锁；不依赖归档索引或外部 ar。原生工作区的静态锁定构建及组合锁 author/replay 也已接通归档选择：先选取私有对象快照，再哈希、验锁及链接；原对象内容不变时重新打包不影响组合锁。动态模式尚未接入。动态路径支持受限的版本符号和 GOT 相对数据访问，不等于自带通用动态加载器。

标准库统一 [原生数据契约 0.4.0](../stdlib/native/SPEC.md)。Linux x86-64 原生方法目录包含数值、变量、类型、函数、字节、协程、异步、并行及张量几何；不能把相同方法目录直接等同于其他架构每个方法均已实测。

## 4. 还未完成

- 完整通用链接能力：任意 ELF/COFF 重定位、TLS、PIE、动态弱绑定、任意 Windows DLL/COMDAT/弱定义等，尚无全面验收。
- 自动递归静态归档抽取、从依赖图自动发现全部对象成员、跨 ABI 的任意库组合尚未实现。当前的显式成员/符号选择不同于自动递归链接。
- 全量 caolib 的草语言源码自举仍未完成；部分工具的 C/汇编源码只是可审查开发参考，现有 byte emitter 不能替代高层语言工具自身实现这一目标。
- ARM64/RISC-V64 实体硬件全套 SDK 实跑仍待；QEMU 结果单独标注。

## 5. 复现入口

- [Linux SDK 双代验收](../verification/linux-x64-sdk-replay/README.md)
- [ARM64/RISC-V64 SDK 双代与库包验收](../verification/workspace-replay/README-target.md)
- [Windows 多对象验收](../verification/fixtures/win64-coff-provider/MULTI-LINK.md)：真实 Windows 使用 `python verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --require-windows --receipt NEW.json`。验收脚本是测试编排，不是日常 SDK 构建依赖。
- [项目历史](HISTORY.md)；早期报告保留其当时的限制，不以历史状态代替本页。
