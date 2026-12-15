# caolib 2.0：离线工作区与统一锁

caolib 2.0 只用 cao.registry、cao.package、.workspace 与 .resolved。不再支持旧单包锁命令和旧方言文件。

    ./linux-x64/caolib deps-tree . stdlib/compute/examples/row-dot.workspace
    ./linux-x64/caolib deps-lock . stdlib/compute/examples/row-dot.workspace row-dot-new.resolved
    ./linux-x64/caolib deps-check . stdlib/compute/examples/row-dot.workspace stdlib/compute/examples/row-dot.resolved
    ./linux-x64/caolib deps-build . stdlib/compute/examples/row-dot.workspace stdlib/compute/examples/row-dot.resolved row-dot.cao
    ./linux-x64/cao row-dot.cao row-dot

deps-vendor 生成锁定的离线依赖目录。list、pack、verify、install 处理单包。format、expand、compact 只处理当前 .cao 文件。

[集合运算](SET-OPERATIONS.md) · [注册表去重](REGISTRY-DEDUP.md) · [跨包依赖](../compute/DEPENDENCIES.md)
