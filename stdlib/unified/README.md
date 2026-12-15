# 草语言标准库 0.2.0：UA1 直接版

本版只接受 [UA1](SPEC.md)，方法见 [catalog.tsv](catalog.tsv)。所有服务直接链接进宿主，不启动外部库程序，不要求旧工具存在。

    u=./stdlib/unified/bin/linux-x64/cao-unified
    "$u" list
    "$u" run stdlib/unified/fragments/parallel-invert.cao > result.bin
    cmp result.bin stdlib/unified/testdata/parallel-invert.out

同一个 Cao 程序先调用并行库，再把实际结果交给字节库，输出一个原始字节 FB。源码在宿主内组装和执行，不必另启汇编器。也可运行现行 CVM2 字节码。

    "$u" serve < stdlib/unified/testdata/session.in.bin > session.out
    cmp session.out stdlib/unified/testdata/session.out.bin

用 call service.method 读取一个正文并输出 UA1 响应；用 serve 接收连续请求并保留该会话的变量。Windows 使用二进制重定向。运行该功能只需本宿主和自己的请求/源文件。

要使用方法名和类型直接生成 hosted CVM2，而不手写 UA1 帧，见 [CaoLink 编译期库调用](../link/README.md)。

## 重建

    zig cc -target x86_64-linux-musl -static -pthread -O2 -s stdlib/unified/src/*.c -o cao-unified

ARM64、RISC-V64 分别用 aarch64-linux-musl、riscv64-linux-musl；Windows 用 x86_64-windows-gnu 并去掉 -static -pthread。标准库实现是直接链接的 C 代码，不宣称是纯草语言库重写。
