# 草语言：当前实现与验收范围

更新：2026-12-24。对应原生工具链基线 [382ae50](https://github.com/Microbiosis/cao-lang/commit/382ae50fbf3f852a8db117f07bb685d049a09d41)。语言名称是“草语言（Cao）”。本项目仍是娱乐性研究项目，不承诺生产级通用编译器或操作系统兼容。

## 1. 架构与自举

- 源码：`source/compiler.cao` 是现行编译器主源码，`source/runtime/*.cao` 是原生 SDK 工具/种子的构建源码，`bootstrap/<target>/cao[.exe]` 是可执行首代编译器，`examples/vm/` 是独立虚拟机。
- 编译器内部统一完成前端解析、中端降级/优化、原生后端编码；不使用 C 输出、LLVM 或外部汇编器作为普通编译路径。原生工具按 ABI、锁、对象解析、链接和构建调度分工。
- 编译器自举、SDK 工具字节重建、依赖管理与带库应用端到端复现是不同验收项。部分原生工具的草语言源码是机器码 emitters；可读的 C/汇编开发参考仍存在，但不参与受验收的原生重建和应用构建。不能据此声称所有高层实现都已用草语言改写。

## 2. 平台矩阵

| 能力 | Linux x86-64 | Linux ARM64 / RISC-V64 | Windows x64 |
|---|---|---|---|
| 普通编译 | ELF64，原生 | ELF64，匹配架构 QEMU | PE32+，原生 Windows |
| SDK 双代重建 | 83 项链接目录、24 项工作区产物双代一致；本次一链接工具及三工作区工具增量双代重建，原生锁定工作区实跑 | 此前完整双代 11 项；此次链接器和重建器增量双代逐字节一致（QEMU） | 2026-12-23 旧版实机双代各 12 项；新版本 Linux Win64 ABI 完整双代各 12 项，待 OS 复验 |
| 静态多对象 | 同提供者 ABI，统一 2–8 对象；总载荷 16 KiB | 应用、标准库和 provider 固定角色；总计 3–16 ELF | 2–8 COFF，对象组合 CMX1 |
| 数据节 | RX、RO、RW、BSS，受限重定位 | RO/RW/BSS、独立纯数据包、跨节及跨对象 PREL32、初始化数据 ABS64（含函数指针） | 独立 RW/NX 与 BSS，受限 .text/.rdata/.data/.bss；CMX1 ADDR64/ADDR32/ADDR32NB、SEARCH_ALIAS 弱外部别名 |
| 动态链接 | 2–8 对象，最多 8 导入与 8 DSO，含数据/GNU 版本、动态可选弱 GOT 指针与构建期 DSO SHA-256 固定；使用宿主 ELF 装载器 | 未支持通用动态链接 | 未支持通用 DLL 导入 |
| 一键锁定构建 | 原生解析、锁定工作区、声明式对象自动发现/编译/加锁，以及带库构建入口；caolib 可作为调用方 | 原生 SDK 直接解析、锁定、分别编译包、组合对象和链接 | 原生依赖解析、COFF 清单自动发现、组合及双锁重放；固定标量对 ABI |
| 实机证据 | Linux x86-64 原生 | QEMU 实跑，不是实体板卡 | Windows 10.0.26300 AMD64 实机；[独立验收回执](../verification/windows-x64-coff-acceptance-20261223.json) |

前一轮单归档递归改动三个工具，完成完整静态/动态 SDK 回归（[前一轮增量验收](../verification/linux-x64-sdk-replay/recursive-archive-acceptance.json)）。本轮跨归档仅改归档工具及 emitter，用两代原生编译器于空 PATH 下独立重建，其他产物沿用前一轮。完整目录哈希、归档直接实跑与隔离工作区组合回归见 [跨归档验收](../verification/linux-x64-sdk-replay/cross-archive-acceptance.json)。本轮未重新执行不受归档 helper 影响的全部通用动态/静态链接回归，也不是从零重新构建全部 107 项。

旧 Windows OS 回执的 12 项中，新的工作区解析与构建工具已更新，不能沿用旧实机结论。新版本的 Linux Win64 ABI 阶段回执见 [独立对象包验收](../verification/windows-x64-managed-abi-acceptance.json) 和 [源码发射双代验收](../verification/windows-x64-managed-source-abi-acceptance.json)，不是 Windows OS 结果。

## 3. 原生库管理与 ABI

当前有两层：

1. `caolib` 是现有完整离线源码包管理命令，发行版仍由 Zig 构建。它的部分能力可以调用独立的原生工具。
2. 原生 SDK 的工作区路径可以自己解析依赖、验证源文件、编制锁并构建应用。ARM64/RISC-V64 可分别编译独立包的 emitter，再自动构造 CMR1 对象组合；CMS1 记录经过验证的每个源片段长度与哈希，CBL3 锁定源账本、ABI 和组合对象。普通工作区仍支持显式 `use`；对象工作区可只指定应用入口，锁定依赖包清单中的 `obj-*` 片段按包名、片段名排序自动发现，原生链接器解析 ELF 后自行识别唯一标准库和 provider ABI 角色（也保留三个显式角色模式），按清单独立验哈希。对象工作区的锁定重放也检查根与传递依赖的版本约束、锁定包集合可达性和无环性，拒绝额外或遗漏的包。先前锁定图阶段每架构 14 项直接图拒绝测试、2 项公开构建入口拒绝、正常旧锁与升级重放以及普通显式构建实跑通过。详见 [锁定图验收](../verification/workspace-replay/pinned-object-graph-acceptance.json)。该阶段增量重建三个变更工具，不是再次完整重建两个 SDK。普通源码格式 1/2 也在三种 Linux 架构执行相同的依赖图、清单身份与片段顺序/哈希检查，旧锁不随注册表新版本漂移。详见 [源码锁定图验收](../verification/workspace-replay/source-lock-graph-acceptance.json)。包纯数据也可参与，无须伪造函数。同一包版本可提供多个独立命名片段，包只锁一次，各片段分别哈希、编译和验锁，拒绝重复的包名/片段名组合。

七包验收：两个架构均从独立版本化包构建，输出 89；只更新可写数据包，输出 90；按旧锁重建仍为 89；改对象字节、缺符号、重复选择、改顺序均拒绝且不发布产物。同包多片段用例也在两个架构实跑通过（六包七片段，89 → 90，旧锁复现 89），并拒绝同包片段的重复选择及顺序篡改。此前五包用例也通过，24 → 25。当前两个架构的 16 独立包通过真实跨对象调用链、升级（35 → 36）、精确重放及旧锁（35）验收；17 对象拒绝，CMR1 仍限 64 KiB。新声明式发现用例（六个可达包、七个对象）两架构均实跑 89→90，旧锁仍为 89；未声明、不可达片段不会纳入，17 对象拒绝；完整 G1/G2 各 11 产物一致，普通显式用例仍输出 89。详见 [声明式对象验收](../verification/workspace-replay/declared-object-acceptance.json) 和 [原生目标工作区](../verification/workspace-replay/README-target.md)。

Windows 原生管理器新增显式 `--fresh-managed` 和 `--reviewed-managed`，按已解析包清单的 `file object ENTRY SHA256` 自动读取并核对独立 COFF 对象，按包名/对象名稳定排序，生成组合对象锁；工作区格式 2 还检验每个对象的声明效果。四/八对象、传递依赖、升级 28→29、旧锁复现以及七种负例，均由 Linux Win64 ABI fixture 验证。本轮增加 `file object-source ENTRY SHA256`，从经过哈希校验的 `objects/ENTRY.cao` 在管理器进程内生成 COFF 字节，与预构建对象混合、按同样的锁定顺序链接，无外部进程。纯源码四对象和混合八对象分别实跑 28、29，与对应预构建路径逐字节一致；八种新增负例拒绝。固定 ABI、最多八对象、仅限七种字节发射指令的 Cao 子集；不是通用源码编译或 Windows OS 实机验收。

Linux x86-64 新增原生声明式对象工作区：应用源码明确选择一个片段，从锁定依赖包清单按包名、片段名自动发现 2–8 个 `obj-*` 独立源发射器，逐个验哈希、编译、生成对象锁及组合锁，构建输出无需手工列对象路径。仍限定 ET_REL 及现有固定 ABI、静态链接和 16 KiB 有效载荷，非普通高层源码到任意目标文件。三个变更的工具及 emitter 由双代原生编译器空 PATH 重建逐字节一致；八对象应用实跑 4106ffff → f306ffff，旧锁重放仍为 4106ffff，显式原始对象输出镜像逐字节一致，八项拒绝与旧工作区回归通过。[本轮回执](../verification/workspace-replay/x64-managed-object-acceptance.json) 为增量验收，不表示重新执行全 83+24 项。

Linux x86-64 的动态和静态链接是两个不同配置。静态路径支持受限 PC8/PC16/PC32/PC64、绝对值固定地址重定位、弱符号（含静态规范 GOT 读取缺失弱符号为零）、COMMON、SIZE32/64、ABS 及 HIDDEN/PROTECTED；并非每个组合都适用于所有镜像。原生静态带库入口可从 GNU/BSD ELF 归档按明确成员名或实际定义符号提取对象，复用原对象锁；不依赖归档索引或外部 ar。原生工作区的静态锁定构建及组合锁 author/replay 也已接通归档选择：先选取私有对象快照，再哈希、验锁及链接；原对象内容不变时重新打包不影响组合锁。静态原生入口也支持从指定根符号递归解析强未定义符号，从显式列表最多八个 ELF 归档自动提取依赖成员（精确 2–8 个对象，合计 8 MiB、4096 条记录及 256 个强未定义引用上限）；仍逐一验证对象锁和组合锁，弱未定义不触发抽取，规范且无实际重定位的 GNU GOT 标记也不作为归档依赖；实际 GOT-base 引用、缺失或歧义拒绝。归档工作区的动态模式尚未接入。动态路径支持受限的版本符号和 GOT 相对数据访问，不等于自带通用动态加载器。

标准库统一 [原生数据契约 0.4.0](../stdlib/native/SPEC.md)。Linux x86-64 原生方法目录包含数值、变量、类型、函数、字节、协程、异步、并行及张量几何；不能把相同方法目录直接等同于其他架构每个方法均已实测。

## 4. 还未完成

- 完整通用链接能力：任意 ELF/COFF 重定位、TLS、PIE、完整动态弱绑定（如版本化/直接弱调用）、任意 Windows DLL/COMDAT/弱定义等，尚无全面验收。
- 从包依赖图自动发现 x86-64 静态归档路径、任意对象成员和跨 ABI 的任意库组合尚未实现；ARM/RISC-V 支持对象工作区中明确声明的 obj-* 片段自动发现，而非扫描任意文件。当前递归限定显式最多八个 ELF 静态归档、精确 2–8 对象；不搜索隐式目录，最多八个对象；动态 many 已拓宽到 2–8 对象并接入原生显式锁定工作区；声明式对象工作区已增加下文所述的 `dso-*` 源码动态路径，其他任意归档和运行时依赖仍不自动发现。2–8 对象实跑、4–8 对象的直接/工作区镜像逐字节相同，八导入含版本化函数、数据与间接调用；替换 DSO 的输出 8f06ffff → 8e06ffff，10 项拒绝。四个变更工具及 emitter 双代逐字节一致，旧静态、动态、声明式管理和普通入口专项回归通过；[动态多对象回执](../verification/linux-x64-sdk-replay/dynamic-many-acceptance.json) 是增量验收，不宣称全部 107 项重新构建。
- 全量 caolib 的草语言源码自举仍未完成；部分工具的 C/汇编源码只是可审查开发参考，现有 byte emitter 不能替代高层语言工具自身实现这一目标。
- ARM64/RISC-V64 实体硬件全套 SDK 实跑仍待；QEMU 结果单独标注。

## 5. 复现入口

- [Linux SDK 双代验收](../verification/linux-x64-sdk-replay/README.md)
- [ARM64/RISC-V64 SDK 双代与库包验收](../verification/workspace-replay/README-target.md)
- [Windows 多对象验收](../verification/fixtures/win64-coff-provider/MULTI-LINK.md)：真实 Windows 使用 `python verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --require-windows --receipt NEW.json`。验收脚本是测试编排，不是日常 SDK 构建依赖。
- [项目历史](HISTORY.md)；早期报告保留其当时的限制，不以历史状态代替本页。

构建期 DSO 固定：原生 `--native-bound-many` 和 `--sdk-locked-bound-many` 接受逐库 `--shared-pin PATH.so SHA256`，与普通自动发现/显式函数方式互斥。对象与 DSO 均先私有快照，再验锁/摘要及读取导出；无 SONAME 时保留原文件名。此功能不固定运行期动态库字节，不扩张到 TLS、PIE 或 COPY。
本轮两个工具与发射器增量双代逐字节一致，八对象直接及原生工作区镜像一致，五项新拒绝与十项既有动态拒绝通过；静态 2/3/4 与八对象组合锁回归通过。[回执](../verification/linux-x64-sdk-replay/dso-pin-acceptance.json)。未重新验收其他架构或全部 SDK。

动态弱导入：默认可见、未版本化的弱未定义符号，且只支持规范 RIP 相对 GOT 指针加载；生成 STB_WEAK / GLOB_DAT，未找到时运行期为零，已提供时可读取数据或经显式指针调用函数。缺失强符号、直接弱调用、版本化弱引用或匹配到版本化弱出口、声明类型冲突仍拒绝；不改变静态弱零规则。显式自动发现与构建期 DSO pin 均可使用。每个传入 DSO 仍必须有实际匹配，不为缺失弱符号添加虚构依赖。
原生双代编译器、三变更工具及发射器逐字节一致；有/无可选导出的同一个程序输出 9706ffff → 8f06ffff → 9706ffff，NOTYPE 检查、五项新拒绝及带 pin 工作区镜像一致；既有动态八对象、DSO 摘要锁、静态弱 GOT/组合锁及独立动态写出器回归通过。[验收回执](../verification/linux-x64-sdk-replay/dynamic-weak-acceptance.json)。未重跑其他架构或完整 83+24 项。

ARM64/RISC-V64 单应用对象工作区：原生链接器解析 ELF 后自行识别唯一标准库与 provider，首先编译、缓存各个已锁定对象，后生成与实际排列一致的 CBL3/CMS1/CMR1。依赖锁保留规范清单顺序，旧锁仍可重建。每架构四变更工具及重建器增量双代一致；七对象升级/重放 89→90、旧锁 89，十三项拒绝（含重复 provider、缺标准库）；十六包十六对象实跑 35，17 对象解析拒绝。仅 QEMU 目标指令集实跑，不代表物理 ARM/RISC-V 实机或此次完整 SDK 编译器双代。[验收回执](../verification/workspace-replay/auto-roles-acceptance.json)。

Linux x86-64 强动态函数指针：自动发现与 DSO pin 路径支持规范 RIP 相对 MOV GOT 地址加载和同一符号的直接/间接调用，含 GNU 版本符号。一个符号只生成一个 STB_GLOBAL/STT_FUNC、GLOB_DAT 槽，跨对象取址一致。四对象直接与原生工作区镜像相同，替换共享库运行结果 8d06ffff → 8b06ffff；拒绝非规范内存指令、缺失强符号、符号类型冲突和私有标记伪造。该能力不扩张到任意地址重定位、TLS、PIE、COPY 或运行时 DSO 内容固定。[增量双代验收](../verification/linux-x64-sdk-replay/dynamic-function-pointer-acceptance.json)。

Linux x86-64 声明式动态对象工作区：在同一 `CAO-OBJECT-WORKSPACE 1` 中从选中依赖包的 `obj-*` 与 `dso-*` 片段分别自动发现对象与共享库源码，按组内包名/入口排序，锁定源文件、实际发射对象及 DSO 名称和摘要。生成路径 `app`、`lib/`、`cao.resolved`、`cao.cohort`、`plan/`；组合锁 v2 包含 DSO 记录，旧静态组合锁仍由同一入口生成 v1。三对象两 DSO（包括版本化函数）直接与管理器镜像一致，升级 8f06ffff→8e06ffff，旧锁逐字节重放，七种拒绝测试通过。仅限字节发射器、2–8 对象及 1–8 DSO；运行期由宿主装载器解析，需将输出 lib 目录置于 LD_LIBRARY_PATH，不声称任意 DSO 依赖树或运行时字节固定。[验收](../verification/workspace-replay/x64-managed-dso-acceptance.json)。

ARM64/RISC-V64 固定虚拟地址 ET_EXEC：初始化 RO/RW 数据中的 64 位绝对地址重定位（R_AARCH64_ABS64 / R_RISCV_64）已接入三角色原生链接器；目标可以是同对象或独立对象命名数据、RO/RW/BSS，仍要求目标加数处于命名符号范围、8 字节对齐零槽及不重叠。绝对地址随镜像布局生成；该数据专项不包括函数指针、动态重定位、PIE。本轮为链接器及重建器增量双代验收，之前完整 SDK 结果不等同于此次完整重建。[回执](../verification/armrv-trio/absolute-data-acceptance.json)。

ARM64/RISC-V64 新增固定地址 ABS64 函数指针：初始化 RO/RW 槽可指向本地命名函数、其他对象命名函数以及固定标准库/provider ABI 入口；函数加数必须为零，符号类型、对齐、零槽、重叠和锁仍验证。应用和提供者对同一个标准库入口取得相同地址，五次实际间接调用；仍不支持动态重定位、PIE 或任意 ELF ABI。两架构链接工具与重建器增量双代一致，公开 SDK 锁定升级、旧锁和负例见 [专项回执](../verification/armrv-trio/function-pointer-acceptance.json)。QEMU，不是实体设备。

Windows x64 CMX1 多对象固定基址 PE 新增 COFF ADDR64、ADDR32、ADDR32NB（RVA）重定位：来源限定初始化 RO/RW 对齐槽，支持同对象/跨对象函数地址、只读数据、可写数据及 BSS，带类型的函数入口加数为零。目标加数不得越过定义节，拒绝混合宽度重叠、错误类型及旧锁。六个独立对象纯草语言 emitter 包生成、混合升级 41→42、旧锁 41、原始对象和源发射入口逐字节一致；独立分阶段与直接入口一致。[验收回执](../verification/windows-x64-coff-absolute-abi-acceptance.json)。PE 固定 0x400000，无基址重定位表或 ASLR，不支持任意单对象 COFF、DLL/COMDAT/弱定义；本轮仅 Linux Win64 ABI harness，未在真实 Windows OS 重测。

Windows x64 CMX1 弱外部符号现支持标准 COFF class 105、单条 SEARCH_ALIAS (3) 辅助记录。跨对象强定义优先；不存在时使用同对象有效已定义后备符号。实际调用和初始化数据绝对指针读取通过；缺强定义且不同对象重复弱别名、错误类型、辅助行索引/保留字节、其他搜索策略、重复强定义均拒绝。独立草语言源码包升级 26→32、旧锁 26，11 个非法包在三个入口共 33 次拒绝。完整 G1/G2 各 12 个产物与既有回归见 [验收回执](../verification/windows-x64-coff-weak-alias-abi-acceptance.json)，仅 Linux Win64 ABI，非 Windows OS。仍不支持 COMDAT、任意链式弱别名、库搜索、DLL 或任意高层 COFF 生成。
