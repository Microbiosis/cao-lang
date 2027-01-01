# ARM64 / RISC-V64 原生数值包

两个目标提供同一标准包 `cao-number 1.6.0`，分别位于 [linux-arm64](linux-arm64/) 与 [linux-riscv64](linux-riscv64/)。包清单固定 `obj-number` 草语言对象发射源码；将匹配目标的包加入原生 SDK 的注册表即可由锁定工作区自动发现、编译和链接。可读指令参考为 [number-integer.S](number-integer.S)。

## 导出

这些符号复用已有 number 服务的数值语义，使用目标原生寄存器接口。参数低 16 位分别放入寄存器 0、1（AArch64 w0/w1，RV64 a0/a1）；结果的低 16 位放在寄存器 0，状态在寄存器 1。成功状态 0，溢出或无符号下溢状态 6，失败保留左操作数。i16 使用二补码；单目方法忽略第二个参数。比较返回 -1/0/+1 的 i16 编码；除余返回商和状态，余数另存于寄存器 2（AArch64 w2，RV64 a2）。除数为零或 i16 最小值除以 −1 时置状态 6，保留左操作数、余数置零。带符号商向零截断，余数与被除数同号或为零。

| 原生导出 | 数值语义 |
|---|---|
| `cao_number_uadd` | u16 加法 |
| `cao_number_usub` | u16 减法 |
| `cao_number_umul` | u16 乘法 |
| `cao_number_sadd` | i16 加法 |
| `cao_number_ssub` | i16 减法 |
| `cao_number_smul` | i16 乘法 |
| `cao_number_sneg` | i16 取负 |
| `cao_number_sabs` | i16 绝对值 |
| `cao_number_ucmp`, `cao_number_scmp` | u16/i16 比较 |
| `cao_number_udivmod`, `cao_number_sdivmod` | u16/i16 除余 |
| `cao_number_ugcd` | u16 最大公约数（0,0 → 0） |
| `cao_number_uisqrt` | u16 整数平方根（向下取整） |
| `cao_number_uand`, `cao_number_uor`, `cao_number_uxor` | u16 按位与、或、异或（状态 0） |
| `cao_number_unot`, `cao_number_upopcount` | 按位取反、置位计数 |
| `cao_number_uclz`, `cao_number_uctz` | 前导零、末尾零计数 |
| `cao_number_urotl`, `cao_number_urotr` | 16 位循环左移、循环右移 |
| `cao_number_umin`, `cao_number_umax`, `cao_number_smin`, `cao_number_smax` | u16/i16 最小值与最大值 |
| `cao_number_ushiftl`, `cao_number_ushiftr`, `cao_number_sshiftr` | 逻辑左移、逻辑右移、算术右移 |

位运算采用固定 16 位语义：`unot` 按位取反，`ushiftl` 逻辑左移并保留低 16 位，`ushiftr` 逻辑右移，`sshiftr` 二补码算术右移，`upopcount` 返回置位数（0–16）。移位数按无符号 16 位解释，仅 0–15 合法；超过范围返回状态 6，保留左操作数。单目方法忽略第二操作数。

`uclz` 与 `uctz` 分别返回 16 位值的前导零和末尾零个数（0–16）；零输入返回 16，状态为 0，忽略第二操作数。

`urotl`、`urotr` 分别循环左移、循环右移；按低 16 位输入操作，移位数取模 16（含 0），最高与最低位循环回绕，状态为 0。

`umin`、`umax` 按 u16 次序选择最小或最大输入；`smin`、`smax` 按 i16 二补码有符号次序选择。结果为所选输入的低 16 位，成功状态为 0。

[Linux x86-64](../linux-x64/number/) 和 [Windows x64](../win64/number/) 同版本分别通过 System V AMD64 与 Win64 原生返回布局提供相同方法及数值契约。

此包通过固定 trio ABI 的标准库角色进入原生链接器；其余二十五个名称由跨对象符号解析器绑定。此阶段是原生静态符号接口，普通 Cao `曹操` 的任意方法分派仍以各目标已有实现为准。

[验收回执](../../../verification/armrv-trio/integer-minmax-acceptance.json)：两个目标的直接 CBL3 路径及原生管理工作区，验证全部三十一项方法、整数包 1.5→1.6、第三方包升级、旧锁复建与错误拒绝。复现：[verify-integer-library.py](../../../verification/armrv-trio/verify-integer-library.py) `QEMU_BIN_DIR --cross-rebuild --direct-only --target arm64`（或 `riscv64`）；管理工作区去掉 `--direct-only`。以提交 `b3ac6d6` 的目标旧数值包和旧 `*-app-integer-object.cao` 作为 `--previous-package`、`--previous-app-source`，可复现数值包 1.5→1.6 和旧锁复建。

## 向量与矩阵

[linux-arm64-linalg](linux-arm64-linalg/) 和 [linux-riscv64-linalg](linux-riscv64-linalg/) 提供 `cao-linalg 1.13.0`（[Linux x86-64 同版本](../linux-x64/linalg/)），与 `cao-number` 及第三方对象组合链接。使用 [既有数值标签和方法号](../SPEC.md)，通过单个原生符号 `cao_number_linalg` 执行：

| 方法号 | 运算 | 结果 |
|---|---|---|
| 4 | u8/u16/i16 三维叉积 | i32 向量 |
| 10 | u8/u16/i16 矩阵乘法 | u16/u16/i16 矩阵 |
| 34 | u8/u16/i16 向量加法 | u16/i32/i32 向量 |
| 35 | u8/u16/i16 向量点积 | u16/u16/i16 |
| 36 | u8/u16/i16 向量减法 | i16/i32/i32 向量 |
| 37 | u8/u16/i16 矩阵转置 | 同标签矩阵 |
| 38 | u8/u16/i16 1–8 阶方阵行列式 | i64 标量（0A） |
| 42 | u8/u16/i16 矩阵加法 | u16/u16/i16 矩阵 |
| 43 | u8/u16/i16 矩阵减法 | i16/u16/i16 矩阵 |
| 44 | u8/u16/i16 矩阵逐元素乘法 | u16/u16/i16 矩阵 |
| 45 | u8/u16/i16 方阵迹 | 精确 i64 标量 |
| 46 | u8/u16/i16 同形矩阵 Frobenius 内积 | 精确 i64 标量 |
| 47 | u8/u16/i16 矩阵乘向量 | u16/u16/i16 向量 |

原生寄存器遵循 AArch64 / RV64 调用约定：参数依次为 32 位方法号、输入地址、32 位长度、输出地址、32 位容量。返回寄存器低 32 位为状态，高 32 位为实际输出字节数；错误不修改输出，长度为零。输入、结果均为小端带标签记录；向量长度及矩阵行列均为 1–8。容量不足返回 8；点积结果超出对应标量范围或矩阵元素超出对应 u16/i16 返回 6。u8 矩阵乘积可直接作为下一次 u16 矩阵乘法的输入。此接口不增加编译器专用指令。

可读开发参考：[number-linalg.reference.c](number-linalg.reference.c)。[验收回执](../../../verification/matrix-vector-exhaustive/managed-regression.json) 记录原生管理工作区四对象构建、双代对象发射、库升级、旧锁复建及非法输入。

复现：用两代 x86-64 原生草语言编译器生成发射器；`--compact` 通过已有字节运算缩短对象发射源码，使其符合 SDK 的 64 KiB 输入限制；本版采用 `--packed`，在保留当前字节与输出后清零之间选择较短的整个发射程序，开发参考对象可用 Clang 19 的目标后端按下列参数独立生成（RV64 另加 `-march=rv64im -mabi=lp64 -mno-relax -fno-inline-functions`）：

```sh
clang --target=aarch64-linux-gnu -Oz -ffreestanding -fno-builtin \
  -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -fno-jump-tables -fno-pic -c stdlib/native/armrv/number-linalg.reference.c -o linalg.o
llvm-objcopy --strip-unneeded --remove-section=.comment --remove-section=.note.GNU-stack \
  --remove-section=.llvm_addrsig linalg.o linalg-stripped.o
python3 verification/armrv-pair/emit.py --packed linalg-stripped.o stdlib/native/armrv/linux-arm64-linalg/fragments/obj-linalg.cao
python3 verification/armrv-trio/verify-linalg-library.py QEMU_BIN_DIR \
  --target arm64 --compiler-pair G1_G2_DIR --reference-object linalg-stripped.o --receipt receipt.json --previous-package OLD_1_11_0_PACKAGE
```

`G1_G2_DIR` 中的 `g1`、`g2` 是相继重建且字节一致的 x86-64 编译器。RISC-V64 将目标三元组改为 `riscv64-linux-gnu`，剥离时另移除 `.riscv.attributes`，验证参数改为 `--target riscv64`。这些非装载元数据剥离是开发步骤；对象发射和正式构建使用草语言工具。

1.11.0 优化矩阵乘法和矩阵乘向量的内部归约：较大形状共享解码后的右矩阵列与左矩阵行，小形状不预解码。保持原有带类型记录、精确 i64 累加、溢出检查和原子输出。见[独立形状检验与性能对照](../../../verification/linalg-row-staging/README.md)。

1.12.0 将方法 46（Frobenius 矩阵内积）改为连续、按输入类型一次分派的精确 i64 归约，去除逐元素重复解码判断和无效矩阵结果准备；ABI、状态优先级、输出原子性及其余方法不变。见[独立测试与性能对照](../../../verification/linalg-flat-inner/README.md)。

1.13.0 将方法 38 扩展到 1–8 阶，4–8 阶通过按子集基数滚动的 160 位精确运算避免中间溢出，最终 i64 超界返回 6；既有 1–3 阶路径及 ABI 保持不变。
