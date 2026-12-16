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

已实现的标准库方法为 number.uadd（含 u16 溢出状态）和 pipe.invert。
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

    ./native-toolchain/experimental/linux-x64/cao-image-compiler --emit-bound link.frame ./application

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
不读取旧运行时种子，也不调用旧镜像写出器。实验标准库当前只支持
number.uadd 与 pipe.invert，其他标准库绑定在构建时拒绝，不回退。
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
