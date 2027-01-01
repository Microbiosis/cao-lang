# 草语言工作区锁写出（实验）

`source/tools/workspace-lock-write.cao` 是纯草语言的
`CAO-DEPS-LOCK 1` 写出器。它把已解析、已排序的包和构建条目
写成和现有包管理器一致的 TSV，并把散列的半字节转换成小写十六进制。
它不会解析依赖、计算散列、读取文件、做效果检查，或代替现有
`caolib deps-check`。可用 caolib 的显式实验参数接入，默认入口不变。目标是把锁文件写出与
版本求解分开迁移，而不是把 Zig 管理器改名为自举版。

## 单帧接口 CDL2

- ASCII `CDL2`，紧接工作区 SHA-256：64 字节，每字节为原半字节值加 1（1–16），高位在前。零保留给截断检查。
- 类型 01 标记一个包记录：包名、版本、包清单 SHA-256、依赖标记（1 无记录、2 后跟依赖清单 SHA-256）。至少一个包；所有包须先于构建记录。
- 类型 02 标记一个构建记录：包名、版本、种类、条目名、内容 SHA-256。字段统一为 u8 长度（1–255）和可见 ASCII 0x21–0x7E；禁止 TSV 注入。
- A5 结束；写出器流式输出，只有整帧通过才追加 A8。包数不再占固定字段或消耗整行数组；管理器按字段和行数计算精确输出字节数，读取普通文件并校验实际 EOF、A8 及每一行，拒绝超出预期或不匹配输出。CLC1 比较输入按实际锁长度动态分配。旧 CDL1 工具/帧拒绝，不回退；重新从草语言源码编译锁工具即可升级，磁盘 CAO-DEPS-LOCK 1 格式不变。
- 草语言基础字节输入的 EOF 与零相同，独立工具不能区分 A5 后的单个 NUL 与 EOF；管理器自己构建帧且不追加任何字节，并对输出进行精确校验。A5 后非零字节、非法标签、截断及构建记录后再出现包记录均拒绝。失败时可能存在前缀，但无 A8，不是可用的锁。

## 重建与验收
也可直接运行 `bash verification/workspace-lock/replay.sh linux-x64 /tmp/new-writer`。

在仓库根目录，以 Linux x86-64 为例：

```sh
env -i PATH=/nonexistent ./bootstrap/linux-x64/cao linux-x64 \
  source/tools/workspace-lock-write.cao /tmp/cao-workspace-lock-write
python3 verification/workspace-lock/native/verify.py /tmp/cao-workspace-lock-write
```

测试驱动用现有 `caolib` 生成基准锁，用独立构造的帧调用草语言
写出器，把输出交回现有管理器验锁并组装源码。覆盖普通和带效果
声明的工作区、版本和构建顺序、1,024 个包、128 个条目及截断。
Python 生成器只用于开发和测试；重建或执行写出器不执行 Python。
ARM64/RISC-V64 可通过 `--runner /absolute/path/to/qemu-ARCH`
执行同样的验证。Windows 交叉生成不等于 Windows 实机验收。

## caolib 试用入口

构建修改后的 caolib 后，把显式、可信、绝对路径的写出器放在命令末尾：

```sh
caolib deps-lock REGISTRY WORKSPACE NEW_LOCK --native-lock-writer /absolute/path/to/writer
caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE --native-lock-writer /absolute/path/to/writer
```

同一后缀适用于 `deps-check`、`deps-build`、`deps-vendor`。
可在最后追加 `--native-lock-runner /absolute/path/to/qemu-ARCH`。
它只运行写出器，不替换 `deps-exe` 自己用于目标构建的 `--runner`。
实验入口需要锁文件父目录可写，在该目录下使用独立的临时目录。
它只在子程序成功、回执完整、逐字段符合已解析结果时才接受锁。
任何错误都会阻止构建或验锁，不会回退到 Zig 写出。未加开关时仍走
原路径；依赖求解、内容哈希、效果校验和文件调度依然由 caolib 完成。

`integration.py` 将原生写出的锁用于真实 CLI，测同一把锁的创建、检查、
组装源码和离线安装，以及 Linux x86-64 普通与效果声明程序的构建和实跑。

还可用 `NATIVE_LOCK_WRITER_DIR` 指向含
`v2-linux-x64`、`v2-linux-arm64`、`v2-linux-riscv64` 的绝对路径目录，
在替换好测试 SDK 的三个 caolib 后，运行现有
`verification/armrv-trio/verify-workspace.py --matching-manager --provider-dependency`。
这会在被测命令追加实验参数，用真正带标准库和第三方库的程序做验证；
同架构运行需设置 `QEMU_BIN_DIR`。这个测试开关不会改变运行时行为。

### 草语言锁内容核对

`deps-check/build/exe/vendor` 可在 `--native-lock-writer` 前加
`--native-lock-compare /absolute/path/to/comparator`。从
`source/tools/workspace-lock-compare.cao` 编出同架构程序即可。
它对已读取的锁快照与草语言写出的规范锁逐字节核对：草语言组件
不接受不同字节、NUL 或截断帧，只有完成才返回 A8。调用方先比长度，
提供恰好一帧并严格检查进程退出和回执；核对失败不会回退，也不发布
构建产物。关闭开关则保留原路径。两个工具由同一个可选的匹配架构
runner 运行。此阶段没有迁移 Zig 的依赖求解、哈希、锁行解析或文件 I/O。

CLC1 帧为 ASCII 魔数、若干以 u8 非零字节对数开头的块（每对为
实际字节、预期字节），最后是 00 A5。调用方拥有帧边界。
EOF 与 NUL 都按零处理；块内禁止零。Python 生成器与验收程序
不参与编译或调用这两个草语言组件。

### 草语言效果限额判定

严格工作区可用 `--native-effects /absolute/path/to/checker` 替代 Zig
对库声明的效果限额判定。这个选项放在
`--native-lock-compare`（可选）和 `--native-lock-writer` 之前；
共用同一个可选的架构 runner。工具缺失、进程错误、回执错误和
超出限额都会拒绝构建，不会退回 Zig 判定。普通工作区不检查效果。
编译 `source/tools/workspace-effects-check.cao` 可重建检查器。

CEP1 单帧依次为 ASCII 魔数、允许效果位掩码加 1、条目数加 1
（0–128 个条目）、按工作区顺序的条目效果掩码加 1（9 表示
无声明）、结尾 A5。掩码位按 read、write、spawn 分配，零掩码表示
pure。回执为 A8、首个出错条目的 1 基索引、错误代码；都为零
表示通过，代码 1–3 表示首个不允许的效果，4 表示缺声明。
调用者负责精确的帧边界，并在成功退出后检查回执长度与字段。
这是对声明的静态检查，不是效果推断，也不是运行时沙箱；
读取清单、挑选声明及求解依赖仍由 Zig 负责。

### 三种架构的普通带库可执行文件

`caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE` 会按正在运行的
Linux caolib 的架构（x86-64、ARM64 或 RISC-V64）选择 SDK 中同架构
的草语言编译器，直接编译锁定后组装的草语言源码。测试环境用
`--runner /absolute/path/to/qemu-ARCH` 执行编译器；实体设备不需要
runner。构建前后核对 ELF 架构，只有编译成功才写入目标路径，且不覆盖
已有文件。严格工作区支持源码片段，不允许额外未声明效果的对象文件。
这一入口不扩展任意 ELF 链接，也不改变 Windows COFF 路径。

### Windows x64 普通源码带库

在 Windows x64 上，普通 `deps-exe` 使用 SDK 的
`bootstrap/win64/cao.exe`，输出名必须以 `.exe` 结尾。
Linux x86-64 可在普通命令后加 `--target win64`，用 Linux 版草语言
编译器直接生成 AMD64 PE32+。两条路径都支持严格工作区里的源码片段，
不会隐式改用 Windows COFF 扩展。完整 Windows COFF SDK 自举和实机验收
另行验证。

命令验收（Windows 上的测试脚本需要 Python，构建入口本身不需要）：

```text
python verification/workspace-lock/verify-ordinary-sdk.py ABS_CAOLIB_EXE win64 ABS_HELPERS
```

Windows 的辅助程序应是 `v2-win64.exe`、`compare-win64.exe` 和
`effects-win64.exe`。从 Linux x86-64 传入 Linux 版 caolib 则测试交叉生成，
只检查 PE 格式与直接编译的字节一致性，不执行 Windows 程序。

### 草语言依赖版本判定

在其他 `--native-*` 参数之前加 `--native-version-gate ABS`，
并指定草语言锁写出器。同一个可选的架构 runner 执行两者。
依赖求解器用草语言判定精确版本与稳定版本的 `^`、`~` 范围，结果
直接影响候选选择和回溯，不是求解完成后的附加检查。失败不会退回 Zig。
相同请求在单个命令内缓存，每次命令最多 12,000 个不同请求。
版本解析、预发布过滤、锁定包筛选、范围前缀规范化、排序、回溯及文件
调度仍由 Zig 负责。因为需要子进程，此入口尚不是性能默认项。

CVR3 批量帧以魔数与条目数（1–64）开头。每条记录先给需匹配的
主/次/修订前缀数量（1–3），再给三个 64 位版本字段的候选/下界
半字节对，高位在前，每个半字节加 1 以区别 EOF。模式 4 表示精确文本，包含 65 对
交错的原始 UTF-8 字节，两边用 01 补到 65 个字节。预发布标签与
构建元数据必须完全相同；ASCII NUL 不允许。帧以 A5 结尾；
输出每条记录的 A8（匹配）或 D0（不匹配），仅完整帧通过才写 A7。
调用者仅在退出成功、长度和每条状态正确且最后是 A7 时写入缓存，
不会使用部分结果。范围为相同前缀且不低于下界，不计算会溢出的上界。
求解器按待选包收集未缓存的版本比较再批量发给草语言；排序、预发布过滤、
锁定包筛选、回溯和数值解析仍由 Zig 完成。此版批量协议替代试验 CVR2；caolib 和版本工具需配套升级。

### 草语言依赖图循环检查

在所有其他 `--native-*` 参数之前加 `--native-graph-gate ABS`，
并同时选择草语言锁写出器。CDG3 采用稀疏图证书，取消 CDG2 的固定 48 点邻接矩阵。
Zig 按真实依赖构建反向索引，提出叶节点移除顺序，未移除的节点排在最后；
以该顺序为节点编号，输出每一条原始依赖边。纯草语言独立核验：
每个已移除节点的所有边必须指向更早节点；每个未移除节点必须至少有一条指向未移除节点的边。
前缀无环、后缀为非空时必然有环，二者共同证明精确的最大残留闭包。
宿主提出证书而非直接替代门控；旧工具、错误证书、缺失或不完整回执均拒绝，
无静默 DFS 回退。版本回溯和诊断仍由 Zig 负责。

CDG3 帧：魔数 `CDG3`，节点总数 n 和已移除数 p（各四字节大端无符号整数），
然后 n 个连续行：01、零个或多个 02 + 四字节大端目标编号、03，最后 A5。
要求 0 < n、p ≤ n、每个目标编号 < n；核验使用常量纸带空间。
完整通过发出 01 A7（无环）或 02 A7（有环）；否则无回执。
帧大小 13 + 2n + 5e，宿主内存 O(n+e)，以实际行、边数及整数可表示范围检查，不设 48 点上限。
草语言输入 EOF 与一个尾随零字节不可区分；宿主生成完整帧、检查普通回执文件及精确长度。
CDG3 取代 CDG2；caolib 和图工具要配套重建，磁盘 CAO-DEPS-LOCK 1 不变。
当时独立 CDP1 求解器和其他原生工作区图的容量不变（CDP1 后续已由 CDP2 取代）。详见[验收](../native-graph-certificate/README.md)。

### 草语言源码组合
`deps-build` 和拼接源码的 `deps-exe` 可在其他原生选项之前加
`--native-compose ABS`，并配合 `--native-lock-writer ABS`。
程序按锁定的 `use` 顺序拼接原始源码字节，不插入分隔符、不改换行。
宿主仍负责解析清单、读取和校验源文件以及启动编译器。
对象专用构建会拒绝此选项，因为它们不会拼接源码。

CCB1 输入：魔数、若干“一个字节的长度（1–255）+原始数据”块，
以字节 00 A5 结束；输出原始拼接结果及 A7。临时文件中不完整的
输出不会进入编译；宿主也检查实际输出长度与全体拼接数据的 SHA-256。块不是源码边界。
工具通过草语言的字节输入读取尾部，EOF 与零字节由同一值表示；
帧长度由宿主生成，协议不用于接受外部帧。

### 一键加载整组原生工作区工具
验收包的 `workspace-sdk` 可与同包的新版 caolib 一起用。以下命令
不需要逐一填写写锁、验锁、效果、版本、依赖环、源码拼接和清单解析这七个工具的路径：

```sh
caolib deps-lock REGISTRY WORKSPACE NEW_LOCK --native-workspace /abs/workspace-sdk
caolib deps-exe REGISTRY WORKSPACE LOCK /abs/workspace-sdk NEW_EXE --native-workspace /abs/workspace-sdk
```

也适用于 `deps-check`、`deps-build` 与 `deps-vendor`。目录固定为
`native-workspace/<运行 caolib 的平台>/`，内含 `lock-write`、
`lock-compare`、`effects`、`versions`、`graph`、`compose`、`deps-scan`（Windows 加
`.exe`）。目录由使用者信任；命令会先检查七个程序是否齐全、架构
是否一致，检查失败不回退。Linux 仿真时可尾随
`--native-lock-runner /abs/qemu-ARCH`，供工具及编译器共用。
Linux x64 生成 Windows 程序时，在 `--native-workspace` 之前加
`--target win64`，仍选择 Linux x64 工具。此入口只覆盖源码工作区，
不接受独立 COFF/ELF 对象构建模式，也不代表 caolib 已自举。


### 草语言读取依赖清单
整组工具里的 `deps-scan` 负责拆解 `cao.deps` 格式 1/2 的标题和行。
Zig 不再重扫原文的列；求解器直接消费带类型的依赖/效果字段。
版本范围、导出是否存在、重复声明与实际文件摘要仍由管理器校验。
原文件字节仍用于锁摘要，锁格式不变。旧六组件目录需要补齐新版工具。

CDS1 帧为魔数、原始清单、FF A5；清单中的 NUL 与 FF 在装帧前拒绝。
回执以 01（依赖）或 02（效果）引出二或三个 NUL 结尾字段，最后 A7。
语法错误的部分回执不会提交给求解器。

### 从源码重建原生工作区工具
在 Linux x86-64 上，将补丁用到对应仓库后，从解压的验收包复验：

```sh
python3 verification/workspace-lock/verify-rebuild-profile.py /abs/extracted-bundle /abs/new-output
```

验证程序使用隔离环境运行草语言编译器：G0 由 `source/compiler.cao`
生成 G1，G1 生成 G2；对比三代，再用 G1 从 `.cao` 源码生成七个工作区
工具的四平台产物，与验收包内 28 个文件对照。用重建的 x64 工具及 G2
编译器重新写锁并构建示例。可另加 `--qemu-arm64`、`--qemu-riscv64`
和对应绝对路径，在匹配 QEMU 上实跑重建的辅助工具；这两套工具由 x64
G1 交叉生成，编译应用仍使用相应平台的发布种子；相应发布种子也会在
QEMU 中独立重建一遍依赖清单解析器并对照。Windows 仅交叉
生成 PE 不算实机。Python 仅调度验收；预编译 caolib 仍负责包管理，
没有在这条命令里重建，整套 SDK 尚未自举。

### Linux x86-64 原生工作区重建器
可以不经 shell 或 Python 调度，直接让 Linux x86-64 程序重建同平台工作区工具：

```sh
/abs/bundle/bin/cao-workspace-rebuild /abs/prior/cao /abs/patched-repo /abs/new-G1
/abs/new-G1/cao-workspace-rebuild /abs/new-G1/cao /abs/patched-repo /abs/new-G2
```

路径须为绝对路径，目标不能已存在。原生重建器以空 PATH 启动上一代
草语言编译器，重建编译器、工作区工具（含完整性检查）和重建器自己。它在私有临时目录
执行，全部成功才发布。它不负责解析或求解第三方依赖，也不重建
Zig 实现的 caolib。汇编参考仅用于开发阶段核对；重建运行使用
`source/runtime/linux-x64-workspace-rebuild.cao`，不用汇编器。
`verify-native-rebuilder.sh` 是复验脚本，不是重建器的运行依赖。

#### Linux x86-64：用 SDK 目录构建

重建目录内已包含由上一代从草语言字节发射源码重建的
`cao-integrity`，无需从发行包另行复制工具。重建目录内
`cao` 是编译器，完整性检查由独立工具提供。只需传 SDK 路径：

```sh
/abs/G2/cao-workspace-build --sdk-exact /abs/G2 /abs/registry /abs/workspace /abs/new-build
/abs/G2/cao-workspace-build --sdk-range /abs/G2 /abs/registry /abs/workspace /abs/new-build
/abs/G2/cao-workspace-build --sdk-locked /abs/G2 /abs/registry /abs/workspace /abs/approved.lock /abs/new-build
```

三条命令都不启动 caolib，不从 PATH 找工具。沿用已验收的锁、快照和
原子发布；指定 SDK 缺少工具、架构不匹配或工具是符号链接时拒绝，不回退。
这是源码片段工作区入口，不接管任意第三方目标文件或 caolib 的全部功能。
复验：`python3 verification/workspace-replay/verify-x64-sdk-entry.py /abs/G2`。

维护参考映像（仅开发时使用 GCC 和 Python，不是重建或构建的依赖）：

```sh
gcc -Os -fno-builtin -fno-stack-protector -fno-pie -no-pie -static -nostdlib \
  -ffunction-sections -fdata-sections -fno-asynchronous-unwind-tables -fno-unwind-tables \
  -Wl,--gc-sections,--build-id=none,-s source/runtime/linux-armrv-workspace-integrity.reference.c -o /tmp/cao-integrity.ref
gcc -nostdlib -static -no-pie -Wa,--defsym,CAO_WORKSPACE_REBUILD=1 \
  -Wl,--build-id=none,-s,-z,noexecstack source/runtime/linux-x64-sdk-rebuild.reference.S -o /tmp/cao-workspace-rebuild.ref
python3 verification/armrv-pair/emit.py /tmp/cao-integrity.ref source/runtime/linux-x64-workspace-integrity.cao
python3 verification/armrv-pair/emit.py /tmp/cao-workspace-rebuild.ref source/runtime/linux-x64-workspace-rebuild.cao
```

当前工作区重建生成 24 个文件，包含工具运行产物和中间字节发射器；独立 replay/range 改由 source-built cao-workspace-stream 分块编译，原 emit-workspace-replay、emit-workspace-range 中间文件由 emit-workspace-stream 和 cao-workspace-stream 取代，正式 cao-workspace-replay、cao-workspace-range 名称与参数不变。
完整性工具的源码是字节发射程序，并非用草语言直接实现的高层摘要算法。

#### 已锁定工作区：连接两个第三方 ELF 对象

```text
cao-workspace-build --sdk-locked-bound-two WORKSPACE_SDK LINK_SDK REGISTRY WORKSPACE APPROVED_LOCK NEW_DIRECTORY BIND ABI ABI_LOCK A A_LOCK B B_LOCK ENTRY
```

除符号 `ENTRY` 外，参数用绝对路径；对象参数也可使用下述归档选择器。WORKSPACE_SDK 是重建目录，
LINK_SDK 是含 `native-toolchain` 的可信 Linux x86-64 SDK 根目录。
入口以同一份已审核的工作区锁验证包和片段，在私有目录中按锁拼装源码，
交给已有双对象链接器核验 ABI、绑定与各对象锁，然后原子发布
`app`、`cao.resolved` 与 `plan/`。不覆盖现有目录，不调用 caolib 或系统链接器。
不会自动重锁；仅接受格式 1 工作区和同一 ABI 的两个受支持的 ELF 对象。
格式 2 的效果限制尚未覆盖外部原生对象，因此此入口拒绝它；
普通格式 2 源码构建不变。支持显式 ELF 归档成员选择；不支持动态库、自动发现或任意 ELF。

验证脚本：`bash verification/workspace-replay/verify-x64-locked-bound-two.sh /abs/G1 /abs/G2`。
x86-64 replay 的开发参考生成需要在 freestanding GCC 参数中增加
`-ffunction-sections -fdata-sections -fno-asynchronous-unwind-tables -fno-unwind-tables`，
链接参数 `-Wl,--gc-sections,--build-id=none,-s,-z,noseparate-code`，
再用 `verification/armrv-pair/emit.py` 转成工作区重建所用的草语言字节发射源码。
运行产物无需这套开发工具。

同一入口还提供 `--sdk-locked-bound-three` 与
`--sdk-locked-bound-four`。三对象在 `B B_LOCK` 后追加
`C C_LOCK`，四对象再追加 `D D_LOCK`；最后一个参数始终是
`ENTRY`。严格校验对象数，每个对象单独验锁。临时合并、工作区锁
与原子发布规则和双对象路径一致。仍只支持格式 1、同一提供者 ABI
与现有原生链接器支持的 ELF 节及重定位。
复验：`bash verification/workspace-replay/verify-x64-locked-bound-multi.sh /abs/G1 /abs/G2`。

#### 一份组合锁批准完整静态构建

```text
cao-workspace-build --sdk-cohort-author-three WORKSPACE_SDK LINK_SDK REGISTRY WORKSPACE APPROVED_LOCK NEW_DIRECTORY BIND ABI ABI_LOCK A A_LOCK B B_LOCK C C_LOCK ENTRY
cao-workspace-build --sdk-cohort-replay-three WORKSPACE_SDK LINK_SDK REGISTRY WORKSPACE APPROVED_LOCK NEW_DIRECTORY BIND ABI ABI_LOCK A A_LOCK B B_LOCK C C_LOCK ENTRY APPROVED_COHORT
```

另有 `two` / `four` 版本，参数依对象数增减。author 完成原有锁定构建
并发布 `cao.cohort`。replay 仅接受调用者已批准的组合锁，不自动生成新批准。
组合锁格式为 `CAO-COHORT\t1\tx86-64\tN\n`，下一行是入口符号，
其后逐行是工作区、工作区锁、绑定、ABI、ABI 锁、按顺序排列的对象和
对象锁的 SHA-256 小写十六进制摘要（每行 LF）。文件名不影响批准，
顺序和内容影响批准。原工作区锁仍核验注册表中的包、片段和依赖。
SDK 工具目录是受信任输入，组合锁既不是签名也不是来源证明。

入口先私有快照这些输入，组合锁摘要与实际使用的是同一份字节。
两个、三个或四个对象参数均可用 `ar:/absolute/lib.a:member.o` 或
`ar-symbol:/absolute/lib.a:defined_symbol`。组合锁路径调用重建的
`cao-archive` 将所选真实对象一次提取到私有目录，哈希其字节并链接同一快照。
归档文件名、重新打包的容器顺序不影响内容相同的组合锁；对象顺序和选取结果
仍锁定。第一个对象也可写 `ar-closure:/absolute/lib.a:root_symbol`，
其余对象位写 `ar-next`，保留原对象锁。原生 helper 从根符号递归搜索一个或多个归档（绝对路径用 `|` 分隔；显式静态入口按真实数量与文件尺寸分配），
强未定义触发抽取、弱未定义不触发；按唯一最高优先级（强 > COMMON > 弱）选取，最高级别并列拒绝，不按容器顺序挑选，也不自动合并多重 COMMON。选取数量必须精确匹配相应的锁槽（本节 2–4 个）。
仅允许在对象参数使用选择器，归档本身不是整体签名或来源证明。
任何不一致均在链接前拒绝；即使替换对象的独立新锁合法，也须明确
author 新组合才能通过 replay。不覆盖既存目录，失败清理中间文件；
总输入快照按实际资源及计数溢出边界流式校验，不再设置固定 4 MiB 配额。格式 1 和静态 ELF 支持范围与原入口一致。
复验：`bash verification/workspace-replay/verify-x64-cohort.sh /abs/G1 /abs/G2`。

#### Linux x86-64 原生包清单签发

```text
cao-workspace-build --sdk-pack SDK PACKAGE_ROOT INDEX NEW_MANIFEST
cao-package-pack SDK PACKAGE_ROOT INDEX NEW_MANIFEST
```

使用绝对路径，SDK 内由草语言重建 `cao-package-pack` 与 `cao-integrity`；
第一条由统一入口调用第二条，不查 PATH，不调用 caolib、C 或 Zig 工具链。
消费现有 CAO-INDEX 格式 1，保留输入行顺序，生成 CAO-PACKAGE 格式 1。
支持 fragment/tool/example 三种源条目、完整现有双字符指令表与
平衡循环校验、SemVer 版本及预发布/构建标记、最多 128 个不同条目。
包名/条目名、许可证非空、文件和目录、清单 64 KiB 元数据限制均检查。源码与许可证按实际字节流式处理；不再有单源 256 KiB 或许可证 64 KiB 的固定配额。选取文件仅一次读取，跨数据块完整校验并对同一私有字节快照计算摘要；目标清单以原子不覆盖方式发布。不修改源目录中的其他文件。
不支持任意归档格式或远程仓库发布，也不声称包源签名。

包清单可直接进入已有工作区范围求解、依赖锁与构建入口，也可用于
原生 ELF 组合锁程序。回归：`python3 verification/workspace-replay/verify-x64-native-pack.py /abs/G1 /abs/G2`。
caolib 仅作为开发测试的独立规范对照，不参与实际清单签发、求解和构建。

#### 原生锁定安装（本地库）

```text
cao-workspace-build --sdk-install SDK SOURCE_ROOT NEW_DIRECTORY APPROVED_MANIFEST_SHA APPROVED_DEPS_SHA_OR_DASH
cao-package-pack --install SDK SOURCE_ROOT NEW_DIRECTORY APPROVED_MANIFEST_SHA APPROVED_DEPS_SHA_OR_DASH
```

安装端要求显式给出已审核的 `cao.package` SHA-256；`cao.deps` 若存在，
须另给已审核的 SHA-256，否则用 `-` 明确批准无依赖文件（发现该文件即拒绝）。
不从不可信源自动生成或接受新的批准。完整匹配清单格式、SemVer、所有
列出的许可证与源文件哈希及字符语法后，按清单保留 fragment/tool/example
三个目录，原样保存已验证的 `cao.package`、LICENSE 和明确批准的 `cao.deps`。
依赖文件校验格式 1/2、版本/范围、效果名称及已声明的条目；拒绝重复效果
声明。未列入清单的文件与索引不复制。只在私有目录中保存校验过的同一
份字节，成功后原子更名、不覆盖；错误或并发失败清理临时目录。
摘要是内容校验，并非发布者签名。允许把成功安装的库目录注册进原生
工作区并直接解析依赖、锁定、构建和按锁重建；本地安装不等于远程包仓库发布。
复验：`python3 verification/workspace-replay/verify-x64-native-install.py /abs/G1 /abs/G2`。

#### Linux x86-64 一键本地库注册表与构建

```text
cao-workspace-build --sdk-registry SDK NEW_REGISTRY SOURCE MANIFEST_SHA DEPS_SHA_OR_DASH [SOURCE MANIFEST_SHA DEPS_SHA_OR_DASH ...]
cao-workspace-build --sdk-registry-build SDK WORKSPACE NEW_RESULT SOURCE MANIFEST_SHA DEPS_SHA_OR_DASH [SOURCE MANIFEST_SHA DEPS_SHA_OR_DASH ...]
```

两条命令接收一组已明确审核摘要的本地包。使用原生锁定安装器在私有
目录内生成相互独立的 pkg-000 等目录，从已验证清单提取名称和版本，
写出标准 CAO-REGISTRY 格式 1，不允许重复的包名/版本组合。最多 48 个
本地候选包，安装文件总字节按实际存储资源和计数边界处理，不再限制在 128 MiB。指定 SDK、输入源与输出使用
绝对路径；不覆盖已有注册表，不读取目录里的未批准包，也不联网。

第二条命令在同一事务内快照工作区，制作独立注册表，通过已有原生
范围求解、锁定和构建驱动实际生成程序；成功才发布包含 registry、
workspace、build/app、build/cao.resolved 和 build/plan 的新目录。
无需另外手写注册表、运行 caolib 或 shell 脚本。可以从该结果目录内
的 registry/workspace 与 build/cao.resolved 重新按锁构建，即使原包
目录后来被修改也不受影响。缺依赖、错误锁、重复包、效果不获准、
已有输出、工具缺失等情况均不得留下不完整结果。
这是本地静态源码工作区的事务；外部 ELF 组合锁也可消费独立注册表，
但并非任意动态 ELF 或所有平台的统一链接闭环。复验：
`python3 verification/workspace-replay/verify-x64-native-registry.py /abs/G1 /abs/G2`。
