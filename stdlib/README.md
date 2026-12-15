# 草语言标准库

只发行 [原生 ABI v1](native/PROVIDER.md) 和 [标准库 0.3.0 数据契约](native/SPEC.md)。数值、类型、协程、异步与并行服务直接链接进原生程序。第三方提供者通过同一 ABI 注册，不需要修改编译器内部的方法表。

[库调用编译前端](link/README.md) 锁定和检查 ABI 声明。独立的 [caolib](manager/README.md) 管理纯草语言源码片段，不负责原生链接或兼容旧协议。
