# 草语言标准库

标准库采用统一的 [原生 ABI](native/PROVIDER.md) 与 [0.4.0 数据契约](native/SPEC.md)，方法目录以 [catalog.tsv](native/catalog.tsv) 为准。独立提供者可以扩展库调用，不必新增编译器专用指令。

- 数值：整数、负数、任意精度、Cao-F16、向量与矩阵；Cao-F16 不是 IEEE 754。
- 结构与控制：变量、运行时类型、函数、字节、静态检查、协程、异步、并行。
- [张量与几何](native/SPATIAL.md)：沿用统一的数值格式和 ABI。

Linux x86-64 的原生运行时具有广泛的标准库方法验收；其他平台只声明实际验收过的 ABI 与方法。Windows 已实跑标准库与第三方带库构建；ARM/RV 具有 QEMU 验证的原生静态绑定，并可把独立代码与纯数据包自动组成锁定对象组合。

[库调用](link/README.md) · [库管理和一键构建](manager/README.md) · [包格式](FORMAT.md) · [当前平台与限制](../docs/STATUS.md)。
