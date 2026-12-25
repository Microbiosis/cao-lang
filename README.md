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
| Linux x86-64 | ELF64；标准库、静态第三方多对象及原生跨静态归档递归抽取、受限动态链接 | 空 PATH 双代（83 链接工具产物、24 工作区产物；最新一链接工具及三工作区工具增量双代重建）；最多八个归档中按唯一最高符号优先级（强 > COMMON > 弱）抽取 2–8 静态对象及组合锁；最多八个动态导入与八个 DSO；静态 PIC 可选弱符号指针读零；新统一静态/动态 2–8 对象入口；原生包清单发现独立对象发射器并加锁 |
| Linux ARM64 | ELF64；原生锁定静态链接 | 匹配架构 QEMU；应用、标准库与多个独立包；可写/只读/BSS、跨包 PREL32 与初始化数据 ABS64（含函数指针），ADRP/ADD 或 8/16/32/64 位整数访存命名数据地址对（支持分离、交错及共享高位） |
| Linux RISC-V64 | ELF64；原生锁定静态链接 | 匹配架构 QEMU；与 ARM64 同类独立包和固定地址数据；AUIPC/ADDI、LB/LBU/LH/LHU/LW/LWU/LD/SB/SH/SW/SD PCREL HI20/LO12_I/S（支持分离及共享高位） |
| Windows x64 | PE32+；COFF、标准库与受限第三方多对象；REL32/ADDR64/ADDR32/ADDR32NB/SECTION/SECREL、规范 MOV 立即数、ABS 常量、修饰符号、弱外部别名、分组节、受限 COMDAT 1–7；固定基址短导入对象与 PE DLL 名称导入 | 2026-12-23 旧版 Windows OS 空 PATH 双代实跑；新原生管理器自动合并 2–8 COFF 对象，Linux Win64 ABI 完整双代各 12 项及实跑，待 Windows OS 复验 |

Linux x86-64 的原生显式锁定工作区还支持 2–8 个动态多对象的构建，[验收回执](verification/linux-x64-sdk-replay/dynamic-many-acceptance.json) 包含八导入、版本符号、数据和替换 DSO 实跑。 `--shared-pin PATH.so SHA256` 另可固定构建期 DSO 的精确字节；原生驱动在私有快照中验证摘要、发现导出，且锁定对象也使用同一份快照。运行时仍按 SONAME 交给宿主加载器。[构建期 DSO 固定验收](verification/linux-x64-sdk-replay/dso-pin-acceptance.json) 记录两工具增量双代、八对象实跑及五项新拒绝测试。 新增受限动态弱符号：规范 GOT 指针读取可选数据或函数，未出现时为零，后续共享库提供时由宿主装载器解析；仍拒绝直接弱调用。显式 GNU 版本弱导入须在构建时匹配锁定 DSO 的确切版本及类型；运行时版本节点保留而可选导出缺失时指针为零，不降级到其他版本。[弱导入验收](verification/linux-x64-sdk-replay/dynamic-weak-acceptance.json) 与 [显式版本弱导入验收](verification/linux-x64-sdk-replay/dynamic-versioned-weak-acceptance.json) 记录三工具双代及原生带库工作区实跑。 强动态函数（含 GNU 版本符号）现支持直接调用与规范 GOT 地址读取共享一个装载器槽；不同对象取址一致，原生锁定工作区与直接构建一致。[强函数指针验收](verification/linux-x64-sdk-replay/dynamic-function-pointer-acceptance.json)。Linux x86-64 进一步支持初始化 RW 数据中强动态函数和数据地址的 R_X86_64_64 重定位（含版本符号；函数加数为零，数据可引用锁定 DSO 符号内的非负偏移），同一导入可同时由 GOT 与多个地址槽引用；公开锁定工作区直接构建验证一致，声明式对象/DSO 源码包的升级与旧锁复建也已实跑，[初始化指针与内部偏移验收](verification/linux-x64-sdk-replay/dynamic-interior-pointer-acceptance.json)。 另支持自动发现／锁定 DSO 的强 initial-exec TLS 导入：规范 RIP 相对 GOTTPOFF 地址加载生成 TPOFF64 槽，实际访问初始化及零填充线程局部数据（含 GNU 版本符号）。[TLS 验收](verification/linux-x64-sdk-replay/dynamic-tls-acceptance.json)。自动发现的强 PC32 数据导入新增受限 COPY：4/8 字节自然对齐可写 DSO 数据（含版本及 BSS），支持规范 RIP 相对 MOV/LEA，定义可执行文件的动态符号并发出 R_X86_64_COPY；实际跨对象/DSO 地址一致、读写、原生包升级旧锁。[COPY 初版验收](verification/linux-x64-sdk-replay/dynamic-copy-acceptance.json)。固定 ET_EXEC 的 COPY 导入现在允许同一可写数据同时被多个对象通过 PC32、规范 GOTPCREL/REX_GOTPCRELX 取址和初始化 RW R_X86_64_64 指针引用；GOT 取址转换为同一复制槽的 LEA，初始化指针写入该槽的固定地址（可含对象内部非负偏移），无需额外动态地址重定位。详见[混合 COPY 验收](verification/linux-x64-sdk-replay/dynamic-copy-mixed-acceptance.json)。

Linux x86-64 的原生管理器支持 [声明式对象工作区](native-toolchain/driver/README.md#linux-x86-64-声明式对象工作区)，从已锁定包清单自动发现独立源码发射器、编译对象、加锁和静态链接，不再手工列对象路径。八对象新旧锁重放和固定 ABI 实跑见 [验收回执](verification/workspace-replay/x64-managed-object-acceptance.json)。原生对象工作区还可自动收集锁定包中 `dso-*` 草语言字节发射器，发射 ELF 共享库并计算实际字节摘要，组合锁 v2 同时约束对象、生成的 DSO 名称和摘要；一键生成应用及 `lib/`，可用宿主 ELF 装载器实跑。[动态对象工作区验收](verification/workspace-replay/x64-managed-dso-acceptance.json)。

ARM64/RISC-V64 最新原生管理路径可从 3–16 个显式选择或按包清单自动发现的独立对象片段生成对象及组合锁（同一个锁定包可包含多个片段），无需手工拼对象包。对象工作区只需显式指定应用入口，标准库与提供者由锁定依赖包的 `obj-*` 独立 ELF 输出自动识别 ABI 角色，其余对象按包名和片段名排序；也支持原有三个角色显式选择的工作区。[自动 ABI 角色验收](verification/workspace-replay/auto-roles-acceptance.json) 记录每架构四工具增量双代、七对象升级/旧锁和十六对象实际运行。两架构现支持固定地址镜像中本地及跨对象的初始化数据 ABS64 指针（RO/RW/BSS）；[增量验收](verification/armrv-trio/absolute-data-acceptance.json)；固定地址镜像亦支持本地、外部命名与固定 ABI 函数指针，五次间接调用验证通过，[函数指针增量验收](verification/armrv-trio/function-pointer-acceptance.json)。ARM64 进一步支持相邻 ADRP/ADD 指令对直接寻址本地与跨对象 RO/RW/BSS，[页地址双代增量验收](verification/armrv-trio/page-address-acceptance.json)。ARM64 另支持 ADRP + 32/64 位 LDR/STR 缩放低12位直接读写，拒绝只读写入和越界访存，[专项验收](verification/armrv-trio/memory-address-acceptance.json)。RISC-V64 亦支持相邻 AUIPC/ADDI PCREL HI20/LO12_I 地址对，独立工作区升级78→79、旧锁78，[专项验收](verification/armrv-trio/riscv-page-address-acceptance.json)。RISC-V64 另支持相邻 AUIPC + LW/LWU/LD/SW/SD（LO12_I/S），本地与跨对象 32/64 位直接访存、自然对齐与全访问边界、只读写入拒绝，[访存专项验收](verification/armrv-trio/riscv-memory-address-acceptance.json)。RISC-V64 现按同节 AUIPC 局部标签匹配每个低位重定位，支持分离和交错指令对、重定位表任意行顺序；只修改各自两个指令槽，重叠拒绝。[交错配对验收](verification/armrv-trio/riscv-interleaved-address-acceptance.json)。ARM64 现亦支持分离、交错 ADRP/ADD 或 LDST32/64 低位配对：同一基址寄存器的最近前置 ADRP、相同符号及加数，两个槽单独校验；RELA 行换序产物一致。[ARM64 交错配对验收](verification/armrv-trio/arm64-interleaved-address-acceptance.json)。两架构进一步支持同一高位 ADRP/AUIPC 的多个规范低位 ADD/ADDI 和访存消费者，校验基址保留、重复槽和独立读写边界；[共享高位双架构验收](verification/armrv-trio/shared-high-acceptance.json)。此前两架构完整双代各 11 个产物相同，锁定图阶段三个变更工具增量双代一致，声明式用例实跑 89→90，旧锁仍为 89。锁定重放原生检查版本约束、图可达性及循环依赖（两架构各 14+2 项拒绝测试）。16 个独立包的原生构建、升级、旧锁复建均通过（35 → 36，旧锁 35）。七包以及六包七片段实跑中，只升级数据包即可使结果 89 → 90，旧锁仍复现 89。普通源码工作区的格式 1/2 在 Linux x86-64、ARM64、RISC-V64 同样核验锁定依赖图及清单内的显式片段顺序和哈希，拒绝一致但不合法的锁；[源码锁验收](verification/workspace-replay/source-lock-graph-acceptance.json) 记录各平台实跑与双代重建范围。Windows 新原生入口 `--fresh-managed` / `--reviewed-managed` 从锁定依赖包清单自动收集独立 COFF 二进制对象和草语言字节发射源码（`file object-source ENTRY SHA256`），无需手工拼 CMX1；源码四对象与混合八对象、升级 28→29、旧锁复现及八种新增拒绝测试通过 Linux Win64 ABI 验收，非 Windows OS 实测。字节发射源码不是任意高层源到 COFF 的编译。Windows CMX1 静态固定基址现支持初始化数据中的绝对指针和 RVA（函数、本地/跨对象数据）；六对象带库应用 41→42、旧锁 41，见 [绝对重定位验收](verification/windows-x64-coff-absolute-abi-acceptance.json)。新 CMX1 也支持 COFF SEARCH_ALIAS 弱外部函数和数据：有强定义优先、无强定义使用同对象已定义后备符号，独立源码包升级实跑 26→32、旧锁 26；见 [弱外部别名验收](verification/windows-x64-coff-weak-alias-abi-acceptance.json)。CMX1 现在每个对象最多 16 个输入节，支持短名与字符串表长名的 .text/.rdata/.data/.bss 及其 $ 后缀分组，跨对象按名称稳定排序；独立源码包升级 40→41、旧锁 40，[分组节双代验收](verification/windows-x64-coff-grouped-sections-abi-acceptance.json)。新 CMX1 支持非关联 COMDAT NODUPLICATES/ANY/SAME_SIZE/无重定位 EXACT_MATCH，代码和数据选择、丢弃定义引用重绑定及独立源码包升级 26→27、旧锁 26，经 [双代 ABI 验收](verification/windows-x64-coff-comdat-abi-acceptance.json)。关联 COMDAT (5) 的同对象父子链现在随根贡献共同保留或丢弃；指针/数据成组选择、丢弃外部引用重绑定，源码包升级 26→27、旧锁 26，[双代 ABI 验收](verification/windows-x64-coff-associative-abi-acceptance.json)。EXACT_MATCH 可比较规范全局目标及同节局部目标重定位语义；LARGEST (6) 按节大小选择并同步关联贡献，源码包升级 32→27、旧锁 32，[双代 ABI 验收](verification/windows-x64-coff-exact-largest-abi-acceptance.json)。NEWEST (7) 使用锁定对象时间戳选择关联组，不读取系统时间；SECTION/SECREL 生成最终 PE 节编号和节内偏移，源码包 32→27 及 37→33，均可重放旧锁。[双代 ABI 验收](verification/windows-x64-coff-newest-secrel-abi-acceptance.json)。CMX1 仍为固定基址；新增显式 CMX2/CWP3 重定位 PE：工作区声明 image\taslr（实际为制表符），从锁定独立对象/草语言发射源码生成 DIR64 基址重定位目录、启用 DYNAMIC_BASE/高熵地址，保留 RVA 与 ABS 标量；拒绝基址依赖的 ADDR32。Linux Win64 ABI 三个装载基址实跑通过，仍非 Windows OS 实测。[专项验收](verification/windows-x64-coff-dir64-aslr-abi-acceptance.json)。所有平台均有明确功能边界；不将部分 ABI、QEMU 或字节级重建称为通用链接或整个仓库完全自举。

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

ARM64/RISC-V64 原生链接器扩展到 1/2 字节命名数据、符号内奇数偏移的字节访问、带符号/无符号窄读取及字节/半字写入；同时保留共享高位、自然对齐、RO 写入拒绝和原有宽访问校验。[QEMU 增量双代与工作区验收](verification/armrv-trio/narrow-address-acceptance.json)。

ARM64/RISC-V64 数据取址扩展：规范地址计算 ADD/ADDI 与初始化 ABS64 指针允许 1 字节对象和合法任意字节偏移（实际宽访存及 PREL32 的范围与对齐检查不变）。[QEMU 增量双代与原生工作区验收](verification/armrv-trio/byte-pointer-acceptance.json)。

Windows x64 原生 CMX1 新增 AMD64 COFF 标准短导入对象（IMPORT_CODE/IMPORT_NAME）：最多 3 个独立命名函数，和普通 COFF 对象共用已锁定构建路径；解析规范 __imp_ 函数 IAT 调用、尾跳转与指针读取，CWP4 写入真实 PE import descriptors、ILT/IAT 和 hint/name 表。Linux Win64 ABI fixture 解析实际导入目录并执行三个已知函数代用实现，非真实 Windows OS/DLL loader 验收。[双代验收](verification/windows-x64-coff-named-import-abi-acceptance.json)。该初版不支持序号/数据导入、完整 import .lib、ASLR 与 DLL 混合、运行时 DLL 内容锁或通用加载器；后续已接通 ASLR 与命名 DLL 的组合。

Windows x64 CMX2/CWP5 现统一命名 DLL 导入与 DIR64 ASLR：同一导入函数可由规范 __imp_ IAT 调用，也可由有函数类型的未定义名称生成一个原生 RIP 相对跳转 thunk，支持直接 CALL/JMP 及 ADDR64 指针。RO/RW 中同一函数地址经加载器重定位，真实导入表与 .reloc 同时生成；三装载基址的 Linux Win64 ABI 实跑、原生工作区升级/旧锁重建及空 PATH 完整双代通过。[验收](verification/windows-x64-coff-import-aslr-abi-acceptance.json)。仍为限定 3 名称导入，要求至少一项真实 DIR64，未覆盖 Windows OS 实际加载、序号/数据导入、导入归档、DLL 输出或 TLS/unwind。

Windows x64 新增命名数据短导入（IMPORT_DATA/IMPORT_NAME）：接受规范 `__imp_NAME` IAT 地址加载，独立对象可读写同一 DLL 数据地址；可与函数导入及 DIR64 共同构建。直接数据调用/尾跳转和直接数据 thunk 拒绝，仍不支持序号、通用 .lib、运行时 DLL 字节固定。原生管理数据源码包升级 42→43、旧锁 42 与三基址 Linux Win64 ABI 验收见[回执](verification/windows-x64-coff-data-import-abi-acceptance.json)，非真实 Windows OS。

Linux x86-64 静态归档选取支持强、COMMON、弱定义的确定性优先级；多个低优先级候选不妨碍唯一高优先级定义，最高优先级并列仍拒绝。直接与递归跨归档选取复用独立对象锁和组合锁，重排不改变已批准产物；不等于一般 GNU 链接器的顺序搜索或 COMMON 自动合并。[增量验收](verification/linux-x64-sdk-replay/archive-ranking-acceptance.json)。

Linux ARM64/RISC-V64 原生静态链接新增规范 GOT 地址对放宽：AArch64 ADR_GOT_PAGE/LD64_GOT_LO12_NC、RISC-V GOT_HI20/PCREL_LO12_I，在相邻同寄存器零加数强符号条件下直接形成最终地址，可用于同/跨对象数据及间接函数调用。空 PATH 双代、原生 SDK 版本升级和旧锁 QEMU 验收通过；不产生动态 GOT，也不代表 PIE、动态链接或实体硬件验收。[专项验收](verification/armrv-trio/got-address-acceptance.json)。
