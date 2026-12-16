# 草语言 Cao 2.5.1 · 原生编译器

草语言是探索自举、虚拟机和原生机器码的娱乐性编程语言。普通 Cao16 源码可用纯草语言内核直接生成机器码。例如在 Linux x86-64：

    ./bootstrap/linux-x64/cao linux-x64 examples/sixteen.cao ./hello
    ./hello

输出 20。带库源码用 `曹操` 表示原生 ABI 调用，按绑定文件选择库方法。

## 原生工具链阶段版（尚未完整自举）

[Linux x86-64 原生入口](native-toolchain/driver/README.md) 可构建仅依赖标准库的程序，也可使用已锁定的 Linux x86-64 ELF 或草语言机器码文本提供者。标准库构建不调用 C 桥；第三方路径的 ELF 布局、入口、重定位和拼装由草语言调度，但 ABI 复核及最后镜像交接暂仍使用 C 桥。旧 C 启动器和旧式 C 生成、链接入口已移除，不会自动回退。

- [编译器源码和自举范围](source/README.md) · [脱离外部依赖的验收标准](docs/BOOTSTRAP-DEPENDENCIES.md)
- [算术、张量与几何标准库](stdlib/native/SPATIAL.md) · [绑定和显式链接](stdlib/link/README.md) · [提供者 ABI](stdlib/native/PROVIDER.md) · [标准库契约](stdlib/native/SPEC.md)
- [迁移边界](docs/NO-COMPAT.md) · [CVM2](examples/vm/README.md) · [库管理器](stdlib/manager/README.md) · [MIT](LICENSE)

发布包自带完整性工具。进入包根目录运行 `./linux-x64/cao verify-dist SHA256SUMS`，无需安装 `sha256sum` 或运行脚本；Windows 用 `.\win64\cao.exe`。还可用 `cao sha256 FILE` 对单个文件生成 SHA-256。

发行目录的 `cao` 保留哈希、锁和分发校验；普通编译与带库构建使用上面的入口。完整工具链尚未从草语言独立重建，库管理器另有自己的构建依赖。
