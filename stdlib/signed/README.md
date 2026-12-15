# 有符号整数扩展库 cao-signed 0.1.0

多行纯草语言实现的 16 位有符号整数运算。采用二进制补码，数值范围 −32768 至 32767。结果超出范围会报错，不会回绕。

| 命令 | 运算 |
| --- | --- |
| sadd | A + B |
| ssub | A − B |
| smul | A × B |
| sneg | −A |
| sabs | \|A\| |
| sdivmod | 同时返回商和余数：商向零截断，非零余数与被除数同号 |
| scmp | 有符号比较，A < B 返回 −1、A = B 返回 0、A > B 返回 1 |

例如 −7 ÷ 3 得商 −2、余数 −1；−32768 ÷ −1 溢出。−32768 的绝对值和取反也会溢出，因为 +32768 不在 i16 内。

## 运行

从仓库根目录执行演示，直接输出 -21（由 −7 × 3 算出）：

    ./stdlib/signed/bin/linux-x64/demo

ARM64 和 RISC-V 64 使用对应目录。Windows x64：

    .\stdlib\signed\bin\win64\demo.exe

通过标准输入测试原始字节接口：

    ./stdlib/signed/bin/linux-x64/smul < stdlib/signed/testdata/mul.in.bin > out.bin

Windows PowerShell 下用 cmd 保留原始字节：

    cmd /c ".\stdlib\signed\bin\win64\smul.exe < .\stdlib\signed\testdata\mul.in.bin > out.bin"

预期字节见 testdata/mul.out.bin。无需 Python、Shell 脚本或外部链接器。源码调用与重建：

    ./linux-x64/cao stdlib/signed/tools/sdivmod.cao sdivmod
    ./linux-x64/caolib verify stdlib/signed
    ./linux-x64/caolib build stdlib/signed stdlib/signed stdlib/signed/examples/demo.lock signed-demo.cao
    ./linux-x64/cao signed-demo.cao signed-demo

## 原始字节和草语言片段接口

标准输入先给一个小端 i16（sneg、sabs）或两个小端 i16，再给终止字节 A5（十六进制）。终止之后的字节不读取。输出为小端 i16 结果和一字节状态；sdivmod 输出两个小端 i16（商、余数）和状态。错误时所有结果字节均为 00。

状态 0 成功、1 溢出、2 除零、3 输入未读到正确终止字节（仅命令行工具）。补码可表示的每个两字节组合都是合法输入。

片段从纸带指针 0 进入并回到 0。格 0～1 为 A 和结果（除法时为商），格 2～3 为 B；sdivmod 把它改为余数，其余操作保留这两格。格 4 为输出状态，片段会重置旧状态。格 5～311 为临时区，调用前须置零，返回后全零；其他格不变。

[验证记录](../../verification/signed-0.1.0.txt)
