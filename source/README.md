# 编译器源码和直接自举

compiler.cao 是四个目标共用的多行 Cao 16 主源码。用本版预编译 Cao 直接生成下一代：

    ./linux-x64/cao source/compiler.cao ./cao-g1
    ./cao-g1 source/compiler.cao ./cao-g2
    ./cao-g2 source/compiler.cao ./cao-g3
    cmp ./cao-g1 ./cao-g2
    cmp ./cao-g2 ./cao-g3

其他目标用对应目录的 Cao；Windows 用 win64\cao.exe。本版不再带专供旧编译器使用的四字符引导源码。仍需一份当前版 G0 可执行文件，不能从空白机器自举。seed/ 的汇编是底层源码溯源；正常构建不调用汇编器、C、LLVM 或 Zig。四个基础字符本身仍是 Cao 16 的有效指令。
