# 草语言编译器源码和自举

compiler.cao 是用 Cao16 编写的纯草语言编译内核。发布的 cao 是包含原生库绑定和直接机器码后端的统一驱动。两者要分开验证：

1. 统一驱动在空 PATH 下将 compiler.cao 编成可运行的 x86-64 原生编译器，不调用 Zig 或链接器。
2. 用该产物重编 compiler.cao，得到 G1；G1 再编 G2，G2 再编 G3。
3. G1–G3 是纯草语言内核，不包含宿主侧锁解析、原生库绑定和静态链接驱动。发行的完整驱动和运行时种子重建仍需 C/Zig。

Linux x86-64：

    ./linux-x64/cao build image stdlib/native/image/linux-x64/cao-seed stdlib/native/image/linux-x64/cao-seed.lock ./cao-core source/compiler.cao
    ./cao-core --bootstrap x64 source/compiler.cao ./cao-g1
    ./cao-g1 source/compiler.cao ./cao-g2
    ./cao-g2 source/compiler.cao ./cao-g3
    cmp ./cao-g1 ./cao-g2
    cmp ./cao-g2 ./cao-g3

bootstrap/ 下的四平台纯草语言二进制只供维护者明确调用和复核。统一驱动不会调用它们，也不包含旧四字符引导源码。
