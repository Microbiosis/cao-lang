# Windows x64 原生整数标准库

`cao-number 1.6.0` 提供与 [ARM64/RISC-V64 数值包](../../armrv/README.md)、[Linux x86-64](../../linux-x64/number/) 一致的三十个 `cao_number_*` 导出和 u16/i16 运算契约：加减乘、取负、绝对值、比较、除余、最大公约数、整数平方根、按位与/或/异或、取反、移位、置位计数及前导零/末尾零计数、循环移位、有符号及无符号最小值/最大值。

位运算采用固定 16 位语义：`unot` 按位取反，`ushiftl` 逻辑左移并保留低 16 位，`ushiftr` 逻辑右移，`sshiftr` 二补码算术右移，`upopcount` 返回置位数（0–16）。移位数按无符号 16 位解释，仅 0–15 合法；超过范围返回状态 6，保留左操作数。单目方法忽略第二操作数。

`uclz` 与 `uctz` 分别返回 16 位值的前导零和末尾零个数（0–16）；零输入返回 16，状态为 0，忽略第二操作数。

`urotl`、`urotr` 分别循环左移、循环右移；按低 16 位输入操作，移位数取模 16（含 0），最高与最低位循环回绕，状态为 0。

`umin`、`umax` 按 u16 次序选择最小或最大输入；`smin`、`smax` 按 i16 二补码有符号次序选择。结果为所选输入的低 16 位，成功状态为 0。

Win64 调用约定：ECX、EDX 的低 16 位为输入；RAX 返回三个无符号 16 位字段（位 0–15 为结果，16–31 为状态，32–47 为余数），高 16 位为零。非除余方法的余数为零。此返回布局适配 Win64 单整数寄存器返回规则；ARM64/RISC-V64 用三个寄存器表达相同数值契约。成功状态 0；算术溢出、无符号下溢、除零返回 6 并保留左操作数。带符号除法向零截断，余数与被除数同号或为零。

在原生注册表注册该包即可使用 `file object-source` 自动编译、锁定及链接。与应用、独立库对象组合，无需增加编译器指令。普通 Cao 方法分派仍按现有目标 ABI。

开发参考：[number-integer.reference.S](number-integer.reference.S)。复现（GNU as 仅用于独立生成参考对象）：

```sh
python3 -B verification/fixtures/win64-coff-provider/build-integer-reference.py
python3 -B verification/fixtures/win64-coff-provider/verify-integer.py --receipt receipt.json
```

[验收回执](../../../../verification/windows-x64-integer-minmax-abi-acceptance.json) 记录双代草语言对象发射、共享边界算例、管理构建、依赖升级与旧锁复建。用提交 `b3ac6d6` 的 1.5.0 包及旧 `integer-test.obj` 分别作为 `--previous-package`、`--previous-app` 参数可复现整数包升级。Linux Win64 ABI 验收，不等同 Windows OS 实机。
