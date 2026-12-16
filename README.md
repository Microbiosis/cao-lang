# 草语言 Cao 2.5.1 · 统一原生编译器

草语言是探索自举、虚拟机和原生机器码的娱乐性编程语言。统一了编译器与 CaoLink，只发行一个 cao 编译入口。普通源码和带库调用的源码共享 Cao16 解析、循环检查与中间指令。曹操是通用原生 ABI 调用，不需要为每个库增加编译器指令。

    ./linux-x64/cao build image stdlib/native/image/linux-x64/cao-seed stdlib/native/image/linux-x64/cao-seed.lock ./hello examples/sixteen.cao
    ./hello

输出 20。添加绑定表和 ABI 锁可调用标准库或已预链接的第三方库，[见完整示例](stdlib/link/DIRECT-IMAGE.md)。同一个 cao 可直接生成 Linux x64、ARM64、RISC-V64 ELF 以及 Windows x64 EXE。用发行种子构建应用不调用 Zig、C 编译器或链接器；Linux x86-64 还可[直接链接独立的第三方原生对象](stdlib/link/STATIC-PROVIDER.md)，不必重新编译种子；对象支持多个代码/只读节与同对象 PC32、PLT32 重定位。其它对象类型仅能明确选择受支持的构建路径，没有自动回退。

## 原生工具链阶段版（实验性，尚未完整自举）

[Linux x86-64 原生入口](native-toolchain/driver/README.md) 可从实际源码、绑定文件和锁构建应用。实验路径由草语言解析绑定文件和 ABI 声明、校验原文件摘要，并写出 ELF；已在空 PATH 下实跑标准库和 Ember、Spark 第三方库样例。详见[验收记录](verification/cao-native-abi-lex.txt)。

这不是完整脱离 C 的版本：ABI 语义复核和实验驱动的部分协调仍由 C 实现，默认发行入口不变。ARM64 与 RISC-V64 的 ABI 分词用 QEMU 实跑，Windows 此项只生成了 PE，未实跑。

- [编译器源码和自举范围](source/README.md) · [脱离外部依赖的验收标准](docs/BOOTSTRAP-DEPENDENCIES.md)
- [算术、张量与几何标准库](stdlib/native/SPATIAL.md) · [绑定和显式链接](stdlib/link/README.md) · [提供者 ABI](stdlib/native/PROVIDER.md) · [标准库契约](stdlib/native/SPEC.md)
- [迁移边界](docs/NO-COMPAT.md) · [CVM2](examples/vm/README.md) · [库管理器](stdlib/manager/README.md) · [MIT](LICENSE)

发布包自带完整性工具。进入包根目录运行 `./linux-x64/cao verify-dist SHA256SUMS`，无需安装 `sha256sum` 或运行脚本；Windows 用 `.\win64\cao.exe`。还可用 `cao sha256 FILE` 对单个文件生成 SHA-256。

统一驱动与运行时种子可用 [C 工具链重建](stdlib/link/README.md#重建统一驱动)，Linux x64 已用 GCC 验证，不再必须先用 Zig 编出哈希模块。库管理器源码仍用 Zig，完整工具链尚未用草语言自举。bootstrap/ 只保存纯草语言内核的自举基准，不是统一驱动的后端或回退。
