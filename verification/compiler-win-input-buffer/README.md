# 普通 Win64 自举：文件输入缓冲

上一代 Win64 普通编译器已有4 KiB文件输出缓冲；本轮补全
文件输入缓冲。文件模式的虚拟内存从一页4096字节扩为两页，
第一页面维持输出缓冲，第二页面用于输入。耗尽实际有效字节
后按4096字节请求 ReadFile，接受小于请求长度的正数读取，
维护游标和有效长度。读取失败、返回长度越界，或实际被消费
的 NUL 字节走原错误路径，删除新建输出。不提前修改纸带；
EOF仍保持原格值，后续 EOF 读取语义与旧版一致。

选择字节优先处理，普通原始 stdin/stdout 仍逐字节即时响应；
输出缓冲、短写拒绝、目标 ABI、ELF/PE 格式及固定529,920
字节普通镜像保持。无需为此增加语法或专用指令。当前四种
普通编译器目标均具有文件输入、输出缓冲。

开发参考 `seed/runtime-win64.S` 的前后实际二进制均为4096字节；
新发射源码保留已通过的共用 Linux 前缀、一次目标选择结构。
开发重现：

```sh
as --64 seed/runtime-win64.S -o /tmp/win-input.o
objcopy -O binary -j .text /tmp/win-input.o /tmp/win-input.bin
python3 verification/compiler-win-input-buffer/generate.py PRIOR PRIOR/source/compiler.cao /tmp/candidate.cao --win-runtime /tmp/win-input.bin
cmp /tmp/candidate.cao source/compiler.cao
```

[256种选择原语回放](prefix.json) 在所有输入上核对边界纸带和
选择结果，除 Win64 第1536至5631字节运行时外逐字节一致；
[257项真实 raw/EOF](raw.json) 和 [458个真实普通编译用例](plain.json)
通过。实际普通源代码与标准库不需要 Python 或汇编器参与构建。

[实际IR和自举镜像](native-ir.json)：结构化IR 35,227→35,476，机器帧
840,705→846,930字节，镜像仍529,920字节；结束标记后的空间
含标记832→583个16字节槽。输入缓冲消耗249个机器码槽；
并未扩大普通固定容器。

## 实际输入读取

[实际 ABI 读写计数与边界](io.json)，Win64 原生编译器通过 Linux
MS ABI fixture 的 ReadFile/WriteFile 测试桩运行；计数来自实际调用，
不是估算。正常 EOF 路径原先读取两次 EOF，本轮保持次数并减少
有内容的输入调用：

| 实际源 | 输入字节 | ReadFile 原→新 | WriteFile |
|---|---:|---:|---:|
| 小源 | 11 | 13→3 | 130 |
| 边界源 | 16,395 | 16,397→7 | 130 |
| 128 KiB 空白与有效程序 | 131,083 | 131,085→35 | 130 |
| 当前完整编译器源码 | 632,513 | 632,515→157 | 130 |

四目标40项输入边界（UTF-8跨页、EOF等）及额外两组真实大源、
三种短正数读取（1、7、4095字节）、读取失败及越界计数拒绝、短写
及失败、两代40项非法源、碰撞及缺源、两代即时原始流测试全部
通过。上述实际次数包含正常 EOF 调用。编译产物除预期
Win64运行时头均字节相同。这是Linux ABI fixture 的测试，不是
Windows OS 内核性能测量。

[六组五对交错基准](bench.json) 的 Linux Win64 ABI 进程 CPU 中位秒：

| 输入 | 上一代 | 输入缓冲版 |
|---|---:|---:|
| 小示例 | 0.093912 | 0.096895 |
| VM | 1.806328 | 1.717802 |
| 源码规划器 | 1.478685 | 1.532230 |
| 混合压力 | 2.805920 | 2.885042 |
| 128 KiB 空白源 | 0.284730 | 0.233070 |
| 当前编译器源码 | 24.093963 | 24.106769 |

各对 RSS 中位相同。空白源约18.1% CPU 改善；完整自举源码
CPU基本不变，说明主要瓶颈仍为纸带解析和发射。实际读取 API
调用明显下降，但不能将其等同于所有输入或真实 Windows OS
的速度提升。测量时存在并行 SDK 验收负载。

## SDK 回归

[x64 85+24 双代实际重建](x64-dual.json) 完全一致，更新普通引导
编译器和两件含编译器的包装体，其他工具与之前一致。
[安装版12项](installed.json)、[正式融合带库](fused.json)、
[40项工作区](x64-workspace.json) 和 [25项链接](x64-link.json)
使用本轮真实两代SDK验收。

[ARM/RV 40份跨主机目标工具](target-sdk-cross.json) 使用两代 x64
Cao 实际编译586个源码块并在 QEMU 执行，结果等于当前正式
目标解码器和发行文件，包括最新按需归档解析链接器。
[代表工具实际编译与运行](target-tools.json) 通过。
两目标实际原生包构建返回65、锁复建和异常拒绝通过；
[ARM64](arm64-linalg.json)、[RISC-V64](riscv64-linalg.json)
各1962次线代对照和版本升级及旧锁重放通过（非实体硬件）。

[Win64 SDK](win-sdk.json) 在 Linux Win64 ABI 下11项工具双代
重建及实际带库路径通过。[整数](win-integer.json) 22,920次、
[矩阵向量](win-linalg.json) 424次对照通过。但非真实Windows OS，
本轮未重新构建 Zig caolib。

[四目标实际匹配环境双代固定点](fixed-point.json) 全部通过。Win64旧运行时产生过渡编译器，再生成新运行时编译器；新运行时两代逐字节一致。ARM/RV及Win64等于x64交叉生成参考。
