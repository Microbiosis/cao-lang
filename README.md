# 草语言 Cao 2.5.1 · 原生编译器

草语言是探索自举、虚拟机和原生机器码的娱乐性编程语言。普通 Cao16 源码可用纯草语言内核直接生成机器码。例如在 Linux x86-64：

    ./bootstrap/linux-x64/cao linux-x64 examples/sixteen.cao ./hello
    ./hello

输出 20。带库源码用 `曹操` 表示原生 ABI 调用，按绑定文件选择库方法。

## Linux x86-64 原生工具链

[原生入口](native-toolchain/driver/README.md) 从草语言源码构建标准库应用，也支持锁定的 Linux x86-64 ELF 提供者或草语言机器码文本提供者。锁生成、ABI 与对象校验、符号和重定位、应用镜像写出均可走草语言工具，不需要 C 构建桥或系统链接器。没有旧入口自动回退。

- [编译器源码和自举范围](source/README.md) · [脱离外部依赖的验收标准](docs/BOOTSTRAP-DEPENDENCIES.md)
- [算术、张量与几何标准库](stdlib/native/SPATIAL.md) · [绑定和显式链接](stdlib/link/README.md) · [提供者 ABI](stdlib/native/PROVIDER.md) · [标准库契约](stdlib/native/SPEC.md)
- [迁移边界](docs/NO-COMPAT.md) · [CVM2](examples/vm/README.md) · [库管理器](stdlib/manager/README.md) · [MIT](LICENSE)

发布包自带完整性工具。进入包根目录运行 `./linux-x64/cao verify-dist SHA256SUMS`，无需安装 `sha256sum` 或运行脚本；Windows 用 `.\win64\cao.exe`。还可用 `cao sha256 FILE` 对单个文件生成 SHA-256。

发行目录的 `cao` 是独立校验工具，不是原生 SDK 的构建依赖。跨目标机器码后端不等于在各宿主完成自举；ARM64、RISC-V64、Windows 的完整带库 SDK 不在本轮自举范围内。库管理器另有自己的构建依赖。

## Windows x64 实机验收

在 Windows x64 原生环境下，草语言编译器从源码连续重建三轮，G0 至 G3 的 EXE 逐字节一致，最后一代编出的示例实跑输出 `20`。CVM2 直接运行及完整嵌套均输出 `321`。详见 [Windows 实机验收记录](verification/windows-x64-native-acceptance.txt)。这验证的是编译器与虚拟机，不包括完整带库 SDK；后者仍只在 Linux x86-64 闭环。

Linux x86-64 支持最多四个分别验锁的 ELF 对象，见[原生驱动](native-toolchain/driver/README.md)；仍限同一提供者 ABI，代码和只读数据总计不超过 255 字节（含对齐填充）。
