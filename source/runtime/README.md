# 由草语言源码生成的实验性 Linux x86-64 运行时

linux-x64-tape-seed.cao 是此阶段的构建输入。它按原生指令编码
写出自行实现的运行时、ELF64 头和程序头，并用循环构造空白应用槽。
不读取或复制既有运行时 ELF、C 库或预编译 C 驱动。构建和生成阶段
不需要 C、Zig、系统汇编器或链接器；只需固定的上一代草语言编译器。
linux-x64-tape.reference.S 把同一组机器指令写成助记符，便于审查，
不参与草语言重建。此次用系统汇编器仅在开发阶段对照这些编码。

    PATH=/nonexistent ./bootstrap/linux-x64/cao source/runtime/linux-x64-tape-seed.cao ./make-tape-seed
    PATH=/nonexistent ./make-tape-seed > ./tape-seed
    chmod +x ./tape-seed

这里的重定向保存原始字节；chmod 只设置文件权限，不参与生成。
ELF 入口为 0x401000，文件偏移 4608 处是 1 MiB 应用槽。执行映射
为 RX，栈和运行时通过 mmap 建立的数据纸带不可执行。
纸带坐标与旧版的 ±16 MiB 边界一致，读入 EOF 时格值保持原样。
支持移动、字节增减、取值、清零、读取、原始字节/十进制输出，
以及应用后端用这些操作构造的循环。

这是 **只含纸带和 I/O 的新种子**。未链接镜像、越界移动和库调用会
拒绝执行；不会回退到旧种子。当前默认带库构建仍使用原有种子，
实验种子不替换它。源码生成的本机纸带运行时不等于已经迁完
标准库分派、第三方 ABI、完整命令入口或一键自举。

验收还把 compiler.cao 的应用机器码装进了这个新种子。实验目录的
cao-tape-compiler-filter 是这个可执行样件，接受「目标选择字节
+ 源码 + NUL」，从标准输出写原生程序。例如 Linux x86-64 目标
选择字节为 02。它不是完整 CLI，也没有库分派能力。

## 实验带库种子

linux-x64-bound-seed.cao 在纸带运行时上实现了 CI_CALL：使用原生
镜像绑定表的服务号、方法、参数宽度和类型标签，构造实际请求，并调用
同一 ELF 内已链接的静态提供者。返回的状态按小端放回纸带；只有状态、
响应长度和结果标签全部正确，才复制结果。调用不移动纸带指针。
运行时只接收可信链接器生成的镜像，不隔离静态库代码，也不是动态链接器。

带库种子的生成命令同上，把源码换成 linux-x64-bound-seed.cao。
可读的指令对照是 linux-x64-bound.reference.S，不是生成过程的依赖。
默认工具链不会自动选择实验种子；实验文件是
native-toolchain/experimental/linux-x64/cao-bound-seed。

Linux x86-64 的草语言源码运行时已实现统一 ABI 的全部 77 项方法，
覆盖任意精度整数、静态类型检查、协程、异步和并行等。
并行用同进程的 Linux 工作线程；异步使用两个 `CLONE_VM|SIGCHLD`
共享内存 worker、futex 阻塞唤醒及回收，并非 pthread 同线程组。
现有绑定大小限制不变；这里只断言 Linux x86-64 的实测，不外推其他平台。
目前允许最多 32 个参数，拼好的请求和期望的结果载荷各不超过 4096
字节；第三方 SysV 调用仍提供标准规定的 64 KiB 输出区。未实现的
标准库方法会返回路由错误，不调用旧 C 运行时。默认构建入口和其他
标准库方法仍未迁移。

## 实验原生文件命令

linux-x64-cli-seed.cao 进一步提供面向编译器内核的文件入口。
用原生后端将 compiler.cao 放进这个种子后，生成的
native-toolchain/experimental/linux-x64/cao-file-compiler 可直接使用：

    ./native-toolchain/experimental/linux-x64/cao-file-compiler example.cao ./example
    ./native-toolchain/experimental/linux-x64/cao-file-compiler linux-arm64 example.cao ./example-arm64

宿主是 Linux x86-64；目标可选 linux-x64（默认）、linux-arm64、
linux-riscv64、win64。它直接读取普通文件、注入目标选择字节和 EOF
终止符，收集编译器生成的完整镜像后，才在目标所在目录写入随机命名的
暂存文件并用硬链接发布。需要目录可写且文件系统支持硬链接；目标必须
不存在。编译或发布失败不覆盖原文件，不把部分镜像留在目标路径。
运行命令不需要脚本、C 编译器、外部链接器或 PATH 下的命令。
空参数仍是原始流入口，同一运行时的已绑定程序仍可用空参数执行。

这条 CLI 只编译普通源码，不是支持绑定清单、库链接和工具链打包
的完整统一驱动。linux-x64-cli.reference.S 是指令审阅用对照，
不参与草语言生成种子的步骤。

## 实验带库镜像组装入口

由 linux-x64-image-seed.cao 生成的新版种子，保留原文件编译功能，
并提供下面的内部构建入口：

    ./native-toolchain/experimental/linux-x64/cao-image-seed --emit-bound link.frame ./application

空种子不再需要嵌入编译器机器码即可发件，只接受 `--emit-bound`；
普通源码文件编译仍由装载编译器的 `cao-image-compiler` 接受。
它接收前面阶段已校验过的二进制链接输入，不接收目录、原始 ABI 清单
或未重定位的通用 .o。发布过程不用脚本或 C 驱动。当前支持 Linux
x86-64，最多一份静态提供者和草语言实验标准库，无外部库时也能输出。

帧固定头为 24 字节：
[CAOBLD1 + NUL][应用长度 u32][提供者长度 u32][相对入口 u32]
[绑定行数 u16][包数 u8][提供者包序号 u8，255 表示无提供者]。
其后依次是应用机器码、内部重定位已完成的提供者字节、108 字节包行、
202 字节绑定行和 A7。所有整数小端，尾标记后必须是 EOF。输入包行的
提供者起始位置、槽内入口字段都为零；本命令按实际应用长度对齐并填入。
第三方包行的首尾服务编号须相同且大于 11，无提供者时其值为零。

本命令计算真实的 16 字节对齐、校验镜像槽、包归属和绑定宽度，
重建 ELF 并使用前一阶段的同目录无覆盖发布机制。它不验证原始依赖锁，
也不会为原始 ELF 目标文件做重定位；这些仍是准备链接输入的上游工作。
不可信的机器码和第三方库不是此命令的输入。常规带库源码到链接输入
的统一驱动尚未迁完。

### 从实际源码和锁走到新版运行时

过渡统一驱动中的 --native-bound 已经把上游接到该入口。例如：

    ./native-toolchain/linux-x64/cao-native-build --native-bound . ./app source.cao source.bind
    ./native-toolchain/linux-x64/cao-native-build --native-bound --provider-object . ./app source.cao source.bind provider.tsv provider.lock provider.o provider-object.lock

第一条只链接实验标准库。第二条接收带原生对象锁的单个第三方
提供者；如果手中是 provider.caohex 及其锁，去掉 --provider-object。
过渡驱动在私有目录快照源码、绑定、ABI 和锁，准备不带最终位置
的链接帧；草语言序列化表，随后交给新版原生入口完成放置和发布。
不读取旧运行时种子，也不调用旧镜像写出器。实验标准库支持这 77 个统一 ABI 方法；不为未知 ABI 绑定回退。
默认构建路径未改变。ABI 语义验证、对象装入协调及启动步骤仍有
C 过渡工具参与，不能把此模式视作完整工具链的无 C 自举。

新版原生带库路径还用草语言对快照计算 SHA-256，并核验
[源码绑定头及 ABI 锁](../tools/NATIVE-LOCK-COMPARE.md)。
校验失败时不会交给后续构建。

实验带库命令已由[草语言匹配完整库方法名](../tools/NATIVE-BINDING-MATCH.md)，
随后把匹配编号交给过渡层验证参数和返回类型。缺少方法不会回退。

实验带库路径还用[草语言计算调用宽度及标签](../tools/NATIVE-BINDING-TYPES.md)，
原始字节和固定类型走同一份类型回执；越界在发布前拒绝。

新版带库路径先由[草语言检查包名、版本和重复导入](../tools/NATIVE-IMPORT-RESOLVE.md)，
才查询 ABI 方法。依赖锁正确但导入版本不一致也不会发布程序。

实验路径由[草语言读取 .caobind 原文](../tools/NATIVE-BINDING-LEX.md)，
后续步骤复用词法回执而不是让 C 重新分割原文件。


## 实验性原生 SDK 重建入口

`linux-x64-sdk-rebuild.cao` 生成一个只使用 Linux x86-64 系统调用的
重建器，不需要脚本、系统 C 工具链、旧驱动或预编译运行时。源文件旁的
`.reference.S` 仅供检查指令，不是重建输入。使用可信编译器和源码：

    ROOT=/absolute/path/to/cao-lang
    PATH=/nonexistent "$ROOT/native-toolchain/experimental/linux-x64/cao-sdk-rebuild" \
      "$ROOT/bootstrap/linux-x64/cao" "$ROOT" /absolute/path/to/new-sdk

它重编编译器、`source/tools` 当前的 28 个草语言工具、四个运行时生成器、
源码编译调度器、编译器装入器和自己的生成器，再执行生成器。随后
用新调度器从源码编译内核，并通过装入器把机器码写入自举生成的两个空种子，
生成文件编译器和镜像编译器。只有全部子编译
和生成通过才在同目录一次性发布新目录，拒绝覆盖；构建目录不能预先
存在。用 `new-sdk/cao-sdk-rebuild` 和 `new-sdk/cao` 可重建同一组产物。
装入器只接收可信的空 CLI 种子和带 A8 的机器码帧，检查 ELF 头、应用槽
签名、陷阱填充及机器码入口，不读取旧编译器成品。输出是草语言组件的
SDK，不含仍由 C 提供的带库准备桥，也不是完整工具链发行包。目标平台和发布流程均限 Linux x86-64。

## 原生验锁与镜像收尾

`cao-sha256` 在匿名文件描述符中串接草语言 SHA-256 四段工具。
传入原始输入、锁记录和可选 ABI 词法标识后，源绑定、ABI 和对象锁
均交给草语言验锁阶段；不再由 C 驱动逐字节构造锁比较帧。哈希阶段核对
实际产生的完整块序列长度，失败不输出摘要。

`cao-finalize-image` 核对已重定位镜像片段与草语言 ABI 表的精确边界，
使原生镜像发布器从匿名文件描述符读取完整帧。Linux procfs 提供
`/proc/self/fd`，无临时拼接文件或 PATH 命令。外层 C 桥仍负责尚未迁移的
ABI 参数语义和提供者 ELF 对象准备，不能把此阶段视作整套无 C。

## 原生 ELF 对象分帧

`cao-object-frames` 为实验带库路径准备 ELF64 文件头、节表、符号表和
重定位的输入帧。它根据已验收的元数据复制真实对象字节，对未知范围、
截断和格式错误直接拒绝。不计算完整绑定语义、不替代 C 的提供者
归并/重定位对象准备，也不是通用系统链接器。

### 大发码器重建

`cao-sdk-rebuild` 对较大的 bound/image 发码器先运行已有的纯
`cao-lower-x64`，再用 `cao-install-compiler` 装入从源码生成的
1 MiB 空纸带种子。运行这个发码器生成新空种。此方式不受旧固定大小
G3 产物限制，不复制旧运行时或调用 C 工具链。未迁完的外层绑定、提供者
归并和原始 ELF 构建准备，仍由过渡 C 驱动完成。

### Provider entry selection (Linux x86-64 native-bound experiment)

The Cao-generated `cao-provider-entry` resolves the required default-visible
global function in a locked ELF provider. Its CSE1 frame contains the validated
string table, requested name, normalized section extents and symbol rows.
The tool checks section ranges and all symbol rows, rejects missing, ambiguous
or invalid entries, and returns an image-relative offset with an A8 receipt.
The native-bound build requires the tool; it does not retry the C selector.
The C bridge still frames the inputs, chooses provider packages and sections,
validates locks against the ABI and coordinates link steps.

### Provider relocation plan (Linux x86-64 native-bound experiment)

The Cao-generated `cao-provider-reloc-plan` takes CRP1: bounded section extents,
the normalized ELF symbol table, and indexed PC32/PLT32 records. It selects
the defining section, validates the symbol and signed addend, checks the patch
span and duplicate writes, and emits a sequence of image-relative offsets
and little-endian 32-bit words. The existing Cao composer consumes those
writes. Native-bound requires both tools; it no longer runs the old rel32
batch helper for providers. The C bridge still frames section/relocation
groups, validates locks and manifests, and invokes the tools.

### Provider ownership and service allocation (Linux x86-64 native-bound)

`cao-provider-owner` consumes COW1 package keys (name, version and pinned ABI
digest) and chooses one eligible, imported and unused provider. It also
consumes CSO1 route information to allocate the unique external service,
rejecting built-in services, conflicting providers and service 42 when
the lab provider is imported. This compiled Cao tool is required on the
experimental path. The C bridge still parses the lock and ABI text,
verifies file digests, carries normalized fields and invokes the tool.

### Native-bound ABI records and execution schedule

The Cao-generated `cao-abi-records` converts normalized CBR1 package/binding
rows into the A5/A6/A7 stream consumed by the existing table serializer.
Object ownership, service checking and relocation are separate stages.
`cao-bound-schedule` validates a complete CBS1 five-job plan before launching
it, then runs binding count, lowering, image/ABI preparation, ABI table
serialization and final image writing in order. Child commands are absolute,
use an empty PATH, fail fast, and redirection outputs use exclusive creation.
The initial CLI, snapshots, lock/manifest validation, plan construction and
deferred image-plan transport are still in the C bridge. This is not yet
a standalone self-hosted driver or a multi-platform scheduling proof.

### Fixed native-bound planning and ABI preflight

The current native-bound launcher supplies CBP1 role paths, not child argv,
redirections, or job ordering. The Cao scheduler validates either the
19-role standard-library-only or 33-role provider request, and constructs
the fixed five-job workflow internally. Its former arbitrary CBS1 command
list is not accepted. Before producing CAB3, the Cao ABI envelope validates
regular input, length and line bounds, and runs the existing Cao grammar
validator with an exact receipt. The native-bound C launcher no longer builds
the grammar frame or checks its text bounds. The legacy launcher is unchanged.
The C launcher still selects and snapshots paths, orchestrates other preflight
steps, and constructs normalized link metadata.

### Bound input and binding preflight

`cao-front-data` captures bounded regular-file input bytes and builds the
binding lexer frame. It also validates selected package/method receipts
and emits the binding-decision frame (including import uniqueness).
The fixed Cao scheduler now accepts CBL1 roles for the source and ABI
locks, CBO1 roles for the third-party ELF object lock, and CBQ1 roles
for import lookup, method selection, and call type computation. It owns command order and arguments for these phases.
The C launcher still assigns scratch filenames, launches the individual
high-level workflows, frames declaration uniqueness and ELF object
metadata. A bound app still executes that C bridge in the image-plan stage.

### Solver-query and executable image-plan generation

`cao-query-plan` converts CQQ1 normalized lookup keys into import and method
queries for the existing exact solver. It chooses eligible candidates of the
correct name/version shape and interleaves the comparison bytes. It also
validates CIP1 executable layout input: limit, provider entry, binding/site
counts, implemented built-in routes, and image-slot budget. It emits the
CBLD1 plan consumed by the existing image finalizer. The fixed Cao scheduler
requires this tool in both lookup phases and image preparation. The C bridge
still chooses provider metadata and invokes the tool for the image plan.

In the native-bound path, `cao-query-source` produces import and method
lookup keys. Its `t` mode reads the final CBR1 method decisions, checks
that each ordinal points to the named method in an imported, locked
package, and produces CTQ1 from the CAB4 signature and the original
binding width tokens. `cao-query-plan t` validates those widths and
provides the type validator's input without a receipt seal. The workflow
does not invoke the old C type-query command or fall back to it. The
later C consumer still rechecks the resulting call-site contracts when
generating final binding metadata.

### Raw binding record normalization and CAB4

`cao-record-reader` validates the lexer marker stream and emits compact
NUL-separated words and records. The native-bound build reads binding
records in this form, and the ABI envelope emits the same form as CAB4.
The raw ABI payload, its locked identity, and fixed signature rows are
unchanged. The C bridge now takes bounded views instead of decoding
per-byte lexer markers; it still interprets binding semantics, consumes
receipts and participates in the full driver.

### Native binding count

The CBQ3 preflight follows the existing CBL1 source and ABI lock checks.
It resolves imports and methods and runs the native type validator before
`cao-front-data c` reads the two receipts. The count stage validates
CBR1 structure, import uniqueness and method index bounds, checks that
the sealed type receipt has exactly one well-formed row per method
selection, and emits a three-byte count only after both pass. The
image-build schedule consumes that count; it no longer calls the C
`binding-count-plan` command. No fallback is used. The C image planner
still rechecks bindings when producing its image metadata.

### Final image binding metadata

In the native bound build, `cao-query-source m` reads the checked binding
rows, locked CAB4 ABI carriers, final decisions and sealed type receipts.
It checks the selected call names, method owners and signature shapes,
then packs the package slots, service/method routes and argument/result
width/tag records in ABI package order. The verified external provider
service number is supplied by the existing object stage. The resulting
sealed metadata is required by the CBP2 workflow; there is no C record
constructor fallback. The existing Cao serializer consumes the same
unsealed rows as before. The surrounding C bridge still performs its
checks, stages provider code and coordinates the executable image plan.

### Native image-plan packaging

The bridge hands raw application and provider code, verified provider
entry and sealed binding records to `cao-query-plan p` in a bounded
CIF1 transport. Cao derives the provider slot and call routes and
packs CIP1, then validates and emits CBLD1. Mode `w` emits the
validated CIP1 for differential testing. Existing direct CIP1
decoding is unchanged. The bound workflow does not fall back to C
packing. Object verification, raw transfers and overall driver
coordination are still handled by the bridge.
