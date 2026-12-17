# caolib 2.0：纯草语言源码包的离线工作区

使用 cao.registry、cao.package、.workspace 与 .resolved。校验包、固定源码哈希并离线拼装。当前登记的 `cao-source` 含一个单指令的可组合源码片段：

    ./linux-x64/caolib verify stdlib/source
    ./linux-x64/caolib deps-tree . stdlib/source/examples/emit-cell.workspace
    ./linux-x64/caolib deps-check . stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved
    ./linux-x64/caolib deps-build . stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved snippet.cao

deps-vendor 生成锁定的离线依赖目录。list、pack、verify 和 install 处理清单内源文件。库调用编译继续使用 [CaoLink ABI 锁](../link/README.md)，没有运行时兼容回退。

[集合运算](SET-OPERATIONS.md) · [注册表去重](REGISTRY-DEDUP.md)

## 一条命令构建可执行文件（Linux x86-64）

`deps-exe` 使用已有的 `.resolved`：先校验工作区、包清单及源文件，再按工作区顺序拼装源码，并调用指定 SDK 的原生编译入口；不改锁，不需要网络或脚本，不会覆盖已有输出。SDK 目录必须来自可信的发行包。普通程序例如：

```sh
./linux-x64/caolib deps-exe . stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved . ./emit-cell
```

已有绑定的程序把绑定文件放在最后，交给同一个原生 SDK 入口：

```text
caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE BINDING
caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE BINDING ABI ABI_LOCK PROVIDER_TEXT OBJECT_LOCK
caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE BINDING --provider-object ABI ABI_LOCK PROVIDER_ELF OBJECT_LOCK
```

绑定首行需锁定**拼装后的整个源码**，第三方 ABI 与对象锁也须预先准备；命令不会为修改过的输入自动重签。绑定和第三方限制与[原生驱动](../../native-toolchain/driver/README.md)相同。普通程序与带库程序分别走原生编译器和原生带库驱动，两个子进程均以空 PATH 搜索环境运行。不支持此入口的平台不会回退。caolib 本身仍由 Zig 构建，不算作草语言 SDK 的自举产物。

使用新版 Linux x86-64 SDK 时，也可让同一工作区一次构建带两个、三个或四个第三方 ELF 对象的应用：

```text
caolib deps-exe REGISTRY WORKSPACE LOCK SDK NEW_EXE BINDING --provider-objects ABI ABI_LOCK A A_LOCK B B_LOCK [C C_LOCK [D D_LOCK]] ENTRY
```

依赖锁先由管理器校验，各份对象按数量交给 SDK 的 `--native-bound-two` 、`--native-bound-three` 或 `--native-bound-four` 入口分别验锁并链接。各份对象属于同一个提供者 ABI，不是多个独立包；该命令不会自动重写锁。链接仍受 SDK 当前支持范围限制：每个对象支持一个 RX 代码节与至多一个只读数据节（各自对齐 1、2、4、8 或 16 字节），合计不超过 255 字节。PC32 可跨对象引用只读数据，PLT32 只允许指向代码。只读数据暂与代码同属 RX 段。管理器由 Zig 构建，执行此流程不需要 Zig，也不代表管理器已经自举。
