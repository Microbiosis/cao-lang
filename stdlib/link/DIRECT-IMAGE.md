# x86-64 直接机器码：构建应用不再需要 Zig

统一编译器 2.1 可以把普通或带库调用的 `.cao` 直接编成机器码，填入经过 SHA-256 锁定的原生运行时种子，生成普通 Linux ELF 或 Windows PE。不生成 C，不启动 C 编译器或链接器。运行时不解释字节码、不开子进程、不生成可写可执行内存；控制流已经是机器指令，`曹操` 落到进程内原生 ABI。

Linux x64，从仓库根目录：

```sh
./linux-x64/cao build image \
  stdlib/native/image/linux-x64/cao-seed stdlib/native/image/linux-x64/cao-seed.lock \
  ./cao-program examples/native/cross-library.cao examples/native/cross-library.caobind \
  stdlib/native/abi.tsv stdlib/native/abi.lock \
  examples/native/provider/lab.tsv examples/native/provider/lab.lock
./cao-program < examples/native/cross-library-on.bin | od -An -tx1
```

期望 `86 06 FF FF`。输入 0 或 EOF 则为 `06 FF FF`。Windows x64 用 `cao.exe`、`stdlib/native/image/win64/cao-seed.exe` 和该目录的 `cao-seed.lock`，输出路径用 `cao-program.exe`。输出文件需不存在，工具不会覆盖。

不调用库的源码只需传到源码路径，省略绑定表和 ABI/锁。V2 运行时种子不接受之前的 V1 镜像。

## 能做什么、不能做什么

- 发行种子预链接 `cao-unified 0.3.0` 和独立提供者示例 `cao-lab 1.0.0`。调用按原生 ABI 声明、源码与绑定哈希验证；库未包含在当前种子时拒绝，不自动走旧链路。
- 种子是构建输入，不是用户运行时要另外安装的组件。目标文件已经包含种子内的库和纸带运行时；运行不需要种子文件或 ABI 清单。种子的 1 MiB 只读可执行预留区包含最终机器码与静态描述符，超出就拒绝。这一版优先可复验，不追求紧凑二进制。
- ARM64/RISC-V64 和未预链接的第三方库仍可显式使用 [原生链接命令](README.md)。只有这条显式链接路径需要 Zig；不进行自动回退。
- 重新制作随发行附带的种子时需要宿主 C 工具链。旧的纯草语言 G0–G3 自举链不变；这不是宣称纯草语言编译器已经能自举这个新后端。

## 重建发行种子（维护者）

```sh
zig cc -target x86_64-linux-musl -static -pthread -O2 -s -DCAO_IMAGE_LAB \
  -Istdlib/native/include stdlib/native/image/slot.S stdlib/native/image/seed.c \
  stdlib/native/src/*.c stdlib/unified/src/*.c examples/native/provider/lab.c -o cao-seed
cao image-lock cao-seed > cao-seed.lock
```

Windows 种子使用 `x86_64-windows-gnu`、`cao-seed.exe`，去掉 `-static -pthread`。锁只能保证使用确切字节，不代表第三方种子受信任。请只使用可信来源的种子。
