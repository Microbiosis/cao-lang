# 链接第三方提供者

使用[原生调度入口](../../native-toolchain/driver/README.md)的 `--native-bound --provider-object` 模式。当前验收范围为 Linux x86-64 单个锁定 ELF 提供者。提供者须满足原生 ABI、静态 RX/RO 节和本地 PC32／PLT32 重定位约束。旧 C 链接入口已移除。

ABI 锁与 ELF 对象锁必须对应提供者，修改对象后旧锁会拒绝构建。CBP8 由草语言核验 ABI、锁和对象，再直接写出镜像；不调用 C 构建桥。原生锁生成步骤见驱动说明。
