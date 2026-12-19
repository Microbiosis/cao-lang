# 草语言工作区锁写出（实验）

`source/tools/workspace-lock-write.cao` 是纯草语言的
`CAO-DEPS-LOCK 1` 写出器。它把已解析、已排序的包和构建条目
写成和现有包管理器一致的 TSV，并把散列的半字节转换成小写十六进制。
它不会解析依赖、计算散列、读取文件、做效果检查，或代替现有
`caolib deps-check`。可用 caolib 的显式实验参数接入，默认入口不变。目标是把锁文件写出与
版本求解分开迁移，而不是把 Zig 管理器改名为自举版。

## 单帧接口 CDL1

- ASCII `CDL1`，一个 u8 包计数 1–48，一个 u8 构建条目计数 0–128。
- 工作区 SHA-256：64 个字节，每字节为原半字节值加 1（1–16），
  高位半字节在前。零保留给截断检查。
- 按包名顺序的每个包：包名字段、版本字段、包清单 SHA-256、
  依赖清单标记。标记 1 表示无记录（输出 `-`），2 后跟依赖清单
  SHA-256。所有摘要使用上面的编码。
- 按工作区声明顺序的每个构建条目：包名、版本、种类、条目名、
  内容 SHA-256。字段是一个 u8 长度（1–255），接可见 ASCII
  0x21–0x7E；禁止向 TSV 注入制表符或换行。
- 帧结尾 A5。写出器流式输出，只有整帧通过才追加单字节 A8。
  调用者须提供一帧，按已知缓冲区长度核对输入边界，并且只在
  子进程成功、末尾存在 A8、输出不超过管理器的大小上限时保存
  A8 之前的内容。遇到非法字段就停止处理剩余条目；失败时可能已有输出前缀，不是可用的锁文件。
  此工具不尝试读取第二帧；排序、重复、标识符语义及包关系由调用者验证。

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
声明的工作区、版本和构建顺序、48 个包、128 个条目及截断。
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
并同时选择草语言锁写出器。求解器将已选包和依赖连成最多 48 点的有向图。
草语言在一次进程启动中运行到固定点：一旦找到不再依赖任何活跃节点的包，
就移除它并清空指向它的入边；重复到没有可移除节点。若仍有存活节点，
当前分支有环，宿主可回溯尝试其他版本。组件缺失或回执不完整时拒绝构建，
不回退到 Zig DFS。Zig 仍构造初始图、调度进程并负责版本回溯。

CDG2 帧：魔数、固定 48×48 行优先邻接表（1 无边、2 有边），最后为 A5。
不足 48 点时补孤立节点。回执为 48 个状态（1 已移除、2 未移除）及 A7。
CDG2 取代 CDG1；caolib 和图工具要配套升级。

### 草语言源码组合
`deps-build` 和拼接源码的 `deps-exe` 可在其他原生选项之前加
`--native-compose ABS`，并配合 `--native-lock-writer ABS`。
程序按锁定的 `use` 顺序拼接原始源码字节，不插入分隔符、不改换行。
宿主仍负责解析清单、读取和校验源文件以及启动编译器。
对象专用构建会拒绝此选项，因为它们不会拼接源码。

CCB1 输入：魔数、若干“一个字节的长度（1–255）+原始数据”块，
以字节 00 A5 结束；输出原始拼接结果及 A7。临时文件中不完整的
输出不会进入编译；宿主也检查输出长度。块不是源码边界。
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
草语言编译器，重建编译器、七个工具和重建器自己。它在私有临时目录
执行，全部成功才发布。它不负责解析或求解第三方依赖，也不重建
Zig 实现的 caolib。汇编参考仅用于开发阶段核对；重建运行使用
`source/runtime/linux-x64-workspace-rebuild.cao`，不用汇编器。
`verify-native-rebuilder.sh` 是复验脚本，不是重建器的运行依赖。
