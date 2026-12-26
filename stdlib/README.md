# 草语言标准库

标准库采用统一的 [原生 ABI](native/PROVIDER.md) 与 [0.4.0 数据契约](native/SPEC.md)，方法目录以 [catalog.tsv](native/catalog.tsv) 为准。独立提供者可以扩展库调用，不必新增编译器专用指令。

- 数值：整数、负数、任意精度、Cao-F16、向量与矩阵；Cao-F16 不是 IEEE 754。
- 结构与控制：变量、运行时类型、函数、字节、静态检查、协程、异步、并行。
- [张量与几何](native/SPATIAL.md)：沿用统一的数值格式和 ABI。

ARM64/RISC-V64 的 [原生数值包](native/armrv/README.md) 提供统一的十四项 16 位整数运算，以及五项带类型向量/矩阵方法，通过独立锁定对象和目标静态 ABI 调用。

各平台支持的 ABI、方法及验收环境见 [当前状态](../docs/STATUS.md)，不将同一方法目录等同于所有平台均已实跑。

[库调用](link/README.md) · [库管理和一键构建](manager/README.md) · [包格式](FORMAT.md) · [当前平台与限制](../docs/STATUS.md)。

Windows x64 的 [原生整数包](native/win64/number/README.md) 与 [原生线性代数包](native/win64/linalg/README.md) 分别复用十四项整数、五项向量/矩阵方法及同一数值契约。
