# 草语言标准库

当前注册表有八个包，按职责切分：

- [cao-value](value/README.md)：36 项统一数值运算；内部片段在 value/core。另有 [caonum JSON 入口](number/README.md)。
- [组合计算示例](compute/README.md)：使用工作区和统一锁重建 GCD、开方回代、矩阵行点积。
- [变量](vars/README.md)、[函数分派](fn/README.md)、[运行时类型](types/README.md)：三种互补功能。
- [八码工具](library/README.md)：保留独立的求和、十六进制和模运算能力，不是方言兼容层。
- examples/libraries 为组合示例注册源码，无第二套数值程序。

    ./linux-x64/caolib registry-audit .
    ./linux-x64/caolib deps-tree . stdlib/compute/examples/row-dot.workspace

[管理器 2.0](manager/README.md) 只用当前工作区和统一锁，旧分立数值工具不再是安装依赖。
