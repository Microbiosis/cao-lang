# 草语言标准库

标准库采用统一的 [原生 ABI](native/PROVIDER.md) 与 [0.4.0 数据契约](native/SPEC.md)，方法目录以 [catalog.tsv](native/catalog.tsv) 为准。独立提供者可以扩展库调用，不必新增编译器专用指令。

- 数值：整数、负数、任意精度、Cao-F16、向量与矩阵；Cao-F16 不是 IEEE 754。
- 结构与控制：变量、运行时类型、函数、字节、静态检查、协程、异步、并行。
- [张量与几何](native/SPATIAL.md)：沿用统一的数值格式和 ABI。

四个目标支持同一组独立原生数值包：`cao-number 1.6.0`（三十项 16 位整数运算，含按位逻辑、移位、位计数、循环移位与最小值/最大值）与 `cao-linalg 1.13.0`（十三项带类型向量/矩阵方法，支持 u8/u16/i16 向量组合，含 u8/u16/i16 矩阵加减乘法、逐元素乘法、转置、1–8 阶精确行列式、迹、Frobenius 内积与矩阵乘向量）。数值契约统一，通过独立锁定对象与目标原生静态 ABI 调用。

| 平台 | 整数 | 线性代数 |
|---|---|---|
| Linux x86-64 | [cao-number](native/linux-x64/number/) | [cao-linalg](native/linux-x64/linalg/) |
| Linux ARM64 / RISC-V64 | [cao-number](native/armrv/README.md) | [cao-linalg](native/armrv/README.md#向量与矩阵) |
| Windows x64 | [cao-number](native/win64/number/) | [cao-linalg](native/win64/linalg/) |

各平台支持的 ABI、方法及验收环境见 [当前状态](../docs/STATUS.md)，不将同一方法目录等同于所有平台均已实跑。

[库调用](link/README.md) · [库管理和一键构建](manager/README.md) · [包格式](FORMAT.md) · [当前平台与限制](../docs/STATUS.md)。
