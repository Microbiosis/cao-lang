# ARM64 / RISC-V64 原生数值包

两个目标提供同一标准包 `cao-number 1.0.0`，分别位于 [linux-arm64](linux-arm64/) 与 [linux-riscv64](linux-riscv64/)。包清单固定 `obj-number` 草语言对象发射源码；将匹配目标的包加入原生 SDK 的注册表即可由锁定工作区自动发现、编译和链接。可读指令参考为 [number-integer.S](number-integer.S)。

## 导出

这些符号复用已有 number 服务的数值语义，使用目标原生寄存器接口。参数低 16 位分别放入寄存器 0、1（AArch64 w0/w1，RV64 a0/a1）；结果的低 16 位放在寄存器 0，状态在寄存器 1。成功状态 0，溢出或无符号下溢状态 6，失败保留左操作数。i16 使用二补码；单目方法忽略第二个参数。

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

此包通过固定 trio ABI 的标准库角色进入原生链接器；新增七个名称由跨对象符号解析器绑定。此阶段是原生静态符号接口，普通 Cao `曹操` 的任意方法分派仍以各目标已有实现为准。

[验收回执](../../../verification/armrv-trio/integer-library-acceptance.json)：Linux x86-64 上两代编译器交叉编译对象发射器；ARM64/RISC-V64 在匹配 QEMU 下执行发射器、原生 CBL3 加锁链接及生成的应用。各 381 次应用对照（3048 次算术对照），三项拒绝、provider 更新和旧锁复建通过。两个目标原生管理工作区也通过包发现、编译、锁定构建、第三方升级和旧锁复建：各 145 次应用对照（1160 次算术对照），错误输入与覆盖拒绝。复现（快速直接路径）：[verify-integer-library.py](../../../verification/armrv-trio/verify-integer-library.py) `--cross-rebuild --direct-only --target arm64`（或 `riscv64`）；管理工作区验收去掉 `--direct-only`。
