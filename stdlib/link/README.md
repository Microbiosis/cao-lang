# Cao 库调用前端：CaoLink 0.1.0

`cao-link` 是编译器外层的库调用前端，把带符号的调用编译成**现有的 hosted CVM2**。它不是运行时代理：生成的字节码直接用当前 `cao-unified` 运行，不需要链接器、ABI 清单、脚本或旧库在场。纯草语言编译器、多行 Cao16 源码、CVM2 格式、普通 ELF/PE 和现行 UA1 宿主均不变。

```text
.caolink + 版本化方法声明 + ABI 哈希锁
  → 符号解析、类型/宽度检查、UA1 调用序列生成
  → 普通 CVM2 字节码
  → cao-unified（现行 UA1 标准库）
```

## 跑通两个库

Linux x64，从仓库根目录：

```sh
./stdlib/link/bin/linux-x64/cao-link compile stdlib/unified/abi.tsv stdlib/unified/abi.lock stdlib/link/examples/parallel-invert.caolink > example.cvm
./stdlib/unified/bin/linux-x64/cao-unified run example.cvm > result.bin
cmp result.bin stdlib/unified/testdata/parallel-invert.out
```

源码只写 `parallel.batch`、`pipe.invert` 和结果引用；输出一个字节 `FB`。程序仍须遵守复杂参数的**方法负载格式**，但不用手写服务号、UA1 头、长度字段或响应读取。另一个 [类型示例](examples/typed-add.caolink) 算出 155，再经过变量库的 set/get，输出小端字节 `9B 00`。ARM64/RISC-V 64 用相应目录。Windows PowerShell 用 `cmd /c` 做二进制重定向：

```powershell
cmd /c ".\stdlib\link\bin\win64\cao-link.exe compile stdlib\unified\abi.tsv stdlib\unified\abi.lock stdlib\link\examples\parallel-invert.caolink > example.cvm"
.\stdlib\unified\bin\win64\cao-unified.exe run example.cvm
```

最后一条输出二进制；需要落盘比较时同样用 `cmd /c` 重定向。不要在 PowerShell 5 用 `>` 接原生二进制 stdout。

## 声明和程序

ABI 文件首行是 `CAO-LIB-ABI 1 包名 版本`，后续行是 `方法名 服务号 方法号 参数类型 结果类型`；实际以 Tab 分列，可使用 ASCII 空格。参数以逗号连接，`-` 表示无参数。ABI 锁由 `cao-link lock abi.tsv` 生成，记录包名、版本和清单原始字节的 SHA-256。编译必查锁，也要求源文件的 `import` 与之匹配。新增方法只改提供者的实现和 ABI 声明，再更新锁；前端没有方法名或服务 ID 白名单。锁固定的是**编译期调用契约**，不认证运行时身份，不替代 caolib 的工作区依赖锁；必须搭配实现同一 UA1 声明的宿主。

- `import 包名 版本`：恰有一个，放在第一条语句。
- `call 方法 参数... -> 结果`：支持 `u8`、`u16`、`i16` 和 `bool` 的数值字面量及同类型结果引用；标签与小端编码由前端生成。复杂记录用 `bytes`，可用 `hex:0001`、`$name`、`$name:偏移:长度`，或用 `+` 拼接多个字节片段。
- `bytes` 返回须写 `-> 名字:实际字节数`（不含 UA1 头与状态）；`same` 返回由唯一字节参数的宽度推导；`void` 返回用 `-> -`。
- `read 名字 字节数` 从实际 stdin 读指定长度；`emit $引用` 向 stdout 写原始字节。标量输出不带库类型标签。支持空行和以 `#` 开始的注释。
- 结果只在声明后可用；切片越界、错误版本/锁、未知方法、实参类型或数量错误均在编译期拒绝。生成代码核对每个响应的路由、长度和状态，标量另查标签；非零状态或不符契约立即终止，返回非零。之前已经成功的调用或输出不会回滚。

当前覆盖现行目录的 65 个方法的**路由声明**，其中基本数值与变量等方法有标量声明；其他方法使用其现有 UA1 字节结构。这是静态长度的直线调用前端，不是通用的曹语言语法扩展：首版不做运行期动态长度、任意控制流、多库版本解析、原生 ELF/PE 调用或高层矩阵类型推断。

## 重建前端

复用 Zig 标准库里的 SHA-256，C 实现解析及 CVM2 生成：

```sh
zig build-obj stdlib/link/src/sha.zig -O ReleaseSmall -target x86_64-linux-musl -femit-bin=sha.o
zig cc -target x86_64-linux-musl -std=c11 -Wall -Wextra -O2 -static stdlib/link/src/cao-link.c sha.o -o cao-link
```

其他目标换 `aarch64-linux-musl`、`riscv64-linux-musl` 或 `x86_64-windows-gnu`；Windows 生成 `cao-link.exe` 并去掉 `-static`。运行预编译前端不需要 Zig、C 或 Python。
