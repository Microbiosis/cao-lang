# Cao VM 原生优化后端

这里没有另一份手写的虚拟机。整个 CVM2 装载器、译码、虚拟纸带和
控制流仍在 `../../cao-vm.cao`。编译过程：

```text
cao-vm.cao → Cao 16 规范展开 → 生成静态 C 控制流 → 编译成 ELF / PE
                                     + 通用宿主纸带与字节 I/O
```

`cao-aot.c` 是构建时翻译器。它只识别 Cao 操作，不识别 CVM2
文件、寄存器、字节码样例或输出。生成文件 `program.inc` 是同一份
草语言源码的静态展开：普通循环仍是原生循环，没有另一个宿主解释器
在运行时逐条分派。 `native.c` 只提供宿主纸带和 I/O，不解释客字节码。

主要改动：

- 宿主纸带按地址直接寻址，容量会向两边扩展。
- 16 格步长的搜索用分层位图定位第一个匹配格，不逐格走。
- 在确认结束条件和搬运格位于不同轨道后，可以批量执行安全的
  搬运循环；不匹配的循环仍按原义编译。格值仍按 256 回绕。

Linux 上重建（从仓库根目录）：

```sh
cc -O2 examples/vm/aot/cao-aot.c -o cao-aot
./cao-aot examples/cao-vm.cao examples/vm/opcodes.tsv > program.check.inc
cmp program.check.inc examples/vm/aot/program.inc
cc -O2 examples/vm/aot/native.c -o cao-vm
./cao-vm < examples/vm/testdata/nested-countdown.cvm
```

交叉构建发行版使用 Zig 的 C 工具链。Linux 三目标分别为
`x86_64-linux-musl`、`aarch64-linux-musl`、`riscv64-linux-musl`，
参数 `-O2 -DNDEBUG -std=c11 -static -s -mcpu=baseline`。Windows 用
`-target x86_64-windows-gnu -O2 -DNDEBUG -std=c11 -s -mcpu=baseline
-nostdlib -fno-stack-protector -fno-builtin -Wl,--entry,cao_entry -lkernel32`。
编好的程序不依赖 Zig、C 编译器、Python 或脚本。Windows 只使用系统
提供的 WinAPI 进行内存分配和字节 I/O。

`runtime-test.c` 是可选的后端回归测试（Linux `cc -O2` 编译即可）。
仓库原有的 `cao` 仍可以重编未加速的纯草语言参考版。两种路径的
CVM2 格式一致；此优化不修改主编译器，也不改变 36 条指令的语义。
