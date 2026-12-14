# 草语言（Cao）

草语言是一个**娱乐性编程语言项目**，从四字符语言实验发展成能自举、能直接生成机器码的编译器。仓库里有两种源码格式：

| 源码 | 允许字符 | 已定义指令 | 怎么运行 |
|---|---:|---:|---|
| `.cao` 原版 | 4 个：`草·？艹` | 10 | 直接用 `cao` 编译 |
| `.caox` 扩展方言 | 16 个：`草·？艹曹操屮槽䒑糙嘈襙曺漕艚螬` | 36 | 先用 `caolib expand` 转成 `.cao`，再编译 |

两种格式都是 UTF-8，每两个字符一条指令，不允许空格、换行或 BOM。`曺` 和 `曹` 是不同字符。扩展方言增加了复制、交换、相邻格算术、搬运和读写组合，没有修改原版编译器或它的自举源码。

## 快速运行

从仓库根目录运行。Linux x86-64：

```sh
# 原版，输出 1
./linux-x64/cao examples/one.cao ./one
./one

# 扩展方言：加 10、翻倍、往返 16 格，输出 20
./linux-x64/caolib expand stdlib/dialect/sixteen.caox sixteen.cao
./linux-x64/cao sixteen.cao ./sixteen
./sixteen
```

Windows x86-64（PowerShell）：

```powershell
.\win64\cao.exe .\examples\one.cao .\one.exe
.\one.exe
.\win64\caolib.exe expand .\stdlib\dialect\sixteen.caox .\sixteen.cao
.\win64\cao.exe .\sixteen.cao .\sixteen.exe
.\sixteen.exe
```

ARM64 或 RISC-V Linux 把目录名换成 `linux-arm64` 或 `linux-riscv64`。工具不会覆盖已存在的输出文件。若 Linux 解压后丢了执行位，给对应的 `cao` 和 `caolib` 执行 `chmod +x`。

## 四平台原生编译

| 主机和目标 | 目标参数 | 产物 |
|---|---|---|
| Linux x86-64 | `linux-x64` | ELF64 |
| Linux ARM64 | `linux-arm64` | ELF64 |
| Linux RISC-V 64 位 | `linux-riscv64` | ELF64（RV64IM，Linux 用户态，无需 libc） |
| Windows x86-64 | `win64` | PE32+ |

统一命令是 `cao [目标] 源文件 新输出文件`，省略目标时默认本机。四种主机均能为四种目标出码。生成机器码不需要解释器、Python、C 工具链或外部链接器。运行产物则需要对应的系统或仿真环境。RISC-V 的 `caolib` 需要 RV64GC；`cao` 生成的 RISC-V 程序仍只用 RV64IM。

## 标准库

[特性库与管理器](stdlib/)有 7 个用四字符草语言写的模块：加、减、乘、除余、比较、十六进制转换和字节和。它们既可独立编译成命令，也能作为片段组合。`caolib` 可离线打包、校验、安装和锁定版本。它是独立的 Zig 程序，使用预编译版不需要安装 Zig，也不参与原版自举。

## 架构和源码

```text
.caox ── caolib expand ──┐
                        ▼
.cao ──────────────→ 四字符源码 → 指令解码、循环配对 → 合并加减及移动 → 原生机器码 → ELF/PE
```

- [source/compiler.cao](source/compiler.cao) 是四个平台共用的**原版编译器主源码**。当前独立编译器是单体，不是插件式微内核；早期 TypeScript 微内核是项目的历史阶段。
- [examples/cao-vm.cao](examples/cao-vm.cao) 是用草语言写的字节码虚拟机，不是编译器；编译后输入 `examples/countdown.cvm`，输出 `321`。
- [seed/](seed/) 是供审计的底层运行时汇编，独立运行和自举不需要重新汇编。
- 当前后端最多接受 32,766 个优化后的指令块；生成文件定长 529,920 字节。Windows PE 使用固定基址，不包含 ASLR 或异常展开信息。

## 实跑与自举

本轮在 **Windows x86-64 实机**、原生 Linux x86-64，以及 QEMU 下的 Linux ARM64 和 RISC-V 实跑。每平台通过 1,231 个输出用例，覆盖全部 36 条指令和 7 个库工具；库管理流程与虚拟机样例也通过。4×4 交叉编译的 16 个组合中，同一目标的产物逐字节一致。见 [平台实跑记录](verification/runtime.md)。

[三轮自举记录](verification/bootstrap-three-rounds.txt)：四个目标的 G0→G1→G2→G3 都逐字节一致；该历史批次中，Windows 是 PE/WinAPI 验证环境，ARM64 与 RISC-V 是 QEMU。实跑记录与自举记录不是同一项测试。

[原版指令](docs/LANGUAGE.md) · [CAOX 指令索引](stdlib/dialect/CAOX16.md) · [项目演进](docs/HISTORY.md) · [MIT 许可证](LICENSE)
