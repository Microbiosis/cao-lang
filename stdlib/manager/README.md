# 草语言库管理器与原生工作区

## 当前推荐入口

现有 `caolib` 是 Zig 构建的离线管理器，运行不需要 Zig；下文保留其命令和显式预链接配置。原生工作区 SDK 是逐步替代外部工具链的路径，不等于 caolib 全量源码自举。

| 目标 | 原生入口 | 范围 |
|---|---|---|
| Linux x86-64 | `cao-workspace-build`，`cao-bound-schedule` | 原生解析/锁/构建、静态多对象和归档源码发现、部分动态链接 |
| ARM64/RISC-V64 | `cao-workspace-sdk --fresh/--replay/--build-locked` | 按显式角色或包清单声明动态发现独立对象片段，精确锁定与组合；同包多片段、纯数据包均可 |
| Windows x64 | `cao-workspace-build.exe --fresh-managed` | 原生依赖解析、按清单自动合并 COFF、静态带库构建，固定标量对 ABI |

ARM/RV 正式路径（使用匹配架构 SDK、绝对路径和可信输入）：

```text
cao-workspace-sdk --fresh SDK REGISTRY WORKSPACE ABI NEW_RESULT
cao-workspace-sdk --build-locked SDK REGISTRY WORKSPACE APPROVAL ABI NEW_RESULT
cao-workspace-sdk --replay SDK REGISTRY WORKSPACE APPROVED_RESULT NEW_RESULT
cao-workspace-sdk --rebuild PREVIOUS_SDK REPOSITORY NEW_SDK
```

`--fresh` 解析并生成新锁；`--build-locked` 保留审核过的依赖版本并生成对象锁；`--replay` 复现全部审核锁。原生管理器逐包独立编译，组合 CMR1 与 CMS1 源账本，CBL3 校验源码、对象和 ABI；不需要手工打包或外部链接器。普通工作区使用显式 `use` 顺序，其独立元数据与 ABI 合约仍需校验。新 `CAO-OBJECT-WORKSPACE	1` 对象工作区在前三个 ABI 角色之外，自动发现锁定依赖包中明确声明的 `obj-*` 片段。纯数据包 RO/RW/BSS 无须伪造函数。两架构七包实跑 89→90，旧锁复现 89，拒绝损坏、重复、缺符号及改序。

[ARM/RV 依赖锁容量](../../verification/armrv-dependency-lock/README.md)：原生正式入口按实际锁长度分配，实测 274,465 字节元数据锁和 67,288 字节真实带库应用锁。锁格式不变；当时三位计划名、48 依赖包、单包清单行数及其他元数据/ABI 表示边界独立保留（独立依赖图额度随后解除）。

Windows 原生入口及跨平台完整验收说明见 [平台状态](../../docs/STATUS.md)。详细 [ARM/RV SDK](../../verification/workspace-replay/README-target.md) 和 [Windows COFF](../../verification/fixtures/win64-coff-provider/MULTI-LINK.md)。

## caolib 2.0 离线源码包命令

使用 cao.registry、cao.package、.workspace 与 .resolved。校验包、固定源码哈希并离线拼装。当前登记的 `cao-source` 含一个单指令的可组合源码片段：

    ./linux-x64/caolib verify stdlib/source
    ./linux-x64/caolib deps-tree . stdlib/source/examples/emit-cell.workspace
    ./linux-x64/caolib deps-check . stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved
    ./linux-x64/caolib deps-build . stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved snippet.cao

**源码包大小：** caolib 不再使用 256 KiB 单片源码、64 KiB 许可证或 4 MiB 拼装/格式转换的固定字节额度。按已打开普通文件的实际大小读取并校验 EOF，使用同一份快照验证语法与 SHA；组合与导出逐片写入私有文件，按锁定顺序发布。CCB1 组合回执还核对拼接内容摘要、实际字节数和尾标。Linux 原生包签发、安装、注册表和重放均采用分块私有快照及流式 SHA，不再额外限定源文件或整个注册表的固定字节额度。Win64 原生依赖解析与独立 compose 对软件包内容流式哈希并按实际大小增长缓冲区；CWB3/CMX1、普通编译器、对象/归档及依赖图、清单行数的真实协议与资源边界仍独立检查。大文件不等于无限内存/磁盘或不限目标格式。

**注册表容量：** 默认 caolib 和 Linux 同架构注册表扫描器使用实际输入大小与候选行数，不再固定为 128 候选或 64 KiB；候选身份及路径分别进行精确索引，审核去重的冲突规则不变。三架构真实 1,024 候选、85,885 字节注册表的原生门控锁、拼装及可执行程序均通过。本轮当时的默认 48 已选包限制已在后续升级中解除，当时原生 CDG2/CDL1、CDP1 和独立原生工作区仍有各自容量，随后逐项重构。详见[注册表容量验收](../../verification/caolib-registry-capacity/README.md)。Win64 独立原生注册表亦采用动态快照与候选向量，路径和身份排序检查重复、按名称二分定位候选；4,097 个实际候选、474,200 字节注册表及真实 managed 构建验收，详见[Win64 注册表容量](../../verification/win64-registry-capacity/README.md)。其选中依赖图、依赖锁与工作区输入/使用固定额度随后解除。

**依赖图容量：** 默认 caolib 使用动态选择栈、名称/锁定版本索引和非递归图遍历，不再固定为 48 已选包或 64 KiB 依赖锁/离线注册表。三架构真实 1,024 已选包、212,300 字节依赖锁，锁定、检查、离线复制、重放计划、源码拼装及 ABI 应用均通过。旧 CAO-DEPS-LOCK 1 格式不变；锁须为普通文件并验证精确 EOF。默认求解器不再以 12,000 次遍历/版本缓存条目限制成功依赖规模，改为独立的 512 次有效候选重试保护（第 513 次明确拒绝），原 CVR3 单帧仍为 64 项；独立 Linux 原生 range 也采用独立候选重试保护，CDP2 的工作量保护另计。普通 CSP1 重放计划固定额度已解除，对象角色计划另有限制。详见[求解容量](../../verification/caolib-search-capacity/README.md)。独立 CDP1 的 16 槽/32 候选由 CDP2 取代，原 CDG2 的 48 包边界和 CDL1 写出限制分别由 CDG3/CDL2 取代。详见[依赖图验收](../../verification/caolib-graph-capacity/README.md)。 Win64 原生独立 resolver 与 managed 构建亦采用动态选包/需求向量、显式决策栈及稀疏图非递归拓扑校验，解除 48 已选包、2,048 需求与 64 KiB 依赖锁/审批缓冲。4,096 选包、12,282 条需求、634,992 字节精确锁实际构建与重放通过；512 失败搜索分支预算、U32 集成锁长度与对象 ABI 独立；工作区固定输入及使用额度随后解除。详见[Win64 依赖图容量](../../verification/win64-graph-capacity/README.md)。 Win64 原生工作区采用动态快照及有序 use 向量，按名称组与精确清单索引绑定；4,099 use、1,024 根需求、361,694 字节工作区，以及 16,385 use、1,409,080 字节工作区均完成实际 managed 构建与审查重放。详见[Win64 工作区容量](../../verification/win64-workspace-capacity/README.md)。默认 Zig caolib 的工作区及普通 CSP1 固定计划额度随后解除；对象角色计划仍独立。

**工作区容量：** 默认 caolib 直接读取已打开普通文件的实际大小、验证精确 EOF，并使用动态需求/use 向量，以相同快照生成工作区摘要。CAO-DEPS-LOCK 1 及 CDL2 按实际 use 行数精确写出、核验，保留重复与顺序；CEP1 原生效果校验按 128 项分批，批内索引映射回全局 use，只有每批回执成功才继续。无 64 KiB 工作区或 128 个需求/use 的固定额度。默认和原生门控 lock/check/vendor/build/exe 走真实源码组合与执行；独立 CSP1 普通重放计划的 128 片段额度也在后续升级中解除（见下节），对象角色计划仍独立。默认求解工作量保护随后改为独立候选重试预算；SHA 长度、系统资源及目标格式等独立边界仍检查。详见[工作区容量验收](../../verification/caolib-workspace-capacity/README.md)。

**单包元数据容量：** caolib 的索引、清单、依赖声明与集合打包不再固定为 64 KiB 或 128 条，按普通文件实际大小读取，用 kind/name 精确索引检查重复、查找片段及效果声明。原生 CDS1 依赖扫描保留原始字节及结束回执；CAC1 版本约束分批验证，单包额度不再受单次验证帧限制。离线复制和注册表去重核验完整清单；旧磁盘格式不变。当时工作区及构建 use 条数仍有限制，后续解除；求解工作量与对象 ABI 独立。详见[单包元数据验收](../../verification/caolib-package-metadata/README.md)。Win64 独立原生解析与 managed 构建采用动态清单/依赖快照和精确索引，实测 4,099 文件/效果项；详见[Win64 原生单包元数据](../../verification/win64-package-metadata/README.md)。其注册表、依赖图、依赖锁与工作区输入/使用固定额度已在后续升级解除，对象数仍独立。

deps-vendor 生成锁定的离线依赖目录。list、pack、verify 和 install 处理清单内源文件。库调用编译继续使用 [CaoLink ABI 锁](../link/README.md)，没有运行时兼容回退。

[集合运算](SET-OPERATIONS.md) · [注册表去重](REGISTRY-DEDUP.md)

## 一条命令构建可执行文件（Linux x86-64）

`deps-exe` 使用已有的 `.resolved`：先校验工作区、包清单及源文件，再按工作区顺序拼装源码，并调用指定 SDK 的原生编译入口；不改锁，不需要网络或脚本，不会覆盖已有输出。SDK 目录必须来自可信的发行包。普通程序例如：

```sh
./linux-x64/caolib deps-exe . stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved . ./emit-cell
```

已有绑定的程序把绑定文件放在最后，交给同一个原生 SDK 入口：

```text
caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE BINDING
caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE BINDING ABI ABI_LOCK PROVIDER_TEXT OBJECT_LOCK
caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE BINDING --provider-object ABI ABI_LOCK PROVIDER_ELF OBJECT_LOCK
```

绑定首行需锁定**拼装后的整个源码**，第三方 ABI 与对象锁也须预先准备；命令不会为修改过的输入自动重签。绑定和第三方限制与[原生驱动](../../native-toolchain/driver/README.md)相同。普通程序与带库程序分别走原生编译器和原生带库驱动，两个子进程均以空 PATH 搜索环境运行。不支持此入口的平台不会回退。caolib 本身仍由 Zig 构建，不算作草语言 SDK 的自举产物。

使用新版 Linux x86-64 SDK 时，也可让同一工作区一次构建带两个、三个或四个第三方 ELF 对象的应用：

```text
caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE BINDING --provider-objects ABI ABI_LOCK A A_LOCK B B_LOCK [OBJECT OBJECT_LOCK ...] ENTRY [--shared LIB.so ... | --dynamic SONAME SYMBOL ...]
```

依赖锁先由管理器校验，各份对象按数量交给 SDK 的 `--native-bound-two` 、`--native-bound-three` 或 `--native-bound-four` 入口分别验锁并链接。各份对象属于同一个提供者 ABI，不是多个独立包；该命令不会自动重写锁。链接仍受 SDK 当前支持范围限制：每个对象支持受限的代码、只读、可写和 BSS 节（对齐 1、2、4、8 或 16 字节），实际合并 ELF 与原生帧按 U32 表示边界检查。新版普通带库入口直接处理二进制 ELF，并支持独立 R--/RW- 分段、多个相对重定位；具体限制见原生驱动。管理器由 Zig 构建，执行此流程不需要 Zig，也不代表管理器已经自举。

## ARM64 / RISC-V64：锁定的三对象构建

```text
caolib deps-exe REGISTRY WORKSPACE RESOLVED SDK NEW_EXE --armrv-objects TARGET APP_LOCK STDLIB_LOCK PROVIDER_LOCK
```

`TARGET` 只接受 `linux-arm64` 或 `linux-riscv64`。工作区须按应用、标准库、第三方库的顺序列出三个来自不同包的 `use` 项。每项是一个可由草语言编译、运行并输出 ELF 目标文件的草语言源码。用目标 SDK 的 `cao-prel-link-trio --author-app`、`--author-stdlib`、`--author-provider` 分别为**实际工作区源码**、ABI 和它吐出的对象生成 CBL3 锁；不能拿原始汇编快照替代源码包内的 Cao 源码。见 [CBL3 格式和验收](../../verification/armrv-trio/README.md)。

CBL3 的源码长度为非零 U32，管理器按普通文件实际长度分配并校验精确锁帧，不再使用固定 64 KiB 源码上限。普通 ELF、归档成员与 CMR1 聚合按独立 U32 长度字段及精确成员边界验证，不再使用固定 64 KiB 或 917,568 字节额度；ABI、14 个显式提供者 ELF 及 16 个选中对象仍独立；显式三角色的原始 CMR1 不再限制为 14 个归档容器，见[容器解耦](../../verification/armrv-cmr1-containers/README.md)。见[宽源锁](../../verification/armrv-wide-cbl3/README.md)及[单对象与归档验收](../../verification/armrv-wide-object/README.md)。

构建先验证工作区锁和包源，再调用 SDK 的草语言编译器及源码生成的对象写入器，核对生成的对象与锁一致，最后由目标链接器校验整份 CBL3 并生成 ELF。不自动重锁、不覆盖现有文件，也不调用外部汇编器或链接器。这条入口仍受三对象链接器的已知 ABI 和重定位限制，不是通用 ARM/RV SDK。

匹配平台可直接执行命令；从 x86-64 交叉验收可显式追加 `--runner /可信的绝对路径/qemu-aarch64` 或 `--runner /可信的绝对路径/qemu-riscv64`。SDK 与执行器都必须可信。交叉模式使用发行包的 x86-64 草语言编译器生成目标对象写入器；其余目标程序经显式执行器运行。管理器自身仍由 Zig 构建，但运行时无需安装 Zig。

### 从已锁定的工作区生成新对象锁并构建

```text
caolib deps-exe REGISTRY WORKSPACE RESOLVED SDK NEW_EXE --armrv-author TARGET ABI [--runner ABSOLUTE_PATH]
```

需要已有且有效的工作区 `.resolved`，无需预先生成三个 CBL3 对象锁。这个显式模式从校验过的源码包构建对象，由目标 SDK 在临时目录内生成并校验三份新锁，再链接应用。它不修改依赖锁、不覆盖输出，也不导出临时对象锁。要用外部提供的对象锁复现构建，仍用 `--armrv-objects`；该模式不会自动更新旧锁。ABI 声明格式及其他限制与三对象模式相同。

## Windows x64：从锁定的工作区构建带库应用

```text
caolib.exe deps-exe REGISTRY WORKSPACE RESOLVED SDK NEW_EXE --win64-author ABI COFF
```

工作区里的草语言片段按 `use` 顺序拼成应用。由 Windows 草语言工具根据实际应用源码、可信 ABI 和 COFF 对象编制临时绑定与对象锁，再由原生构建器独立验锁并写出 PE。支持的应用仍限于 `number.uadd → winpair.sum` 的现有配置，不是通用 Windows 链接。应用依赖锁不会改写，已经存在的输出不会覆盖。ABI 和 COFF 是显式的新输入，不是依赖锁已认证的包，需自行确认来源。

Linux x86-64 上的开发验收可显式传入可信的 `--runner ABSOLUTE_PATH`，否则不会尝试运行 PE。验收用的 Win64 ABI 启动器不等于 Windows 实机。

锁定构建也有不重签的入口：

```text
caolib.exe deps-exe REGISTRY WORKSPACE RESOLVED SDK NEW_EXE --win64-locked CWB3
```

CWB3 是已由草语言锁生成工具制作好的包，含应用源码、绑定、ABI、ABI 锁、对象锁与 COFF。 应用源码长度由 CWB3 实际剩余帧长决定，不再按 4096 字节拒绝；原生整体帧不再有 1 MiB 固定缓冲区额度，按实际读取字节增长，在已打开文件的实际尺寸检查 U32 整帧长度，检查分配失败、源/元数据/对象字段加和及 EOF；绑定、ABI 和对象仍遵守各自的格式限制。原始快照、必要的可修改验证副本与独立 PE 输出前缀互不覆盖，SHA 长度计数使用 64 位；分块 I/O 和短进程几何内存增长不等于常量内存或无限容量。管理器先比较工作区拼出的源码与包内源码的原始字节，再由草语言构建器验锁并链接；不会调用锁生成工具。如果源码或对象变了而没有显式更新锁，构建失败，原文件不变。该入口的 ABI 范围不变。Linux 测试仍可显式追加可信的 `--runner ABSOLUTE_PATH`。

### Windows x64：一条命令生成应用及两份锁

```text
caolib.exe deps-exe REGISTRY WORKSPACE - SDK NEW_DIRECTORY --win64-bundle ABI COFF
```

`-` 明确表示新解析依赖，不读取或更新旧锁。也可以把这一参数替换为已审核的 `cao.resolved` 路径：
只使用锁内版本，即使注册表出现更高的兼容版本，也不升级或改写原锁；
缺失、损坏或与工作区不符的锁会使构建失败。源码提供者模式同样适用。
这里仍会为显式提供的 ABI/COFF 或 CMX1/CMX2 对象集合编制新对象锁；原来的 64 KiB 对象输入额度已改为实际 U32 帧长度检查。如果两份锁都已审核，则用
`--win64-locked` 原样重放。成功后新目录包含 `app.exe`、
`cao.resolved` 和 `provider.cwb3`；解析、验锁与链接任何一步失败都不发布目录。
已有目录不覆盖。下次可用 `deps-exe ... --win64-locked` 和这两份锁复现，无需重新签锁。
仍限格式 1 和现有 Win64 ABI，ABI/COFF 是显式提供的可信输入。管理器目前仍由 Zig
构建；新命令不需要现场安装 Zig 或 C 工具链。

### Windows x64：原生管理器自动收集独立对象

```text
cao-workspace-build.exe --fresh-managed REGISTRY WORKSPACE ABI NEW_DEPS_LOCK NEW_CWB3 NEW_EXE
cao-workspace-build.exe --reviewed-managed REGISTRY WORKSPACE ABI DEPS_LOCK CWB3 NEW_EXE
```

此入口不调用 caolib，也无需调用方手工拼 CMX1。Windows 专用包清单增加
`file object ENTRY SHA256`（四列以 Tab 分隔），对象位于 `objects/ENTRY.obj`。
也可声明 `file object-source ENTRY SHA256`，对应 `objects/ENTRY.cao` 中的七指令 Cao 字节发射源码。管理器在进程内核验源码哈希、解码 COFF，并锁定实际生成的对象字节，不调用外部编译器或执行发射程序。只收集选中依赖包的声明对象，按包名和对象名排序，将实际字节和清单哈希绑定到两份锁。同包不得以预构建对象和源码重复声明同名入口。
格式 2 还要求每个对象以对应类型 `effect object ENTRY MASK` 或 `effect object-source ENTRY MASK` 声明效果并符合允许集合，不推断机器码实际效果。
当前支持预构建和源码发射的 AMD64 COFF 对象与归档（至少 2 个顶层记录，按实际整包 U32 长度及资源限制扩展、固定标量对 ABI；展开后的普通对象动态分配，短导入目录仍独立限 6 项）。历史 CMX1/CMX2 1 MiB 输入、对象发射源码的固定额度已从原生管理入口移除；
不是任意源代码的 COFF 编译路径，也不是 Zig caolib 的跨平台包安装扩展。
独立源码、预构建对象与静态归档的十六对象调用链、混合短导入、版本升级与旧锁复建已通过 Linux Win64 ABI 实跑，待新版真实 Windows OS 验收。

### Windows x64：直接使用静态库成员

`--win64-author` 和 `--win64-bundle` 的 COFF 参数可以写成
`'ar:C:\path\provider.lib:provider.obj'`。草语言读取指定的常规 .lib
成员（包括长文件名），无需先解包。只读取对象，不用库索引按符号自动抽取，
不支持导入对象、thin archive 或路径型成员名。锁校验的是所选对象字节，
不是整个 .lib 文件；不改动原库。ABI 和链接限制不变。

也可以用 `'ar-symbol:C:\path\provider.lib:cao_pfn'` 按导出符号选择对象。
管理器用 COFF 的第一个链接器索引定位成员，再核对对象自己的符号表确实定义了
该导出；选中的对象仍按原有 ABI 和锁校验。当前只选一个 AMD64 COFF 对象，
不递归抽取其他对象，不支持 DLL 导入库或通用多对象链接。

### Windows x64：从草语言提供者源码构建

```text
caolib.exe deps-exe REGISTRY WORKSPACE - SDK NEW_DIRECTORY --win64-source-bundle ABI PROVIDER.cao
```

不需要预先准备 COFF 文件。此模式使用 SDK 自带的草语言编译器生成
提供者程序，实际运行它生成 COFF，再编制两份锁并链接应用。为防止
任意代码在构建时运行，提供者仅接受有限的加减输出指令子集，并逐字节
核对生成的对象。它不是任意草语言程序转 COFF 的通用后端；ABI 和
包管理器限制与上一节相同。回放仍使用 `--win64-locked` 和已有双锁。
`--runner` 仅用于 Linux x86-64 上的交叉编译和 Win64 ABI 验收。

### 库导出的效果声明（工作区格式 2）

这是构建期接口检查。每个实际拼入程序的 `use` 条目都需要一条效果声明；工作区声明允许的效果集合。示例中的列以 Tab 分隔：

```text
CAO-WORKSPACE	2
allow	write
require	my-lib	1.0.0
use	my-lib	fragment	emit
```

库在 `cao.deps` 中写（`require` 行仍可照常使用）：

```text
CAO-DEPS	2
effect	fragment	emit	write
```

- 名称是 `read`、`write`、`spawn`；多项用逗号拼接。`pure` 表示空集合，只能单独使用。
- 每个导出独立声明。组合多个导出时，每一项所声明的效果都必须落在 `allow` 集合中。缺声明、未知效果、重复声明或超出允许集合，均在写出锁或产物之前拒绝。
- `deps-lock` 将工作区和包的 `cao.deps` 内容摘要锁定；`deps-check`、`deps-build`、`deps-exe`、`deps-vendor` 重放同一检查。声明或策略改变后必须显式重锁；格式 1 工作区保持原行为。
- 这是对可信库作者声明的检查，不推断源码实际效果，也不是运行时沙箱。格式 2 下的 `deps-exe` 暂只接受普通源码构建；额外原生对象、动态库和其他外部绑定尚无对等的锁定效果声明，因而明确拒绝。没有引入效果处理器，也不改变草语言语法或机器码后端。

Linux x86-64 可用 `bash verification/library-effects/verify.sh` 构建和实跑样例。

### 实验：使用草语言工作区锁写出器

为 `deps-lock`、`deps-check`、`deps-build`、`deps-exe` 或 `deps-vendor`
追加 `--native-lock-writer /absolute/path/to/writer`，
可由草语言生成规范锁，管理器仅按解析结果逐字段核对，不回退。
[接口、限制与验收](../../verification/workspace-lock/README.md)。

`deps-build` 和拼接源码的 `deps-exe` 还可在原生选项最前面加
`--native-compose /absolute/path/to/composer`。
草语言工具按 `use` 顺序写出已核验的源码，不自动加换行。
源码包的读取与校验仍由 caolib 负责；工具失败不会回退。

用验收包里的 `--native-workspace /abs/workspace-sdk` 可一次启用全部
原生工作区工具。缺文件或架构错误均拒绝，不回退；它不替代对象链接入口。
原生工作区也用草语言扫描 `cao.deps` 标题与字段，锁摘要仍针对原始清单字节。

On Linux x86-64, ARM64 and RISC-V64, the source workspace profile can hand version
selection and backtracking to the native solver by appending
`--native-solver /absolute/path/cao-workspace-solve`. This dynamically sized CDP2 path
does not replace package discovery or build orchestration. The same absolute
workspace runner, if supplied, also launches the same-architecture solver. See
[the solver protocol and limits](../../verification/workspace-solver/README.md).

On Linux x86-64, ARM64 and RISC-V64, append `--native-registry /absolute/path/cao-workspace-registry` after
the workspace profile (and optional native solver) to parse original
`cao.registry` rows through the native registry reader. No parser fallback
is used. The native reader validates package identifiers and every relative-path
component, and rejects repeated package/version pairs or repeated paths.
The A9 reader also parses registry semantic versions into a fixed record
(major, minor, patch as little-endian u64; prerelease and build offsets in
the original version text). Older A7 and A8 readers are rejected. The host
uses typed values for candidate ordering and independently rechecks names
and paths before file access. Each workspace or package manifest supplies its version constraints as
one CAC1 batch to that reader (maximum 128 lines). Each 27-byte result is
a mode (0 exact, 1 caret, 2 tilde) followed by the same typed version;
the result ends in AA. Empty range suffixes, overflow and prerelease/build
suffixes on ranges are rejected. A reader supporting only A9 registry
rows cannot replace this reader; there is no fallback. The manager still
reads manifests, checks package metadata, orders candidates and drives the
build; default mode is unchanged. The registry helper's ELF machine must
match the manager. On Linux the existing absolute `--native-lock-runner`
option, if supplied with the workspace profile, also runs the registry
helper (for example, for testing under matching QEMU); this does not relax
the ELF machine check.
[Target manager acceptance](../../verification/workspace-registry/README.md).

## Export a locked workspace for standalone Linux source replay

`caolib deps-replay-plan REGISTRY WORKSPACE LOCK NEW_PLAN_DIR` runs the
normal lock and effect checks, then exports ordered snapshots with a
`build.csp` manifest and provenance `cao.resolved`. Replay never re-resolves a
registry or changes a lock. It verifies each snapshot using the trusted Cao
integrity executable and compiles directly without the Zig manager:
```sh
cao-workspace-replay ABS_CAO ABS_CAO_INTEGRITY ABS_BUILD_CSP ABS_PLAN_DIR ABS_NEW_OUTPUT
```

The plan is trusted input from the authoring step. Keep it with the approved
lock; this profile does not authenticate a replacement plan. The input
directory is flat: `000.cao`, `001.cao`, ..., `999.cao`, `1000.cao`, and so on, in lock use order. Old names and CSP1 format remain valid. The ordinary plan uses an actual-size exact-EOF snapshot and checked row count, not a 128-fragment quota.
`CSP1` occupies the first LF-terminated line, followed by one lowercase
SHA-256 digest per LF-terminated line. Build output is published without
overwriting an existing file or symbolic link. The compiler and integrity
tool paths are trusted, absolute paths. Replaying does not require Zig,
caolib, a shell or Python.

When the complete source order is already known, the same native tool can
snapshot those files and create a standalone plan without caolib:

```sh
cao-workspace-replay --author ABS_CAO_INTEGRITY ABS_NEW_PLAN_DIR ABS_FRAGMENT_1 [ABS_FRAGMENT_2 ...]
```

This accepts one or more regular files in argument order, subject to OS argument and representability limits, streams their actual bytes,
rejects final-component symlinks, and publishes a new plan directory without
replacing an existing path. It does not resolve versions, check package
effects, or produce `cao.resolved`; use `deps-replay-plan` for a
registry-resolved, lock-checked export. Retain the plan in a trusted location.

For an already approved format-1 or format-2 source workspace, the same executable can
recover the snapshot directly from the registry without invoking caolib:

```sh
cao-workspace-replay --locked ABS_CAO_INTEGRITY ABS_REGISTRY_DIR ABS_WORKSPACE ABS_CAO_RESOLVED ABS_NEW_PLAN_DIR
```

It checks the pinned dependency graph against the hashed workspace and
package dependency manifests (including expected absence). Exact, caret and
tilde constraints are checked against the pinned versions; every pinned
package must be reachable and the graph must be acyclic. For both source
workspace formats, the lock's uses must match the workspace's explicit order
and the selected package manifest's declared fragment name and hash; the
copied fragment bytes must match that hash. Format 2 additionally checks the
selected effect declarations against the workspace budget. This does not
solve a newer graph, authorize an untrusted replacement lock, or audit
unselected files or licenses. Pinned package and requirement storage now grows with the actual graph, using sparse adjacency and an iterative traversal. Ordinary selected fragments grow with the actual use count; object role/ABI limits remain separate. Selected source bytes no longer have a fixed aggregate quota.
Linux x86-64, ARM64 and RISC-V64 share this validation; see the
[source lock acceptance](../../verification/workspace-replay/source-lock-graph-acceptance.json).

A bounded native first-lock path is available for fragment workspaces whose
root and transitive requirements all name exact numeric versions:

```sh
cao-workspace-replay --lock-exact ABS_CAO_INTEGRITY ABS_REGISTRY_DIR ABS_WORKSPACE ABS_NEW_RESULT_DIR
```

This walks the dependency graph, rejects conflicts and cycles, writes the
standard `cao.resolved`, and verifies and exports `plan/build.csp` and its
snapshots before publishing the result directory. Supports workspace formats
1 and 2; format 2 must pass its declared effect policy. Invoke the ordinary
replay command on the resulting `plan` directory to build. This profile does
not support ranges or prerelease/build metadata in requirements; those still
use caolib. On Linux x86-64 it uses the supplied native integrity tool and
`/proc/self/exe` to invoke the same verified plan recovery path. All three native Linux exact/range/replay readers allocate registry, selected package, requirement and dependency-lock storage from the actual input
([capacity acceptance](../../verification/standalone-native-graph/README.md)).
This is not a package installer or a substitute for verifying the provenance of a registry.

To publish the lock, plan, and Linux x86-64 executable together with one call:

```sh
cao-workspace-build --exact ABS_CAO_REPLAY ABS_CAO ABS_CAO_INTEGRITY ABS_REGISTRY_DIR ABS_WORKSPACE ABS_NEW_RESULT_DIR
cao-workspace-build --range ABS_CAO_REPLAY ABS_CAO ABS_CAO_INTEGRITY ABS_REGISTRY_DIR ABS_WORKSPACE ABS_CAO_RANGE ABS_NEW_RESULT_DIR
cao-workspace-build --locked ABS_CAO_REPLAY ABS_CAO ABS_CAO_INTEGRITY ABS_REGISTRY_DIR ABS_WORKSPACE ABS_APPROVED_LOCK ABS_NEW_RESULT_DIR
```

The exact mode uses the exact-version first-lock profile above. Range mode
uses the explicit, trusted native solver executable described below. Locked
mode accepts a previously approved lock and does not resolve versions. All
three modes publish `cao.resolved`, `plan/`, and `app` in a fresh directory only
after all checks and compilation succeed. They do not run the built
application or replace any existing output path.

The bounded native resolver handles exact, caret and tilde requirements,
including transitive constraints and tagged registry versions:

```sh
cao-workspace-range ABS_CAO_REPLAY ABS_CAO_INTEGRITY ABS_REGISTRY_ABS ABS_WORKSPACE ABS_NEW_RESULT
```

It writes a standard lock plus checked plan. Use `cao-workspace-build --range`
if you want the executable in the same invocation. Use `--locked` to rebuild
a previously approved result without solving again. Exact requirements match
the full version including prerelease and build tags. Caret and tilde bases
must be untagged and exclude prerelease candidates. Build metadata does not
change precedence; equal numeric cores use ascending raw version text.
Malformed version tags are rejected. Native Linux range resolution uses a dynamic constraint vector, name index and explicit backtracking stack; graph closure and cycle checking are independent of word width. Instead of the former 12,000-visit/materialization quota, it permits 512 alternate candidate attempts across the entire search, independent of deterministic descent and actual manifest count. Candidate traversal is restricted to exact-name registry groups; the optional CDP2 solver has a separate work guard. The disk lock format remains unchanged; fragment/manifest and object layout limits remain independent. Format-2 declaration checks still run before publication.

### Linux x86-64：原生静态构建直接选取归档成员

原生 SDK 的 `cao-bound-schedule --native-bound-two/three/four` 静态入口的对象参数
可以直接使用 `ar:/absolute/lib.a:member.o` 或
`ar-symbol:/absolute/lib.a:defined_symbol`。由草语言源码重建的独立 `cao-archive`
读取完整 GNU/BSD ELF 归档，按真实 ELF 符号定义唯一选取对象，不把归档索引当作可信定义，
在私有目录生成所选对象并使用原成员对象锁独立验证。整个路径无需 Zig、ar、nm 或系统链接器。
归档快照及成员目录按实际大小分配，不再固定限制 8 MiB 或 4096 条记录；归档解析的单对象 64 KiB 和正式链接器的单对象 32 KiB 固定文件额度已取消，统一按实际文件尺寸、SHA-256 长度和 ELF 边界校验；16 KiB 总载荷限制亦已取消；1 MiB 合并 ELF 载体限制亦已取消，仍按 U32 帧、相对重定位和各 ELF/ABI 字段边界检查。成员名称限普通 .o 文件名。
此显式静态入口支持普通 ELF 归档；混合 DSO 使用下文声明式工作区。
这不是整个归档的锁。原生工作区 `cao-workspace-build --sdk-locked-bound-two/three/four`
与 `--sdk-cohort-author-two/three/four`、`--sdk-cohort-replay-two/three/four`
也接受相同的对象选择参数；组合锁入口在私有目录中仅提取一次，然后对实际对象
字节和独立对象锁哈希、验锁及链接。重新打包或更改归档路径但对象字节及对象
顺序相同，旧组合锁可继续使用；改变成员内容须重新批准。禁止将归档选择器用于
ABI、绑定、对象锁或其他元数据参数。

同一原生入口也支持递归自动抽取：第一个对象参数写
`ar-closure:/absolute/lib.a:root_symbol`，其余对象参数写 `ar-next`；
各自的独立对象锁参数仍保留。例如三对象参数为：

```text
ar-closure:/absolute/lib.a:cao_spark_provider ROOT_LOCK ar-next DEP1_LOCK ar-next DEP2_LOCK cao_spark_provider
```

从根定义出发，按已选成员及其符号表中的强未定义符号顺序寻找唯一真实定义，
已选成员封闭循环；弱未定义符号不抽取。精确匹配 2/3/4 或 many 对象入口的锁槽数量，
缺少定义、歧义、超出槽位或锁不一致均拒绝。重新打包顺序不影响解析；不曾需要的
成员不会进入链接。组合锁哈希的是一次读取归档后提取的对象快照，不是归档名称或索引。
跨归档时，用 `|` 分隔显式绝对路径（在 shell 中将整个参数加引号）：
```text
'ar-closure:/absolute/root.a|/absolute/dep.a:root_symbol'
```
归档列表、候选、强未定义引用及显式递归选中对象按真实输入处理，不再受固定八归档、8 MiB、4096 记录、256 引用或八选中对象的额度限制；每个候选对象按实际字节及 ELF 结构校验，固定 64 KiB 文件额度已取消，实际加载段边界另计。
重复文件身份、缺失、格式不符、资源或格式计数溢出均拒绝。依赖顺序由根符号及引用顺序决定，而非归档顺序。
单个归档路径中的 `|` 仅在递归选择器保留为分隔符；明确成员选择器不变。
此能力适用于原生显式静态入口及显式工作区组合锁，不是 caolib 的 Zig 归档模式，不自动发现归档路径。声明式静态归档亦已扩容；含 DSO 的混合发现同样按实际对象及归档数量扩展，仍受动态导入与格式边界限制。


### Linux x86-64：caolib 从静态库选取已锁定的对象

`deps-exe ... --provider-objects` 的每个对象参数可写为
`'ar:/path/libexample.a:member.o'`。对应的 `*_LOCK` 仍是成员对象本身的锁，
不是整个 .a 的锁；未选取的成员不会进入程序。构建时直接读取常规 GNU 或 BSD .a，
无需运行 ar 或系统链接器。支持短名称、GNU 名称表和 LLVM BSD 内联名称；同名目标、缺失对象、过期锁、
坏档案或 thin archive 一律拒绝。不支持按未解析符号自动抽取成员。
这里的 BSD 测试使用 ELF 成员，不包含 Mach-O 或 Darwin 格式。单个库最多 8 MiB 和 4096 条记录；对象和重定位限制与原入口相同。

GNU 和 LLVM BSD 格式的 ELF .a 也可用 `'ar-symbol:/path/libexample.a:exported_symbol'` 显式选择对象。
支持 32/64 位 GNU 索引，索引必须唯一指向真实成员，成员 ELF 自己必须
定义该全局或弱符号；仍须对选中的对象提供匹配的锁。BSD 支持小端 32 位 ranlib 索引。大端、BSD 64 位索引、Mach-O 和递归自动抽取不在此模式范围内，按文件名模式不变。


### ARM64/RISC-V64：对象工作区声明式发现

在新工作区中仅指定三个 ABI 角色；以下字段之间使用实际制表符：

```text
CAO-OBJECT-WORKSPACE    1
require    app    ^1.0.0
use    app    fragment    emit
use    stdlib    fragment    emit
use    provider    fragment    emit
```

`cao-workspace-sdk --fresh` 解析依赖后，从选中版本的
`cao.package` 中发现所有声明为 `file	fragment	obj-...` 的片段，
按 (包名, 片段名) 排序，排除前三个显式选择，再独立编译、签发组合锁。
非声明文件、无关包和普通片段不参与；原生自动发现的角色数仍限 16，其 CMS1/CMR1 生产者最多 14 个提供者角色。显式三角色的原始 CMR1 按实际长度、U32 聚合字段及独立选中对象数校验，不受 14 个归档容器限制。
`--replay` / `--build-locked` 重新核对锁内清单和片段次序与摘要；
不重新选择依赖版本。并在重放时从已经验过哈希的依赖清单检查锁定图：精确版本（含标签）、^/~ 范围、全部根及其传递依赖、所有锁定包可达、无循环。即使提供一个合法但非依赖图成员的包或错误版本及其真实清单哈希，也拒绝。普通源码构建入口不接受对象工作区。
这是声明式对象发现，不是自动扫描目录或任意 ABI 链接。

Linux x86-64 原生 SDK 的 `--sdk-locked-bound-many`、`--sdk-cohort-author-many`、`--sdk-cohort-replay-many` 按实际数量处理两个或更多独立锁定静态对象和十进制 CAO-COHORT 1 组合锁；
原生静态归档递归抽取按实际数量分配。详见 [原生驱动](../../native-toolchain/driver/README.md)。
Zig caolib 的多对象参数同步扩容，明确归档成员按实际选中的归档路径缓存；原生入口无需调用 caolib。

Linux x86-64 原生管理器还接受 [声明式对象工作区](../../native-toolchain/driver/README.md#linux-x86-64-声明式对象工作区)：一个应用源码，锁定依赖图内的 `obj-*` 发射器片段各自编译、自动加锁及链接（至少 2 个普通对象，按实际数量分配；静态归档也动态扩展，含 DSO 的混合路径保留独立额度）。使用 `--sdk-managed-author` / `--sdk-managed-replay`，无需 Zig caolib 或手工传对象路径。

原生显式锁定工作区的 `--sdk-locked-bound-many` 支持两个或更多独立对象，并可在 ENTRY 后追加 `--shared LIB.so ...` 或 `--dynamic SONAME SYMBOL ...` 生成动态应用。新增 `--shared-pin LIB.so SHA256 ...` 允许此原生工作区固定每个构建期 DSO 的 SHA-256，通过实际长度私有快照完成核验和导出发现，已取消显式 DSO 的固定 16 MiB 字节额度；运行时宿主加载器不受该摘要限制。声明式 DSO 源码输出也取消固定 0xffffff 字节额度，使用同一摘要及实际资源边界；原组合锁格式不变。显式 `--dynamic` 与 `--shared` / `--shared-pin` 均支持按实际数量的独立对象队列；显式 --dynamic 的最终导入与 DSO 按实际数布局；--shared/--shared-pin 自动发现及原生工作区、caolib 支持实际数量（4,097 导入、257 DSO 实跑），声明式 DSO 组合锁按实际角色扩展（33 DSO 审核重放及 9 DSO+归档混合实跑）；保留独立加载器格式与系统资源限制。

原生显式锁定动态工作区也支持未版本化可选弱 GOT 数据/函数指针；`--shared-pin` 构建期校验后保留弱运行期查找，未找到时指针为零。版本化及直接弱调用不支持。另支持强动态初始化 RW 地址槽 R_X86_64_64（对齐、含版本化函数或数据；函数零加数，数据支持锁定 DSO 符号内非负偏移），自动发现及构建期 DSO pin 路径均可与 GOT 引用共用导入。[验收](../../verification/linux-x64-sdk-replay/dynamic-interior-pointer-acceptance.json)。

ARM64/RISC-V64 单应用选择模式如下（实际制表符分隔）：

```text
CAO-OBJECT-WORKSPACE	1
require	app	^1.0.0
use	app	fragment	emit
```

只含一个应用 `use`，其余可达依赖包必须在清单明确标记 `obj-*`。原生链接器按实际 ELF 验证结果确定唯一标准库和 provider，补充对象仍按包名、片段名排序；源账本和 CBL3 绑定自动排列后的实际对象，依赖锁仍保持规范声明顺序。缺失或重复 ABI 角色拒绝；不是任意 ABI 或一般链接器。

Linux x86-64 声明式对象工作区可用 `dso-*` 片段声明共享库字节发射器，与 `obj-*` 片段同属锁定依赖图；同一原生 author/replay 入口生成应用、DSO、源码锁和组合锁 v2，无需手工提供 DSO 参数。详见 [原生驱动](../../native-toolchain/driver/README.md#声明式共享库源码工作区linux-x86-64)；不等于通用高层源码共享库编译。

ARM64/RISC-V64 受限原生带库入口也能链接初始化 RO/RW 数据中的固定地址
ABS64 / R_RISCV_64 指针，目标可为同对象或跨对象的命名 RO/RW/BSS 数据。
仍按 CBL3 对象锁和固定 ABI 角色核验，不是动态链接或 PIE。
[专项验收](../../verification/armrv-trio/absolute-data-acceptance.json)。

初始化 RO/RW 绝对地址亦可绑定本地、跨对象或固定 ABI 函数入口；函数加数必须为零且类型匹配，仍是固定地址静态镜像。[函数指针验收](../../verification/armrv-trio/function-pointer-acceptance.json)。

ARM64 同一公开原生工作区路径支持相邻 ADRP/ADD 页地址对，直接寻址本地及其他对象的命名 RO/RW/BSS；需规范同寄存器指令、匹配 RELA 符号及加数。[页地址增量验收](../../verification/armrv-trio/page-address-acceptance.json)。ARM64 公开构建另支持 32/64 位 LDR/STR 缩放地址对，检查访问宽度、边界、自然对齐、只读权限，[增量验收](../../verification/armrv-trio/memory-address-acceptance.json)。RISC-V64 同样接通相邻 AUIPC/ADDI PCREL HI20/LO12_I，低位标签必须实际指向同节高位指令，独立包升级与旧锁通过。[RISC-V64 页地址验收](../../verification/armrv-trio/riscv-page-address-acceptance.json)。RISC-V64 也支持 AUIPC 与相邻 LW/LWU/LD/SW/SD 的 I/S 型地址重定位，覆盖跨对象 32/64 位直接读写、BSS、自然对齐及只读权限校验。[增量验收](../../verification/armrv-trio/riscv-memory-address-acceptance.json)。RISC-V64 进一步允许一个命名函数内分离、交错的 HI20/LO12_I/S，通过低位标签匹配、独立指令槽重叠校验、任意 RELA 行顺序；[交错配对验收](../../verification/armrv-trio/riscv-interleaved-address-acceptance.json)。ARM64 亦支持分离交错 ADRP/ADD/LDST32/64，最近前置同寄存器 ADRP 与低位符号/加数相同；[ARM64 交错配对验收](../../verification/armrv-trio/arm64-interleaved-address-acceptance.json)。

Windows CMX1 锁定的多对象带库构建支持固定基址初始化 RO/RW 槽的 ADDR64、ADDR32、ADDR32NB：函数指针、跨对象 RO/RW/BSS 地址及 RVA。六对象草语言发射源码包与原始对象路径一致，升级和旧锁实跑通过。[Linux Win64 ABI 验收](../../verification/windows-x64-coff-absolute-abi-acceptance.json)。不代表 Windows OS 复验或 ASLR 支持。

Windows CMX1 原生管理器接受 SEARCH_ALIAS 弱外部符号的独立对象：强定义由新版本包提供时覆盖本地后备函数或数据，旧锁仍复现原对象和行为。源码独立包 26→32、旧锁 26，错误别名/类型/重复强定义拒绝；[Linux Win64 ABI 验收](../../verification/windows-x64-coff-weak-alias-abi-acceptance.json)。非 Windows OS 实机。

Windows 原生 CMX1 对象包可以包含最多 16 个规范输入节，支持四种基类的 $ 后缀分组以及长节名；自动按节名排列贡献，跨对象链接与旧锁重放无需手工拆包。源码包升级实跑 40→41，旧锁 40，[Linux Win64 ABI 双代验收](../../verification/windows-x64-coff-grouped-sections-abi-acceptance.json)。不含 COMDAT 或 Windows OS 复验。

Windows CMX1 原生管理器可合并包含非关联 COMDAT 的独立对象包，按锁定包顺序确定 ANY/SAME_SIZE/无重定位 EXACT_MATCH 的首个贡献；NODUPLICATES 检查冲突。源码包版本升级 26→27，旧锁 26，42 次异常拒绝。[Linux Win64 ABI 双代验收](../../verification/windows-x64-coff-comdat-abi-acceptance.json)，非 Windows OS。

Windows CMX1 关联 COMDAT (5) 可将同对象的代码、RO 指针和 RW 数据按父贡献整体保留或丢弃，无需拆包；多级父链、跨对象引用和原生源码包升级 26→27、旧锁 26 已通过 [双代 Linux Win64 ABI 验收](../../verification/windows-x64-coff-associative-abi-acceptance.json)，24 次异常拒绝，非 Windows OS。

Windows CMX1 现支持语义 EXACT_MATCH 和 LARGEST：符号表行号不同但目标语义相同的贡献合并；最大贡献的关联子节一并切换。独立源码包更新 32→27、旧锁 32，原始对象和源码锁及 PE 一致；[双代 Linux Win64 ABI 验收](../../verification/windows-x64-coff-exact-largest-abi-acceptance.json)，非 Windows OS。

Windows CMX1 原生锁定构建支持 NEWEST (7) 按已锁定对象时间戳选择关联贡献；SECTION/SECREL 可将最终 PE 节索引和节内偏移写入对象初始化数据。独立源码包升级 32→27 及 37→33，旧锁保持 32、37；[双代 Linux Win64 ABI 验收](../../verification/windows-x64-coff-newest-secrel-abi-acceptance.json)，非 Windows OS。

Linux x86-64 原生声明式对象/DSO 工作区与显式锁定入口支持强 initial-exec TLS 导入（GOTTPOFF/TPOFF64），含初始化、零填充及版本化 TLS 数据，锁定源码包可升级并复建旧锁。[验收](../../verification/linux-x64-sdk-replay/dynamic-tls-acceptance.json)。仍由宿主 ELF 加载器执行 TLS 分配及运行期解析。

Linux x86-64 的 [声明式静态归档工作区](../../native-toolchain/driver/README.md#声明式静态归档工作区linux-x86-64) 使用锁定依赖中的 `arc-*` 发射器，从指定入口及普通对象的强未定义引用自动解析成员，并锁定完整归档。[混合工作区](../../native-toolchain/driver/README.md#普通对象归档及-dso-混合工作区) 同时锁定普通对象、完整归档和 DSO，并将剩余动态符号交给原生动态链接。

**原生锁写出 CDL2：** 纯草语言锁写出器采用类型标记流式行协议，取消 CDL1 的 48 包计数限制。管理器按实际字段计算精确输出长度并验证普通文件、EOF、回执和每行；CLC1 比较帧使用动态容量。旧 CDL1 写出器须重建，磁盘锁格式不变。该轮 CDG2 图门控仍限 48 包，后续 CDG3 已解除。详见[验收](../../verification/native-lock-stream/README.md)。

**原生稀疏图证书 CDG3：** 按实际依赖构建反向索引和排列，在纯草语言门控独立验证全部边与最大循环残留闭包（不是宿主 DFS 的静默替代）；固定 48×48 矩阵移除。CDG2 工具须重建；磁盘锁格式不变。当时独立 CDP1 求解器容量未变，后续由 CDP2 取代。详见[验收](../../verification/native-graph-certificate/README.md)。

**独立版本求解器 CDP2：** 移除 CDP1 固定 16 槽/32 候选位掩码；按实际稀疏约束和每槽候选范围分配，原生独立迭代回溯、增量约束交集与循环检测。宿主独立验证完整依赖闭包、版本和回执；旧 CDP1 工具须重建，磁盘锁不变。原生 100,000 搜索步上限已由 [索引式搜索升级](../../verification/cdp2-search-capacity/README.md) 替换为 512 次真正备选尝试保护；实际资源与索引表示边界仍存在。详见[验收](../../verification/native-solver-capacity/README.md)。
