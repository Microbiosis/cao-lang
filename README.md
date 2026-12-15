# 草语言 Cao 2.0 · 原生标准库 0.3.0

草语言是娱乐性编程语言项目，探索自举、虚拟机和原生机器码。新的库调用编译前端直接生成原生链接代码；链接后的 ELF/PE 在本进程内调用标准库和显式声明的第三方提供者，不运行 VM、旧宿主或协议适配器。

Linux x64 运行已经链接好的跨库示例：

    ./examples/native/bin/linux-x64/cross-library | od -An -tx1

预期为 `ab a2 00`。第一字节来自“标准库并行 → 第三方异或 → 标准库取反”，后两字节是同一程序中跨库传递的有类型整数。现行平台包括 Linux x86-64、ARM64、RISC-V64 和 Windows x64，实测范围以验收报告为准。

- [原生编译及复现](stdlib/link/README.md) · [提供者 ABI v1](stdlib/native/PROVIDER.md) · [标准库数据契约](stdlib/native/SPEC.md)
- [内核与直接自举](source/README.md) · [独立 CVM2](examples/vm/README.md)
- [纯草语言源码包管理](stdlib/manager/README.md) · [兼容移除范围](docs/NO-COMPAT.md) · [验收记录](verification/cao-native-0.3.0.txt) · [MIT 许可证](LICENSE)

原有纯草语言编译器保持小：独立 Cao16 程序和自举不依赖标准库，新库调用是工具链的单独前端和原生链接路径，不是往四字符内核里加一组服务指令。编译、链接时用 Zig 的 C 工具链，运行发行二进制不用它，也不用任何脚本。
