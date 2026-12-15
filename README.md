# 草语言 Cao 2.1 · 统一原生编译器

草语言是探索自举、虚拟机和原生机器码的娱乐性编程语言。2.1 合并编译器与 CaoLink，只发行一个 cao 编译入口。普通源码和带库调用的源码共享 Cao16 解析、循环检查与中间指令。曹操是通用原生 ABI 调用，不需要为每个库增加编译器指令。

    ./linux-x64/cao build image stdlib/native/image/linux-x64/cao-seed stdlib/native/image/linux-x64/cao-seed.lock ./hello examples/sixteen.cao
    ./hello

输出 20。添加绑定表和 ABI 锁可调用标准库或已预链接的第三方库，[见完整示例](stdlib/link/DIRECT-IMAGE.md)。同一个 cao 可生成 Linux x64 ELF 与 Windows x64 EXE，构建应用时不调用 Zig、C 编译器或链接器。ARM64、RISC-V64 的带库应用和未装入种子的第三方库仍须明确使用 cao build link，没有自动回退。

- [编译器源码和自举范围](source/README.md) · [脱离外部依赖的验收标准](docs/BOOTSTRAP-DEPENDENCIES.md)
- [绑定和显式链接](stdlib/link/README.md) · [提供者 ABI](stdlib/native/PROVIDER.md) · [标准库契约](stdlib/native/SPEC.md)
- [迁移边界](docs/NO-COMPAT.md) · [CVM2](examples/vm/README.md) · [库管理器](stdlib/manager/README.md) · [MIT](LICENSE)

bootstrap/ 仅保存纯草语言编译器的自举基准，不是新入口的后端或回退。统一驱动本身仍用 C/Zig 构建，不能把纯草语言内核的自举算作新版驱动的自举。
