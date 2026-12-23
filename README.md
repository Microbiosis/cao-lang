# 草语言 Cao 2.5.1 · 原生编译器

草语言是探索自举、虚拟机和原生机器码的娱乐性编程语言。普通 Cao16 源码可用纯草语言内核直接生成机器码。例如在 Linux x86-64：

    ./bootstrap/linux-x64/cao linux-x64 examples/sixteen.cao ./hello
    ./hello

输出 20。带库源码用 `曹操` 表示原生 ABI 调用，按绑定文件选择库方法。

## Linux x86-64 原生工具链

[原生入口](native-toolchain/driver/README.md) 从草语言源码构建标准库应用，也支持锁定的 Linux x86-64 ELF 提供者或草语言机器码文本提供者。锁生成、ABI 与对象校验、符号和重定位、应用镜像写出均可走草语言工具，不需要 C 构建桥或系统链接器。没有旧入口自动回退。
独立验收可按[原生 SDK 双代重建](verification/linux-x64-sdk-replay/README.md)从源码复查 81 个 Linux x86-64 构建产物。

- [编译器源码和自举范围](source/README.md) · [脱离外部依赖的验收标准](docs/BOOTSTRAP-DEPENDENCIES.md)
- [算术、张量与几何标准库](stdlib/native/SPATIAL.md) · [绑定和显式链接](stdlib/link/README.md) · [提供者 ABI](stdlib/native/PROVIDER.md) · [标准库契约](stdlib/native/SPEC.md)
- [迁移边界](docs/NO-COMPAT.md) · [CVM2](examples/vm/README.md) · [库管理器](stdlib/manager/README.md) · [MIT](LICENSE)

发布包自带完整性工具。进入包根目录运行 `./linux-x64/cao verify-dist SHA256SUMS`，无需安装 `sha256sum` 或运行脚本；Windows 用 `.\win64\cao.exe`。还可用 `cao sha256 FILE` 对单个文件生成 SHA-256。

发行目录的 `cao` 是独立校验工具，不是原生 SDK 的构建依赖。跨目标机器码后端不等于在各宿主完成自举；ARM64、RISC-V64、Windows 的完整带库 SDK 不在本轮自举范围内。库管理器另有自己的构建依赖。

## Windows x64 实机验收

在 Windows x64 原生环境下，草语言编译器从源码连续重建三轮，G0 至 G3 的 EXE 逐字节一致，最后一代编出的示例实跑输出 `20`。CVM2 直接运行及完整嵌套均输出 `321`。详见 [Windows 实机验收记录](verification/windows-x64-native-acceptance.txt)。这验证的是编译器与虚拟机，不包括完整带库 SDK；后者仍只在 Linux x86-64 闭环。

受限的 [Windows 带库工作区构建](verification/win64-coff-workspace.txt) 也已接入 `caolib deps-exe`，从已锁工作区及显式提供的 ABI、COFF 生成 PE。此前受限的原生总入口已在真实 Windows x64 上验收；最新 REL32_1 至 REL32_5、最多 64 个短名或长名符号及代码/只读数据混合重定位扩展也接入这条原生构建链，已通过 Linux Win64 ABI 实跑，尚未在真实 Windows OS 上复验。仍不等于通用 COFF 或完整库管理器自举。

Linux x86-64 支持最多四个分别验锁的 ELF 对象，见[原生驱动](native-toolchain/driver/README.md)。二、三、四对象入口和 `caolib deps-exe` 都可处理同一提供者 ABI 下合计 16384 字节的代码、只读数据和对齐填充，不经旧文本转换。只读数据节支持 [PC32／PC64 相对地址表](verification/ro-relocations/README.md)。[独立 ELF 可执行入口](verification/four-object-large/README.md)可分开映射代码 RX、只读数据 R--，并支持[独立可写数据和零填充 BSS](verification/linux-x64-writable/README.md)。普通带库构建也可使用[跨对象可写数据](verification/linux-x64-bound-writable/README.md)。

Linux x86-64 的[普通带库构建](verification/dynamic-versioned/README.md)可追加 `--shared PATH.so`，从共享库运行时元数据自动匹配最多 8 个动态导入（函数和数据合计，不依赖 ELF 节表）。支持 ELF PIC 代码直接读写 DSO 导出的数据，以及 GNU 符号版本（例如 `name@VER`）；运行时仍由系统加载器装载共享库。

ARM64 和 RISC-V64 的实验入口已能在各自架构的 QEMU 下生成并核验源码快照、ABI 和对象三项锁，再链接并运行同一对象内的调用。范围仅限一个 ABI 与一种 PREL32 重定位，见[绑定验收](verification/armrv-bound-lock/README.md)，不是完整 SDK。

实验性的 [ARM64/RISC-V64 双对象链接](verification/armrv-pair/README.md) 让应用和提供者分别验锁，再解析跨对象 PREL32 引用并生成可执行文件；两种架构都在 QEMU 实跑。仍限单一 ABI 和一条跨对象重定位。

[ARM64/RISC-V64 三对象链接](verification/armrv-trio/README.md) 另行验锁应用、原生标准库 `number.uadd` 和第三方提供者，处理两条真实的跨对象重定位。库管理器也可从已锁定工作区生成三个新对象锁并链接应用，见[一键构建](stdlib/manager/README.md)。实验性的[原生首次构建](verification/workspace-replay/README-target.md#first-locked-object-build)不需要预先生成锁文件，可一次解析依赖、加锁和链接。实验入口也支持 ARM64 CALL26、RISC-V64 JAL 直接调用、第三方库直接调用标准库及单个提供者常量的只读分段；仍不是完整 SDK。
