# Linux x86-64 原生整数标准库

`cao-number 1.5.0` 提供与 [ARM64/RISC-V64](../../armrv/README.md) 和 [Windows x64](../../win64/number/) 相同的二十六个原生 `cao_number_*` 导出及 u16/i16 数值契约。

System V AMD64 ABI：输入为 EDI、ESI 的低 16 位；RAX 返回三个 16 位字段，位 0–15 为结果、16–31 为状态、32–47 为余数，高 16 位为零。成功状态 0，溢出、下溢或除零状态 6，失败保留左操作数、余数置零。带符号值用二补码，除法向零截断，余数与被除数同号或为零；比较返回 −1、0、+1 的 i16 编码。非除余方法余数为零。

| 导出后缀 | 功能 |
|---|---|
| uadd, usub, umul | u16 加减乘 |
| sadd, ssub, smul | i16 加减乘 |
| sneg, sabs | i16 取负、绝对值 |
| ucmp, scmp | u16/i16 比较 |
| udivmod, sdivmod | u16/i16 除余 |
| ugcd, uisqrt | 最大公约数、整数平方根 |
| uand, uor, uxor | u16 按位与、或、异或（状态 0） |
| unot, upopcount | 按位取反、置位计数 |
| uclz, uctz | 前导零、末尾零计数 |
| urotl, urotr | 16 位循环左移、循环右移 |
| ushiftl, ushiftr, sshiftr | 逻辑左移、逻辑右移、算术右移 |

位运算采用固定 16 位语义：`unot` 按位取反，`ushiftl` 逻辑左移并保留低 16 位，`ushiftr` 逻辑右移，`sshiftr` 二补码算术右移，`upopcount` 返回置位数（0–16）。移位数按无符号 16 位解释，仅 0–15 合法；超过范围返回状态 6，保留左操作数。单目方法忽略第二操作数。

`uclz` 与 `uctz` 分别返回 16 位值的前导零和末尾零个数（0–16）；零输入返回 16，状态为 0，忽略第二操作数。

`urotl`、`urotr` 分别循环左移、循环右移；按低 16 位输入操作，移位数取模 16（含 0），最高与最低位循环回绕，状态为 0。

包声明固定草语言对象发射源码 `obj-number`；把匹配目标的包加入原生注册表后，锁定工作区自动生成并链接该对象。符号接口复用现有 number 数值语义，不新增编译器指令或重复服务号；普通 Cao 字对调用仍使用既有 ABI。

可读开发参考：[number-integer.reference.S](number-integer.reference.S)。生成独立 ELF 参考及复现验收：

```sh
as --64 -o number.o stdlib/native/linux-x64/number/number-integer.reference.S
python3 verification/armrv-pair/emit.py --dense number.o stdlib/native/linux-x64/number/fragments/obj-number.cao
python3 -B verification/linux-x64-integer/verify.py SDK_G1 SDK_G2 --receipt receipt.json
```

[验收回执](../../../../verification/linux-x64-integer/rotate-acceptance.json) 记录跨平台共享 191 组输入、26 项运算（按 16 KiB 链接预算分成两批）、原生管理工作区、数值包 1.4→1.5 与旧锁复建。旧版包和旧版测试提供者取自提交 `2a2654d`，用 `--previous-package` 和 `--previous-provider` 参数复现实际版本升级。
