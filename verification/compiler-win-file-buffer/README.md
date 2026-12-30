# 草语言普通 Win64 自举：文件输出缓冲

普通自举编译器写出固定 529,920 字节 ELF/PE 镜像。本轮在 Win64
普通编译器文件模式新增 4,096 字节写缓冲，以分块刷新取代每字节
一次 WriteFile。文件输入仍逐字节处理，原始 stdin/stdout 也保持
即时响应。输出计数仍逐字节维护，成功退出先核验完整镜像尺寸，
然后刷新尾块；短写或失败走原有删除新输出的错误路径。十进制
输出之前刷新待写数据。原有语法、通用 ABI、目标映像容器不变。
新增 4 KiB 文件模式分配，原始流不分配该缓冲。

开发参考 `seed/runtime-win64.S` 与上一代 PE 的文件偏移
1536–5631 一致，新参考仍为 4096 字节。实际源码发射区的替换
由开发工具生成，并独立解释基础指令验证四目标前缀；除 Win64
运行时外前缀与入口、退出状态完全一致。最终自举消费提交的
草语言源码，不使用 Python 或汇编器。

```sh
as --64 seed/runtime-win64.S -o /tmp/win-runtime.o
objcopy -O binary -j .text /tmp/win-runtime.o /tmp/win-runtime.bin
python3 verification/compiler-win-file-buffer/emit-region.py PRIOR/source/compiler.cao /tmp/win-runtime.bin /tmp/candidate.cao
cmp /tmp/candidate.cao source/compiler.cao
```

[前缀核验](prefix.json)；[458 个正常与非法编译差分](plain.json)。
[实际 Win64 ABI WriteFile 测试](io.json) 在 Linux x86-64 fixture
中统计该 API 的实际调用，20 个相同输入及四种目标的成功编译
均从 529,920 次文件写入减至 130 次；模拟在第 1、65、130 次调用
短写和失败均拒绝，删除新输出。原有输出冲突、缺源、非法 UTF-8、
NUL、截断及原始流即时交互通过。测试不是 Windows 内核性能测量。

[实际 IR 指标](native-ir.json)：结构化 IR 35,711→36,033 条，
机器帧 852,349→860,375 字节。固定自举容器仍为 529,920 字节，
含结束标记只剩 54 个16字节槽（原376）。此次为实际文件写入
性能优化，不宣称容量扩大或全部工作负载提速；后续需要重新
考虑固定普通容器与常量发射结构。Win64 文件输入缓冲未实现。

[五对交错实际编译基准](benchmark.json)，均为 Linux Win64 ABI
harness 下相同输入、相同目标机器码（仅运行时头不同）：

| 输入 | 原版 CPU 中位秒 | 新版 CPU 中位秒 |
|---|---:|---:|
| sixteen | 0.202853 | 0.090455 |
| VM | 2.076112 | 2.114418 |
| 源码规划器 | 1.964655 | 1.762782 |
| 混合压力 | 3.841284 | 3.562266 |
| 编译器源码 | 29.162750 | 29.728697 |

各对 RSS 中位数相同；小样例比原版快约55.4%，其他输入的
CPU 耗时有升有降，存在同时进行的 SDK 验收负载。不能将其
视为真实 Windows OS 上的性能或所有输入的全面提速。

## 完整 SDK 回归

实际 [x64 85+24 双代重建](x64-dual.json) 产物逐字节相同。
只有 x64 普通引导编译器及两件嵌入普通编译器的正式包装体
更新，其他 x64 工具与前版一致；新发行双代哈希目录重新核对。
[12项安装版文件/映像编译器](installed.json)、[正式融合带库入口](fused.json)、
[40项工作区](x64-workspace.json) 和 [25项链接配置](x64-link.json)
使用实际新一代及相同完整 SDK 核验。

[ARM/RV 40 项跨主机原生工具产品](target-sdk-cross.json) 从两代
x64 Cao 实际编译并在匹配 QEMU 执行 584 个源码片，结果与正式
目标解码器、当前归档索引工具及发行文件逐字节一致。代表性
[匹配目标编译和执行](target-tools.json) 均通过。两目标原生带库
包构建及锁重放实跑输出65，分别7类异常拒绝；[ARM64](arm64-linalg.json)
和 [RISC-V64](riscv64-linalg.json) 各1,962次线性代数对照、版本
升级及旧锁重放通过。此处为匹配ISA的QEMU，不是物理板卡测试。

[Windows SDK](win-sdk.json) 在 Linux Win64 ABI fixture 中完成
11 项工具双代重建及原生、管理带库路径回归；[整数](win-integer.json)
22,920 和 [矩阵向量](win-linalg.json) 424 次实际对照通过。本轮
未执行真实 Windows OS 或重建 Zig caolib，不能视为完整 Windows
原生 SDK 闭环。

[四目标实际匹配环境双代固定点](fixed-point.json) 全部通过。Win64 先由旧运行时产生过渡编译器，再生成具有新运行时的编译器，两代新运行时编译器逐字节一致；ARM/RV 及 Win64 等于 x64 交叉生成的对应参考。
