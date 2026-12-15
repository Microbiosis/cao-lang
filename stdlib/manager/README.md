# caolib 0.9.0：离线库管理

0.9.0 新增 [整库审计与去重](REGISTRY-DEDUP.md)：同名同版本的完整副本只保留一份，内容冲突时拒绝合并。

0.8.0 新增 [库条目的集合运算与重打包](SET-OPERATIONS.md)：交、并、差、相对补集；原有多包与单包命令仍可用。

旧版 list、verify、pack、install、lock、build、format、compact、expand 以及旧锁 CAO-LOCK 1 仍可用。从 0.7.0 起，多包工作区支持五条命令：

| 命令 | 作用 |
|---|---|
| deps-tree | 列出直接和传递依赖、版本条件及选定版本 |
| deps-lock | 解析依赖，校验包文件，写统一锁 |
| deps-check | 验证工作区、锁、依赖声明、许可证和源码 |
| deps-build | 按锁合并指定源码，生成一份 .cao |
| deps-vendor | 把锁定依赖复制到新的独立离线目录 |

## 从仓库根目录运行

    ./linux-x64/caolib deps-tree . stdlib/compute/examples/row-dot.workspace
    ./linux-x64/caolib deps-check . stdlib/compute/examples/row-dot.workspace stdlib/compute/examples/row-dot.resolved
    ./linux-x64/caolib deps-build . stdlib/compute/examples/row-dot.workspace stdlib/compute/examples/row-dot.resolved row-dot.cao
    ./linux-x64/cao row-dot.cao row-dot
    ./row-dot < stdlib/compute/testdata/row-dot.in.bin > result.bin

预期输出字节为 7A 00 00（122，状态 0）。gcd-i16 和 root-square 同样附有工作区与统一锁。其他平台用对应目录的可执行文件。生成新锁或搬运依赖包：

    ./linux-x64/caolib deps-lock . stdlib/compute/examples/row-dot.workspace row-dot-new.resolved
    ./linux-x64/caolib deps-vendor . stdlib/compute/examples/row-dot.workspace stdlib/compute/examples/row-dot.resolved vendor
    ./linux-x64/caolib deps-build vendor vendor/cao.workspace vendor/cao.resolved offline.cao

vendor 含选中的包、注册表、工作区和锁；不复制编译器或已有二进制。输出文件和目录必须是新名称。

## 声明、版本与校验

文件用 UTF-8、Tab 分列、LF 行尾，最后一行含换行。

- cao.registry：头部 CAO-REGISTRY 与版本 1。每条为 package、包名、完整 SemVer、注册表根目录下的相对路径；同一包可登记多个版本。
- 包内可选的 cao.deps：头部 CAO-DEPS 与版本 1。每条为 require、包名、版本条件。旧包没有该文件视为无声明依赖。
- .workspace：头部 CAO-WORKSPACE 与版本 1；根依赖使用 require 行，用 use、包名、类别、条目名选择需拼装的源码，顺序有意义。
- 版本条件支持精确版本、caret 和 tilde。例如 ^1.2.3 允许同一主版本下的后续版本；~1.2.3 限于 1.2.x；^0.2.3 限于 0.2.x，^0.0.3 只允许 0.0.3。预发布版必须用精确版本指定。不含通配、或条件或远程下载。
- 同一工作区每个包只选一个版本，优先试较新版本；传递冲突时回退。缺包、版本冲突、循环和缺少导出分别报错。每个注册、工作区或依赖表最多 128 条，最多选择 48 个包，回溯上限 12,000 状态。
- 统一锁固定工作区、包版本、包清单、依赖声明及各 use 条目的 SHA-256 和顺序。新版本入库不会冲掉旧锁。要更新请显式生成新锁。
- 注册表应来自可信本地目录；路径格式检查不是文件系统沙箱。预编译程序不依赖 caolib、注册表、Zig 或脚本；只有重编 caolib 本身需要 Zig。

[计算套件的依赖图](../compute/DEPENDENCIES.md) · [验证记录](../../verification/caolib-0.7.0.txt)
