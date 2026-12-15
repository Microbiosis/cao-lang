# cao-float 0.1.0：草语言浮点库

全用多行草语言写成。支持浮点加、减、乘、除和比较，每个值占两字节。采用自定义二进制格式 **Cao-F16**，不是 IEEE 754 binary16。

## 数值格式

两个字节依次为：尾数 `M`、符号与偏置指数 `SE`。第二字节最高位为符号 `S`，低 7 位为 `E`。

- `00 00` 是唯一的零。非零数规定 `128 ≤ M ≤ 255`、`1 ≤ E ≤ 127`。
- 数值是 `(-1)^S × (M / 128) × 2^(E − 64)`。有效尾数精度为 8 个二进制位，指数范围为 −63 至 +63。
- 四则运算舍入到最近值，正好在中间时选偶数尾数。舍入后的非零指数低于最小值时返回零并标记下溢；高于最大值时返回零并标记上溢。
- 没有负零、次正规数、NaN 或无穷大。精确比较返回相等、小于或大于，不进行舍入。
- 例：`C0 40` 是 1.5；`80 3F` 是 0.5；除法结果 `C0 41` 是 3。

## 直接运行

Linux x86-64，从项目根目录运行：

```sh
./stdlib/float/bin/linux-x64/demo
./stdlib/float/bin/linux-x64/fdiv < stdlib/float/testdata/div-input.bin |
  cmp - stdlib/float/testdata/div-expected.bin
```

演示输出三行 `192`、`65`、`0`，分别是结果尾数、带符号的指数、成功状态。ARM64 与 RISC-V 换成对应目录。Windows PowerShell 运行 `.\stdlib\float\bin\win64\demo.exe`；要传原始字节则用：

```powershell
cmd /c ".\stdlib\float\bin\win64\fdiv.exe < .\stdlib\float\testdata\div-input.bin > float-result.bin"
```

独立命令 `fadd`、`fsub`、`fmul`、`fdiv`、`fcmp` 先读 A 再读 B，共四个原始字节，输出 `[结果低字节, 结果高字节, 状态]`。输入缺少的字节按 0，额外字节不读取。要严格区分文件截断，请在调用前验证长度。

## 作为片段调用

从纸带第 0 格进入并返回。第 0～1 格为 A，2～3 格为 B。调用后 0～1 格改写为结果，2～3 格保持原样，第 4 格为状态：

| 状态 | 含义 |
|---:|---|
| 0 | 成功 |
| 1 | 至少一个操作数不是合法编码 |
| 2 | 下溢 |
| 3 | 上溢 |
| 4 | 除数是零 |

任何错误的结果字段为两个零字节。编码错误优先于除零。比较成功时第 0 格是 0（等于）、1（小于）或 2（大于），第 1 格为 0。片段使用第 400～735 格作工作区，调用前须清零，结束时清零；不改动数学、函数或变量库保留的其他区域。

```sh
./linux-x64/caolib verify stdlib/float
./linux-x64/caolib build stdlib/float . stdlib/float/examples/demo.lock float-demo.cao
./linux-x64/cao float-demo.cao float-demo
./float-demo
```

编译、拼装、运行均不需要 Python、C、Zig 或脚本。加减先对阶并保留舍入所需的低位信息，乘法用精确尾数乘积，除法逐位取商并保留余数信息。只有结果规格化后才舍入一次。

[验收记录](../../verification/float-0.1.0.txt) · MIT 许可证
