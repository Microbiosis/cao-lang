# Windows x64 原生线性代数标准库

`cao-linalg 1.13.0` 与 [Linux x86-64](../../linux-x64/linalg/) 和 [ARM64/RISC-V64 版本](../../armrv/README.md) 使用相同十三项数值方法（叉积、矩阵乘法、向量加减、点积、矩阵转置、行列式、矩阵逐元素加减乘、矩阵迹、矩阵内积及矩阵乘向量）、带类型数据格式、状态码和边界，均由 `cao_number_linalg` 符号调用。

Win64 ABI 参数依次为方法号、输入地址、输入长度、输出地址、输出容量。前四项通过 ECX、RDX、R8D、R9 传递，第五项为栈参数；RAX 低 32 位为状态，高 32 位为输出长度。输入/输出的标签见 [标准契约](../../SPEC.md)。出错保留输出缓冲区，返回长度 0。

有符号 i16 向量使用标签 13，沿用方法 4、34、35、36；加减及叉积返回 i32 向量，点积返回检查溢出的 i16 标量。方法 10 支持标签 18 的 i16 矩阵乘法，返回同标签矩阵，精确累加后检查每个元素的 i16 范围；u16 矩阵可继续进行乘法（结果仍为 u16，精确累加后检查溢出），原 u8 矩阵和向量契约不变，混合输入标签拒绝。

将此包加入 Windows 原生管理工作区可通过 `file object-source` 发现、编译草语言 COFF 发射源码并生成锁定链接产物。与独立应用和第三方对象组合时使用普通原生符号，保持方法号和数值契约跨平台一致。

开发参考：[共享线性代数实现](../../armrv/number-linalg.reference.c)。重新生成与验收：

```sh
python3 -B verification/fixtures/win64-coff-provider/build-linalg-reference.py clang
python3 -B verification/fixtures/win64-coff-provider/verify-linalg.py --suite legacy --receipt legacy.json --previous-package OLD_1_7_0_PACKAGE
python3 -B verification/fixtures/win64-coff-provider/verify-linalg.py --suite elementwise --receipt elementwise.json
python3 -B verification/fixtures/win64-coff-provider/verify-linalg.py --suite hadamard --receipt hadamard.json
python3 -B verification/fixtures/win64-coff-provider/verify-linalg.py --suite trace --receipt trace.json
python3 -B verification/fixtures/win64-coff-provider/verify-linalg.py --suite matinner --receipt matinner.json
python3 -B verification/fixtures/win64-coff-provider/verify-linalg.py --suite matvec --receipt matvec.json
```

验收回执：[Win64 ABI](../../../../verification/matrix-vector-exhaustive/managed-regression.json)。Linux x86-64 Win64 ABI 历史版本 1.10.0 的直接及管理构建、第三方更新和原锁复建；[既有完整 SDK 双代回执](../../../../verification/windows-x64-linalg-signed-sdk-acceptance.json) 记录上一版本的工具链验收；实际 Windows OS 仍需实机验收。

方法 37 接受 u8/u16/i16 矩阵并返回同类型转置；方法 38 接受 1–8 阶同类方阵并返回精确 i64 行列式（标签 0A），最终值超出 i64 返回 6。

方法 42/43 为矩阵逐元素加减，输入同标签同形状。u8 加法结果为 u16，减法结果为 i16；u16/i16 输入保持原类型，所有溢出或下溢均返回 6 且保留输出。

方法 44 为 Hadamard 逐元素乘法：同标签、同形状矩阵对应元素相乘，u8 提升为 u16，u16/i16 保持类型，任一乘积溢出返回 6 且输出不变。

方法 45（trace）接收 1–8 阶 u8/u16/i16 方阵，精确求主对角线之和，返回标签 0A 的 i64 标量。非方阵、非法标签、长度、容量错误仍遵守统一状态和原子输出契约。

方法 46（matinner）精确计算同类型、同形状的 1–8 × 1–8 矩阵 Frobenius 内积，返回 i64（标签 0A）。可将相同矩阵作为两个输入计算平方范数；可与前一运算得到的 u16 或 i16 矩阵直接组合。

1.9.0 同时支持 12 标签 u16 向量的叉积、加法、点积、减法。加减精确提升至 i32；叉积检查 i32 范围，点积检查 u16 范围。可直接将 u8 向量加法返回的 u16 结果用于这四种方法，不需重新编码。

方法 47（matvec）接收同元素类型的 m×k 矩阵及长度 k 向量，生成长度 m 的 u16/u16/i16 向量。精确 i64 行累加后检查结果范围，失败保留原输出；可直接组合既有矩阵及向量加法结果。

1.11.0 优化矩阵乘法和矩阵乘向量的内部归约：较大形状共享解码后的右矩阵列与左矩阵行，小形状不预解码。保持原有带类型记录、精确 i64 累加、溢出检查和原子输出。见[独立形状检验与性能对照](../../../../verification/linalg-row-staging/README.md)。

1.12.0 将方法 46（Frobenius 矩阵内积）改为连续、按输入类型一次分派的精确 i64 归约，去除逐元素重复解码判断和无效矩阵结果准备；ABI、状态优先级、输出原子性及其余方法不变。见[独立测试与性能对照](../../../../verification/linalg-flat-inner/README.md)。

1.13.0 将方法 38 扩展到 1–8 阶，4–8 阶通过按子集基数滚动的 160 位精确运算避免中间溢出，最终 i64 超界返回 6；既有 1–3 阶路径及 ABI 保持不变。
