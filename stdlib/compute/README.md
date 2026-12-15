# 草语言数学与计算套件 cao-compute 0.1.0

[统一数值接口 caonum](../number/README.md)：类型标记、JSON 结果和统一错误码。

一个入口，保留各个库的独立接口。原有数学算法未复制到新包；新包只写了参数和结果转换的草语言片段，配方直接锁定实际的库源码。同一套件内可独立使用这些库，也可通过三条已验证的组合程序一起执行。

| 用途 | 库 | 输入与范围 |
|---|---|---|
| 无符号整数 | [cao-math](../value/README.md) | u16；加减乘除、比较、GCD、整数根 |
| 负数与有符号整数 | [cao-signed](../value/README.md) | i16；商向零截断，检查溢出和除零 |
| 任意位数整数 | [cao-big](../value/README.md) | 十进制文本；任意位数非负输入，可输出负差值；加减比较 |
| 浮点 | [cao-float](../value/README.md) | 有限 Cao-F16；自定义格式，不是 IEEE 半精度 |
| 实数运算 | [cao-real](../value/README.md) | 同一 Cao-F16 表示；平方根、取整、取符号和近似常量 |
| 矩阵与向量 | [cao-matrix](../value/README.md)、[cao-vector](../value/README.md) | 输入 u8；矩阵维度与常用向量长度 1～8 |

配合 [变量库](../vars/README.md)、[函数分派](../fn/README.md) 和 [运行时类型](../types/README.md) 可组合程序。这三个不是每个数学命令的运行时依赖。

## 三条组合程序

在仓库根目录执行。程序读取原始二进制输入；每项附带一组输入和预期输出，见 testdata/。

    ./stdlib/compute/bin/linux-x64/gcd-i16 < stdlib/compute/testdata/gcd-i16.in.bin > gcd.out
    ./stdlib/compute/bin/linux-x64/root-square < stdlib/compute/testdata/root-square.in.bin > root.out
    ./stdlib/compute/bin/linux-x64/row-dot < stdlib/compute/testdata/row-dot.in.bin > dot.out

Linux ARM64、RISC-V 64 换对应目录。Windows PowerShell 用 cmd 保留数据的原始字节，例如：

    cmd /c ".\stdlib\compute\bin\win64\row-dot.exe < .\stdlib\compute\testdata\row-dot.in.bin > dot.out"

- **gcd-i16**：负数库先求幅值，转换后交给无符号数学库。样例 GCD(−42, 30) = 6；特别处理 −32768 的幅值 32768。输入：两个小端 i16，再接 A5。输出：小端 u16、状态。0 成功；1 输入不完整或终止符错误。
- **root-square**：实数库开平方，再把舍入后的根交给浮点乘法。样例输入 2，返回根 1.4140625 及平方的舍入结果 2。输入：两个 Cao-F16 字节；输出：根、平方和状态，共五字节。状态 1 非法编码、2 平方下溢、3 平方上溢、5 负数开方；开方失败时两个结果都为零，平方失败时保留根。
- **row-dot**：先算 C=A×B，再取 C 的一行与向量求点积。样例第一行 [58,64] 与 [1,1] 得 122。输入：原矩阵命令的完整数据帧（含 A5），再接从 0 开始的行号、向量长度、u8 向量元素、第二个 A5。成功输出小端 u16 和状态 0；失败值清零，1–4 沿用矩阵状态，其中 4 也用于点积溢出；5 行号或向量长度无效；6 所选行不能无损转成 u8；7 向量终止符不正确。额外数据不读。

## 按锁文件重建

从仓库根目录运行：

    ./linux-x64/caolib verify stdlib/compute
用 caolib deps-build . stdlib/compute/examples/row-dot.workspace stdlib/compute/examples/row-dot.resolved rebuilt.cao 重建。
    ./linux-x64/cao row-dot.cao row-dot

可换用 gcd-i16.lock 或 root-square.lock；输出名须是新文件。预编译程序可独立运行，不依赖 Python、脚本、库管理器或编译器。

[依赖图与版本清单](DEPENDENCIES.md) · [运行验证](../../verification/compute-0.1.0.txt)
