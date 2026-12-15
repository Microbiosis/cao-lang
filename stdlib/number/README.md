# caonum 0.1.0：统一数值接口

[纯草语言数值并集与全集](../value/README.md)：直接编译运行的统一二进制数值库。

整数、大整数、Cao-F16、向量和矩阵共用一个支持类型标记、JSON 和统一错误码的入口。原库源码、二进制协议和纸带 ABI 没有改变，计算仍由已有的草语言原生工具完成。

从仓库根目录运行：

    ./linux-x64/caonum add u16:1000 u16:30
    ./linux-x64/caonum divmod i16:-7 i16:3
    ./linux-x64/caonum sqrt f16:8041
    ./linux-x64/caonum dot 'u8vec:[1,2,3]' 'u8vec:[4,5,6]'
    ./linux-x64/caonum json stdlib/number/examples/matrix.json

Linux ARM64、RISC-V 64 换对应目录；Windows x64 用 .\win64\caonum.exe。也可先指定 --root，指向可信仓库的根目录。无需 Zig、Python 或脚本；需保留 stdlib 下的原生工具布局。本版已把需要的无符号工具放入 stdlib/math/bin，保留先前的 ZIP 供旧版使用。

## 请求和响应

命令行简写为 OP 类型:值 [类型:值]。数组使用 JSON。程序调用可用 caonum json 文件名；文件名为 - 时从标准输入读一个请求：

    {"op":"divmod","args":[{"type":"i16","value":"-7"},{"type":"i16","value":"3"}]}

    {"ok":true,"type":"i16.divmod","value":{"quotient":"-2","remainder":"-1"}}

失败（进程退出码 2）：{"ok":false,"code":"E_DIVZERO"}。所有数值结果都是字符串，数组成员也一样，避免 JSON 客户端把大整数转成双精度。输入整数接受十进制字符串或 JSON 整数，不接受小数或指数。统一入口的大整数操作数上限为 4096 个有效十进制数字，JSON 请求上限 16 KiB；并未修改原任意精度库。

| 类型 | 支持的操作 |
|---|---|
| u8、u16 | add、sub、mul、divmod、cmp、gcd、isqrt |
| i16 | add、sub、mul、divmod、cmp、neg、abs；商向零截断 |
| big | 有符号十进制 add、sub、cmp；幅值运算交给原大整数库 |
| f16 | Cao-F16 的 M、SE 两字节，用四个十六进制字符表示；add、sub、mul、div、cmp、neg、abs、sign、sqrt、floor、ceil、trunc、round |
| u8vec | 长度 1～8；add 返回 u16vec，sub 返回 i16vec，dot 返回 u16，三维 cross 返回 i32vec |
| u8mat | 各维度 1～8；matmul 返回 u16mat |

比较返回 type=order，值 -1、0、1。constant u8:1～5 返回 π、e、√2、ln 2、φ 的 Cao-F16 近似；f16 不是 IEEE 半精度。

## 显式转换和统一错误

不同类型不自动混算。cast 可精确转换整数与 Cao-F16，也可将较宽的整型向量、矩阵在检查范围后转为 u8：

    ./linux-x64/caonum cast u8 u16:255
    ./linux-x64/caonum cast u8vec 'u16vec:[58,64]'
    ./linux-x64/caonum cast f16 u16:257

最后一条返回 E_INEXACT，不悄悄舍入。JSON 形式为 {"op":"cast","to":"u8","args":[{"type":"u16","value":"255"}]}。

错误码：E_TYPE 类型不匹配；E_ARITY 参数个数不对；E_OPERATION 不支持此操作；E_FORMAT 编码非法；E_SHAPE 维度不合；E_RANGE 超出类型范围；E_INEXACT 有损转换；E_OVERFLOW、E_UNDERFLOW 结果越界或浮点下溢；E_DIVZERO 除零；E_DOMAIN 定义域错误；E_BACKEND 后端工具缺失或运行失败；E_INTERNAL 未分类的内部错误。

依据类型与操作从可信的库目录调用固定工具，不执行请求指定的任意命令。这个外部接口不替代草语言内部 ABI。

[验收记录](../../verification/caonum-0.1.0.txt) · [数学与计算库](../compute/README.md)
