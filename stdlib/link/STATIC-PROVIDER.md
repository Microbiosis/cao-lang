# Linux x86-64 静态原生提供者对象

草语言 2.3 可以把**未预装进种子**的库对象和普通 `.cao` 一起直接链接为静态 ELF。应用构建不调用 Zig、C 编译器、外部链接器或脚本，也不重建 V4 种子。其它输出架构仍支持原有直接生成，但不支持对象链接。不会自动切换后端。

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

- 文件为 Linux x86-64 System V 小端 ELF64 `ET_REL`。只有一个非空、可分配的 RX PROGBITS 段，对齐不超过 16 字节；无重定位项（包括调试和异常展开）、未定义符号、可写数据、TLS、额外的可分配段、动态表或 COMDAT。当前版本不解析 `.a`、`.so`、PE/COFF，也不执行任何重定位。
- 整个代码段必须由作者构建为可移动的独立机器码，不调用宿主函数，不依赖绝对地址。一个公开全局 `STT_FUNC` 符号要与 ABI 最后一列一致，入口和函数区间均必须在 RX 段内。入口签名见 [cao-static-provider.h](../native/include/cao-static-provider.h)。可返回至多 65,536 字节的标签/数据；本协议只支持无外部状态的提供者。状态码、输入/输出标签仍沿用标准库调用契约。
- `cao lock ABI` 固定 ABI 字节，`cao object-lock ABI OBJECT` 校验对象并输出包含包名、版本、ABI SHA-256 与对象 SHA-256 的锁。构建需要源码绑定、ABI 锁、对象锁和种子锁。对象按包的 ABI 归属匹配，不按 CLI 出现顺序匹配。一个对象对应一个导入包及一个独立的服务编号（不能覆盖内建服务）；必需但遗漏的对象、重复对象和非 Linux x86-64 目标都会被拒绝。
- 程序和对象机器码共用 1 MiB 的只读可执行区域；正常数据仍在独立的读写区。不会申请 RWX，也不会在运行时装载或修补代码。完整程序无需原始对象文件就能运行。
- **对象是受信任的同进程原生代码，不是沙箱。** 文件结构、锁和入口边界校验不能证明机器指令安全，也不能证明编译产物确实无绝对引用；请只使用来源可信、可复现构建的对象。

维护者可一次编译示例对象（应用用户不需要 Zig）：

```sh
zig cc -target x86_64-linux-musl -O2 -g0 -ffreestanding -fPIC \
  -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -Istdlib/native/include -c examples/native/provider/spark.c -o spark.o
./linux-x64/cao object-lock examples/native/provider/spark.tsv spark.o > spark-object.lock
```
