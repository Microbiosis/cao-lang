# 草语言 Cao 2.0 · 清理候选

草语言是一个娱乐性编程语言项目，探索自举、虚拟机和原生机器码。此候选只保留当前 Cao 16 源码、原生编译器和统一离线依赖工作流。

    ./linux-x64/cao examples/sixteen.cao ./sixteen
    ./sixteen
    ./linux-x64/caonum add u16:1000 u16:30
    ./linux-x64/caolib deps-check . stdlib/compute/examples/row-dot.workspace stdlib/compute/examples/row-dot.resolved

Linux ARM64、RISC-V 64 用对应目录；Windows x64 用 win64 目录下的 .exe。caonum 只调当前统一数值库，不需要安装旧工具。

- [编译器与直接自举](source/README.md)
- [数值库](stdlib/value/README.md) · [JSON 数值命令](stdlib/number/README.md)
- [统一库调用与变量槽引用](stdlib/interop/README.md)
- [草语言虚拟机 2.0.1](examples/vm/README.md) · [字节码样例](examples/countdown.cvm)
- [库管理器](stdlib/manager/README.md) · [计算示例](stdlib/compute/README.md)
- [迁移边界](docs/CLEAN-2.md) · [本版验收](verification/clean-2.0.txt) · [MIT 许可证](LICENSE)

运行预编译工具不依赖 Python、Zig、C 工具链或脚本；重编 Zig 实现的库管理器及 JSON 入口本身才需要 Zig。旧接口和文件可在 [上一篇完整快照](https://github.com/Microbiosis/cao-lang/tree/1f42dccf68d9eb8385724f804d998383bc563261) 找到，不是本候选依赖。
