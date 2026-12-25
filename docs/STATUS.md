# 草语言：当前实现与验收范围

更新：2026-12-25。以当前签出版本及各专项验收回执为准。语言名称是“草语言（Cao）”。本项目仍是娱乐性研究项目，不承诺生产级通用编译器或操作系统兼容。

## 1. 架构与自举

- 源码：`source/compiler.cao` 是现行编译器主源码，`source/runtime/*.cao` 是原生 SDK 工具/种子的构建源码，`bootstrap/<target>/cao[.exe]` 是可执行首代编译器，`examples/vm/` 是独立虚拟机。
- 编译器内部统一完成前端解析、中端降级/优化、原生后端编码；不使用 C 输出、LLVM 或外部汇编器作为普通编译路径。原生工具按 ABI、锁、对象解析、链接和构建调度分工。
- 编译器自举、SDK 工具字节重建、依赖管理与带库应用端到端复现是不同验收项。部分原生工具的草语言源码是机器码 emitters；可读的 C/汇编开发参考仍存在，但不参与受验收的原生重建和应用构建。不能据此声称所有高层实现都已用草语言改写。

## 2. 平台矩阵

| 能力 | Linux x86-64 | Linux ARM64 / RISC-V64 | Windows x64 |
|---|---|---|---|
| 普通编译 | ELF64，原生 | ELF64，匹配架构 QEMU | PE32+，原生 Windows |
| SDK 双代重建 | 83 项链接目录、24 项工作区产物在 COPY 扩展前完整双代一致；后续 COPY 与混合引用为三个原生链接/动态工具及发射器增量双代，原生锁定和声明式工作区实跑 | 此前完整双代 11 项；此次链接器和重建器增量双代逐字节一致（QEMU） | 2026-12-23 旧版实机双代各 12 项；新版本 Linux Win64 ABI 完整双代各 12 项，待 OS 复验 |
| 静态多对象 | 同提供者 ABI，统一 2–8 对象；总载荷 16 KiB | 应用显式入口，标准库与 provider ABI 角色自动识别（或显式指定）；总计 3–16 ELF | 2–8 COFF，对象组合 CMX1 或显式 CMX2 |
| 数据节 | RX、RO、RW、BSS，受限重定位 | RO/RW/BSS、独立纯数据包、跨节及跨对象 PREL32、初始化数据 ABS64（含函数指针）；ARM64 ADRP/ADD 或 8/16/32/64 位整数访存（支持分离交错）、RISC-V64 PCREL HI20/LO12_I/S 地址及 8/16/32/64 位访存对（支持分离与交错）；两架构均支持共享高位的多低位消费者、字节粒度 ADD/ADDI 与初始化 ABS64 命名数据取址、规范静态 GOT 地址对放宽 | 独立 RW/NX 与 BSS，受限 .text/.rdata/.data/.bss；CMX1 ADDR64/ADDR32/ADDR32NB（含规范 MOV 立即数）、ABS 常量、修饰符号、SEARCH_ALIAS 弱外部别名、SECTION/SECREL、每对象最多16分组节、受限 COMDAT 1–7；CMX2 DIR64/.reloc ASLR ABI 验收 |
| 动态链接 | 2–8 对象，最多 8 导入与 8 DSO，含数据/GNU 版本、动态可选弱 GOT 指针（含显式 GNU 版本）、初始化 RW 的强 R_X86_64_64 地址、强 initial-exec TLS（GOTTPOFF/TPOFF64）、4/8 字节 COPY（PC32、规范 GOT MOV、初始化 RW R64 混合引用）及构建期 DSO SHA-256 固定；使用宿主 ELF 装载器 | 未支持通用动态链接 | CMX1/CWP4 或 CMX2/CWP5，最多 3 AMD64 短导入对象、命名函数 IAT/原生直接调用 thunk、命名数据 IAT 取址与 DIR64 组合；宿主负责加载，未支持任意 DLL 导入 |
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

Linux x86-64 的动态和静态链接是两个不同配置。静态路径支持受限 PC8/PC16/PC32/PC64、绝对值固定地址重定位、弱符号（含静态规范 GOT 读取缺失弱符号为零）、COMMON、SIZE32/64、ABS 及 HIDDEN/PROTECTED；并非每个组合都适用于所有镜像。原生静态带库入口可从 GNU/BSD ELF 归档按明确成员名或实际定义符号提取对象，复用原对象锁；不依赖归档索引或外部 ar。原生工作区的静态锁定构建及组合锁 author/replay 也已接通归档选择：先选取私有对象快照，再哈希、验锁及链接；原对象内容不变时重新打包不影响组合锁。静态原生入口也支持从指定根符号递归解析强未定义符号，从显式列表最多八个 ELF 归档自动提取依赖成员（精确 2–8 个对象，合计 8 MiB、4096 条记录及 256 个强未定义引用上限）；仍逐一验证对象锁和组合锁，弱未定义不触发抽取，唯一最高优先级定义按强 > COMMON > 弱选择，最高级别并列拒绝；规范且无实际重定位的 GNU GOT 标记也不作为归档依赖；实际 GOT-base 引用、缺失或歧义拒绝。归档工作区的动态模式尚未接入。动态路径支持受限的版本符号和 GOT 相对数据访问，不等于自带通用动态加载器。

标准库统一 [原生数据契约 0.4.0](../stdlib/native/SPEC.md)。Linux x86-64 原生方法目录包含数值、变量、类型、函数、字节、协程、异步、并行及张量几何；不能把相同方法目录直接等同于其他架构每个方法均已实测。

## 4. 还未完成

- 完整通用链接能力：任意 ELF/COFF 重定位、完整 TLS 模型、PIE、通用 COPY、完整动态弱绑定（如直接弱调用、初始化弱指针）、任意 Windows DLL/COMDAT/弱定义等，尚无全面验收。
- 从包依赖图自动发现 x86-64 静态归档路径、任意对象成员和跨 ABI 的任意库组合尚未实现；ARM/RISC-V 支持对象工作区中明确声明的 obj-* 片段自动发现，而非扫描任意文件。当前递归限定显式最多八个 ELF 静态归档、精确 2–8 对象；不搜索隐式目录，最多八个对象；动态 many 已拓宽到 2–8 对象并接入原生显式锁定工作区；声明式对象工作区已增加下文所述的 `dso-*` 源码动态路径，其他任意归档和运行时依赖仍不自动发现。2–8 对象实跑、4–8 对象的直接/工作区镜像逐字节相同，八导入含版本化函数、数据与间接调用；替换 DSO 的输出 8f06ffff → 8e06ffff，10 项拒绝。四个变更工具及 emitter 双代逐字节一致，旧静态、动态、声明式管理和普通入口专项回归通过；[动态多对象回执](../verification/linux-x64-sdk-replay/dynamic-many-acceptance.json) 是增量验收，不宣称全部 107 项重新构建。
- 全量 caolib 的草语言源码自举仍未完成；部分工具的 C/汇编源码只是可审查开发参考，现有 byte emitter 不能替代高层语言工具自身实现这一目标。
- ARM64/RISC-V64 实体硬件全套 SDK 实跑仍待；QEMU 结果单独标注。

## 5. 复现入口

- [Linux SDK 双代验收](../verification/linux-x64-sdk-replay/README.md)
- [ARM64/RISC-V64 SDK 双代与库包验收](../verification/workspace-replay/README-target.md)
- [Windows 多对象验收](../verification/fixtures/win64-coff-provider/MULTI-LINK.md)：真实 Windows 使用 `python verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --require-windows --receipt NEW.json`。验收脚本是测试编排，不是日常 SDK 构建依赖。
- [项目历史](HISTORY.md)；早期报告保留其当时的限制，不以历史状态代替本页。

构建期 DSO 固定：原生 `--native-bound-many` 和 `--sdk-locked-bound-many` 接受逐库 `--shared-pin PATH.so SHA256`，与普通自动发现/显式函数方式互斥。对象与 DSO 均先私有快照，再验锁/摘要及读取导出；无 SONAME 时保留原文件名。此功能不固定运行期动态库字节；该早期阶段未支持 TLS、PIE 或 COPY，后续强 initial-exec TLS 和受限 COPY 已分别验收，PIE 仍待。
本轮两个工具与发射器增量双代逐字节一致，八对象直接及原生工作区镜像一致，五项新拒绝与十项既有动态拒绝通过；静态 2/3/4 与八对象组合锁回归通过。[回执](../verification/linux-x64-sdk-replay/dso-pin-acceptance.json)。未重新验收其他架构或全部 SDK。

早期动态弱导入验收：默认可见、未版本化的弱未定义符号，且只支持规范 RIP 相对 GOT 指针加载；生成 STB_WEAK / GLOB_DAT，未找到时运行期为零，已提供时可读取数据或经显式指针调用函数。缺失强符号、直接弱调用、版本化弱引用或匹配到版本化弱出口、声明类型冲突当时均拒绝（显式版本弱引用后续已扩展）；不改变静态弱零规则。显式自动发现与构建期 DSO pin 均可使用。每个传入 DSO 仍必须有实际匹配，不为缺失弱符号添加虚构依赖。
原生双代编译器、三变更工具及发射器逐字节一致；有/无可选导出的同一个程序输出 9706ffff → 8f06ffff → 9706ffff，NOTYPE 检查、五项新拒绝及带 pin 工作区镜像一致；既有动态八对象、DSO 摘要锁、静态弱 GOT/组合锁及独立动态写出器回归通过。[验收回执](../verification/linux-x64-sdk-replay/dynamic-weak-acceptance.json)。未重跑其他架构或完整 83+24 项。

ARM64/RISC-V64 单应用对象工作区：原生链接器解析 ELF 后自行识别唯一标准库与 provider，首先编译、缓存各个已锁定对象，后生成与实际排列一致的 CBL3/CMS1/CMR1。依赖锁保留规范清单顺序，旧锁仍可重建。每架构四变更工具及重建器增量双代一致；七对象升级/重放 89→90、旧锁 89，十三项拒绝（含重复 provider、缺标准库）；十六包十六对象实跑 35，17 对象解析拒绝。仅 QEMU 目标指令集实跑，不代表物理 ARM/RISC-V 实机或此次完整 SDK 编译器双代。[验收回执](../verification/workspace-replay/auto-roles-acceptance.json)。

Linux x86-64 强动态函数指针：自动发现与 DSO pin 路径支持规范 RIP 相对 MOV GOT 地址加载和同一符号的直接/间接调用，含 GNU 版本符号。一个符号只生成一个 STB_GLOBAL/STT_FUNC、GLOB_DAT 槽，跨对象取址一致。四对象直接与原生工作区镜像相同，替换共享库运行结果 8d06ffff → 8b06ffff；拒绝非规范内存指令、缺失强符号、符号类型冲突和私有标记伪造。该能力不扩张到任意地址重定位、TLS、PIE、COPY 或运行时 DSO 内容固定。[增量双代验收](../verification/linux-x64-sdk-replay/dynamic-function-pointer-acceptance.json)。

Linux x86-64 强动态初始化指针：在文件中实际存在的对齐 RW 数据槽中，支持 R_X86_64_64 到 DSO 数据及函数（含 GNU 版本符号，函数零加数，数据加数非负且小于锁定 DSO 符号 st_size）；以原生预链接器标记和动态写出器二次校验真实 RW LOAD、原始零占位、加数与重叠，写出宿主装载器解析的额外 RELA 记录。四对象同一动态函数多地址槽/GOT 地址一致、共享数据通过指针实际读写；扩展表 33 地址槽实跑、每符号 32 引用上限。空 PATH 三变更工具双代、公开锁定工作区直接镜像一致；声明式三对象与两 DSO 源码包升级 8f06ffff→8e06ffff、旧锁复现 8f06ffff，七项拒绝；负数或越界数据加数、非零函数加数、RO/代码位置、弱绝对符号、未对齐或重叠槽仍拒绝。运行期 DSO 字节仍不固定，非任意动态重定位。新增普通/版本数据内部偏移 +4，实际写入第二元素且首元素不变；14 项拒绝。见 [增量双代验收](../verification/linux-x64-sdk-replay/dynamic-interior-pointer-acceptance.json)。

Linux x86-64 强 initial-exec TLS：自动发现或锁定 DSO 中 STT_TLS 符号，检查 PT_TLS 模板尺寸/偏移；规范 RIP 相对 MOV R_X86_64_GOTTPOFF 生成共享 R_X86_64_TPOFF64 槽，由宿主 ELF 加载器解析。跨对象取得同一线程偏移、经 FS 实际读写初始化和零填充数据、GNU 版本 TLS、工作区锁定构建一致。暂不支持本地 TLS、TLSGD/TLSDESC/弱 TLS、任意 TLS 重定位或完整动态加载器。[验收](../verification/linux-x64-sdk-replay/dynamic-tls-acceptance.json)。


Linux x86-64 声明式动态对象工作区：在同一 `CAO-OBJECT-WORKSPACE 1` 中从选中依赖包的 `obj-*` 与 `dso-*` 片段分别自动发现对象与共享库源码，按组内包名/入口排序，锁定源文件、实际发射对象及 DSO 名称和摘要。生成路径 `app`、`lib/`、`cao.resolved`、`cao.cohort`、`plan/`；组合锁 v2 包含 DSO 记录，旧静态组合锁仍由同一入口生成 v1。三对象两 DSO（包括版本化函数）直接与管理器镜像一致，升级 8f06ffff→8e06ffff，旧锁逐字节重放，七种拒绝测试通过。仅限字节发射器、2–8 对象及 1–8 DSO；运行期由宿主装载器解析，需将输出 lib 目录置于 LD_LIBRARY_PATH，不声称任意 DSO 依赖树或运行时字节固定。[验收](../verification/workspace-replay/x64-managed-dso-acceptance.json)。

ARM64/RISC-V64 固定虚拟地址 ET_EXEC：初始化 RO/RW 数据中的 64 位绝对地址重定位（R_AARCH64_ABS64 / R_RISCV_64）已接入三角色原生链接器；目标可以是同对象或独立对象命名数据、RO/RW/BSS，仍要求目标加数处于命名符号范围、8 字节对齐零槽及不重叠。绝对地址随镜像布局生成；该数据专项不包括函数指针、动态重定位、PIE。本轮为链接器及重建器增量双代验收，之前完整 SDK 结果不等同于此次完整重建。[回执](../verification/armrv-trio/absolute-data-acceptance.json)。

ARM64/RISC-V64 新增固定地址 ABS64 函数指针：初始化 RO/RW 槽可指向本地命名函数、其他对象命名函数以及固定标准库/provider ABI 入口；函数加数必须为零，符号类型、对齐、零槽、重叠和锁仍验证。应用和提供者对同一个标准库入口取得相同地址，五次实际间接调用；仍不支持动态重定位、PIE 或任意 ELF ABI。两架构链接工具与重建器增量双代一致，公开 SDK 锁定升级、旧锁和负例见 [专项回执](../verification/armrv-trio/function-pointer-acceptance.json)。QEMU，不是实体设备。

ARM64 原生链接器新增相邻 ADRP/ADD（HI21 / LO12_NC）命名数据地址对：校验两个 RELA 记录、同一符号与加数、规范同寄存器指令和重叠范围，按最终布局写入页偏移及低 12 位。真实读写本地及跨对象 RO/RW/BSS，支持受限符号内加数。[专项验收](../verification/armrv-trio/page-address-acceptance.json)。两架构链接器增量双代及原有回归，非实体硬件或全 SDK 重建。

ARM64 新增 ADRP + 32/64 位 LDR/STR 缩放低12位地址重定位（LDST32/64_ABS_LO12_NC），检查规范指令、相同符号与加数、自然对齐、整个访问范围以及只读区写入拒绝。64 位高低半字及跨对象 BSS 实际读写通过，[专项验收](../verification/armrv-trio/memory-address-acceptance.json)。QEMU 增量双代，非全 SDK 或实体设备。

RISC-V64 新增相邻 AUIPC/ADDI（PCREL_HI20 / PCREL_LO12_I）命名数据地址对，低位重定位必须指向同节 AUIPC 的局部标签，验证节、偏移、绑定类型、加数及同寄存器规范指令。按目标地址与 AUIPC 的差值，带符号低12位和进位高20位编码；本地及跨对象 RO/RW/BSS 实际读写、第三方升级和旧锁复建通过。[专项验收](../verification/armrv-trio/riscv-page-address-acceptance.json)。该阶段不支持 RELAX、非相邻配对、GOT/TLS 或任意指令重定位。

RISC-V64 新增规范 AUIPC + LW/LWU/LD/SW/SD 相邻指令对，低位 LO12_I/S 使用同节 AUIPC 的局部标签；S 型立即数正确分片编码，确保整个访问落在命名数据符号内、自然对齐且拒绝只读写入，QEMU 增量双代及公开工作区升级回放验收通过。[访存专项验收](../verification/armrv-trio/riscv-memory-address-acceptance.json)。

RISC-V64 扩展至同一命名函数内分离、交错的 HI20/LO12_I/S 指令对；全节扫描按真实 AUIPC 局部标签匹配，重定位表换序产物完全一致，分别检查两个四字节槽而不是占用中间指令。当时每个高位仅允许一个低位（后续已扩展），拒绝缺配对、重复、重叠和错标签。双代 QEMU 及公开锁定 SDK 验收见 [交错配对验收](../verification/armrv-trio/riscv-interleaved-address-acceptance.json)。该阶段 ARM64 仍仅相邻对。

ARM64 随后支持同一命名函数内分离、交错的 ADRP/ADD/LDST32/64 配对。按低指令基址寄存器选择最近前置 ADRP，再核验符号及加数完全一致，支持重定位表行换序；当时每高位仅一个低位（后续已扩展）、各槽独立检查，拒绝缺少、重复和重叠配对。增量双代与公开 SDK 验收见 [ARM64 交错配对验收](../verification/armrv-trio/arm64-interleaved-address-acceptance.json)。

Windows x64 CMX1 多对象固定基址 PE 新增 COFF ADDR64、ADDR32、ADDR32NB（RVA）重定位：来源限定初始化 RO/RW 对齐槽，支持同对象/跨对象函数地址、只读数据、可写数据及 BSS，带类型的函数入口加数为零。目标加数不得越过定义节，拒绝混合宽度重叠、错误类型及旧锁。六个独立对象纯草语言 emitter 包生成、混合升级 41→42、旧锁 41、原始对象和源发射入口逐字节一致；独立分阶段与直接入口一致。[验收回执](../verification/windows-x64-coff-absolute-abi-acceptance.json)。PE 固定 0x400000，无基址重定位表或 ASLR，不支持任意单对象 COFF、DLL/COMDAT/弱定义；本轮仅 Linux Win64 ABI harness，未在真实 Windows OS 重测。

Windows x64 CMX1 弱外部符号现支持标准 COFF class 105、单条 SEARCH_ALIAS (3) 辅助记录。跨对象强定义优先；不存在时使用同对象有效已定义后备符号。实际调用和初始化数据绝对指针读取通过；缺强定义且不同对象重复弱别名、错误类型、辅助行索引/保留字节、其他搜索策略、重复强定义均拒绝。独立草语言源码包升级 26→32、旧锁 26，11 个非法包在三个入口共 33 次拒绝。完整 G1/G2 各 12 个产物与既有回归见 [验收回执](../verification/windows-x64-coff-weak-alias-abi-acceptance.json)，仅 Linux Win64 ABI，非 Windows OS。该轮尚未支持 COMDAT、任意链式弱别名、库搜索、DLL 或任意高层 COFF 生成。

Windows x64 CMX1 分组节：每个 COFF 对象 1–16 个非空节，原有四类节和规范 $ 后缀短/长名称均受支持；长名采用节头十进制字符串表偏移，普通辅助符号采用标准 0/offset。按基类、完整节名稳定排序，相同名称保持对象与节输入顺序。跨分组节/对象代码、RO、RW、BSS 与辅助记录实际运行；16 节通过、17 节拒绝，独立源码包升级 40→41，旧锁 40，九非法包在三入口共 27 次拒绝。完整空 PATH 双代各 12 个产物及回归 [验收回执](../verification/windows-x64-coff-grouped-sections-abi-acceptance.json)，Linux Win64 ABI 而非 Windows OS；该轮不包含 COMDAT、任意自定义节或 DLL。

Windows x64 CMX1 非关联 COMDAT：每节一个零偏移外部键，按独立对象顺序选择首个合法贡献，支持 NODUPLICATES、ANY、SAME_SIZE、仅无重定位的 EXACT_MATCH。同键节名称、基类、类型、对齐及选择策略必须匹配；保留节对丢弃键的引用重绑定，局部丢弃目标拒绝。代码与数据选择、绝对指针以及锁定源码包 26→27、旧锁 26；14 个非法包在三个入口共 42 次拒绝。完整空 PATH 双代各 12 产物及回归 [验收回执](../verification/windows-x64-coff-comdat-abi-acceptance.json)，Linux Win64 ABI，不是 Windows OS。该轮尚未支持关联 COMDAT、带重定位 EXACT_MATCH、LARGEST/NEWEST、DLL。

Windows x64 CMX1 关联 COMDAT (5)：通过同对象节辅助记录的父节号建立可传递父子图，先选择非关联根，再整体保留或丢弃关联贡献；父节可后置，允许有效多级关联，拒绝缺失、越界、自环、循环及非 COMDAT 根。保留节对丢弃关联全局定义的引用必须找到唯一有效同名目标；仅丢弃且不引用的定义不进入镜像。关联代码、RO 指针、RW 数据组联动实跑，源码包升级 26→27、旧锁 26，八非法包三入口共 24 次拒绝。完整空 PATH 双代各 12 产物及回归 [验收回执](../verification/windows-x64-coff-associative-abi-acceptance.json)，Linux Win64 ABI 非 Windows OS。该轮尚不支持带重定位 EXACT_MATCH、LARGEST/NEWEST、任意节类型、DLL 或 Windows unwind 元数据。

Windows x64 CMX1 新增语义 EXACT_MATCH 与 LARGEST (6)：匹配节字节、重定位位置/类型、全局目标名称及类型或同贡献局部目标偏移，不依赖各对象独立符号行号；拒绝弱外部或跨贡献静态目标等未覆盖语义。LARGEST 选最大节，同大小以输入顺序决胜，替换胜者时整个关联父子图随之切换。两顺序实际调用、局部与全局重定位、源码包 32→27、旧锁 32、原始对象与源码包锁和 PE 一致，六非法包三入口 18 次拒绝及篡改锁拒绝。完整空 PATH 双代各 12 项及旧回归 [验收回执](../verification/windows-x64-coff-exact-largest-abi-acceptance.json)，Linux Win64 ABI 非 Windows OS。该轮尚未覆盖 NEWEST、跨贡献静态目标 EXACT_MATCH、任意节类型、DLL/ASLR。

Windows x64 CMX1 新增 NEWEST (7) 与 SECTION/SECREL (10/11)：按锁定 COFF 输入的无符号时间戳选择最新贡献，相同值保留输入首个，关联组随根切换，不读取系统时间。SECTION 写 16 位最终 PE 节编号（合并 RX 为 2、RW/BSS 为 3；零加数）；SECREL 写 32 位最终节内偏移（RX 含 128 字节调用前缀、RW 从独立节起点算），仅规范对齐初始化 RO/RW 槽，支持同对象/跨对象目标及节内合法加数。实际代码读取索引和偏移、核对 PE 节表与文件位置，源码包升级 32→27、37→33，旧锁 32、37；八非法包三入口 24 次拒绝及两次篡改锁拒绝。完整空 PATH 双代各 12 项 [验收回执](../verification/windows-x64-coff-newest-secrel-abi-acceptance.json)，Linux Win64 ABI 非 Windows OS。COMDAT 选择值 1–7 仅在上述受限语义范围内支持，任意 COFF 节、TLS、unwind、DLL、ASLR 仍待。

Linux x86-64 2026-12-25 完整复验：空 PATH 从源码重新生成两代完整 83 项链接工具谱和 24 项工作区工具谱（含生成器及重复编译器项），双代逐字节一致，链接谱与发行目录一致；另两动态 ELF 写出器也双代重建。完整链接回归和隔离原生工作区回归均退出 0，覆盖 2–8 独立对象、静态归档、动态版本符号/弱指针/初始化指针/initial-exec TLS、原生打包安装解析验锁构建与旧锁复建。[验收回执](../verification/linux-x64-sdk-replay/full-sdk-replay-2026-12-25.json)。不等于任意 ELF、caolib 高层源码完全自举或跨平台闭环。

ARM64/RISC-V64 2026-12-25 全新双代复验：分别在匹配 QEMU-user 空 PATH 下由上一代重建编译器与 10 项 SDK 工具，新代再重建，两个目标各 11 项双代及发布产物逐字节一致。重建版原生打包、安装、注册、解析与带库构建实跑 65，普通源码 2→3，自动角色发现七对象 89→90→89，交错地址重定位应用 78→79；错误 ABI、缺失/重复角色、缺符号、旧锁及占用输出的范围内负例通过。[验收回执](../verification/workspace-replay/fresh-armrv-rebuild-2026-12-25.json)。仅 QEMU 指令集与 Linux ABI 验收、精选最新公开入口回归，未跑所有历史用例或实体硬件；不等同任意 ELF、动态链接或高级源码完全自举。

Windows x64 CMX1 新增代码内规范 MOV r64/32 立即数 ADDR64/ADDR32/ADDR32NB（RVA）、COFF ABS(-1) 标量以及大小写敏感的 ? @ $ . 修饰符号。ABS 不加镜像基址，仅支持绝对32/64位地址槽和立即数；拒绝标量 RVA、PC 相对、节相对及溢出。五个独立对象直接/分阶段实跑 77→79，原生源码包升级54→56、旧锁54、原始与管理入口逐字节相同；11非法包三入口33拒绝、篡改锁拒绝。完整编译器加11原生工具双代及既有回归通过 [验收回执](../verification/windows-x64-coff-immediate-absolute-abi-acceptance.json)。Linux Win64 ABI 非 Windows OS，仍为固定基址、不支持 DLL/ASLR 或任意指令/COFF。

Linux x86-64 显式版本弱 GOT 导入：构建时对指定 GNU 版本、符号类型与 DSO 导出匹配，生成 WEAK GLOB_DAT 及强版本节点需求；运行时版本节点保留时缺失可选数据/函数可为零，非默认版本可被精确选择。缺失或错误版本、直接弱调用、强弱冲突及类型冲突拒绝，仍由宿主 ELF 加载器执行。[增量验收](../verification/linux-x64-sdk-replay/dynamic-versioned-weak-acceptance.json)。不表示完整 TLS、PIE、COPY 或通用动态链接器完成。

ARM64/RISC-V64 原生共享高位重定位：同一 ADRP/AUIPC 可供多个低位地址生成、读取及写入指令共同使用，允许 ADD/ADDI 目的寄存器与基址不同，拒绝提前覆盖基址的低位、重复槽及错配；实际读写、RELA 行乱序镜像一致，原生工作区升级/旧锁复建。[双架构增量验收](../verification/armrv-trio/shared-high-acceptance.json)，QEMU-user 非实体板卡，不代表任意指令数据流或跨不同加数的通用页共享。

Windows x64 新增显式可重定位 CMX2/CWP3：COFF ADDR64 真实镜像地址在 PE .reloc 目录生成排序、分页 DIR64，代码立即数、初始化 RO/RW 地址槽均覆盖，ABS 标量和 RVA 不重定位；自动管理工作区在头部（格式2允许效果之后）指定 image\taslr，锁定清单确保构建模式一致。固定 CMX1 不变，ASLR 模式拒绝基址依赖 ADDR32、无地址槽或错误目录记录。Linux Win64 ABI 独立加载器分别在首选基址及两个超过4GiB的备选基址实际执行；源码包升级及旧锁复建通过，**并非 Windows OS ASLR 实测**。[专项验收](../verification/windows-x64-coff-dir64-aslr-abi-acceptance.json)。仍不支持 DLL/TLS/任意 PE 重定位或通用指令扫描。

Linux x86-64 新增固定 ET_EXEC 的受限 COPY 动态数据重定位：自动发现/固定 DSO 的强、默认可见、自然对齐 4/8 字节可写数据，支持代码 PC32 规范 MOV 读写与 LEA 地址获取。生成定义于可执行文件的动态符号及 COPY 槽，由宿主加载器复制初始化/零填充数据并重绑定 DSO 访问。版本符号、跨对象与 DSO 地址一致和实际写入，原生锁定/声明式包升级旧锁通过。初版拒绝弱或 protected、错误宽度、混合 GOT/绝对引用及伪造私有标记；非任意 COPY 或 PIE。[增量验收](../verification/linux-x64-sdk-replay/dynamic-copy-acceptance.json)。

Linux x86-64 固定 ET_EXEC 的 COPY 混合引用升级：同一强默认可见的 4/8 字节可写导出可由 PC32、规范 GOTPCREL/REX_GOTPCRELX MOV、初始化 RW R_X86_64_64 指针（内部非负偏移）共同引用。GOT MOV 放宽为 LEA，固定地址指针与 DSO 重绑定共享 COPY 槽；拒绝非规范 GOT 指令、越界/负加数和未对齐/只读地址槽。仍非一般尺寸 COPY、PIE、任意 ELF 或独立运行时加载器。[增量验收](../verification/linux-x64-sdk-replay/dynamic-copy-mixed-acceptance.json)。

ARM64/RISC-V64 窄数据重定位：AArch64 LDST8/16_ABS_LO12_NC（LDRB/LDRSB/LDRH/LDRSH/STRB/STRH），RISC-V LB/LBU/LH/LHU/SB/SH 规范共享高位对；接受 1/2 字节命名数据及自然对齐半字、奇数偏移字节。保留宽地址/重定位边界，防止小符号尺寸下溢；拒绝只读写入、错配、越界、错误低位和共享基址覆盖。增量双代、原生 SDK 升级与旧锁及回归均在 QEMU 验收，非实体板卡。[验收](../verification/armrv-trio/narrow-address-acceptance.json)。

ARM64/RISC-V64 字节粒度数据取址：规范 ADRP/ADD 与 AUIPC/ADDI 形成实际地址而非访存，允许 1 字节对象与合法任意字节内偏移；初始化对齐 RO/RW ABS64 地址槽可指向同对象或跨对象命名数据的任一有效字节（函数指针仍仅零加数），PREL32 与实际宽访存仍保持对齐、范围检查。拒绝 one-past、负偏移、超范围、非零占位与未对齐槽。两架构空 PATH 增量双代一致、声明式原生工作区实跑与旧锁重建；非实体板卡。[专项验收](../verification/armrv-trio/byte-pointer-acceptance.json)。

Windows x64 固定基址 CMX1/CWP4 名称导入：标准 AMD64 IMPORT_OBJECT_HEADER（IMPORT_CODE/IMPORT_NAME）和普通独立 COFF 共用 2–8 条锁定记录（至少两个普通对象，最多三个导入记录）。每个有效短导入对象为一个唯一 __imp_NAME IAT 槽；规范零加数 REL32 CALL/JMP [RIP+disp] 及 MOV r64,[RIP+disp]，跨对象复用同槽；生成真实 PE descriptors、ILT/IAT、DLL 名称与 hint/name 字符串。编译/链接阶段不加载 DLL，运行期交给 Windows 宿主，锁只固定输入短导入声明；Linux ABI fixture 按实际导入目录仅映射三个已知测试导出。1/2/3 导入、两 DLL、跨对象共享、尾跳转、原生管理源码包 42→43 与旧锁42通过；40项拒绝。完整编译器+11原生工具空 PATH 双代与旧回归，[验收](../verification/windows-x64-coff-named-import-abi-acceptance.json)。非 Windows OS；该初版尚无数据/序号导入、直接导入 thunk、完整 .lib 导入库解析、ASLR+DLL、DLL 输出、TLS/unwind 或运行时 DLL 字节固定。后续组合见下。

Windows CMX2/CWP5：在原生名称 DLL 导入与既有 CMX2 DIR64 配置之间建立统一构建路径，不再需要二选一。规范的有函数类型未定义名称生成一个 RIP 相对间接跳转 thunk，可用零加数 REL32 直接 CALL/JMP 和规范 ADDR64 指针引用，普通 __imp_NAME IAT 引用共享同一导入槽。CWP5 尾部记录 DIR64 计数、导入计数、排序地址槽和导入记录；写出器独立检查，移动 .idata 文件偏移但不改变 RVA，输出真实导入目录与 .reloc。RO/RW 两处指向同一 thunk，在 Linux ABI 三基址正确重定位；管理源码包 42→43、旧锁42，28 项拒绝。既有 CWP1–4 和旧专项回归、完整编译器+11工具双代通过。[验收](../verification/windows-x64-coff-import-aslr-abi-acceptance.json)。非 Windows OS，最多 3 导入、要求至少一项真实 DIR64，仍不支持完整导入归档、序号/数据导入、任意 DLL 或运行时字节固定。

Linux x86-64 静态归档符号优先级：单归档 ar-symbol 与多归档 ar-closure 共用强 > COMMON > 弱排名，不受归档/成员顺序影响；同最高等级多个定义、显式成员名冲突、缺符号与旧对象锁仍拒绝。唯一弱后备实际链接运行，与直接对象镜像一致；低等级并列不遮蔽唯一强定义。原生组合锁在重排后重放一致。COMMON 多定义合并、传统按命令行顺序提取和动态归档工作区仍不支持。增量空 PATH 双代重建编译器、归档 helper 和七项工作区工具，非全 107 项重建。[专项验收](../verification/linux-x64-sdk-replay/archive-ranking-acceptance.json)。

ARM64/RISC-V64 静态 GOT 地址对放宽：AArch64 ADR_GOT_PAGE/LD64_GOT_LO12_NC，RISC-V GOT_HI20/PCREL_LO12_I，限定相邻、同寄存器、零加数、一次消费者、已解析强符号。在原生固定 ET_EXEC 镜像内将间接地址加载改为 ADD/ADDI，保留符号位置、代码长度和锁定输入，支持应用/标准库/provider 角色及自定义命名函数的间接调用、RO/RW/BSS 数据取址。错配、缺失目标、错误类型、非规范指令与旧锁拒绝；重排 RELA 后同一镜像。新增 56 项运行对照/50 项拒绝、双架构原生 SDK 升级与旧锁重建，增量双代链接器与重建器一致。[验收](../verification/armrv-trio/got-address-acceptance.json)，仅 QEMU-user，不生成动态 GOT、不支持通用 PIC 指令数据流、动态链接或 PIE。

Windows x64 命名数据短导入：AMD64 IMPORT_DATA/IMPORT_NAME (5) 与 IMPORT_CODE (4) 共用锁定对象路径和 PE IAT；仅允许规范 REL32 MOV r64,[RIP+disp] 获取数据地址，拒绝直接裸符号 thunk 和直接 IAT CALL/JMP，不限制后续程序自己的访存。两个独立对象通过实际 IAT 槽对同一变量写读，并混合函数导入；CMX2/CWP5 加入真实 DIR64 函数指针后三个 Linux ABI 基址实跑。原生锁定工作区源码包 42→43、旧锁42，13 项新增拒绝，完整编译器+11工具空 PATH 双代及既有回归。[验收](../verification/windows-x64-coff-data-import-abi-acceptance.json)。依旧不是 Windows OS，也未解析完整 import .lib、序号、TLS/unwind 或任意 DLL 导入。
