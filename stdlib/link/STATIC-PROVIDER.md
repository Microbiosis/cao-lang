# Linux x86-64 静态原生提供者对象

草语言 2.4 可以把**未预装进种子**的库对象和普通 `.cao` 一起直接链接为静态 ELF。应用构建不调用 Zig、C 编译器、外部链接器或脚本，也不重建 V4 种子。其它输出架构仍支持原有直接生成，但不支持对象链接。不会自动切换后端。

在目录根运行（输出文件必须不存在）：

```sh
./linux-x64/cao build image \
  stdlib/native/image/linux-x64/cao-seed stdlib/native/image/linux-x64/cao-seed.lock \
  ./spark-demo examples/native/static-provider.cao examples/native/static-provider.caobind \
  stdlib/native/abi.tsv stdlib/native/abi.lock \
  examples/native/provider/spark.tsv examples/native/provider/spark.lock \
  --objects examples/native/provider/spark.o examples/native/provider/spark-object.lock
./spark-demo < examples/native/cross-library-on.bin | od -An -tx1
```

这一个真实 `.cao` 示例混合调用独立的 `cao-spark` 和内建 `cao-unified`。输出为 `8e 06 ff ff`；输入零或 EOF 时输出 `06 ff ff`。修改或更新对象后必须重新锁定，已锁对象可直接分发。

## 提供者发布规范

- 文件为 Linux x86-64 System V 小端 ELF64 `ET_REL`。允许多个非空的 RX 代码段和只读常量段，对齐不超过 16 字节；拒绝可写数据、TLS、动态表、COMDAT 和未定义符号。
- 只解析 `SHT_RELA` 中的 `R_X86_64_PC32` 和 `R_X86_64_PLT32`。后者只直连同一对象定义的函数（常规 PC 相对调用，显式加数 −4），不会生成动态 PLT。链接时计算有符号 32 位位移；同一位置不能重复修补，目标符号必须是已映射段内的定义。PC32 允许定义段内的常量偏移、段末后的第一个地址，以及最多 15 字节的指令末尾偏置。编码参考 [x86-64 psABI，Relocation Types](https://refspecs.linuxfoundation.org/elf/x86_64-SysV-psABI.pdf#page=42)。
- 不接受跨对象未定义引用、绝对地址重定位、GOT/TLS 重定位、`.a`、`.so` 或 PE/COFF。零重定位对象仍是同一个 ELF 格式的合法子集，不走另一条路径。
- 对象必须由作者构建为可移动的独立机器码，不调用宿主函数，不依赖绝对地址。一个公开全局 `STT_FUNC` 符号要与 ABI 最后一列一致，入口和函数区间均必须在 RX 段内。入口签名见 [cao-static-provider.h](../native/include/cao-static-provider.h)。可返回至多 65,536 字节的标签/数据；本协议只支持无外部状态的提供者。状态码、输入/输出标签仍沿用标准库调用契约。
- `cao lock ABI` 固定 ABI 字节，`cao object-lock ABI OBJECT` 校验对象并输出包含包名、版本、ABI SHA-256 与对象 SHA-256 的锁。构建需要源码绑定、ABI 锁、对象锁和种子锁。对象按包的 ABI 归属匹配，不按 CLI 出现顺序匹配。一个对象对应一个导入包及一个独立的服务编号（不能覆盖内建服务）；必需但遗漏的对象、重复对象和非 Linux x86-64 目标都会被拒绝。
- 程序、对象代码和只读常量共用 1 MiB 的只读可执行区域；正常数据仍在独立的读写区。不会申请 RWX，也不会在运行时装载或修补代码。完整程序无需原始对象文件就能运行。
- **对象是受信任的同进程原生代码，不是沙箱。** 文件结构、锁和入口边界校验不能证明机器指令安全，也不能证明编译产物确实无绝对引用；请只使用来源可信、可复现构建的对象。

维护者可一次编译示例对象（应用用户不需要 Zig）：

```sh
zig cc -target x86_64-linux-musl -O2 -g0 -ffreestanding -fPIC \
  -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -Istdlib/native/include -c examples/native/provider/spark.c -o spark.o
./linux-x64/cao object-lock examples/native/provider/spark.tsv spark.o > spark-object.lock
```


## 多节对象和真实重定位示例

同一份 Cao 源码换用另一张绑定表，调用包含只读查表、独立辅助函数的 cao-ember，仍可在同一个进程里调用原 cao-spark 和标准库：

    ./linux-x64/cao build image \
      stdlib/native/image/linux-x64/cao-seed stdlib/native/image/linux-x64/cao-seed.lock \
      ./reloc-demo examples/native/static-provider.cao examples/native/reloc-provider.caobind \
      stdlib/native/abi.tsv stdlib/native/abi.lock \
      examples/native/provider/ember.tsv examples/native/provider/ember.lock \
      examples/native/provider/spark.tsv examples/native/provider/spark.lock \
      --objects examples/native/provider/spark.o examples/native/provider/spark-object.lock \
      examples/native/provider/ember.o examples/native/provider/ember-object.lock

输入 1 输出 44 06 FF FF；输入 0 或 EOF 输出 06 FF FF。示例 ember.o 中，读取常量用 PC32，调用第二个代码段的辅助函数用 PLT32。应用构建不调用 Zig，也不需要更换与 2.3 字节一致的 V4 种子。

维护者重做 ember.o 时，在上面的 clang/Zig 编译示例上添加 -ffunction-sections -fdata-sections，将 spark.c 换为 ember.c，再为 ember.tsv 与新对象重建锁。
