# 草语言特性库与库管理器

[纯草语言数值并集与全集](value/README.md)：直接编译运行的统一二进制数值库。

[统一数值接口 caonum](number/README.md)：类型标记、JSON 结果和统一错误码。

[caolib 0.9.0：多包管理、集合运算与整库去重](manager/README.md)

[数学与计算套件](compute/README.md) · [依赖梳理](compute/DEPENDENCIES.md)

库由真正的四字符 `.cao` 源码组成；`caolib` 是独立的 Zig 原生程序，仓库同时提供原版草语言编译器 `cao`。运行不需要安装 Zig、C、Python、Node，不需要运行脚本或联网。

```text
库清单 + 项目配方
   │ caolib lock  锁定包版本、清单及每个模块的 SHA-256
   │ caolib build 校验并按顺序拼装
   ▼
单个 .cao 文件
   │ cao  双字符指令 → 循环配对与优化记录 → 原生机器码
   ▼
Linux ELF / Windows PE
```

## 从仓库根目录运行

Linux x86-64：

```sh
./linux-x64/caolib verify stdlib/library
./linux-x64/caolib build stdlib/library . stdlib/library/examples/demo.lock demo.cao
./linux-x64/cao demo.cao ./demo
./demo
```

Windows x86-64（PowerShell）：

```powershell
.\win64\caolib.exe verify .\stdlib\library
.\win64\caolib.exe build .\stdlib\library . .\stdlib\library\examples\demo.lock demo.cao
.\win64\cao.exe demo.cao demo.exe
.\demo.exe
```

这个例子用两个库片段，把 19 加 13 的结果转换为十六进制，输出 `20`。ARM64 或 RISC-V（RV64GC）Linux 使用同名平台目录。输出文件已存在时请换名。独立 ZIP 使用同样的命令，但把路径中的 `stdlib/`（或 `stdlib\\`）去掉。

## 源码排版

`caolib format input.cao output.cao` 保留指令顺序，输出带换行、循环缩进和行末换行的源码。输出是新文件，不覆盖输入。需要恢复紧凑形式时用 `caolib compact`；需要四字符规范形式时用 `caolib expand`。两者都会忽略合法排版，不改变程序行为。

## 其他独立包

[数学](math/README.md) · [变量](vars/README.md) · [函数](fn/README.md) · [运行时类型](types/README.md) · [任意精度](big/README.md) · [浮点](float/README.md)

可参考[集成示例](../examples/libraries/README.md)组合多个库。每个目录有自己的清单、锁和调用约定。

## 特性库

以下为原有的八码库 `cao-std`；16 位无符号运算见独立的 [数字数学库 cao-math](math/README.md)。

`library/tools/*.cao` 是可单独编译的命令，输入是**原始字节**，不是十进制文本。双字节工具缺失的输入按 0 处理，多余字节忽略。

| 名称 | 输入 | 命令输出 |
|---|---|---|
| `add8` | A、B | (A+B) mod 256，十进制加换行 |
| `sub8` | A、B | (A−B) mod 256，十进制加换行 |
| `mul8` | A、B | (A×B) mod 256，十进制加换行 |
| `divmod8` | A、B | 无符号商、余数，各一行；B=0 时返回 0、A |
| `cmp8` | A、B | 相等=0，小于=1，大于=2 |
| `hex8` | A | 两个大写十六进制 ASCII 字符，不加换行 |
| `sum8` | N，然后 N 字节 | 字节和 mod 256，十进制加换行；不足按 0 补，多余忽略 |

例如 Linux 上：`./linux-x64/cao stdlib/library/tools/divmod8.cao ./divmod8 && printf '\023\005' | ./divmod8`，得到 `3`、`4` 两行。

### 可组合片段约定

`library/fragments/*.cao` 存放可复用片段，不是单独运行的命令。把入口指针所在格记作 0：

- 输入 A 放格 0、B 放格 1。单输入片段要求格 1 为 0。`sum8` 的格 0 放 N，再从标准输入读 N 字节。
- 格 2–9 是工作区，进入时要求为 0，离开时归零；返回时指针在格 0，不触碰范围以外的格子。
- 结果放格 0。`divmod8`、`hex8` 在格 1 返回余数、第二个 ASCII 字符；其余片段把格 1 清零。
- 管理器做有序源码拼装，不会推断纸带布局，也不会替程序检查片段接口。每个片段必须独立配平循环。
- .cao 在完整指令之间允许 ASCII 空格、Tab 与换行；不得拆开一条双字符指令、加入 BOM 或全角空格。

## 库管理

以下以 Linux x86-64 为例，Windows 把 `./linux-x64/caolib` 换成 `.\win64\caolib.exe`。

```sh
./linux-x64/caolib list stdlib/library
./linux-x64/caolib verify stdlib/library
./linux-x64/caolib install stdlib/library vendor-cao
./linux-x64/caolib lock vendor-cao . stdlib/library/examples/demo.recipe my-demo.lock
./linux-x64/caolib build vendor-cao . my-demo.lock my-demo.cao
```

`install` 只复制通过验证的源码、清单和许可证，不执行库代码。为自制包生成清单，准备分目录的 .cao 文件、`LICENSE` 和索引后运行：

```sh
./linux-x64/caolib pack my-library my-library/cao.index my-library/cao.package
```

v1 管理本地离线单包，不提供网上仓库、依赖求解或签名；哈希检查完整性，不证明发布者身份。见 [库格式 v1](FORMAT.md) 和 [原版草语言编译器源码](../source/compiler.cao)。

## 曹操扩展方言

编译器与管理器均直接识别 16 字符、36 条指令：见 [原六字符指令](dialect/CAOX.md) 和 [本次新增指令](dialect/CAOX16.md)。库包仍为 cao-std 0.1.0。

[可逆源码缩减](COMPACT.md)：`caolib compact` 和 `caolib expand` 可组合使用。

## 线性代数

- [矩阵乘法库](matrix/README.md)：各维度 1～8 的长方形 u8 矩阵，u16 溢出报错。
- [向量计算库](vector/README.md)：向量加减、点积、三维叉积。

## 数值扩展

- [有符号整数扩展库](signed/README.md)：i16 加减乘、商与余数、取负、绝对值和有符号比较。
- [实数运算扩展库](real/README.md)：Cao-F16 平方根、四种整数舍入、取符号和常量。
