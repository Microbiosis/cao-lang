# Linux x86-64 原生线性代数标准库

`cao-linalg 1.0.0` 与 [ARM64/RISC-V64](../../armrv/README.md#向量与矩阵)、[Windows x64](../../win64/linalg/) 共用五项方法：叉积、矩阵乘法、向量加法、点积和减法。沿用 [数值标签与状态码](../../SPEC.md)。

System V AMD64 ABI：`cao_number_linalg(method, input, length, output, capacity)` 参数依次使用 EDI、RSI、EDX、RCX、R8D；RAX 低 32 位为状态，高 32 位为结果长度。失败时长度为零且输出缓冲区不变。输入输出采用小端带标签记录；向量和矩阵各维度为 1–8。

将此包加入原生 SDK 注册表，通过锁定工作区发现并编译 `obj-linalg` 草语言对象发射源码，和独立应用、第三方原生符号一起链接。无需增加编译器指令。

可读开发参考：[共享线性代数实现](../../armrv/number-linalg.reference.c)。按以下命令生成参考 ELF 对象（GCC 版本差异可能影响参考字节，不改变接口），再运行两个原生编译器代的管理工作区验收：

```sh
gcc -Os -ffreestanding -fno-builtin -fno-stack-protector \
  -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-jump-tables \
  -fno-pic -mno-red-zone -c stdlib/native/armrv/number-linalg.reference.c -o linalg.o
python3 verification/armrv-pair/emit.py linalg.o stdlib/native/linux-x64/linalg/fragments/obj-linalg.cao
python3 -B verification/linux-x64-linalg/verify.py SDK_G1 SDK_G2 --receipt receipt.json
```

[验收回执](../../../../verification/linux-x64-linalg/acceptance.json) 对两代发射、同一跨平台 106 项运算、依赖升级、旧锁复建及错误输入进行原生实跑验证。
