# 矩阵乘法库 cao-matrix 0.1.0

纯草语言实现 C = A × B，不是逐元素相乘。A 为 m×k，B 为 k×n；各维度为 1～8，输入元素是 u8，输出是 u16。任一结果大于 65535，整次运算失败，不返回截断值或部分结果。暂不支持带符号或浮点矩阵。

    [1 2 3] × [ 7  8] = [ 58  64]
    [4 5 6]   [ 9 10]   [139 154]
              [11 12]

## 运行与重建

仓库根目录运行演示，逐行输出 58、64、139、154：

    ./stdlib/matrix/bin/linux-x64/demo

Linux ARM64、RISC-V 64 使用对应目录。Windows x64：

    .\stdlib\matrix\bin\win64\demo.exe

也可运行读取原始二进制输入的工具：

    ./stdlib/matrix/bin/linux-x64/matmul-u8 < stdlib/matrix/testdata/demo.in.bin > out.bin

Windows PowerShell 用 cmd 保留原始字节：

    cmd /c ".\stdlib\matrix\bin\win64\matmul-u8.exe < .\stdlib\matrix\testdata\demo.in.bin > out.bin"

预期输出参见 testdata/demo.out.bin。运行不依赖 Python、脚本或外部链接器。原生重建：

    ./linux-x64/cao stdlib/matrix/tools/matmul-u8.cao matmul-u8
    ./linux-x64/caolib verify stdlib/matrix
    ./linux-x64/caolib build stdlib/matrix stdlib/matrix stdlib/matrix/examples/demo.lock matrix-demo.cao
    ./linux-x64/cao matrix-demo.cao matrix-demo

## 二进制和组合接口

输入为 [A行, A列, B行, B列]、按行排列的 A 和 B 的 u8 数据，末尾为 A5（十六进制，之后的数据忽略）。成功输出 [00, C行, C列] 和行优先的小端 u16 元素。失败只输出状态字节：1 维度超出 1～8 或头部提前结束；2 A 列数不等于 B 行数；3 元素提前结束或终止字节错误；4 结果溢出。

fragments/matmul-u8.cao 从指针 0 进入并回到 0；格 0～3 传递维度并保持，格 4 返回状态（入口为 0，非零时保留原状态、跳过运算）。矩阵纸带从格 480 开始，步长 8，每条记录的 +2、+3 为低、高字节。A、B、C 分别从记录 0、64、128 开始，各自按实际列数排布。A/B 的高字节为 0，输入不变，C 入口为 0。格 473、记录的其他格和格 5～306、370～386 为入口及出口均为 0 的临时区；其余纸带格保持不变。

examples/demo-input.cao 和 examples/demo-output.cao 提供组合示例。examples/wire.lock 可重建等价于命令行工具的源码。

[运行验证](../../verification/matrix-0.1.0.txt)
