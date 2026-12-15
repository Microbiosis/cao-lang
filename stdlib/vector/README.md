# 向量计算库 cao-vector 0.1.0

纯草语言整数向量运算。输入元素为 u8（0～255），两个向量必须等长；加减和点积支持 1～8 个分量，叉积只支持三维。暂不接受负数或浮点输入。

| 命令 | 运算 | 结果元素 |
|---|---|---|
| vadd | 对应分量相加 | u16 |
| vsub | A − B | i16 |
| vdot | A 与 B 的点积 | 一个 u16；超过 65535 则报错 |
| cross3 | A × B（右手系） | 三个 i32，不截断 |

A = (1, 2, 3)，B = (4, 5, 6)：加法得 (5, 7, 9)，减法得 (−3, −3, −3)，点积得 32，叉积得 (−3, 6, −3)。

## 运行与重建

仓库根目录运行点积演示：

    ./stdlib/vector/bin/linux-x64/demo

Windows 用 .\stdlib\vector\bin\win64\demo.exe；Linux ARM64 和 RISC-V 64 使用对应目录。演示直接输出 32。要试跑标准输入工具：

    ./stdlib/vector/bin/linux-x64/vdot < stdlib/vector/testdata/demo.in.bin > out.bin

Windows PowerShell：

    cmd /c ".\stdlib\vector\bin\win64\vdot.exe < .\stdlib\vector\testdata\demo.in.bin > out.bin"

out.bin 应与 testdata/dot.out.bin 一致。运行不依赖 Python 或脚本。原生重建：

    ./linux-x64/cao stdlib/vector/tools/cross3.cao cross3
    ./linux-x64/caolib verify stdlib/vector
    ./linux-x64/caolib build stdlib/vector stdlib/vector stdlib/vector/examples/demo.lock vector-demo.cao
    ./linux-x64/cao vector-demo.cao vector-demo

## 二进制和组合接口

输入为 [A长度, B长度]、A 和 B 的 u8 元素，最后为 A5（十六进制，之后的数据忽略）。成功输出 [00, 元素数] 和小端结果（带符号数为二进制补码）。失败仅输出状态字节：1 头部提前结束或长度非法（叉积必须正好 3）；2 两个合法长度不等；3 元素提前结束或终止字节错误；4 点积超过 65535。

fragments/ 中的片段从指针 0 进入并回到 0；格 0、1 传递长度，格 2、3 保留，格 4 返回状态（入口为 0，非零时原样传递）。向量区从格 2080 开始，记录步长 8，数据在记录起点 +2、+3（低、高字节）。记录 0～7 和 8～15 分别存 A、B，输入的高字节为 0；输入不改。记录 16 起存结果，入口为 0；叉积每个 i32 以小端连续写两条记录。格 2073、记录的其他格和格 5～306、370～389 为入口和出口均为 0 的临时区。其余格保持不变。

向量库和矩阵库的数据区不重叠，可依次调用。调用时要设置各自的维度和状态，共用临时区不存持久数据。

[运行验证](../../verification/vector-0.1.0.txt)
