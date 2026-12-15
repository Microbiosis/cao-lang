# 计算示例依赖

    当前组合示例 → cao-compute（组合片段）及 cao-core（内部运算片段）
    统一数值入口 caonum → stdlib/value/bin 的 CA 01 原生工具
    项目 .workspace + .resolved → caolib deps-build → Cao 源码 → 原生代码

cao-core 在 stdlib/value/core，收纳直接重建所需的运算与协议片段。旧独立数值库的安装目录已不再需要。预编译运算可独立运行，不读取注册表或库管理器。

catalog.tsv 列出八个当前包；dependencies.tsv 列出三项示例的每个锁定阶段。示例的专用帧与 [统一数值格式](../value/README.md) 是不同用途。
