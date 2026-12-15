# 四目标直接机器码：构建应用不再需要 Zig

统一编译器 2.5 可以把普通或带库调用的 `.cao` 直接编成机器码，填入经过 SHA-256 锁定的原生运行时种子，生成 Linux x64、ARM64、RISC-V64 的静态 ELF 或 Windows x64 PE。不生成 C，不启动 C 编译器或链接器。运行时不解释字节码、不开子进程、不生成可写可执行内存；控制流已经是机器指令，`曹操` 落到进程内原生 ABI。

从仓库根目录，示例宿主为 Linux x64，目标为 ARM64：

```sh
./linux-x64/cao build image \
  stdlib/native/image/linux-arm64/cao-seed stdlib/native/image/linux-arm64/cao-seed.lock \
  ./cao-program examples/native/cross-library.cao examples/native/cross-library.caobind \
  stdlib/native/abi.tsv stdlib/native/abi.lock \
  examples/native/provider/lab.tsv examples/native/provider/lab.lock
./cao-program < examples/native/cross-library-on.bin | od -An -tx1
```

第二条命令需在 ARM64 Linux 运行，或用 QEMU user mode（例如 `qemu-aarch64 ./cao-program`）。期望 `86 06 FF FF`。输入 0 或 EOF 则为 `06 FF FF`。换目标时只改种子及它的锁：

| 目标 | 种子目录 | 种子文件 | 重建工具链目标 |
|---|---|---|---|
| Linux x64 | `stdlib/native/image/linux-x64` | `cao-seed` | `x86_64-linux-musl` |
| Linux ARM64 | `stdlib/native/image/linux-arm64` | `cao-seed` | `aarch64-linux-musl` |
| Linux RISC-V64 | `stdlib/native/image/linux-riscv64` | `cao-seed` | `riscv64-linux-musl` |
| Windows x64 | `stdlib/native/image/win64` | `cao-seed.exe` | `x86_64-windows-gnu` |

锁名都是 `cao-seed.lock`。输出文件需不存在，工具不会覆盖。Windows 宿主使用对应的 `cao.exe`，PE 输出使用 `.exe`。

不调用库的源码只需传到源码路径，省略绑定表和 ABI/锁。Linux x86-64 使用 V4 种子，其他目标继续使用各自的 V3 种子；种子不接受较早的布局；不同指令集的种子、签名和锁不能混用。

## 能做什么、不能做什么

- 发行种子预链接 `cao-unified 0.4.0` 和独立提供者示例 `cao-lab 1.0.0`。张量与几何已包含在内建库中。调用按原生 ABI 声明、源码与绑定哈希验证；未内置的库可以使用 Linux x86-64 的显式对象输入或另一个显式构建命令；不会自动走旧链路。
- 种子是构建输入，不是用户运行时要另外安装的组件。目标文件已经包含种子内的库和纸带运行时；运行不需要种子文件或 ABI 清单。种子的 1 MiB 只读可执行预留区包含最终机器码与静态描述符，超出就拒绝。
- Linux x86-64 支持 [显式对象链接](STATIC-PROVIDER.md)，无外部链接器。任意的 C/Zig 提供者仍可明确使用 [原生链接命令](README.md)；没有自动回退。
- 发行种子由维护者用 C 工具链构建。纯草语言固定点编译器不包含统一驱动的 ABI 解析或静态链接实现，不能据此宣称整个 2.5 工具链已自举。

## 重建发行种子和示例（维护者）

在仓库根目录把 `DIR` 和 `TARGET` 设成上表任一行。先改用新路径或移出旧发行文件，避免覆盖本地用户文件。Linux 的 `FLAGS` 为 `-static -pthread`，Windows 留空；`SUFFIX` 仅在 Windows 为 `.exe`。

```sh
zig cc -target "$TARGET" $FLAGS -O2 -s -DCAO_IMAGE_LAB \
  -Istdlib/native/include stdlib/native/image/slot.S stdlib/native/image/seed.c \
  stdlib/native/src/*.c stdlib/unified/src/*.c examples/native/provider/lab.c \
  -o "$DIR/cao-seed$SUFFIX"
./linux-x64/cao image-lock "$DIR/cao-seed$SUFFIX" > "$DIR/cao-seed.lock"

./linux-x64/cao build image "$DIR/cao-seed$SUFFIX" "$DIR/cao-seed.lock" \
  "./new-cross-library$SUFFIX" examples/native/cross-library.cao \
  examples/native/cross-library.caobind stdlib/native/abi.tsv stdlib/native/abi.lock \
  examples/native/provider/lab.tsv examples/native/provider/lab.lock
```

Linux x64 本机不用 Zig 也能重建种子。将上例的 `zig cc -target "$TARGET" $FLAGS` 替换成 `cc -std=c11 -static -pthread`，仍使用同一份源码与相同的其余参数，然后用 `cao image-lock` 生成此新种子的锁。新种子的二进制字节可能与发行种子不同，两者的锁不能交换。

锁只能保证使用确切字节，不代表第三方种子受信任。迁移内建提供者版本时须同步运行时注册、直接种子允许列表、ABI 清单与锁、各演示绑定，再重建四个平台的种子和示例。
