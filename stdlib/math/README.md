# cao-math 0.1.0：草语言数字数学特性库

这是用 Cao 16 写的无符号 16 位整数库，不依赖宿主数学函数。7 个可拼装片段、8 个独立命令。编译和运行均不需要 Python、Zig、Node 或脚本。已有 Cao 16 和 caolib 0.5.0 可直接使用，不需修改编译器。

## 直接运行

从 GitHub 下载源码时，先把 [四平台可执行文件压缩包](cao-math-bin-0.1.0.zip) 解压到 `stdlib/math/`，生成 `stdlib/math/bin/`。如果已下载完整交付 ZIP，`bin/` 已存在，不必再解压。以下命令从项目根目录运行。Linux x86-64：

```sh
./stdlib/math/bin/linux-x64/demo < stdlib/math/testdata/pair-1000-30.bin  # 43
./stdlib/math/bin/linux-x64/dec16 < stdlib/math/testdata/u16-65535.bin    # 65535
```

ARM64 和 RISC-V Linux 换用对应平台目录。Windows PowerShell：

```powershell
cmd /c ".\stdlib\math\bin\win64\demo.exe < .\stdlib\math\testdata\pair-1000-30.bin"
cmd /c ".\stdlib\math\bin\win64\dec16.exe < .\stdlib\math\testdata\u16-65535.bin"
```

这里让系统按原始字节重定向输入；不要用 PowerShell 文本管道传二进制。普通工具先读 A，再读 B，每个数是两个小端字节（低字节在前）。`isqrt16`、`dec16` 只读 A。EOF 缺的字节按 0 补，额外字节忽略。

| 名称 | 语义（0 ≤ A,B ≤ 65535） | 工具输出 |
|---|---|---|
| `add16` | `(A+B) mod 65536`，并给出溢出标志 | 结果两字节 + 1 字节进位 |
| `sub16` | `(A−B) mod 65536`，并给出借位标志 | 结果两字节 + 1 字节借位 |
| `mul16` | `(A×B) mod 65536`，只取低 16 位 | 结果两字节 |
| `divmod16` | 整数商及余数；除零返回商 0、余数 A、状态 1 | 商两字节 + 余数两字节 + 1 字节状态 |
| `cmp16` | 比较 A、B，相等 0／小于 1／大于 2 | 比较结果 1 字节 |
| `gcd16` | 欧几里得最大公约数；gcd(0,0)=0 | 结果两字节 |
| `isqrt16` | 向下取整的整数平方根，返回 0～255 | 结果两字节 |
| `dec16` | 转成十进制，无前导零 | ASCII 文字后接 LF |

正常除法的状态字节为 0。所有二字节结果都为小端。`dec16` 只提供独立命令，不是可拼装的片段。此版不支持有符号数、浮点或任意精度，乘法不提供高位或溢出标志。

## 放入自己的草程序

以入口指针为第 0 格。第 0～1 格放 A，第 2～3 格放 B；工作区第 5～301 格进入前清零。返回时指针始终回到第 0 格，并清空第 5～301 格，负地址和第 302 格及以上不动。所有片段会覆盖输入；若要保留请先复制。此 ABI 不等同于旧八码特性库。

- `divmod16` 在第 0～1 格返回商，第 2～3 格返回余数，第 4 格返回状态。
- `add16`、`sub16` 在第 0～1 格返回结果，第 4 格返回进位／借位。
- `cmp16` 返回码放第 0 格，第 1 格为 0。
- 其他片段将两字节结果置于第 0～1 格，第 4 格为 0。
- 除 `divmod16` 外，第 2～3 格归零。除 `divmod16`、`add16`、`sub16` 外，第 4 格归零。

用库管理器直接拼装自带的示例（`1000 / 30` 得商 `33`、余数 `10`，接 `add16` 得 `43`）：

```sh
./linux-x64/caolib list stdlib/math
./linux-x64/caolib verify stdlib/math
./linux-x64/caolib build stdlib/math . stdlib/math/examples/demo.lock math-demo.cao
./linux-x64/cao math-demo.cao math-demo
./math-demo < stdlib/math/testdata/pair-1000-30.bin
```

自行编单个工具：`./linux-x64/cao stdlib/math/tools/dec16.cao dec16`。Windows 将编译器和管理器换成 `win64` 目录的同名 `.exe`，输出命名用 `.exe`。样例输出只显示第 0 格，仅用于上述输入。

## 实现

每个数在运算时拆为二进制位。加减用逐位进位，乘法用移位加法，除法用 17 位余数的恢复除法，最大公约数迭代取余，整数平方根利用奇数和。十进制命令从右往左取除以 10 的余数。计算、进位和 I/O 都在可直接编译的 `.cao` 中；`caolib` 只负责离线包校验与拼装。

许可证为 MIT。平台和测试范围见 [验收记录](../../verification/math-0.1.0.txt)。
