# ARM64 / RISC-V64：CMR1 容器数量与选中对象解耦

本页记录容器数量解耦的历史版本；后续 [选中对象动态向量](../armrv-selected-vector/README.md) 取消链接器的 16 选中对象上限，[工作区角色向量](../armrv-workspace-role-vector/README.md) 取消独立自动发现角色的固定 16 上限。

provider_bundle 原来直接以 14 个提供者侧对象槽限制 CMR1 的成员总数。
但普通 GNU/BSD ar 容器只是候选 ELF 的载体；没有被提取的归档成员不
占用最终链接槽。这让包含许多独立归档的正常复合对象过早被拒绝。

新版先检查 CMR1 声明的成员数不超过 (payload_bytes-8)/68，
即每个成员必须拥有至少 4 字节长度和 64 字节内容。仍逐一验证所有
成员、准确的边界、归档 framing 与 ELF 结构，防止截断、越界、伪造
计数及后置多余数据；不是简单提高常量，也不跳过未选中成员的检查。

显式 ELF 解析前独立检查提供者侧最多 14 个槽；递归提取每个候选前
独立检查包括 APP 和 STANDARD 的 16 个选中对象上限。原始文件 U32
长度，归档索引、符号顺序及 ABI 均不变。原来的 CBL3 锁字节和可运行
映像不变。原生自动发现的工作区/CMS1 生产者仍有 16 个独立角色约束，
本轮不声称将其解除。三角色工作区可以由第三个 Cao 源直接发射 CMR1。

开发参考 C/汇编用于核对发行字节；目标工具由独立的匹配目标 Cao
编译器双代重建。QEMU-user 是匹配指令集的验证环境，不是实体硬件。

## 直接和正式工作区验收

[直接验收](containers-direct.json)：两目标分别测试 3、14、15、17、64、
1024 个原始 CMR1 成员，最大案例含 1023 个归档容器。只有五个 ELF
对象进入最终映像；原先紧凑的三个成员与全部新案例产物逐字节一致，
每个目标实际运行 9+10+5=24；旧链接器对超过 14 成员的合法包明确拒绝。
保留 16 个选中对象正例，17 个选中对象和 15 个显式提供者 ELF 拒绝，
并校验恶意长度、错误计数、截断、尾部数据和锁摘要篡改。

相同 14 成员输入的五对交错 CPU 中位时间（含 QEMU 宿主进程）：
ARM64 19.931→16.370 ms，RISC-V64 10.803→13.885 ms；各自 RSS 中位均为
22,080 KiB。这是带并行负载的短测试，结果有升有降；改进目标是容量
与正确性，不据此主张性能提升。

[正式三角色工作区](containers-managed.json)：第三个 Cao 源实际产生
17 成员的原始 CMR1，ARM64 和 RISC-V64 均经原生 fresh/reviewed 和
caolib author/reviewed 真实构建；帧、映像完全一致，9+10+5=24（含提供者
加 5），同长度对象篡改和源篡改均拒绝发布。空 PATH。

## 回归与源码重建

[52 项直接链接](direct-regression.json)、[历史锁](legacy.json)、
[宽 CBL3](wide-cbl3.json)、[宽 CMR1](wide-cmr1.json)、
[宽对象](wide-object.json)、[动态加载池](pools.json)、
[高计数符号](indexed-symbols.json)、[重定位索引](reloc-index.json)、
[区间索引](interval-index.json)、[归档索引](archive-index.json)、
[归档按需](demand.json)；[自动归档/管理重放](archive-managed.json)、
[高需求管理](demand-managed.json)、[宽对象管理](wide-object-managed.json)、
[动态池管理](pools-managed.json) 均通过。
[两目标原生包构建](native-package.log) 实跑65，包升级2→3，
旧锁精确重放，逐目标7项拒绝；[x64 40项工作区](x64-workspace.json)、
[25项链接](x64-link.json) 通过。[精确复用核验](sdk-reuse.json) 核对
四目标编译器双代、36个未改变的 ARM/RV SDK 双代产物、x64 85+24
个双代产物和 Win64 12 个发行产物。

[ARM64 线代](arm64-linalg.json)及[RISC-V64 线代](riscv64-linalg.json)
各 1962 次对照（包括库和提供者版本升级、旧锁）通过。
[匹配目标双代重建](dual-rebuild.json)：140 个真实 Cao 源码块
（ARM64 每代32、RISC-V64 每代38）分别由目标编译器编译并执行，
两代链接器和官方原生解码器、独立参考及发行文件逐字节一致。
本轮未改变普通编译器、ABI 或 Windows 工具；没有新的 Windows OS
或实体 ARM64/RISC-V64 测试。
