# 实数运算扩展库 cao-real 0.1.0

沿用 [cao-float 的 Cao-F16](../float/README.md) 数值格式。运算用多行草语言实现，不调用宿主浮点函数。Cao-F16 是 16 位自定义格式而非 IEEE 754；只能表示有限个有理数，不能枚举实数集，也不能精确表示一般无理数。

| 命令 | 运算 |
|---|---|
| rabs、rneg、rsign | 绝对值、取负、符号（−1、0 或 +1） |
| rsqrt | 非负数的平方根，舍入到最近的 Cao-F16；负数返回定义域错误 |
| rfloor、rceil、rtrunc | 向下、向上、向零取整（仍返回 Cao-F16 编码） |
| rround | 取最近整数；恰在中点时取偶数，如 −2.5 → −2、−1.5 → −2 |
| rconst | 按编号取一个常量的最近 Cao-F16 表示 |

常量编号：1 = π（3.140625），2 = e（2.71875），3 = √2（1.4140625），4 = ln 2（0.69140625），5 = φ（1.6171875）。这些是预先舍入的常量，不是运行时计算的任意精度表示。平方根用逐位整数开方，按精确余数作最后一次舍入；这些输入的平方根不会恰落在两个 Cao-F16 表示的中点。取整结果在这个格式中是精确值。

## 运行与重建

仓库根目录运行 Linux x86-64 演示：

    ./stdlib/real/bin/linux-x64/demo

输出三行：181、64、0。前两行是 √2≈1.4140625 的编码字节，最后是成功状态而非小数位。Linux ARM64、RISC-V 64 选对应目录，Windows x64 运行 .\stdlib\real\bin\win64\demo.exe。无需 Python 或脚本。

二进制输入试跑：

    ./stdlib/real/bin/linux-x64/rsqrt < stdlib/real/testdata/sqrt2.in.bin > out.bin

Windows PowerShell 用 cmd 保持字节重定向：

    cmd /c ".\stdlib\real\bin\win64\rsqrt.exe < .\stdlib\real\testdata\sqrt2.in.bin > out.bin"

结果可与 testdata/sqrt2.out.bin 比对。离线重建：

    ./linux-x64/cao stdlib/real/tools/rsqrt.cao rsqrt
    ./linux-x64/caolib verify stdlib/real
    ./linux-x64/caolib build stdlib/real stdlib/real stdlib/real/examples/demo.lock sqrt-demo.cao
    ./linux-x64/cao sqrt-demo.cao sqrt-demo

## 字节接口与片段 ABI

普通命令输入两个字节 [M,SE]；rconst 只读一个编号字节。输出为 [M,SE,状态]。短输入未读到的字节按 0 处理；多余字节不读。状态：0 成功；1 非法 Cao-F16 编码；5 负数开平方；6 未定义常量编号。失败时两个结果字节均清零。规范零为 00 00，没有负零、无穷或 NaN。

片段从指针 0 进入并返回指针 0。格 0、1 传入并接收结果，rconst 仅读取格 0 的编号；格 4 返回状态。格 2、3 保留，可在下一步作为 cao-float 的第二操作数。格 400～745 是临时区，入口须为零，出口清零；其他纸带格不变。可与浮点、矩阵、向量库按各自的接口组合。

[运行验证](../../verification/real-0.1.0.txt)
