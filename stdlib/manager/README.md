# caolib 2.0：纯草语言源码包的离线工作区

使用 cao.registry、cao.package、.workspace 与 .resolved。校验包、固定源码哈希并离线拼装。当前登记的 `cao-source` 含一个单指令的可组合源码片段：

    ./linux-x64/caolib verify stdlib/source
    ./linux-x64/caolib deps-tree . stdlib/source/examples/emit-cell.workspace
    ./linux-x64/caolib deps-check . stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved
    ./linux-x64/caolib deps-build . stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved snippet.cao

deps-vendor 生成锁定的离线依赖目录。list、pack、verify 和 install 处理清单内源文件。库调用编译使用 [CaoLink ABI 锁](../link/README.md)，工具不互相代办，也没有运行时兼容回退。

[集合运算](SET-OPERATIONS.md) · [注册表去重](REGISTRY-DEDUP.md)
