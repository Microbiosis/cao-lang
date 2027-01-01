# Linux x86-64 原生构建入口

本页聚焦 Linux x86-64 的 CBP8 调度与受限 ELF 链接；其他目标并非此入口的兼容回退：[ARM64/RISC-V64 静态原生 SDK](../../verification/workspace-replay/README-target.md)、[Windows 原生 COFF/PE](../../verification/fixtures/win64-coff-provider/MULTI-LINK.md)。各目标当前验收边界见 [平台状态](../../docs/STATUS.md)。

标准库：

```sh
env -i PATH=/nonexistent ./native-toolchain/experimental/linux-x64/cao-bound-schedule \
  --native-bound . ./tensor examples/native/tensor-geometry.cao examples/native/tensor-geometry.caobind
./tensor < examples/native/tensor-geometry.bin
```

已锁定的第三方 ELF：

```sh
env -i PATH=/nonexistent ./native-toolchain/experimental/linux-x64/cao-bound-schedule \
  --native-bound --provider-object . ./ember-app \
  examples/native/static-provider.cao examples/native/ember-provider.caobind \
  examples/native/provider/ember.tsv examples/native/provider/ember.lock \
  examples/native/provider/ember.o examples/native/provider/ember-object.lock
printf '\001' | ./ember-app | od -An -tx1
```

草语言机器码文本提供者使用同样的参数顺序，但去掉 `--provider-object`，并提供文本及其对象锁。Ember 预期输出 `44 06 ff ff`。

这里不再发行旧 C 启动器、独立 C ELF 链接入口、旧的 C 生成模式或内部 C 构建桥。Linux x86-64 第三方构建使用 CBP8：前置原生任务核验源码和 ABI/对象锁，随后重新生成并比较类型回执，物化提供者、拼合应用镜像、序列化调用表并发布。普通编译请参见[根目录示例](../../README.md)。锁生成与 SDK 再自举使用下面的独立原生命令。

## 从原始第三方源码准备新锁（Linux x86-64）

`cao-abi-envelope` 检查 ABI 清单并生成固定宽度的包名和版本标识。
`cao-sha256` 从实际文件重新计算摘要，支持输出源绑定首行、ABI 锁和对象锁。
`--emit-object-lock` 的最后一个参数是同一份 ABI 清单的 33 字节摘要回执（32 字节摘要和 A6 结束标志），不是文本十六进制。实际构建会再次验证三份锁，写出锁文件并不代表获得通过。

从仓库根目录运行，`WORK` 是已存在的空工作目录。应用源码、绑定声明、ABI 文件和提供者文本均由使用者提供：

```sh
T="$PWD/native-toolchain/linux-x64"
N="$PWD/native-toolchain/experimental/linux-x64"
export PATH=/nonexistent
"$N/cao-abi-envelope" "$T" "$ABI" "$WORK/identity" > "$WORK/abi.carrier"
"$N/cao-sha256" "$T" "$ABI" > "$WORK/abi.digest"
"$N/cao-sha256" "$T" "$ABI" --emit-lock "$WORK/identity" > "$WORK/abi.lock"
"$T/provider-hex" < "$PROVIDER_TEXT" > "$WORK/provider.frame"
"$T/elf-object-pack" < "$WORK/provider.frame" > "$WORK/provider.o"
"$N/cao-sha256" "$T" "$WORK/provider.o" --emit-object-lock "$WORK/identity" "$WORK/abi.digest" > "$WORK/object.lock"
"$N/cao-sha256" "$T" "$SOURCE" --emit-lock - > "$WORK/source.header"
```

以生成的 `source.header` 作为绑定声明首行，再写入导入和调用声明。
随后使用本页的第三方构建命令，传入对应的 ABI、ABI 锁、提供者文本和对象锁。
草语言工具自行解析并封装提供者；`.caohex` 是带符号和位移标记的机器码文本，不是通用汇编语言。


## 两个锁定对象直接构建

`cao-bound-schedule --native-bound-two ABS_SDK OUTPUT SOURCE BIND ABI ABI_LOCK A A_LOCK B B_LOCK ENTRY`

本候选版允许每个对象带至多一个只读数据节，代码和只读数据支持 1、2、4、8、16 字节对齐。代码节和只读数据节中的 PC32、PC64 均可跨对象引用代码或常量；PLT32 只可从代码指向代码。普通纯代码／只读数据的旧输出不变；使用可写数据时会单独映射 RW- 段，并把只读常量放在 R-- 段。两个对象仍须属于同一 ABI，实际布局受 U32 帧及镜像可表示范围、重定位约束。
新增 Linux x86-64 双对象构建。它在空 PATH 下包含原生验锁、跨对象链接、对象封装和最终 CBP8 构建。
适用限制及例子见[第三方提供者](../../stdlib/link/STATIC-PROVIDER.md)；原 `--native-bound` 不变。

## 三个锁定对象直接构建

```text
cao-bound-schedule --native-bound-three ABS_SDK OUTPUT SOURCE BIND ABI ABI_LOCK A A_LOCK B B_LOCK C C_LOCK ENTRY
```

三个对象须属于同一提供者 ABI，各自以独立的锁验证原始文件。预链接器一次布局并全局解析三个对象，支持跨对象 PC32、PC64、指向代码的 PLT32、1/2/4/8/16 字节节对齐和只读常量。缺失或重复的符号、错锁、不可接受的重定位会被拒绝。每个对象限一个代码节及各一个只读节、可写初始化节、BSS。代码、数据、BSS 和节对齐填充计入实际合并 ELF 载体；不支持通用 ELF 或多 ABI。

## 四个锁定对象直接构建

```text
cao-bound-schedule --native-bound-four ABS_SDK OUTPUT SOURCE BIND ABI ABI_LOCK A A_LOCK B B_LOCK C C_LOCK D D_LOCK ENTRY
```

四个对象须属于同一个提供者 ABI，每个对象有独立原始文件锁。
原生预链接器统一布局及查找符号（不是逐对合并），支持跨对象 PC32/PC64 和只指向代码的 PLT32。
每个对象仍受限于单代码节以及各一个 RO、初始化 RW 与 BSS 节，代码、数据与对齐填充按实际布局检查。二、三、四对象正式入口均先分别验锁并预链接，再把二进制 ELF 对象和新内部锁交给原生提供者加载流程，不需要 `provider-hex` 或 `elf-object-pack`。默认路径为静态链接，仍不包括多 ABI 或任意 ELF；显式动态导入见下文。

端到端验收：`CAO_TEST_LARGE_PROVIDER=2097152 bash verification/four-object/verify-entrypoints.sh`。验收夹具采用实际 2,097,152 字节填充；在移除了两个文本转换工具的 SDK 中，从普通草语言源码同时调用标准库和四对象提供者，直接入口与 `caolib deps-exe` 输出相同。16385 字节现在也可构建；旧额度已取消。下游 1 MiB 原始合并 ELF 与提供者镜像额度亦已取消，按实际帧和镜像长度动态分配；实测 2,097,668 及 16,777,732 字节实际合并载荷。直接单对象的头/符号/重定位预解析 u24 字段已升级为 u32，真实 33,555,852 字节原始 ELF 的三个字段均跨旧边界并通过实际执行。二、三对象等价覆盖见 `bash verification/multi-object-large/verify.sh`，同样在没有文本转换工具的 SDK 中运行。

PC64 是 8 字节有符号相对重定位（S + A − P），源位置和目的地均可在代码或只读数据中。
只读节的重定位表仅允许 PC32 和 PC64。各个表必须指向正确的节和符号表，拒绝重复表、
溢出、越过节末尾或相互覆盖的写入。只读数据偏移表及函数分发实跑见
[只读节重定位验收](../../verification/ro-relocations/README.md)。
验收：CAO_TEST_PC64=1 bash verification/four-object/verify-entrypoints.sh。

静态 PIC（受限）：已绑定到同一镜像内的符号时，Linux x86-64 预链接器
支持 GCC 产生的 `R_X86_64_REX_GOTPCRELX` 的 64 位 RIP 相对 MOV 取址形式。
它把取址改为 LEA，不创建 GOT，也不提供动态链接。只接受带 −4 加数、
零位移占位和规定指令字节的形式；整条 7 字节指令参加重叠检查。
验收：`CAO_TEST_STATIC_PIC=1 bash verification/four-object/verify-entrypoints.sh`。

使用 GCC `-fPIC -fno-plt` 编出来的直接符号调用也可以静态链接。对
`R_X86_64_GOTPCRELX`，仅接受加数 -4、零位移占位符的 RIP 相对间接
`call` 或 `jmp`，并要求目标落在代码中。预链接器等长改写为直接跳转，不生成
GOT 或 PLT；指令和位移的全部字节都不能与别的重定位重叠。其他无 REX 的
GOT 取址形式仍未支持。

静态弱符号（受限）：对于已定义、默认可见的 ELF `STB_WEAK` 函数及数据，
同名唯一强定义优先；其次为合并的 COMMON 暂定定义；均没有时按输入对象及符号表顺序选择首个弱定义。
两个强定义仍拒绝。支持代码、只读、可写和 BSS 节中的常规已定义符号，
沿用既有重定位限制。弱 ABI 入口和匹配的未支持定义节（例如 SHN_ABS）拒绝。
静态且无动态导入时，默认可见的未定义弱符号以 S=0 处理：
绝对 R_X86_64_64/32/32S 写入 S+A（宽度仍检查），可用于正式带库应用的代码立即数及
RO/RW 可选指针；若符号实际上已定义，仍不能将其未知装载地址固化到 ET_REL 中。
固定基址 ET_EXEC 还支持 RO/RW 中 PC32/PC64 的 S+A-P；可重定位载体没有确定 P，拒绝。
静态缺失弱符号的规范 RIP 相对 64 位 GOT 指针读取（R_X86_64_REX_GOTPCRELX 或 GOTPCREL，addend -4）现在直接变为同长度 MOV r64,0，保留标志位及原寄存器，不依赖装载基址。普通带库载体与固定基址 ET_EXEC 均可使用；完整七字节占用检查。未解析弱引用用于 PLT、间接调用/跳转、非规范 GOT 指令、动态导入及其他未支持形式仍拒绝。
验收：`CAO_TEST_WEAK_ZERO=1 bash verification/four-object/verify-entrypoints.sh` 与
`CAO_TEST_WEAK_ZERO=1 bash verification/linux-x64-fixed-abs/verify.sh`。
验收：`CAO_TEST_WEAK=1 bash verification/four-object/verify-entrypoints.sh`。
本例经过 SDK 与 caolib 两个正式入口，独立锁定四个对象，并验证强符号覆盖弱定义
与无歧义的纯强符号对照结果相同。

静态 COMMON：带库镜像与固定地址可执行文件支持最多 64 个默认可见的
全局对象型 SHN_COMMON 名字，按最大尺寸及最大对齐（1–16 字节）合并，
分配零初始化的 BSS 存储。强定义覆盖 COMMON，COMMON 覆盖弱定义；
被强定义覆盖的暂定空间仍计入容量上限。普通纯 ET_REL 导出不支持 COMMON。
隐藏、错误对齐、超容量、作为 ABI 入口或分支目标的 COMMON 拒绝。
验收：`CAO_TEST_COMMON=1 bash verification/four-object/verify-entrypoints.sh` 与
`CAO_TEST_COMMON=1 bash verification/linux-x64-fixed-abs/verify.sh`。

ELF 符号大小重定位：支持 `R_X86_64_SIZE32`、`R_X86_64_SIZE64`，
使用已解析定义的精确 `st_size`（COMMON 使用合并后的最大尺寸），
而非符号地址或推测的节长度。接受代码立即数、只读表和可写表，
含普通局部、全局、已定义弱符号；静态未定义弱符号的尺寸为零。
计算无符号 Z+A，拒绝负结果、32 位溢出、越节声明和重定位重叠。
无动态未定义尺寸支持。固定地址 ET_EXEC 和纯 ET_REL 均可处理确定尺寸；
普通 ET_REL 仍拒绝 COMMON。验收：
`CAO_TEST_SIZE=1 bash verification/four-object/verify-entrypoints.sh` 与
`CAO_TEST_SIZE=1 bash verification/linux-x64-fixed-abs/verify.sh`。

### 动态容量原生预链接对象（实验入口）

```text
cao-two-object --locked-rel-four SDK SOURCE BINDING ABI ABI_LOCK A A_LOCK B B_LOCK C C_LOCK D D_LOCK ENTRY > merged.o
```

另有 `--locked-rel-two` 和 `--locked-rel-three`，各自严格匹配对象数。原始对象逐份验锁，统一解析跨对象引用并修正重定位。产物直接是
ELF64 可重定位对象，不经单字节长度的十六进制中间格式；代码、只读常量与填充按真实布局分配，并检查各重定位宽度、地址及系统资源。只导出 ABI 指定的一个代码入口，无待处理重定位。
只读字节暂与代码放在同一个段，依然是同一 ABI，且不支持可写节和动态链接。
这些入口与正式构建共用同一预链接器。独立文本输出接口不用于正式多对象构建。
测试见 `verification/four-object-large/verify.sh`。

### 普通应用的可写数据与动态导入

上述二、三、四对象命令和 `caolib deps-exe --provider-objects` 可链接含
一个初始化可写节和一个零填充 BSS 节的每个提供者对象。可从代码或只读数据
跨对象使用相对引用；受限 RW 节自身的 PC32/PC64、固定地址 ET_EXEC 的绝对重定位及符号大小、绝对符号值亦已扩展。本地 TLS 和任意重定位仍不支持；动态 initial-exec TLS 见下。
有可写数据时，应用与提供者代码为 RX，只读数据及绑定表为 R--，可写存储为 RW-。

命令末尾追加 `--dynamic SONAME SYMBOL` 可显式导入共享库函数。也可追加 `--shared PATH.so` 自动发现；未声明 SONAME 的库按文件名写入运行时依赖，不写入构建路径。
最多 8 个动态导入和 8 个 DSO；自动发现入口支持 [PIC 数据和 GNU 版本符号](../../verification/dynamic-versioned/README.md)。三种方式不可混用。新增 `--shared-pin PATH.so SHA256`：每个库指定 64 位小写十六进制 SHA-256；先将独立对象和 DSO 读入私有快照，原生摘要工具验 DSO 后再从相同快照读取导出；错误摘要或改变的文件拒绝构建。显式 DSO 及显式锁定工作区已取消固定 16 MiB / 0xffffff 字节文件额度：按实际文件长度进行私有快照及映射，校验完整长度；受 SHA-256 位长度、真实系统资源及 ELF 表结构约束。声明式 DSO 源码发射产物同样按实际长度检查并以相同 SHA-256 长度边界、ELF 与系统资源约束为准。仍按 SONAME（或原文件名）运行时加载，不对运行时 DSO 做哈希校验。
链接器会把已验锁对象里的受支持外部函数调用转换为链接器生成的跳板，或沿用显式跳板。运行依赖宿主的 glibc ELF 装载器；动态库文件
由可信运行环境提供，原对象锁不包含它。用法与测试见
[动态带库构建](../../verification/dynamic-bound/README.md)。

静态 ELF 符号可见性：普通带库构建的已引用、强全局函数及对象（含 NOTYPE）
支持 HIDDEN / PROTECTED 定义，隐藏引用可绑定同一静态链接组内的定义。
代码、只读数据、可写数据、BSS 与 SIZE32/SIZE64 使用统一选择与重定位规则。
非默认可见的 ABI 入口、弱定义、COMMON、ABS、INTERNAL、保留可见性位以及
动态导入路径仍拒绝；不将非默认符号升级为动态导入或默认为零。
已引用同名重复强定义仍拒绝；不承诺未引用符号的全局重复扫描。
验收：`CAO_TEST_VISIBILITY=1 bash verification/four-object/verify-entrypoints.sh`；
`CAO_TEST_VISIBILITY=1 bash verification/dynamic-versioned/verify.sh`。

原生静态归档递归抽取对 PIC 对象仅忽略无实际重定位引用的规范 GNU `_GLOBAL_OFFSET_TABLE_` 占位符；真正的 GOT-base 重定位仍拒绝。缺失弱符号的规范 GOT 指针读取与此配合，归档中的可选成员不会被隐式抽取。

### 统一静态与动态多对象入口（按实际对象数量扩容）

```text
cao-bound-schedule --native-bound-many SDK EXE SOURCE BIND ABI ABI_LOCK OBJECT OBJECT_LOCK ... ENTRY
cao-two-object --locked-exec-many SDK SOURCE BIND ABI ABI_LOCK OBJECT OBJECT_LOCK ... ENTRY
cao-two-object --locked-rel-many SDK SOURCE BIND ABI ABI_LOCK OBJECT OBJECT_LOCK ... ENTRY
```

前一个正式带库入口根据成对的对象路径与锁数量动态分配独立对象描述符与私有快照，
取消固定八对象额度；最低两个对象，实际受进程参数、可用内存、目标文件实际长度及 SHA-256 位长度、
实际 U32 原始合并 ELF 与帧可表示范围（含 544 字节头）、受限重定位和固定提供者 ABI 约束。只读/可写布局及跨对象符号解析
使用统一循环；不拼接输入对象、不跳过单对象锁。后两个为固定地址 ET_EXEC 和受限 ET_REL
直接测试入口。原生归档选择器（含 `ar-closure:/absolute/archive.a:root` 和 `ar-next`）支持静态 many 对象，归档快照、候选、实际闭包及私有路径动态分配；显式原始/组合锁保持兼容。
含 DSO 的声明式混合工作区也按实际对象和归档数量扩容。显式 DSO 自动发现按实际对象数量分配私有快照，并以哈希索引管理暂时未定义的符号。
同一 many 入口也接受在 ENTRY 后的 `--shared LIB.so ...` 或 `--dynamic SONAME SYMBOL ...`，最多八个导入、八个 DSO；显式 `--dynamic` 独立对象数量不再固定为八，
`--shared` / `--shared-pin` 自动发现也不再固定八个独立对象；静态解析结束后仍最多八个动态导入。动态 many 的原生工作区使用 `--sdk-locked-bound-many` 同样追加后缀；动态路径可追加 `--shared-pin LIB.so SHA256 ...` 批准构建期每个 DSO 的字节，DSO 运行时仍由宿主加载器按 SONAME 解析，可能替换，显式 many 的 DSO 后缀不与静态组合锁 author/replay 混用；包内 DSO 自动发现及动态组合锁由下文声明式对象工作区提供。Zig caolib 的 `--provider-objects` 同步扩容，并缓存实际选择的归档，非自动递归归档抽取。

```text
cao-workspace-build --sdk-cohort-author-many WORKSPACE_SDK LINK_SDK REGISTRY WORKSPACE RESOLVED NEW_DIR BIND ABI ABI_LOCK OBJ LOCK ... ENTRY
cao-workspace-build --sdk-cohort-replay-many WORKSPACE_SDK LINK_SDK REGISTRY WORKSPACE RESOLVED NEW_DIR BIND ABI ABI_LOCK OBJ LOCK ... ENTRY APPROVED_COHORT
cao-workspace-build --sdk-locked-bound-many WORKSPACE_SDK LINK_SDK REGISTRY WORKSPACE RESOLVED NEW_DIR BIND ABI ABI_LOCK OBJ LOCK ... ENTRY
```

显式静态组合锁沿用 CAO-COHORT 1，N 为十进制对象数，按实际 5+2N 个输入哈希
动态创建与逐字节重放。旧 2–8 对象锁保持字节一致；对象改变时须重新生成新锁。
取消固定 4096 字节锁记录和 21 项私有快照限制。显式原生归档选择和下述声明式普通对象均按实际数量扩展；声明式静态归档也按实际数量扩展；声明式含 DSO 的工作区按实际对象、归档数量及真实资源/格式边界扩容，最多八个动态导入和八个 DSO。


### Linux x86-64 声明式对象工作区

```text
CAO-OBJECT-WORKSPACE	1
require	app	^1.0.0
use	app	fragment	app
```

上面字段之间为实际制表符。必须显式选择一个普通应用源码片段。已解析的根和传递依赖包清单中所有 `file	fragment	obj-名称	SHA256` 行自动按包名、片段名排序并验证。每个 `obj-*` 是可由 Cao 编译成独立字节发射器的源码，发射结果须为 AMD64 ELF ET_REL；不是任意高层函数的目标文件编译。仅选取可达、已锁定的包版本，不扫描目录；无清单或不可达片段不会纳入。至少 2 个普通对象，按实际数量分配；每个对象按实际文件长度快照及验锁、U32 原始合并 ELF 与帧可表示范围、固定提供者 ABI（普通工作区格式 1/2 不进入此路径）。静态归档和含 DSO 的自动发现均可动态扩展；最终动态导入和 DSO 仍各限八个。

```text
cao-workspace-build --sdk-managed-author WORKSPACE_SDK LINK_SDK REGISTRY WORKSPACE NEW_DIR BIND ABI ABI_LOCK ENTRY
cao-workspace-build --sdk-managed-replay WORKSPACE_SDK LINK_SDK REGISTRY WORKSPACE NEW_DIR BIND ABI ABI_LOCK ENTRY APPROVED_DEPS_LOCK APPROVED_COHORT
```

新建入口从清单解析范围、生成依赖锁；重放只使用批准的已锁定包版本，重新验证依赖图及片段哈希。原生驱动分别编译发射器、自动生成每个对象的 ABI 锁、组合锁、链接标准库及第三方代码，并原子发布 `NEW_DIR/app`、`cao.resolved`、`cao.cohort`、`plan/`。组合锁含工作区、依赖锁、绑定、ABI、ABI 锁与按顺序的对象和锁哈希；版本更新必须生成新的批准记录。既有普通源码与显式对象入口保持不变；静态归档和共享库分别可使用下文的声明式入口。

验证：`python3 verification/workspace-replay/verify-x64-managed-objects.py G1 G2 LINK_G1 LINK_G2`（测试样本的汇编与编码属于开发期，正式入口不调用外部汇编器）。大对象组独立验收见 [声明式工作区对象容量](../../verification/linux-x64-managed-object-capacity/README.md)。

动态自动发现支持可选弱数据/函数 GOT 指针读取（`STB_WEAK`、`R_X86_64_GLOB_DAT`）。已知函数类型的可选弱符号可使用规范的 CALL/JMP（PLT32、PC32 或 GOT 间接分支），调用跳板与函数指针读取共用同一装载器槽；GNU 显式版本引用在构建时要求精确匹配，运行时仍可以缺失（版本节点须保留）。缺失时槽为零，**应用必须先检查函数地址再调用，或保证当前路径不调用缺失函数**；弱数据不能用作控制转移。此能力适用于 `--shared`、`--shared-pin` 及声明式工作区，不增加运行期 DSO 内容锁。

强动态函数地址读取与调用可共用一个真实 GOT 槽，包括 GNU 版本化符号。支持规范 RIP 相对 MOV、直接 CALL/JMP 和已支持的 GOT 间接分支；自动发现构建路径保持多个对象得到同一个装载器解析的地址，而非不同跳板地址。该机制同样适用于显式 DSO 摘要 pin；不支持任意动态地址重定位。

### 声明式静态归档工作区（Linux x86-64）

沿用上述 `CAO-OBJECT-WORKSPACE` 和 `--sdk-managed-author/replay`。依赖包在清单中声明 `file fragment arc-名称 SHA256`，草语言发射器产出 GNU/BSD 静态 ELF 对象归档。解析器在可达且锁定的包内按包名和片段名选定归档源；驱动从 ENTRY 自动递归选择唯一最高优先级定义（强 > COMMON > 弱），可与普通 `obj-*` 发射对象组成同一静态闭包，共至少 2 个选中对象，归档清单、显式对象及递归选中对象按实际数量分配，生成独立对象锁，链接及原子发布程序。

计划以 `ARC1` 标记；组合锁版本 3 首行 `CAO-COHORT	3	x86-64	N	M`（N 为选取对象数、M 为归档数，均为规范十进制），其余按顺序锁定工作区、依赖锁、绑定、ABI、ABI 锁、对象和对象锁，再附 M 个完整归档字节摘要，包括未选取成员。升级或任何锁/源摘要变化需重新批准；旧锁可复建。普通对象按锁定顺序先纳入闭包，已存在的普通对象定义优先满足引用；归档补齐入口及所有普通对象的强未定义引用，按强 > COMMON > 弱选取唯一成员。

验收：`python3 verification/workspace-replay/verify-x64-managed-archive.py G1 G2 --receipt receipt.json`。

### 普通对象、归档及 DSO 混合工作区

同一工作区可声明 `obj-*`、`arc-*`、`dso-*`。先纳入锁定普通对象，归档按现有强 > COMMON > 弱的唯一最高定义规则递归抽取，未找到静态定义的强引用交给锁定 DSO 的原生符号解析和重定位阶段；入口仍必须由静态对象定义，歧义直接拒绝。最终至少 2 个静态对象（实际数量）与最多 8 个 DSO 链接；动态导入数量及重定位沿用现有入口。计划顺序为普通对象、`ARC1` 区、`DSO1` 区；组合锁版本 4 的首行为 `CAO-COHORT\t4\tx86-64\tN\tA\tD`（N 选取对象、A 归档、D DSO 数，均为十进制），记录所有对象、完整归档摘要及 SONAME 和 DSO 字节摘要。单独静态归档 v3、单独 DSO v2 格式保持原样。运行时由宿主装载 DSO。

验收：`CAO_TEST_MIXED_ARCHIVE=1 python3 -B verification/workspace-replay/verify-x64-managed-dso.py G1 G2 G1 G2`。

### 声明式共享库源码工作区（Linux x86-64）

沿用 `--sdk-managed-author SDK LINK_ROOT REGISTRY WORKSPACE NEW_DIR BIND ABI ABI_LOCK ENTRY` 与 `--sdk-managed-replay ... APPROVED_DEPS_LOCK APPROVED_COHORT`。依赖包在原 `file fragment ENTRY SHA256` 清单中声明 `obj-*` ELF ET_REL 发射器和 `dso-*` ELF ET_DYN 发射器，显式 `use` 仍只指定应用。原生解析器按照对象组、共享库组内的包名/入口稳定排序，将所有源码快照与哈希绑定至依赖锁；后者在 `build.csp` 以 `DSO1` 标记。

驱动编译并运行锁定的字节发射器，解析生成的加载器视图，按 SONAME（无 SONAME 时为 dso-N.so）写入 `lib/`，同名库拒绝。组合锁版本 2 的首行是 `CAO-COHORT\t2\tx86-64\tN\tM`（N 对象、M DSO，均为十进制），随后入口、原有 5+2N 个输入摘要，再逐个记录 DSO 文件名与 64 位十六进制摘要（各占一行）。同时固定对象、DSO 名称和实际生成字节的 SHA-256，原生构建使用 `--shared-pin` 复核同一字节。静态工作区仍生成原生组合锁版本 1。应用和库、两份锁、计划一起原子发布。示例运行：`LD_LIBRARY_PATH=/absolute/NEW_DIR/lib /absolute/NEW_DIR/app`。限制：至少 2 个对象、1–8 DSO，Cao 字节发射器而非通用高级源编译成共享库；不自动链接任意共享库依赖树，也不保证宿主运行期字节不被替换。

Linux x86-64 原生自动 DSO 发现和构建期摘要锁定也支持初始化 RW 中
强动态 `R_X86_64_64` 指针槽（含版本函数及数据）。函数仅零加数；
数据偏移须非负、小于锁定 DSO 的符号尺寸且不超过 0x7fffffff。直接
构建、`--sdk-locked-bound-many` 与声明式 DSO 路径共用原生驱动；
同一导入可以包含 GOT 引用与多个初始化地址槽，宿主 ELF 加载器解析。
拒绝 RO/RX、BSS、负/越界数据加数、非零函数加数、弱绝对导入、未对齐及重叠槽。
见 [专项验收](../../verification/linux-x64-sdk-replay/dynamic-interior-pointer-acceptance.json)。

### Linux x86-64 initial-exec TLS 导入

自动发现及 --shared-pin 路径支持强 STT_TLS 导入，包含 GNU 版本符号。ELF DSO 的 PT_TLS 及符号尺寸必须有效。原始 ET_REL 引用仅接受规范 RIP 相对 MOV R_X86_64_GOTTPOFF（加数 -4、零占位），由原生预链接器和动态写出器生成每符号一个 R_X86_64_TPOFF64 槽并设置 DF_STATIC_TLS；实际线程偏移由宿主加载器计算。可组合普通函数、数据和 TLS 导入。弱 TLS、TLSGD/TLSDESC、本地 TLS、非规范指令及混合普通/TLS 引用拒绝；构建锁不固定运行时共享库字节。见 [验收](../../verification/linux-x64-sdk-replay/dynamic-tls-acceptance.json)。
