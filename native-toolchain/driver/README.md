# Linux x86-64 原生构建入口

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

本候选版允许每个对象带至多一个只读数据节，代码和只读数据支持 1、2、4、8、16 字节对齐。代码节和只读数据节中的 PC32、PC64 均可跨对象引用代码或常量；PLT32 只可从代码指向代码。普通纯代码／只读数据的旧输出不变；使用可写数据时会单独映射 RW- 段，并把只读常量放在 R-- 段。两个对象仍须属于同一 ABI，含填充合计上限 16384 字节。
新增 Linux x86-64 双对象构建。它在空 PATH 下包含原生验锁、跨对象链接、对象封装和最终 CBP8 构建。
适用限制及例子见[第三方提供者](../../stdlib/link/STATIC-PROVIDER.md)；原 `--native-bound` 不变。

## 三个锁定对象直接构建

```text
cao-bound-schedule --native-bound-three ABS_SDK OUTPUT SOURCE BIND ABI ABI_LOCK A A_LOCK B B_LOCK C C_LOCK ENTRY
```

三个对象须属于同一提供者 ABI，各自以独立的锁验证原始文件。预链接器一次布局并全局解析三个对象，支持跨对象 PC32、PC64、指向代码的 PLT32、1/2/4/8/16 字节节对齐和只读常量。缺失或重复的符号、错锁、不可接受的重定位会被拒绝。每个对象限一个代码节及各一个只读节、可写初始化节、BSS。代码、数据、BSS 和节对齐填充合计最多 16384 字节；不支持通用 ELF 或多 ABI。

## 四个锁定对象直接构建

```text
cao-bound-schedule --native-bound-four ABS_SDK OUTPUT SOURCE BIND ABI ABI_LOCK A A_LOCK B B_LOCK C C_LOCK D D_LOCK ENTRY
```

四个对象须属于同一个提供者 ABI，每个对象有独立原始文件锁。
原生预链接器统一布局及查找符号（不是逐对合并），支持跨对象 PC32/PC64 和只指向代码的 PLT32。
每个对象仍限一个 RX 节及至多一个 RO 节，代码、只读数据和对齐填充合计
不超过 16384 字节。二、三、四对象正式入口均先分别验锁并预链接，再把二进制 ELF 对象和新内部锁交给原生提供者加载流程，不需要 `provider-hex` 或 `elf-object-pack`。默认路径为静态链接，仍不包括多 ABI 或任意 ELF；显式动态导入见下文。

端到端验收：`CAO_TEST_LARGE_PROVIDER=15868 bash verification/four-object/verify-entrypoints.sh`。验收夹具含 15868 字节填充，总载荷恰为 16384 字节；在移除了两个文本转换工具的 SDK 中，从普通草语言源码同时调用标准库和四对象提供者，直接入口与 `caolib deps-exe` 输出相同。16385 字节拒绝发布。二、三对象等价覆盖见 `bash verification/multi-object-large/verify.sh`，同样在没有文本转换工具的 SDK 中运行。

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

### 16 KiB 原生预链接对象（实验入口）

```text
cao-two-object --locked-rel-four SDK SOURCE BINDING ABI ABI_LOCK A A_LOCK B B_LOCK C C_LOCK D D_LOCK ENTRY > merged.o
```

另有 `--locked-rel-two` 和 `--locked-rel-three`，各自严格匹配对象数。原始对象逐份验锁，统一解析跨对象引用并修正重定位。产物直接是
ELF64 可重定位对象，不经单字节长度的十六进制中间格式；代码、只读常量与
填充合计上限为 16384 字节。只导出 ABI 指定的一个代码入口，无待处理重定位。
只读字节暂与代码放在同一个段，依然是同一 ABI，且不支持可写节和动态链接。
这些入口与正式构建共用同一预链接器。独立文本输出接口不用于正式多对象构建。
测试见 `verification/four-object-large/verify.sh`。

### 普通应用的可写数据与动态导入

上述二、三、四对象命令和 `caolib deps-exe --provider-objects` 可链接含
一个初始化可写节和一个零填充 BSS 节的每个提供者对象。可从代码或只读数据
跨对象使用相对引用；可写节自身的初始化重定位与 TLS 仍不支持。
有可写数据时，应用与提供者代码为 RX，只读数据及绑定表为 R--，可写存储为 RW-。

命令末尾追加 `--dynamic SONAME SYMBOL` 可显式导入共享库函数。也可追加 `--shared PATH.so` 自动发现；未声明 SONAME 的库按文件名写入运行时依赖，不写入构建路径。
最多 8 个动态导入和 8 个 DSO；自动发现入口支持 [PIC 数据和 GNU 版本符号](../../verification/dynamic-versioned/README.md)。两种方式不可混用。
链接器会把已验锁对象里的受支持外部函数调用转换为链接器生成的跳板，或沿用显式跳板。运行依赖宿主的 glibc ELF 装载器；动态库文件
由可信运行环境提供，原对象锁不包含它。用法与测试见
[动态带库构建](../../verification/dynamic-bound/README.md)。
