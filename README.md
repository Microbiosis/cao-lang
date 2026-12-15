# 草语言（Cao 16）

[纯草语言数值并集与全集](stdlib/value/README.md)：直接编译运行的统一二进制数值库。

[统一数值接口 caonum](stdlib/number/README.md)：类型标记、JSON 结果和统一错误码。

[caolib 0.9.0：多包管理、集合运算与整库去重](stdlib/manager/README.md)

[数学与计算套件](stdlib/compute/README.md) · [依赖梳理](stdlib/compute/DEPENDENCIES.md)

草语言是一个娱乐性编程语言项目，包含能自举、能直接生成机器码的编译器、虚拟机和离线标准库。**新版 `cao` 直接编译 16 字符 `.cao`：36 条指令，不再需要先转换方言。** 原四字符源码和旧 `.caox` 输入仍然有效。

## 快速运行

Linux x86-64：

```sh
./linux-x64/cao examples/sixteen.cao ./sixteen
./sixteen
```

Windows x86-64（PowerShell）：

```powershell
.\win64\cao.exe .\examples\sixteen.cao .\sixteen.exe
.\sixteen.exe
```

样例输出 `20`。旧样例 `examples/one.cao` 仍输出 `1`。ARM64 和 RISC-V Linux 分别用 `linux-arm64` 和 `linux-riscv64`。输出文件必须是新文件；若 Linux 解压后丢了执行位，给对应程序执行 `chmod +x`。

## 语言与编译器

指令仍只用 `草·？艹曹操屮槽䒑糙嘈襙曺漕艚螬`，UTF-8、两字一条。完整指令之间可用 ASCII 空格、Tab 和换行（LF、CRLF），指令中间不能断开；仍不接受 BOM。见[可直接编译的多行示例](examples/multiline/count.cao)。已定义的指令与格子副作用见 [Cao 16](docs/CAO16.md)。

`cao [目标] 源文件 新输出文件`：支持 `linux-x64`、`linux-arm64`、`linux-riscv64` 和 `win64`，不指定目标时默认本机。编译单个程序不需要脚本、Zig、C 工具链或外部链接器。生成的 RISC-V 可执行文件面向 RV64IM Linux 用户态。

[source/compiler.cao](source/compiler.cao) 是当前带换行和缩进的纯草语言编译器主源码。可以从不含排版的 [source/bootstrap-four.cao](source/bootstrap-four.cao) 先生成能读多行源码的种子，再自举主源码。详见 [源码与自举](source/README.md)。编译过程没有中间文件，也无需借助 `caolib`。历史上的 TypeScript 微内核与当前单体编译器并非同一版本。

## 标准库和验证

[stdlib/](stdlib/) 含 7 个可组合模块和离线库管理器。 独立的 [数字数学库 cao-math](stdlib/math/README.md) 提供 16 位整数运算、可组合片段和四平台原生命令。管理器还支持[可逆源码缩减](stdlib/COMPACT.md)。还可以编译 [草语言虚拟机](examples/cao-vm.cao)，输入 `examples/countdown.cvm`，得到 `321`。

## 新增草语言库

- [变量库](stdlib/vars/README.md)：16 个运行时槽，支持赋值、取值、存在检查、清除和复制。
- [函数库](stdlib/fn/README.md)：参数和返回值约定，由运行时编号分派到六个函数。
- [类型库](stdlib/types/README.md)：检查与严格转换 bool、u8、u16、i16 的运行时标签。
- [任意精度整数库](stdlib/big/README.md)：支持任意位数的精确十进制整数运算，不使用浮点。
- [浮点库](stdlib/float/README.md)：Cao-F16 加减乘除、比较、舍入及范围状态，不是 IEEE 半精度。
- [有符号整数扩展库](stdlib/signed/README.md)：i16 加减乘、商与余数、取负、绝对值和有符号比较。
- [实数运算扩展库](stdlib/real/README.md)：Cao-F16 平方根、四种整数舍入、取符号和常量。
- [矩阵乘法库](stdlib/matrix/README.md)：各维度 1～8 的长方形 u8 矩阵，u16 溢出报错。
- [向量计算库](stdlib/vector/README.md)：向量加减、点积、三维叉积。
- [三库一起工作的示例](examples/libraries/README.md)：从变量取值、做类型检查、按编号调用函数、保存并输出结果。

这些库使用现有 Cao 16 指令实现；没有增加编译器内建的名字、函数或类型系统。

[多行源码与自举验收](verification/layout-integration.txt) · [历史源码迁移](verification/source-migration.txt) · [Cao 16 功能验证](verification/cao16-direct.txt) · [caolib 0.5.0 实跑](verification/compact.txt) · [历史四平台实跑（caolib 0.3.0）](https://github.com/Microbiosis/cao-lang/blob/c87a2037b51b409506a3c46df10c8edc31e7be0a/verification/runtime.md) · [历史三轮自举](verification/bootstrap-three-rounds.txt) · [项目演进](docs/HISTORY.md) · [MIT 许可证](LICENSE)
