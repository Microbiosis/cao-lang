# 链接第三方提供者

使用[原生调度入口](../../native-toolchain/driver/README.md)的 `--native-bound --provider-object` 模式。这是 Linux x86-64 单个锁定 ELF 提供者的基础入口，现行多对象功能见下文以及 [平台状态](../../docs/STATUS.md)。提供者须满足原生 ABI、静态 RX/RO 节和本地 PC32／PLT32 重定位约束。旧 C 链接入口已移除。

ABI 锁与 ELF 对象锁必须对应提供者，修改对象后旧锁会拒绝构建。CBP8 由草语言核验 ABI、锁和对象，再直接写出镜像；不调用 C 构建桥。原生锁生成步骤见驱动说明。

## 正式入口：两个独立验锁的 ELF 对象

```sh
PATH=/nonexistent ./native-toolchain/experimental/linux-x64/cao-bound-schedule \
  --native-bound-two "$PWD" ./app app.cao app.caobind provider.tsv provider.lock \
  A.o A-object.lock B.o B-object.lock ENTRY
```

此模式从两个独立对象及其锁直接生成可执行文件。原生调度器在私有目录固定应用、绑定与 ABI 快照，逐个验对象锁后预链接，自动封装和锁定合成对象，再使用 CBP8 构建并发布。原输入产物不会被修改；目标已存在会拒绝覆盖。应用不需要手动生成 `.caohex` 或合成对象锁。

当前正式模式支持同一提供者 ABI 下 至少 2 个独立锁定对象（支持 many）、受限 RX/RO/RW/BSS 布局及既有 1 MiB 原始合并 ELF 载体（含头部）。三、四对象入口、重定位及动态选项详见 [原生驱动](../../native-toolchain/driver/README.md)，不是任意 ELF 或多独立 ABI 提供者。

## 单独预链接（受限调试接点；非推荐的日常路径）

从仓库根目录运行下列原生工具；`$PWD` 必须是绝对 SDK 根目录：

```sh
PATH=/nonexistent ./native-toolchain/experimental/linux-x64/cao-two-object \
  --locked "$PWD" app.cao app.caobind provider.tsv provider.lock \
  A.o A-object.lock B.o B-object.lock ENTRY > provider.caohex
```

入口先核对源码与绑定首行、ABI 清单和 ABI 锁，以及两个输入对象各自的
对象锁。两个对象锁使用同一份提供者 ABI 的包名、版本与摘要，但分别绑定
各自的 ELF 字节。对象只读取一次，验锁和重定位用同一批内存字节。入口只在
全部校验和重定位成功后输出结果；源码、绑定声明和 ABI 清单暂限各小于
8192 字节。

两个输入需为 ELF64 x86-64 可重定位对象，各含一个非空且按字节对齐的可执行
分配节；合计机器码至多 255 字节，入口必须同时匹配 ABI 首行且在第一个节的
起点。支持在两个对象间按符号名应用 PC32/PLT32；缺失或重复的所需定义、
重叠修补位置均拒绝。协作用同一提供者 ABI 不等于多个独立提供者 ABI。

输出是一份新的提供者文本，须为重新封装的 ELF 另发输出锁，再交给
`--native-bound`，由公开入口独立核验输出及完整绑定语义。还不是
多提供者调度或通用 ELF 链接器；日常的两对象构建请使用上方正式命令。
[实跑和限制](../../verification/linux-x64-two-object.txt)。
