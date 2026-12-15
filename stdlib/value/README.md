# cao-value 2.0.0：统一格式的纯草语言数值库

这是实际的库，不是注册表合集，也不是 caonum 的 JSON 适配器。每个工具的输入校验、格式转换、运算和响应输出都编进同一个原生程序；运行不启动旧工具、不调用 Zig、Python、Shell 或宿主数学库。旧独立数值库和旧接口不随 2.0 分发；对应历史版本仍可从 [迁移前快照](https://github.com/Microbiosis/cao-lang/tree/1f42dccf68d9eb8385724f804d998383bc563261) 查阅。

- **标量并集**（cao-value-scalar）：31 项，涵盖 u16、i16、Cao-F16、实数运算和任意位数十进制。
- **数值全集**（cao-value）：在同一份标量实现上加入 5 项向量和矩阵运算，共 36 项。重合的 31 个源码文件和预编译程序按字节一致。只需装其中一个；完整仓库里只登记全集这一个包。

## 同一套二进制格式

每个工具都从标准输入读一个帧：

    CA 01 | 类型 + A 的值 | [类型 + B 的值] | A5

CA 是魔数，01 是版本；参数个数由命令固定；A5 是终止符。额外字节不读。成功响应：

    CA 01 00 | 结果类型 + 结果值

失败响应恰为三个字节 CA 01 状态，没有半个结果。整数均是小端。

| 标签（十六进制） | 对应值 |
|---|---|
| 01 | u8，一个字节；rconst 的常量编号 |
| 02 / 03 | u16 / i16，两个字节；i16 为二进制补码 |
| 04 | Cao-F16 的原 M、SE 两个字节，不是 IEEE 754 |
| 05 / 06 | 两个 u16 / 两个 i16，依次为商、余数 |
| 07 | 关系值，一个补码字节：FF=小于、00=相等、01=大于 |
| 11 | u8 向量：一个长度字节，随后逐分量输入 |
| 12 / 13 / 14 | u16 / i16 / i32 向量：一个长度字节，随后每分量 2 / 2 / 4 字节 |
| 15 / 16 | u8 / u16 矩阵：行数、列数、按行排列的元素，每元素 1 / 2 字节 |
| 20 | 十进制非负输入：ASCII 数字，以 LF 终止 |
| 21 | 十进制结果：ASCII 数字，可带负号，以 LF 终止 |

标签和状态另见机器可读的 [types.tsv](types.tsv) 与 [status.tsv](status.tsv)。

状态：00 成功；01 帧头或终止符错误；02 类型标签不对；03 数值编码非法；04 溢出；05 下溢；06 除零；07 定义域错误或未知常量；08 维度或形状不合法。畸形帧同时有多个问题时只返回一个。类型不自动隐式转换。向量和矩阵维度仍为 1～8，叉积必须三维；精确大整数目前只接受两个非负十进制操作数，减法可返回负值。

## 可执行程序

| 家族 | 命令 |
|---|---|
| u16 | uadd、usub、umul（检查溢出）、udivmod、ugcd、uisqrt、ucmp |
| i16 | sadd、ssub、smul、sdivmod、sneg、sabs、scmp |
| 曹浮点 | fadd、fsub、fmul、fdiv、fcmp |
| 实数扩展 | rabs、rneg、rsign、rsqrt、rfloor、rceil、rtrunc、rround、rconst |
| 精确十进制 | bigadd、bigsub、bigcmp |
| 仅全集 | vadd、vsub、vdot、cross3、matmul |

当前仓库只分发并登记含 36 项的全集；标量并集是其 31 项子集。从仓库根目录运行：

    ./stdlib/value/bin/linux-x64/sdivmod < stdlib/value/testdata/sdivmod.in.bin > out.bin

预期十六进制字节 CA 01 00 06 FE FF FF FF，对应 −7 ÷ 3 得商 −2、余数 −1。用对应 bin/<平台> 目录可运行 Linux ARM64、RISC-V 64 或 Windows x64，Windows 原始重定向可用 cmd：

    cmd /c ".\stdlib\value\bin\win64\sdivmod.exe < .\stdlib\value\testdata\sdivmod.in.bin > out.bin"

库工具源码在 tools/，可用 cao 直接重新编译。全集另附当前工作区、统一锁和内部 core 的注册片段；已组装 tools/ 不需先运行管理器。caonum 的 CLI/JSON 接口继续单独提供，适合交互；它不属于此处的原生二进制帧实现。

[2.0 验收](../../verification/clean-2.0.txt) · [0.1 历史验证](../../verification/cao-value-0.1.0.txt)
