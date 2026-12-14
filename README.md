# 草语言跨平台编译器：四平台版

草语言是一个娱乐性项目，用四个字符探索编译器、虚拟机和自举。

四个平台共用 `source/compiler.cao`。每个主机版本都是一个独立可执行文件，均可为下列四个目标直接生成机器码和可执行文件，无需 Python、脚本、C 工具链、外部汇编器或链接器。

| 主机与目标 | 目标参数 | 本机编译器 | 生成格式 |
|---|---|---|---|
| Windows x86-64 | `win64` | `win64/cao.exe` | PE32+ |
| Linux x86-64 | `linux-x64` | `linux-x64/cao` | ELF64 |
| Linux ARM64 | `linux-arm64` | `linux-arm64/cao` | ELF64 |
| Linux RISC-V 64 位 | `linux-riscv64` | `linux-riscv64/cao` | ELF64（RV64IM 指令、Linux 系统调用、不依赖 libc） |

## 源码从哪里看

| 文件 | 角色 |
|---|---|
| [source/compiler.cao](source/compiler.cao) | **唯一的本版编译器主源码**，四个平台共用 |
| [examples/cao-vm.cao](examples/cao-vm.cao) | 草语言虚拟机的例子，不是编译器 |
| [seed/](seed/) | 已嵌入编译器的底层运行时汇编，供审计 |
| 四个平台目录里的 `cao` / `cao.exe` | 编译好的可执行文件；G0、G1、G2、G3 也都是可执行文件 |

[从第一版到三轮自举的进展](docs/HISTORY.md) · [语言指令](docs/LANGUAGE.md)

## 运行

统一命令：`cao [目标] 源文件 新输出文件`。省略目标时默认本机。目标不同也可以直接编译；只有运行生成的程序时才需要目标机器或模拟器。Linux 产物如果在传输后丢了执行位，用 `chmod +x 文件名` 恢复。输出必须是新文件，不覆盖已有文件。带空格的路径加引号。

在 Windows PowerShell 上为 RISC-V 交叉编译：

```powershell
.\win64\cao.exe linux-riscv64 .\examples\one.cao .\demo-riscv64
```

在 Linux RISC-V 机器上直接编译并执行（输出 `1`）：

```sh
./linux-riscv64/cao examples/one.cao ./demo
./demo
```

在 x86-64 Linux 主机上用 QEMU 执行 RISC-V 产物：

```sh
./linux-x64/cao linux-riscv64 examples/one.cao ./demo-riscv64
qemu-riscv64 ./demo-riscv64
```

## 前端、中端、后端与自举

```text
仅四字符的 compiler.cao
  → 前端：按两字解码、验证循环配对
  → 中端：合并连续相同的加减或移动
  → 目标后端：直接编码目标 CPU 指令并写入 ELF64 或 PE32+
  → 下一代独立编译器
```

以 RISC-V 原生 Linux 为例：

```sh
./linux-riscv64/cao source/compiler.cao ./cao-rv-g1
./cao-rv-g1 source/compiler.cao ./cao-rv-g2
cmp ./linux-riscv64/cao ./cao-rv-g1
cmp ./cao-rv-g1 ./cao-rv-g2
```

每个生成文件使用 16 字节指令块，循环在程序装载时配对，跳转表位于独立的可写内存里，机器码段不需要写权限。RISC-V 机器码直接调用随 ELF 内嵌的少量输入输出与数据带边界检查与扩展例程，不依赖解释器或 Wasm。每个程序目前最多 32,766 个优化后的指令块，产物定长 529,920 字节。Windows PE 使用固定基址，不含 ASLR 或异常展开信息。RISC-V 版本面向 64 位 Linux 用户态，不是 RV32、裸机固件或 Windows on RISC-V。

`seed/` 的汇编文件可阅读和审计，运行和自举不需要重新汇编。样例还有草语言编写的虚拟机 `examples/cao-vm.cao`，编译后的虚拟机从标准输入读取 `examples/countdown.cvm` 并输出 `321`。

`verification/` 记录实际检查范围。Linux x86-64 在云端原生运行；ARM64 和 RISC-V 在 QEMU user-mode 运行；Windows 用 x64 PE/WinAPI 验证环境运行，不等同真机测试。

四个平台的 G0 到 G3 均已逐字节比对。ARM64 与 RISC-V 的 G3 重编虚拟机后均输出 `321`。见 [三轮自举记录](verification/bootstrap-three-rounds.txt)。

## 特性库、库管理器与 CAOX 方言

[stdlib/](stdlib/) 含 7 个可拼装的纯草语言模块、离线库管理器源码和 [16 字符方言指令表](stdlib/dialect/CAOX16.md)。编译器仍只接受原版四字符；管理器先将扩展源码转换为四字符源码，再交给原版编译器。库管理器的预编译文件与各平台的原版编译器同目录。

以 Linux x86-64 为例，在仓库根目录运行：

```sh
./linux-x64/caolib verify stdlib/library
./linux-x64/caolib expand stdlib/dialect/sixteen.caox sixteen.cao
./linux-x64/cao sixteen.cao ./sixteen
./sixteen
```

示例输出 `20`。在 Windows 上，用 `.\win64\caolib.exe` 和 `.\win64\cao.exe sixteen.cao sixteen.exe` 运行对应步骤；ARM64 和 RISC-V（RV64GC）Linux 分别使用 `linux-arm64` 和 `linux-riscv64`。
