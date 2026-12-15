# 草语言 Cao 2.0 · 标准库直接版

草语言是一个娱乐性编程语言项目，探索自举、虚拟机和原生机器码。当前标准库只发布统一的 UA1 接口。数值、类型、协程、管道、异步与数据并行服务直接链接进同一宿主，不生成其他库协议帧、不启动旧程序、不依赖旧工具目录。

    ./stdlib/unified/bin/linux-x64/cao-unified list
    ./stdlib/unified/bin/linux-x64/cao-unified run stdlib/unified/fragments/parallel-invert.cao > result.bin
    cmp result.bin stdlib/unified/testdata/parallel-invert.out

基础编译与自举不依赖标准库：

    ./linux-x64/cao examples/sixteen.cao ./sixteen
    ./sixteen

- [编译期通用库调用（CaoLink）](stdlib/link/README.md)
- [标准库用法](stdlib/unified/README.md) · [唯一公共格式 UA1](stdlib/unified/SPEC.md) · [方法目录](stdlib/unified/catalog.tsv)
- [内核与直接自举](source/README.md) · [原生虚拟机 CVM2](examples/vm/README.md)
- [离线工作区与锁](stdlib/manager/README.md) · [当前验收](verification/cao-ua-direct.txt)
- [旧格式移除范围](docs/NO-COMPAT.md) · [MIT 许可证](LICENSE)

不改变独立 ELF/PE 的指令语义，也不向它们追加 FFI。需要库调用的草语言源码用统一宿主的 hosted 配置，使用现行 CVM2 执行字节码。运行预编译工具不需要 C、Zig、Python 或脚本。
