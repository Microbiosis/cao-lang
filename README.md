# 草语言 Cao 2.0 · 原生源码调用版

草语言是娱乐性编程语言项目，探索自举、虚拟机和原生机器码。现行原生目标可直接编译带库调用的 `.cao` 源码：普通字对编译为字节纸带和原生循环；`曹操` 是一个通用的库入口，可在循环和分支里静态绑定内建或第三方方法。

    ./stdlib/link/bin/linux-x64/cao-link build zig . x86_64-linux-musl ./out-cao examples/native/cross-library.cao examples/native/cross-library.caobind examples/native/provider/lab
    ./out-cao/cao-program < examples/native/cross-library-on.bin | od -An -tx1

期望 `86 06 FF FF`。也可直接运行发行包的 `examples/native/bin/<平台>/cross-library`（Windows 加 `.exe`），不依赖 Zig 或脚本。

- [源码调用、一步构建和示例](stdlib/link/README.md) · [提供者 ABI v1](stdlib/native/PROVIDER.md) · [标准库数据契约](stdlib/native/SPEC.md)
- [内核与直接自举](source/README.md) · [独立 CVM2](examples/vm/README.md) · [纯草语言源码包管理](stdlib/manager/README.md)
- [兼容移除范围](docs/NO-COMPAT.md) · [本版本验收](verification/cao-source-native.txt) · [MIT 许可证](LICENSE)

原生目标经过单独的 CaoLink 前端，用 C/Zig 静态链接；它不是纯草语言编译器的完整原生自举。纯草语言内核、旧的 36 条基础指令、自举种子和独立 CVM2 保持原样。标准库和第三方库都在同一进程原生运行，无协议适配和 VM 回退。
