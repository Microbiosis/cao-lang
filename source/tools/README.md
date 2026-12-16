# 草语言原生工具自举阶段

`elf-object-pack.cao` 用草语言构建 ELF64、x86-64、ET_REL 对象：从帧读取
代码与符号，自己写 ELF 头、节表、全局函数符号和代码节。它不接收 ELF 模板，
也不复制预先链接的目标文件。

## 用上一代重建

使用已通过三代固定点验收的纯草语言编译器，例如 `cao-g3`：

```
PATH=/nonexistent ./cao-g3 source/tools/elf-object-pack.cao ./elf-object-pack
```

其他运行架构可在源码前显式指定 `linux-arm64`、`linux-riscv64` 或 `win64`。
生成的封装工具可运行在对应宿主上，但封装的目标对象仍是 x86-64 ELF。

## 字节接口

输入一帧 321 字节，按下列顺序，不附带 ELF 元数据：

| 长度 | 含义 |
|---|---|
| 1 字节 | 代码长度 1–255 |
| 64 字节 | 导出名，非空，以 NUL 填充；用于 Cao provider 时用 ABI 定义的 ASCII 标识符 |
| 255 字节 | 原始代码字节，短于 255 时填充（不计入逻辑代码长度） |
| 1 字节 | `A5` 结尾标记 |

结果是 792 字节的一个对象。拒绝截断、零长度、空符号和错误终止符，不输出对象。
该程序处理一帧，不解释后续字节；不负责验证机器指令、签名或提供者语义。
对象含单 RX 节、零偏移入口，不做跨节或跨对象重定位。
完整工具链仍需把汇编解析、锁验证、链接及种子重建迁走；这不是完整自举结论。

## 本代验收

G1、G2、G3 独立将同一纯草语言源码编译成逐字节相同的 x86-64 封装器。
arm64 / riscv64 在 QEMU 运行，选取同样的输入，产出的 x86-64 对象完全一样；
Windows 目标交叉生成，仅检查 PE，不声称 Windows OS 运行。
Linux x86-64 实测覆盖 1–255 字节所有长度、所有截断位置、所有错误终止符，
以及实际提供者对象的封装、锁定、链接和三个程序输出。在这代重建及应用验收期间，
PATH 为空，未调用 C/Zig 编译器、汇编器或外部链接器。封装之前的助记符/标签编码
使用固定的上一代项目汇编器；封装之后仍使用固定的上一代项目链接驱动。

| 项目 | SHA-256 |
|---|---|
| 固定前代纯编译器 | `090a69d99e755106d083d9aea8e7ace4384143ee6656533dc1e6b4a1bb104990` |
| 本代草语言工具源码 | `4e8f514794e270dcf069aec4ec0baab3ef43e4fb70b558aa9938af15d7d6f37e` |
| 本代 x86-64 工具 | `6c5b1ee244e3e7a8f50bdc4f8a81579b1ced8ed55074fcbf1af75d117c8b7970` |
| 用本代封装的 Spark 对象 | `cac2cf08cda89ae843a60ba8d912d263f1215e97600409a23ea3a0ef99a8d100` |

## 从文本到提供者对象

本代新增 `provider-hex.cao`，用上一代草语言编译器生成，和上面的封装器
组成一条完全不用外部汇编器的窄路径。输入是三行 ASCII（LF）：
两位小写十六进制代码长度、1–63 字节的 ABI 导出名、恰好对应长度的小写
代码字节文本（无空格，一行；各记号为两位小写十六进制字节，或下面的 `@hh`）。
名称必须是 ABI 声明中的有效标识符；
此步骤拒绝空名和内嵌 NUL，名称/所有者匹配仍由对象锁检查。转换器能在
文本还没读完整时输出部分帧，但只有合法记录才有终止标记。封装器在检查
完整帧之前不写任何对象字节；不能把不带终止标记的部分帧当可用工件。

```sh
PATH=/nonexistent ./cao-g3 source/tools/provider-hex.cao ./provider-hex
PATH=/nonexistent ./cao-g3 source/tools/elf-object-pack.cao ./elf-object-pack
PATH=/nonexistent ./provider-hex < examples/native/provider/spark.caohex |
  PATH=/nonexistent ./elf-object-pack > spark-cao.o
./linux-x64/cao object-lock examples/native/provider/spark.tsv spark-cao.o
```

这一步从文本生成的是可验证的 x86-64 ELF 提供者对象，不复制现有 `.o`，
也不运行 C 或旧汇编器。输入是机器字节文本（不是通用助记符汇编）。

`@hh` 引用本代码节中从零算起的目标字节偏移，输出 4 个小端字节，
计算 `目标 - (当前输出偏移 + 4)`。例如 `0f85@52` 会生成一条
`jne` 的近跳转位移，前提是 `0x52` 落在代码内。长度行按**输出机器字节**
计数：`@hh` 占四字节，不是三个文本字符。工具拒绝越界目标、放不下
四字节的字段和格式错误；它不检查目标是否是指令边界。该操作在打包前
解析局部相对引用，不生成 ELF 重定位节，也不是命名标签或跨对象链接。
完整的符号、跨节/跨对象重定位和锁校验迁移仍未完成。

迁移检查点：`provider-hex.cao` 新版由前代纯草语言编译器重建；软件输出
的七个 Spark 分支字段不再手填。从新文本生成的对象仍与上一代对象逐字节相同。
独立测试穷举这套单代码节格式能表示的 506 个相对位移（−255 至 +250），
九类无效局部引用不给封装器提交有效帧。

| 局部引用工具工件 | SHA-256 |
|---|---|
| 草语言源码 | `160416ac94137fe032f5edb2696312a32978f0263f6f8fc152fdcefc3a6be480` |
| x86-64 工具 | `d80926c39e3d73b502185e933e5b633b6f56eb2d6e998fe9bc4bb28ed2a0603c` |
| Spark 文本 | `1aeef261b74fe40e75dd0e44cbabadbeacd01e341c998e7d087d29f80b5c88c8` |

阶段版自带这两个可执行文件，位于 `native-toolchain/<宿主平台>/`。
不用先重编即可运行上面的例子，把相应命令替换成该目录里的程序就行。
Windows 有原生 PE 工件，但本阶段未在 Windows OS 实跑；工具输出的
提供者对象仍只适用于 Linux x86-64 链接。

## 跨对象符号解析构件（本地阶段）

[规范化符号解析入口](SYMBOL-RESOLVE.md)由草语言编写、从前一代纯草语言
编译器构建。两份独立 ELF 对象互相引用不同名字的符号，解析器验证名称
并求出实际的跨对象目标位置；重复、未定义等错误不产生成功收据。
这是解析工件，而不是完整 ELF 符号读取或跨对象链接器。
当前的带库入口请见[原生调度说明](../../native-toolchain/driver/README.md)。

- [Static object lock verifier](STATIC-OBJECT-LOCK.md): checks the canonical record against independently supplied identity and digests.
- [SHA-256 frame padding](SHA256-FRAMEPAD.md): pads raw input for the separate SHA-256 compression stage.
- `rel32-patch.cao` computes checked signed x86-64 PC32 and PLT32 patch bytes from resolved target, addend and place values.
- [Pure Cao SHA-256](SHA256.md): native object-lock preflight uses all four stages rather than a C hash routine.
- [Pure Cao section layout](SECTION-LAYOUT.md) and [the ELF writer](ELF-RX-WRITE.md) compute section offsets and serialize the complete RX-only ELF image.
- [Pure Cao native slot writer](NATIVE-SLOT-WRITE.md): serializes a bound application from a seed and a validated replacement frame.

## 提供者 ELF 文件头（本地阶段）

[文件头解析入口](NATIVE-PROVIDER-ELF-HEADER.md)直接读取实际封装对象，
为 Linux x86-64 带库路径输出受校验的节表元数据。不调用旧 C 文件头
解析器回退；节表、符号解析和重定位仍由当前过渡驱动处理。

[节表解析入口](NATIVE-PROVIDER-ELF-SECTIONS.md)使用同一真实对象的
节头生成供加载器消费的元数据。它替换带库构建的原始节头读取，
不是替换符号解析、重定位或整套驱动。

[符号表读取入口](NATIVE-PROVIDER-ELF-SYMBOLS.md)从真实对象读取静态
ELF64 符号，输出由入口查找和重定位共享的规范记录。字符串查找以及
重定位的解码、计算和应用仍待迁移。

[重定位记录读取入口](NATIVE-PROVIDER-ELF-RELA.md)处理真实的 PC32/PLT32
条目。已锁定的多节 Ember 目标文件可通过同一个草语言带库构建入口
链接和实跑。C 仍计算并应用补丁。

[提供者重定位位移](NATIVE-PROVIDER-REL32.md)由纯草语言计算，带库
路径只批量输入经验证的坐标并复制收到的补丁字节。无 C 算术回退。
