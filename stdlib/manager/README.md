# caolib 2.0：离线工作区与统一锁

使用 cao.registry、cao.package、.workspace 与 .resolved。校验包、固定源码哈希并离线拼装，不替应用选择运行协议。

    ./linux-x64/caolib verify stdlib/unified
    ./linux-x64/caolib deps-tree . stdlib/unified/examples/parallel-invert.workspace
    ./linux-x64/caolib deps-check . stdlib/unified/examples/parallel-invert.workspace stdlib/unified/examples/parallel-invert.resolved
    ./linux-x64/caolib deps-build . stdlib/unified/examples/parallel-invert.workspace stdlib/unified/examples/parallel-invert.resolved ua-client.cao
    ./stdlib/unified/bin/linux-x64/cao-unified run ua-client.cao

deps-vendor 生成锁定的离线依赖目录。list、pack、verify 和 install 处理清单内源文件；管理器不是标准库运行依赖。

[集合运算](SET-OPERATIONS.md) · [注册表去重](REGISTRY-DEDUP.md)
