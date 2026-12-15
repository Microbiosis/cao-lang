# 草语言原生库调用前端 CaoLink 0.2.0

这个前端保留草语言内核不变。它把带符号的库调用编成原生 C 调用序列，再由 Zig 的 C 工具链静态链接（Windows 系统基础运行库仍由操作系统提供）。生成的 ELF/PE 不含字节码解释器，不需要启动器、Python、shell、Zig 或旧标准库工具。Cao16 基础字符层和本前端是不同入口；这里没有宣称原生库调用已写进纯草语言的自举编译器。

```text
.caolink + 各库 ABI 声明和哈希锁
  → 解析多库 import、检查参数类型和静态宽度
  → 普通 C 调用序列 → 静态链接标准库 + 显式提供者
  → 运行 ELF/EXE，直接调用进程内函数
```

## 不用脚本，运行现成原生程序

Linux x64（ARM64、RISC-V64 用对应目录）：

    ./examples/native/bin/linux-x64/cross-library | od -An -tx1

Windows 运行 `examples\native\bin\win64\cross-library.exe`。若要保存二进制结果，在 PowerShell 使用：

    cmd /c ".\examples\native\bin\win64\cross-library.exe > result.bin"
    Format-Hex .\result.bin

期望 `AB A2 00`。首字节来自「标准库的并行计算 → 独立库的异或 → 标准库的取反」；后两字节来自「标准库加法 → 独立库加偏置 → 标准库变量」。两组链都在同一原生程序内。

## 从源码转成并链接原生程序

Linux x64，从仓库根目录执行：

```sh
./stdlib/link/bin/linux-x64/cao-link compile stdlib/native/abi.tsv stdlib/native/abi.lock examples/native/provider/lab.tsv examples/native/provider/lab.lock examples/native/cross-library.caolink > cross-library.c
zig cc -target x86_64-linux-musl -std=c11 -O2 -static -pthread -Istdlib/native/include cross-library.c examples/native/provider/lab.c stdlib/native/src/cao-native.c stdlib/unified/src/*.c -o cross-library
./cross-library | cmp - examples/native/cross-library.out
```

ARM64/RISC-V64 使用 `aarch64-linux-musl` 或 `riscv64-linux-musl`。Windows 使用 `x86_64-windows-gnu`，不传 `-static -pthread`，输出 `cross-library.exe`。PowerShell 5 的重定向可能重新编码生成文件，用 `cmd /c` 或在 POSIX 工具链中交叉构建。编译原生程序有工具链依赖，运行上述预编译程序没有这些依赖。

## 程序语句

- `import 包名 版本`：可有多个，放在所有调用前。一个 ABI 路由只认一份锁，一条路由只能绑定到声明的提供者。
- `call 方法 参数... -> 结果`：支持 `u8/u16/i16/bool` 精确标量或 `bytes` 记录。可引用前面的结果，`$name:偏移:长度` 可取字节切片，`+` 可拼接原始字段。
- `read 名字 长度` 读取精确长度的标准输入，`emit $名字` 写原始字节到标准输出。短输入为错误。
- `bytes` 返回显式写 `-> 名字:字节数`；`same` 从唯一字节入参推导宽度；无结果用 `-> -`。当前是静态宽度的直线调用，不承诺动态长度推断或任意控制流。

新声明使用 `CAO-NATIVE-ABI`，新锁使用 `CAO-NATIVE-LOCK`。旧声明、旧锁和旧输出入口均拒绝。更多参见 [提供者 ABI](../native/PROVIDER.md)。

## 重建前端

```sh
zig build-obj stdlib/link/src/sha.zig -O ReleaseSmall -target x86_64-linux-musl -femit-bin=sha.o
zig cc -target x86_64-linux-musl -std=c11 -O2 -static stdlib/link/src/cao-link.c sha.o -o cao-link
```
