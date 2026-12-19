# caolib 2.0：纯草语言源码包的离线工作区

使用 cao.registry、cao.package、.workspace 与 .resolved。校验包、固定源码哈希并离线拼装。当前登记的 `cao-source` 含一个单指令的可组合源码片段：

    ./linux-x64/caolib verify stdlib/source
    ./linux-x64/caolib deps-tree . stdlib/source/examples/emit-cell.workspace
    ./linux-x64/caolib deps-check . stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved
    ./linux-x64/caolib deps-build . stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved snippet.cao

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
caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE BINDING --provider-objects ABI ABI_LOCK A A_LOCK B B_LOCK [C C_LOCK [D D_LOCK]] ENTRY [--shared LIB.so ... | --dynamic SONAME SYMBOL ...]
```

依赖锁先由管理器校验，各份对象按数量交给 SDK 的 `--native-bound-two` 、`--native-bound-three` 或 `--native-bound-four` 入口分别验锁并链接。各份对象属于同一个提供者 ABI，不是多个独立包；该命令不会自动重写锁。链接仍受 SDK 当前支持范围限制：每个对象支持一个 RX 代码节与至多一个只读数据节（各自对齐 1、2、4、8 或 16 字节），含填充的总载荷在二、三、四对象入口均可达 16384 字节，统一直接处理二进制 ELF，不经过单字节长度的文本载体。PC32 可跨对象引用只读数据，PLT32 只允许指向代码。只读数据暂与代码同属 RX 段。管理器由 Zig 构建，执行此流程不需要 Zig，也不代表管理器已经自举。

## ARM64 / RISC-V64：锁定的三对象构建

```text
caolib deps-exe REGISTRY WORKSPACE RESOLVED SDK NEW_EXE --armrv-objects TARGET APP_LOCK STDLIB_LOCK PROVIDER_LOCK
```

`TARGET` 只接受 `linux-arm64` 或 `linux-riscv64`。工作区须按应用、标准库、第三方库的顺序列出三个来自不同包的 `use` 项。每项是一个可由草语言编译、运行并输出 ELF 目标文件的草语言源码。用目标 SDK 的 `cao-prel-link-trio --author-app`、`--author-stdlib`、`--author-provider` 分别为**实际工作区源码**、ABI 和它吐出的对象生成 CBL3 锁；不能拿原始汇编快照替代源码包内的 Cao 源码。见 [CBL3 格式和验收](../../verification/armrv-trio/README.md)。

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

CWB3 是已由草语言锁生成工具制作好的包，含应用源码、绑定、ABI、ABI 锁、对象锁与 COFF。管理器先比较工作区拼出的源码与包内源码的原始字节，再由草语言构建器验锁并链接；不会调用锁生成工具。如果源码或对象变了而没有显式更新锁，构建失败，原文件不变。该入口的 ABI 范围不变。Linux 测试仍可显式追加可信的 `--runner ABSOLUTE_PATH`。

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

On Linux x86-64, the source workspace profile can explicitly hand version
selection and backtracking to the native solver by appending
`--native-solver /absolute/path/cao-workspace-solve`. This bounded path
does not replace package discovery or build orchestration. See
[the solver protocol and limits](../../verification/workspace-solver/README.md).

On Linux x86-64, append `--native-registry /absolute/path/cao-workspace-registry` after
the workspace profile (and optional native solver) to parse original
`cao.registry` rows through the native registry reader. No parser fallback
is used. The native reader validates package identifiers and every relative-path
component, and rejects repeated package/version pairs or repeated paths.
The A9 reader also parses registry semantic versions into a fixed record
(major, minor, patch as little-endian u64; prerelease and build offsets in
the original version text). Older A7 and A8 readers are rejected. The host
uses typed values for candidate ordering and independently rechecks names
and paths before file access. Constraints in workspace and dependency inputs
are still parsed by the manager; default mode is unchanged.
