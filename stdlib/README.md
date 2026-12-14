# 草语言特性库与库管理器 v0.3.0

> 下面的路径以独立 ZIP 为基准；从 GitHub 克隆使用时，见[仓库根目录的快速运行](../README.md#特性库库管理器与-caox-方言)。

库由真正的四字符 `.cao` 源码组成；`caolib` 是独立的 Zig 原生程序，包内还带原版草语言编译器 `cao`。运行不需要安装 Zig、C、Python、Node，不需要运行脚本或联网。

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

## 快速运行

先解压，再在解压后的目录运行。Windows x86-64（PowerShell）：

```powershell
.\win64\caolib.exe verify library
.\win64\caolib.exe build library . library\examples\demo.lock demo.cao
.\win64\cao.exe demo.cao demo.exe
.\demo.exe
```

Linux x86-64：

```sh
./linux-x64/caolib verify library
./linux-x64/caolib build library . library/examples/demo.lock demo.cao
./linux-x64/cao demo.cao ./demo
./demo
```

ARM64 或 RISC-V（RV64GC）Linux 把目录名换成 `linux-arm64` 或 `linux-riscv64`。如解压工具未保留执行位，可用 `chmod +x` 给对应的 `cao` 和 `caolib` 恢复执行位。演示把 19 和 13 相加，然后转成十六进制，输出 `20` 和换行。目标已存在时，请换个新名字。

## 特性库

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

例如 Linux 上：`./linux-x64/cao library/tools/divmod8.cao ./divmod8 && printf '\023\005' | ./divmod8`，得到 `3`、`4` 两行。

### 可组合片段约定

`library/fragments/*.cao` 存放可复用片段，不是单独运行的命令。把入口指针所在格记作 0：

- 输入 A 放格 0、B 放格 1。单输入片段要求格 1 为 0。`sum8` 的格 0 放 N，再从标准输入读 N 字节。
- 格 2–9 是工作区，进入时要求为 0，离开时归零；返回时指针在格 0，不触碰范围以外的格子。
- 结果放格 0。`divmod8`、`hex8` 在格 1 返回余数、第二个 ASCII 字符；其余片段把格 1 清零。
- 管理器做有序源码拼装，不会推断纸带布局，也不会替程序检查片段接口。每个片段必须独立配平循环。
- .cao 不得添加空格、换行或 BOM。

## 库管理

以下以 Linux x86-64 为例，Windows 把 `./linux-x64/caolib` 换成 `.\win64\caolib.exe`。

```sh
./linux-x64/caolib list library
./linux-x64/caolib verify library
./linux-x64/caolib install library vendor-cao
./linux-x64/caolib lock vendor-cao . library/examples/demo.recipe my-demo.lock
./linux-x64/caolib build vendor-cao . my-demo.lock my-demo.cao
```

`install` 只复制通过验证的源码、清单和许可证，不执行库代码。为自制包生成清单，准备分目录的 .cao 文件、`LICENSE` 和索引后运行：

```sh
./linux-x64/caolib pack my-library my-library/cao.index my-library/cao.package
```

v1 管理本地离线单包，不提供网上仓库、依赖求解或签名；哈希检查完整性，不证明发布者身份。见 [库格式 v1](FORMAT.md) 和 [原版草语言编译器源码](https://github.com/Microbiosis/cao-lang)。

## 曹操扩展方言

管理器 v0.3.0 支持 16 字符、36 条指令：见 [原六字符指令](dialect/CAOX.md) 和 [本次新增指令](dialect/CAOX16.md)。库包仍为 cao-std 0.1.0。
