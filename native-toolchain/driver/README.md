# Linux x86-64 原生统一入口（本地阶段）

当前入口 `native-toolchain/linux-x64/cao-native-build` 把已发布的原生
工具串成一次调用：先用草语言工具编码机器字节和跳转、封装提供者 ELF 对象，
草语言[读取提供者文件头](../../source/tools/NATIVE-PROVIDER-ELF-HEADER.md)、[节表](../../source/tools/NATIVE-PROVIDER-ELF-SECTIONS.md)、[符号表](../../source/tools/NATIVE-PROVIDER-ELF-SYMBOLS.md)和[重定位记录](../../source/tools/NATIVE-PROVIDER-ELF-RELA.md)，
校验 ABI 格式及真实 ABI、目标文件的摘要锁，并[解码源码、展开指令](../../source/tools/NATIVE-SOURCE-DECODE.md)及[合并基础操作](../../source/tools/NATIVE-PRIMITIVE-FOLD.md)。[结构校验与指令布局](../../source/tools/NATIVE-STRUCTURE-LAYOUT.md)也由草语言处理。过渡帧生成器
处理其余 ABI 与提供者地址分配；[提供者重定位位移](../../source/tools/NATIVE-PROVIDER-REL32.md)由草语言批量计算。草语言工具计算循环跳转位移，直接生成
[x86-64 应用机器码](../../source/tools/NATIVE-X64-APP-CODE.md)、固定布局的
[提供者表与调用绑定表](../../source/tools/NATIVE-BINDING-TABLE.md)并输出最终镜像字节。
执行只调用 SDK 内的原生工具，不要求 Python、Shell 脚本、C 编译器或 Zig。
这是基于已发布 SDK 的阶段驱动，**不是整套驱动的纯草语言自举**：进程和文件
协调层目前是小型 C 启动器。此入口的对象锁预校验由草语言 SHA-256
组件和验锁工具完成，缺少组件即失败，无 C 摘要回退。C 工具仍负责种子验证、布局结果独立复核、绑定语义匹配、提供者内存布局、符号名字匹配、重定位范围校验、已计算补丁的复制及帧准备；草语言生成应用机器码、提供者表、调用绑定表和最终镜像字节。

从仓库根目录测试草语言应用同时调用标准库和外部 Spark：

```sh
PATH=/nonexistent ./native-toolchain/linux-x64/cao-native-build . ./spark-app \
  examples/native/static-provider.cao examples/native/static-provider.caobind \
  examples/native/provider/spark.tsv examples/native/provider/spark.lock \
  examples/native/provider/spark.caohex examples/native/provider/spark-caohex-object.lock
printf '\001' | ./spark-app | od -An -tx1
```

应输出 `8e 06 ff ff`。空输入及输入 0 均应输出 `06 ff ff`。
不调用库时，只传 SDK、输出和源码。这条路径直接运行上代草语言编译器，
不读取旧驱动或 C 运行时种子：

```sh
PATH=/nonexistent ./native-toolchain/linux-x64/cao-native-build . ./plain examples/sixteen.cao
./plain
```

也可使用 `--plain-target . TARGET OUTPUT SOURCE.cao` 生成 linux-x64、
linux-arm64、linux-riscv64 和 win64 产物。Linux x86-64 已原生实跑，
两个交叉 Linux 目标在 QEMU 跑过；Windows 只验证生成和 PE 类型。
有 ABI 库调用的应用继续使用独立的 bound 构建路径。

使用可信 SDK、源码与锁；原生提供者不是沙箱。输出不可覆盖现有文件。
一次接收一个外部提供者，不是通用跨对象链接器。用 `--provider-object` 可提交已锁定的多节 ELF 对象（仅支持文档中的 RX/RO 和 PC32/PLT32 子集）。复测了原生标准库与提供者
调用、普通程序、错误提供者文本、过时对象锁、损坏的 ABI 和绑定、以及
禁止覆盖。程序运行时不重建驱动本身。若要重建此阶段 C 启动器：

```sh
cc -std=c11 -O2 -static native-toolchain/driver/cao-native-build.c -o cao-native-build
cc -std=c11 -O2 -static -Istdlib/native/include stdlib/link/src/*.c \
  -o native-toolchain/linux-x64/cao-bound-frame
```

## 原生源码编译调度器

实验 `--native-bound` 在拿到经 ABI 验证的绑定数量后，用源码生成的
`cao-lower-x64` 从原文编译到 x86-64 机器码。调度器用匿名内存文件串接
五个草语言阶段：UTF-8 解码与指令展开、基础操作合并、结构校验、
循环布局、机器码生成。它检查完整回执、循环记录配对、代码大小及
终止标记，再输出机器码帧。不会运行 C 的循环拼接或旧源码调度作为回退。

它只接收可信 SDK 工具目录、草语言源文件、已确认绑定数文件
（u16 小端 + A3），标准输出是机器码字节 + A8。原始 ABI 的语义、
静态目标文件准备与外层统一入口仍有 C 参与。此调度器是 SDK
重建命令的输出之一，无需系统汇编器或编译器即可由上一代草语言重建。

## 同一个命令检查跨对象解析

```sh
PATH=/nonexistent ./native-toolchain/linux-x64/cao-native-build --resolve-symbols . \
  examples/native/symbols/two-elf.frame 2 ./symbols.out
cmp ./symbols.out examples/native/symbols/two-elf.out
```

输入为经过 ELF 提取与排序的[规范符号帧](../../source/tools/SYMBOL-RESOLVE.md)；
第二个参数后的数字是独立已知的引用数。统一入口只在长度和成功标记都
正确后写出解析结果，并拒绝覆盖现有文件。两份原始汇编仅为验收来源。
此命令解析真实跨对象引用，但不把结果自动应用回 ELF，更没有开启
通用跨对象链接；缺少该整合不影响前一个单提供者构建命令。

也可以直接输入对象，不必事先生成符号帧或传入引用数量：

```sh
PATH=/nonexistent ./native-toolchain/linux-x64/cao-native-build --resolve-elf . \
  ./symbols.out examples/native/symbols/a.o examples/native/symbols/b.o
cmp ./symbols.out examples/native/symbols/two-elf.out
```

当前 ELF 提取器是临时 C 输入边界，只接受受支持的 x86-64 小端
ELF64 ET_REL、可执行代码节以及 PC32/PLT32 重定位子集。草语言归并器
负责按完整名称解析。入口独立计数并校验结果长度和成功标记；缺失定义、
重复定义、现有输出均拒绝。它输出重定位解析记录，不写入最终可执行文件。
单独重建临时提取器：

```sh
cc -std=c11 -O2 -static native-toolchain/driver/elf-symbol-normalize.c \
  -o native-toolchain/linux-x64/elf-symbol-normalize
```

## 实际链接多个代码对象

```sh
PATH=/nonexistent ./native-toolchain/linux-x64/cao-native-build --link-elf . \
  _start ./rel32-demo examples/native/symbols/start.o examples/native/symbols/reply.o
./rel32-demo
```

两份独立对象都有对方符号的 PLT32 引用，生成的静态 ELF 应输出
`cao rel32 executed OK!`。构建不调用系统链接器。草语言按名称解析符号并
计算 `S+A-P`。草语言布局工具计算代码节偏移和镜像大小，草语言写入工具生成 ELF 全部字节。
临时 C 外壳仍读取 ELF、把代码和补丁复制到已指定的位置，并通过操作系统原子发布结果；
若草语言布局或写入组件缺失，链接失败，不回退到旧的 C 计算。
这是 Linux x86-64 RX 代码节路径：不支持只读或可写数据节、动态链接、
任意 ABI 提供者或跨平台最终应用链接。执行示例是独立测试步骤，
构建命令不执行不受信任的编译产物，也不覆盖现有路径。

```sh
cc -std=c11 -O2 -static native-toolchain/driver/elf-rx-link.c \
  -o native-toolchain/linux-x64/elf-rx-link
```

实验 `--native-bound` 的源码、ABI、对象摘要及验锁由
`cao-sha256` 处理；`cao-object-frames` 准备四类 ELF 输入帧；
`cao-finalize-image` 核验镜像与 ABI 表边界并用原生种子发布。
这些工具均为 SDK 从草语言源码生成的组件，无 C 路径回退。
完整语义绑定、提供者归并及总入口仍由过渡层协调。
