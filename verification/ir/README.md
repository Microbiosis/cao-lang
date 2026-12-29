# 带库编译的中端 IR 验收

本目录验证 `source/tools/native-primitive-fold.cao` 的标量归约、方向保留及边界语义。
开发生成器只用于重现可审阅的 Cao16 源码；发行 SDK 直接从该 Cao 源码重建。

```sh
python3 -B verification/ir/build-fold.py /tmp/fold.cao
cmp /tmp/fold.cao source/tools/native-primitive-fold.cao
env -i PATH=/nonexistent ./bootstrap/linux-x64/cao /tmp/fold.cao /tmp/fold
cmp /tmp/fold native-toolchain/linux-x64/native-primitive-fold
```

规范化对照用穷举标量短序列、全部短操作组合、移动分段、模 256 的进位和
确定性随机序列，分别运行 Linux x64、ARM64/RISC-V64 QEMU 和 Linux Win64 ABI
工具。另验证独立输入结束、非法字节与循环/I/O/ABI 调用边界。

```sh
cc -O2 -fPIE -pie verification/fixtures/win64-coff-provider/pe-abi-harness.c -o /tmp/pe-runner
python3 -B verification/ir/verify-fold.py --qemu-dir /absolute/qemu-user/bin \
  --pe-runner /tmp/pe-runner --baseline-fold /absolute/previous/native-toolchain/linux-x64/native-primitive-fold
python3 -B verification/ir/benchmark-fold.py /absolute/previous --receipt /tmp/benchmark.json
```

基线为精确的上一发行版。性能验收交错运行新旧源码降级与完整带库构建（实际执行
标准库及第三方库），分别报告 IR 数量、机器码帧大小、最终镜像大小、耗时和
Linux `wait4` 单进程峰值 RSS；固定填充的最终 ELF 大小可能不随机器码缩减而变化。
同时测量原版张量几何和第三方示例，避免根据人为构造的消除场景推断普遍性能。
Windows ABI 测试不等同于真实 Windows OS 验收。

## UTF-8 前端

`build-decode.py` 从既有指令表生成共享 UTF-8 前缀决策树源码，37 种合法字符对和
词法规则保持不变。`verify-decode.py` 独立检查 256 种字符对、字节变异、截断、空白及长流。

```sh
python3 -B verification/ir/build-decode.py /tmp/decode.cao
cmp /tmp/decode.cao source/tools/native-source-decode.cao
python3 -B verification/ir/verify-decode.py --qemu-dir /absolute/qemu-user/bin --pe-runner /tmp/pe-runner
python3 -B verification/ir/benchmark-decode.py /absolute/previous --receipt /tmp/decode-benchmark.json
```

测量解码、完整降级和带库构建的中位耗时、峰值 RSS、IR 与最终 ELF。基线与候选的
primitive、IR 及最终 ELF 一致；普通独立编译器未改动。

## 源码到规范 IR 融合

Linux x86-64 带库编译使用单一源码到规范 IR 阶段，协议见 [NATIVE-SOURCE-IR](../../source/tools/NATIVE-SOURCE-IR.md)。使用 `verify-source-ir.py --qemu-dir ... --pe-runner ... --receipt ... --budget-edge` 对照独立规范 IR oracle、两种内部模式、词法拒绝与预算边界。使用 `verify-fused-bound.py G2 --receipt ...` 从实际重建工具验证正式带库入口及旧阶段移除后的行为。独立解码和归约工具用于语义诊断。

Linux x64 [双代源重建](source-ir-dual-rebuild.json)与[完整回归](source-ir-sdk-regression.json)
覆盖 84 个链接 SDK 产物、24 个工作区产物、4 个动态工具产物（各代字节一致），
25 个链接和 32 个工作区验收配置。实测 [五组交错基准](source-ir-benchmark.json)：
混合源码到规范 IR 中位时间 0.7991 s → 0.4450 s，4 MiB 预算边界降级
6.9511 s → 4.5942 s；完整带库构建的不同样例有升有降，不能据此宣称整体提速。

## 源码直接生成结构化 IR

`build-source-ir.py --plan` 生成正式 Linux x86-64 带库降级的 [native-source-plan](../../source/tools/NATIVE-SOURCE-PLAN.md)，解析、展开、归约及绑定/循环检查合一，输出与旧语义对照一致的 A4/A7 骨架。

[四目标对照](source-plan-acceptance.json)和[双代重建](source-plan-dual-rebuild.json)覆盖 85 个链接 SDK 及 24 个工作区产物、四个动态工具产物。[完整 SDK 回归](source-plan-sdk-regression.json)通过 25 个链接及 32 个工作区配置，19,580 次常规数值对照。实际 [降级边界](source-plan-boundary-acceptance.json) 和 [正式带库构建](source-plan-official-bound-acceptance.json) 另行验收。

正式路径中被合并的两份源文件合计 269203 字节，新阶段 224392 字节（减少 16.6%），诊断工具仍保留。五组交错[实测](source-plan-benchmark.json)：混合源码的解析至骨架阶段中位耗时 0.2078 s → 0.0279 s，完整降级 0.8938 s → 0.7444 s；张量和第三方例子的阶段分别缩短 55.6% 和 32.5%。清零压力样例该阶段增加 23.6%，完整降级基本不变。完整带库构建的三个样例分别约 −1.0%、+3.9%、+0.5%，不宣称普遍提速。

```sh
python3 -B verification/ir/verify-source-plan.py --baseline PRIOR --qemu-dir QEMU_BIN_DIR --pe-runner PE_RUNNER --receipt /tmp/plan.json --budget-edge
python3 -B verification/ir/verify-lower-plan.py PRIOR --receipt /tmp/lower.json
python3 -B verification/ir/benchmark-source-plan.py PRIOR --receipt /tmp/benchmark.json --pairs 5
```

## 结构化 IR 决策分派精简

UTF-8 决策树直接消费比较残值，合并原有的双标志分派；完整 16 格移动直接输出对应规范位移，并保留此前同向余量。生成的 `native-source-plan.cao` 从 224392 字节缩至 201292 字节（减少 10.3%），37 种合法指令、IR 格式及固定大小发行镜像不变。

[交错实测](plan-dispatch-benchmark.json)以此前融合阶段为基线，六组源代码至骨架及降级对照、三组真实带库程序的 ELF 和运行输出完全一致。完整张量与第三方示例中位构建时间分别下降 6.2% 和 3.1%，清零压力例增加约 0.5%；阶段耗时有升有降，不代表全面提速。

```sh
python3 -B verification/ir/verify-plan-dispatch.py --baseline PRIOR --qemu-dir QEMU_BIN_DIR --pe-runner PE_RUNNER --receipt /tmp/dispatch.json --budget-edge
python3 -B verification/ir/benchmark-plan-dispatch.py PRIOR --receipt /tmp/dispatch-benchmark.json --pairs 5
```

[四目标对照](plan-dispatch-acceptance.json)涵盖两种预算模式各 73760 条骨架记录、565 项非法输入及 160 个完整位移余量组合，Linux x64 的 [实际降级边界](plan-dispatch-boundary-acceptance.json)另行验证。[双代源重建](plan-dispatch-dual-rebuild.json)中 85 个链接产物及 24 个工作区产物各代一致，8 个跨目标阶段产物亦一致。[正式带库入口](plan-dispatch-official-bound-acceptance.json)与[完整 SDK 回归](plan-dispatch-sdk-regression.json)通过 57 个配置及至少 19580 次数值对照。ARM/RISC-V 使用 QEMU，Windows 使用 Linux Win64 ABI 测试。


## 复合指令内待归约状态分析

`native-source-plan.cao` 生成阶段跟踪单个 UTF-8 解析叶内部的待归约状态，省去已知空单元的重复刷新；条件阈值刷新保留未知状态。生成源码从 201292 字节缩减为 139707 字节（减少 30.6%），指令数从 30452 减为 21215；发行镜像大小、语法和规范 IR 不变。

[交错基准](plan-liveness-benchmark.json)中七个阶段样例及三个正式带库构建的输出与上一版本一致。混合源码至骨架耗时下降约 3.0%，复合指令压力例增加约 5.0%；完整张量、第三方、清零压力构建分别约 +8.7%、−4.8%、−0.5%。本次主要收益为编译阶段结构简化，不宣称整体提速。

```sh
python3 -B verification/ir/verify-plan-dispatch.py --baseline PRIOR --qemu-dir QEMU_BIN_DIR --pe-runner PE_RUNNER --receipt /tmp/liveness.json --budget-edge --leaf-liveness
python3 -B verification/ir/benchmark-plan-dispatch.py PRIOR --receipt /tmp/benchmark.json --pairs 5 --compound-heavy
```

[四目标及复合指令入态对照](plan-liveness-acceptance.json)、[降级边界](plan-liveness-boundary-acceptance.json)、[双代重建](plan-liveness-dual-rebuild.json)、[正式带库入口](plan-liveness-official-bound-acceptance.json)和[完整 SDK 回归](plan-liveness-sdk-regression.json)记录本轮验收。ARM/RISC-V 使用 QEMU，Windows 为 Linux Win64 ABI 测试。

## 结构化 IR 的内部单元布局

按 Cao16 的 16、8、1 格移动指令编码成本重排 35 个逻辑四格块。复制和比较的临时格、操作码及符号扩展常量保持隔离。源码生成器不改变运行状态数、语法或 A4/A7 骨架语义。移动指令 13,428 → 8,893（减少 33.8%），总指令 21,215 → 16,680（减少 21.4%），源码 139,707 → 108,147 字节（减少 22.6%），固定大小发行镜像不变。

[五组交错基准](plan-tape-layout-benchmark.json)以精确上一发行版为基线。七组降级结果、三组正式带库构建及运行输出相同。移动压力解析阶段中位时间减少 25.7%；混合、清零、复合指令和精确预算样例的解析时间分别增加约 3.8%、4.4%、17.0% 和 10.8%。完整降级六组时间下降约 2.8%–5.5%，混合例增加约 3.0%。完整带库张量、第三方、清零压力构建分别约 −1.4%、−1.7%、+1.2%；峰值 RSS 不变。本轮收益主要是指令与源码精简，不能宣称全面提速。

[四目标语义对照](plan-tape-layout-acceptance.json)、[实际降级边界](plan-tape-layout-boundary-acceptance.json)、[双代源码重建](plan-tape-layout-dual-rebuild.json)、[正式带库路径](plan-tape-layout-official-bound-acceptance.json)及[完整 SDK 回归](plan-tape-layout-sdk-regression.json)提供验收回执。ARM/RISC-V 使用 QEMU，Windows 为 Linux Win64 ABI 测试。

## 比较状态局部化

`native-source-plan` 比较临时状态复用每个四格块的 +2 格：`草曹` 复制比较值同时清零该格，匹配标志在进入回调前消费。共享比较标志不再进入正式解析路径；诊断路径不变。生成指令 16,680 → 15,845（减少 5.0%），源码 108,147 → 103,284 字节（减少 4.5%）。原生编译器、源码语法、ABI 与 A4/A7 骨架语义不变。

独立验证实际生成器的比较函数，遍历 65,536 种字节与常量组合，包含同一块嵌套比较、临时格清零及原格保留：`python3 -B verification/ir/verify-plan-local-compare.py --receipt RECEIPT`。另通过四目标规范骨架、实际降级边界、正式带库入口；本轮从两代重建的原生 x64 编译器跨目标重新生成四工具，未变的 SDK 产品沿用先前已验证双代的精确字节。

[穷举比较](plan-local-compare-oracle.json)、[四目标语义](plan-local-compare-acceptance.json)、[实际降级边界](plan-local-compare-boundary-acceptance.json)、[四目标双代](plan-local-compare-cross-rebuild.json)、[SDK 增量双代](plan-local-compare-incremental-dual-rebuild.json)、[正式带库](plan-local-compare-official-bound-acceptance.json)。ARM/RISC-V 为 QEMU，Windows 为 Linux Win64 ABI。

[固定 CPU 的七组五对交错基准](plan-local-compare-benchmark.json)运行时另有独立 SDK 回归。七组机器码及三组实际带库程序输出逐字节不变；以 CPU 时间中位数计，张量与清零压力完整构建分别约减少 6.2% 与 6.3%，外部提供者约增加 0.9%。独立[四组长流七对基准](plan-local-compare-stage-benchmark.json)中混合、清零、移动阶段约减少 1.7%、3.2%、0.5%，复合阶段约增加 1.8%，RSS 在每对内不变。小样本和完整降级有混合变化，不能宣称全部程序提速。

[58 项完整 SDK 回归](plan-local-compare-sdk-regression.json)通过 25 个链接配置、33 个工作区配置，整数库和线性代数分别至少 22,920、1,556 次真实数值对照。现行本体、库和工作区协议保持原有语义。

## UTF-8 分派局部化与单元布局精简

正式 `native-source-plan` 在 UTF-8 决策树中用 `草曹` 清零读取块的 +2 格，作为每次候选分派的局部标志；失败分支与匹配分支都在递归前消耗该标志。删除三个不再使用的逻辑块（flag、pending、mflag），重排 32 个剩余四格块以减少 16/8/1 格位移指令。独立诊断生成器字节不变，原生编译器核心和字对语法、A4/A7 规范骨架、预算、ABI 与发行镜像大小不变。

生成指令 15,845 → 14,621（−7.7%），移动指令 8,227 → 7,133（−13.3%），源码 103,284 → 95,510 字节（−7.5%），逻辑块 35 → 32。来源为真实生成源码与两代原生编译器跨目标重建；[跨目标与静态指标](plan-local-dispatch-cross-rebuild.json)记录两代实际二进制 SHA256 与诊断一致性。

[四目标语义](plan-local-dispatch-acceptance.json)覆盖两种模式各 117,924 条骨架记录与每模式 565 项拒绝样例，并核对精确预算；[降级边界](plan-local-dispatch-boundary-acceptance.json)与[比较辅助函数穷举](plan-local-dispatch-compare-oracle.json)另行验证。[前缀转移穷举](plan-local-dispatch-prefix-oracle.json)核对 89 状态、130 合法边、22,654 非法转移在两模式实际拒绝（45,308 次），以及全部 42 种终止叶在两模式接受。独立前缀转移验证使用 `python3 -B verification/ir/verify-plan-local-dispatch.py --receipt RECEIPT`。ARM/RISC-V 为 QEMU，Windows 为 Linux Win64 ABI，并非实机。

[固定 CPU 的交错完整基准](plan-local-dispatch-benchmark.json)（五对，另有独立回归）七组骨架与机器码、三组带库构建及输出一致。按 CPU 时间，中位张量、第三方构建分别约减少 9.0%、3.5%，清零压力完整构建增加约 2.2%；同配对峰值 RSS 无变化。[七对长流阶段基准](plan-local-dispatch-stage-benchmark.json)中混合、清零、移动分别约减少 6.3%、0.5%、5.3%，复合增加 10.5%。本轮主要是内部状态精简，不能宣称所有程序加速。

[增量双代重建](plan-local-dispatch-incremental-dual-rebuild.json)、[正式带库入口](plan-local-dispatch-official-bound-acceptance.json)记录实际工具及输出；未改动 SDK 产品沿用先前双代验收的精确字节。

[59 项完整 SDK 回归](plan-local-dispatch-sdk-regression.json)覆盖 25 个链接配置及 34 个工作区配置，包含当前整数库 22,920 次和线性代数标准库 1,796 次真实数值对照（含逐元素乘法），全部通过。原有工作区和公开调用契约未改变。

## 有界最短指令路径

正式源码规划工具将 128 个已分配的纸带位置作为图顶点，±1、±8、±16 格纯指针移动作为等权边。生成器预计算所有端点对的最短字对序列，旧单向编码若已经最短则保持不变。所有中途位置均受 0–127 的边界约束，不会访问或改写格值；诊断工具仍生成逐字节相同的旧源码。非移动指令、其访问位置、循环控制点与骨架格式不变。

[独立全对最短路径验证](plan-bounded-moves-oracle.json)采用 Floyd–Warshall 与生成器的 BFS 作交叉对照，覆盖 16,384 对端点，5,952 对严格缩短；真实生成程序中的 7,488 个非移动指令及位置逐一相同，全部 128 格边界检查通过。生成指令 14,621 → 14,175（−3.1%），移动字对 7,133 → 6,687（−6.3%），源码 95,510 → 92,347 字节（−3.3%）。这里的最短是**草语言指令编码长度**，不是最短物理位移或最快机器码。反向修正使原语级移动总步数 29,994 → 30,548，四目标固定大小 529,920 字节镜像不变，非零字节末端位置向后移动 2,176 字节。不能宣称机器码压缩。

[四目标骨架](plan-bounded-moves-acceptance.json)与[降级边界](plan-bounded-moves-boundary-acceptance.json)结果一致，另有[45,308 次非法前缀检查](plan-bounded-moves-prefix-oracle.json)、[比较函数穷举](plan-bounded-moves-compare-oracle.json)、[正式带库入口](plan-bounded-moves-official-bound-acceptance.json)和[ARM64/RISC-V64 目标本地重编及 Win64 ABI 原生双代重编](plan-bounded-moves-target-native.json)。Windows 使用 Linux Win64 ABI；ARM64/RISC-V64 使用 QEMU，不代表实体设备。

固定 CPU [七对长流](plan-bounded-moves-stage-benchmark.json)按 CPU 时间中位数：混合及移动样例约 +5.1%、+7.6%，清零及复合样例约 −0.2%、−0.7%；[五对完整构建](plan-bounded-moves-benchmark.json)张量、第三方及清零压力样例分别约 −0.8%、−1.2%、+3.6%。两组均逐字节核对实际产物、同配对峰值 RSS 一致，运行时另有独立 SDK 验收。本轮收益是生成源码的指令长度具有明确最优性且更紧凑，不是全面运行加速。

[全新双代原生 SDK](plan-bounded-moves-dual-rebuild.json)在空 PATH 内通过正式重建器从源码完整重建 x86-64 两代各 85 个链接、24 个工作区产物，另有两代共四个动态工具和两代四目标源码规划产物；对应代际与发行目录逐字节匹配。测试安装的工具和最终完整重建结果逐文件一致。[60 项 SDK 回归](plan-bounded-moves-sdk-regression.json)覆盖 25 个链接、35 个工作区配置（包含 22,920 次整数和 2,284 次线性代数实际数值对照），所有退出状态和输出通过。Linux x86-64 为原生执行；其余目标口径同上。

### UTF-8 残值代价分派

正式生成器使用确定性的子集动态规划选择每个前缀的候选字节顺序，避免高位 UTF-8 字节在前几个 ASCII 检查中重复进行高代价复制。代价模型见 [源码规划协议](../../source/tools/NATIVE-SOURCE-PLAN.md)。独立 [前向子集 DP 审计](verify-plan-dispatch-cost.py) 检查全部 89 个前缀、42 个合法叶和 24,946 个状态，估算总代价由 80,293 降至 31,330（不是实际时间）。诊断生成器不变；正式草语言源码条数 14,175 → 14,173，固定发行镜像仍为 529,920 字节。

五对交替实测：[规划器阶段](plan-dispatch-cost-stage-benchmark.json) 的 mixed、clear stress、compound 与 movement CPU 时间中位数分别减少 32.1%、54.1%、20.7%、46.0%；输出骨架、记录数及内存峰值对照一致。[实际降级及完整带库构建](plan-dispatch-cost-benchmark.json) 的五个短/压力降级样例 CPU 时间减少 6.8–51.3%，完整构建 tensor、provider、stress 的 CPU 时间中位数分别变化 −2.8%、+0.7%、+15.8%；完整构建与 SDK 回归同时运行、样本有波动，不能宣称整体提速。应用 ELF 和实际输出逐字节一致。独立 4 MiB 边界测试另行完成。复现时可用 `benchmark-plan-dispatch.py BASELINE --receipt OUT --skip-budget-edge`。

四目标 [源码一致性与边界](plan-dispatch-cost-acceptance.json)、[完整叶与移动边界](plan-dispatch-cost-boundary.json)、[UTF-8 前缀拒绝穷举](plan-dispatch-cost-prefix-oracle.json)；[原生规划器双代](plan-dispatch-cost-target-native.json)、[x86-64 SDK 双代](plan-dispatch-cost-dual-rebuild.json)、[正式带库入口](plan-dispatch-cost-official-bound.json)、[SDK 回归](plan-dispatch-cost-sdk-regression.json)。ARM64/RISC-V64 使用目标架构 QEMU，Windows 使用 Linux Win64 ABI harness，而非相应实体机器/Windows OS。

### 精确预算的十六进制倒计数
`verify-plan-budget-digits.py` (run on the historical release 84a2e4f) independently exhausts the 256-state transition for every expansion weight, compares real checked-mode IR across all four generated binaries with the preceding release, and includes mixed and ABI-bound cases. `verify-source-plan.py --legacy-frame --budget-edge` in historical mode separately checks exact 4 MiB acceptance and one-over refusal.
`benchmark-plan-budget-digits.py` measures paired mode-02 and mode-01 stage output and resource usage; `benchmark-plan-budget-ingress.py` measures actual lowering of a source beyond the small-input threshold. CPU timings are local measurements, not estimates of whole-toolchain performance.

### 流式源码协议 03

现行完整带库规划改为版本 03，不再附带固定基础操作展开预算。开发及部署请参见 [新协议和实际资源边界](../../source/tools/NATIVE-SOURCE-PLAN.md)。

verify-streaming-lower.py 检验真实降低入口、旧边界及超过旧边界的合法输入、4 MiB 以上原始文件、绑定、混合指令、实际代码和资源拒绝。现行 verify-source-plan.py、verify-plan-dispatch.py 及 verify-plan-local-dispatch.py 默认验证版本 03，历史模式用 --legacy-frame；历史性能脚本和回执应在对应历史版本使用。

五对固定 CPU 交替测量，1,080,000 字节相同合法源码的规划 CPU 时间 10.825→9.267 秒，完整降级 10.723→8.940 秒；旧精确展开边界完整降级 14.907→13.292 秒，IR/机器帧及实测峰值 RSS 不变。混合样例降级只改善 0.3%，不能推断全链提速。超过旧上限的正式带库应用实跑、近满应用槽、超槽原子拒绝及汇编参考开发复现分别见 streaming-v3-public.json、streaming-v3-lowering.json 和 build-streaming-drivers.py。

## Wide source snapshot / fused native SHA-256

The Linux x86-64 public snapshot route no longer accepts a u24-sized
snapshot header. It checks the actual 64-bit SHA bit count, uses exact
regular-file reads and EOF confirmation, and does standard SHA-256
compression directly with 32-bit native words in a fixed-size buffer.
The standalone portable Cao bit-frame SHA tools remain unchanged;
the emitted native SHA driver does not execute those processes.
No external SHA implementation is needed at runtime or rebuild time.
The checked developer assembly reference is not a rebuild input.

- `verify-wide-sha.py --receipt FILE --random`: byte-exact snapshots and independent hashlib digests (including 64 MiB), padding boundaries, file/stdin, invalid input.
- `verify-wide-sha-public.py --output DIR`: 16,777,639 source bytes through the actual bound provider build under empty PATH; modified same-size source with the old lock refuses publication.
- `wide-sha-compare.json`: same-input elapsed time and digest checks against the unmodified portable-stage-based public driver.
- `wide-sha-dual.json`: changed native emitters independently built with both verified generations; unchanged SDK components are reused only after exact hash comparison. Not a fresh full cross-platform rebuild.

## 动态应用布局（Linux x86-64）

正式带库编译按实际 IR、机器码、提供者以及绑定表的字节数进行布局。

- `verify-dynamic-lower.py`：旧小程序逐字节对照、100 组随机嵌套循环、超过旧 20 位跨度及固定槽的机器码、错误输入和实际资源边界。直接发射器仍输出零跨度模板，驱动核验并修补实际 signed rel32。
- `verify-dynamic-image-public.py`：独立锁定的真实提供者与标准库、长循环、旧锁篡改和覆盖拒绝。
- `verify-dynamic-image-invalid.py`：直接最终镜像输入的长度、元数据、入口和回执负例。
- `CAO_TEST_DYNAMIC_WRITABLE=1 CAO_TEST_WIDE_APP=1 bash verification/dynamic-bound/verify.sh`：多对象 RW、动态加载及 4 MiB 以上真实 ELF。再设置 `CAO_TEST_WIDE_COUNT=50000 CAO_TEST_WIDE_MANAGED=1` 可验证超过旧槽位的管理入口；215000 条的单源码片仍存在独立包打包容量约束；设置 `CAO_TEST_WIDE_SPLIT=1 CAO_TEST_WIDE_MANAGED=1` 使用六个各自循环平衡的源码片，管理入口生成并运行同样超过 5 MB 的 ELF。
- `build-dynamic-image-seed.py`、`build-dynamic-consumers.py` 及 `build-streaming-drivers.py` 为可选的开发参考重建工具；发行 SDK 从 Cao 源码重建，不使用这些脚本及系统汇编/C 工具。

历史 03 流式规划回执中旧 1 MiB 槽及 SHA u24 拒绝为当时的结果。现行 `verify-streaming-lower.py`、`verify-streaming-public.py` 按动态布局验证前述边界的新接受行为。应用槽不再固定填充；不保证历史 ELF 字节一致，程序语义、ABI 及源锁格式不变。编译器安装槽和独立对象格式、平台及工作区约束不在此升级中解除。


## 协议03输出格与纸带布局精简

正式规划器保持专用输出格在每次输出后为零：非零常量末次输出用既有的输出并清零指令，零填充直接输出，避免下一次重复清零。其余状态不变。将协议 03 已有的 14 个四格逻辑块按生成源码实际移动次数重新布局，局部比较与绑定复制格保持独立，负移动符号扩展不与相邻常量冲突。

[独立结构对照](plan-output-layout-oracle.json) 逐一核对布局前后 4,952 个非移动指令及其逻辑位置（不含移动指令）；检查全部 3,136 对纸带位置的最短路径，并执行 1,536 组常量及重复输出、1,536 组输出格零值 canary。诊断生成器输出完全不变。生成源码 61,068 → 54,863 字节（−10.2%），总指令 9,291 → 8,429（−9.3%），移动指令 4,234 → 3,477（−17.9%）。固定大小发行镜像不变。

[固定 CPU 五对交错基准](plan-output-layout-benchmark.json) 记录 7 种源码、骨架记录数和机器帧以及三种实际带库构建的相同 ELF/输出；输出压力样例 20,480 条骨架记录、462,862 字节机器帧完全一致。长样例规划 CPU 时间有升有降，移动/复合例约 −3.9%/−3.4%，输出压力约 +1.3%；小样例变化受亚毫秒尺度影响。张量、外部提供者、清零压力完整构建约 −1.2%/+1.1%/−0.1%，每对峰值 RSS 不变。主要收益是结构与源码编码的精简，不是全面运行加速。

[四目标规范骨架](plan-output-layout-semantic.json)、[非法前缀](plan-output-layout-prefix.json)、[比较状态穷举](plan-output-layout-compare.json)、[超过历史展开上限](plan-output-layout-cross-over.json)、[完整降级边界](plan-output-layout-lower.json) 与 [正式带库入口](plan-output-layout-official-bound.json) 均按协议 03 验证。四目标规划器从双代曹编译器生成并逐字节核对；ARM64/RISC-V64 通过 QEMU 的目标本地编译，Windows 通过 Linux Win64 ABI harness 编译，非实体设备。旧 01/02 明确拒绝，外部 Cao16 语法及调用 ABI 无变化。

复现：
```sh
python3 -B verification/ir/build-source-ir.py examples/vm/opcodes.tsv /tmp/plan.cao --plan
cmp /tmp/plan.cao source/tools/native-source-plan.cao
python3 -B verification/ir/verify-plan-output-layout.py PRIOR --receipt /tmp/layout.json
python3 -B verification/ir/verify-source-plan.py --baseline PRIOR --qemu-dir QEMU_BIN_DIR --pe-runner PE_RUNNER --receipt /tmp/semantic.json --budget-edge
python3 -B verification/ir/benchmark-plan-output-layout.py PRIOR --receipt /tmp/bench.json --pairs 5 --compound-heavy --skip-budget-edge
```

[全新 x86-64 双代源重建](plan-output-layout-dual.json) 每代 85 个链接和 24 个工作区产物与安装于验收环境的产物逐字节相同。[四目标双代规划器](plan-output-layout-native.json)、[超历史容量实际带库 ELF](plan-output-layout-large-public.json) 与 [完整 SDK 回归](plan-output-layout-sdk-regression.json) 同时通过；此前 4 MiB 展开与 1 MiB 槽限制未恢复，全部三类大应用的新旧 ELF 和输出字节一致。


## 协议03原位残值分派

原来的每个 UTF-8 兄弟比较需要把残值复制到临时格。新的分派使用原位残值：非零分支直接交给下一个兄弟，末端不匹配时清零残值及运行标志；匹配时残值已为零，先消费相邻标志再读取下一个字节。对子树和剩余兄弟归纳，所有返回路径残值及标志均为零，因此非零分支循环最多执行一次。无新增指令、ABI、IR、协议或纸带容量，诊断生成器与历史版本保持字节一致；兄弟顺序仍沿用上一版，以隔离本轮变化。

生成源码 54,863 → 50,353 字节（−8.2%），8,429 → 7,773 条指令（−7.8%）；固定大小发行镜像不变。[真实生成分派片段的全状态验证](plan-destructive-dispatch-invariant.json) 89 个前缀节点、22,784 次字节状态转换，68,352 次零值核验；[完整规划器非法转移](plan-destructive-dispatch-prefix.json) 22,654 项及 255 个非法协议版本拒绝。[独立 IR 对照](plan-destructive-dispatch-semantic.json) 四目标各 6,440 组输入、117,924 条骨架记录，565 个非法输入；超历史展开预算和[正式降低边界](plan-destructive-dispatch-lower.json)均保持。[公开构建路径](plan-destructive-dispatch-bound.json)在移除旧四个拆分阶段后仍能运行。

[固定 CPU 五对交替基准](plan-destructive-dispatch-benchmark.json)：七类规划阶段 CPU 时间减少 17.2–75.3%，其中输出压力 −66.6%、清零压力 −75.3%、位移 −62.1%。较长样例实际降级 −15.0–74.1%，但复合指令例 +0.5%；完整带库构建清零压力 −11.1%，两个小例 +1.7%/+3.9%。IR 记录数、机器帧、ELF、程序输出及测得峰值 RSS 在比较中保持一致；不宣称全链普遍提速。[四目标 G1/G2](plan-destructive-dispatch-dual.json) 仅从实际此前已源码重建的各目标曹编译器重建修改后的规划器，其他原生 SDK 产物按原双代精确哈希复用；ARM64/RISC-V64 为匹配 QEMU-user，Windows 为 Linux Win64 ABI harness。完整编译器本体 `source/compiler.cao` 不变。

复现：
```sh
python3 -B verification/ir/build-source-ir.py examples/vm/opcodes.tsv /tmp/plan.cao --plan
cmp /tmp/plan.cao source/tools/native-source-plan.cao
python3 -B verification/ir/verify-plan-destructive-dispatch.py --receipt /tmp/invariant.json
python3 -B verification/ir/verify-plan-local-dispatch.py --receipt /tmp/prefix.json
python3 -B verification/ir/verify-plan-dispatch.py --baseline PRIOR --qemu-dir QEMU_BIN_DIR --pe-runner PE_RUNNER --receipt /tmp/semantic.json --budget-edge --leaf-liveness
python3 -B verification/ir/benchmark-plan-output-layout.py PRIOR --receipt /tmp/bench.json --pairs 5 --compound-heavy --skip-budget-edge --schema cao-plan-v3-destructive-dispatch-benchmark
```

[原生 SDK 回归](plan-destructive-dispatch-sdk-regression.json)：25 个直接链接配置、37 个工作区配置及三项额外矩阵乘向量/窄 COPY 检查全部通过；Linux x86-64 数值对照至少 26,784 次，Win64 ABI 矩阵乘向量 424 次。三种大应用的原源码、ELF 和输出均与上一已验收版本逐字节一致。

ARM64/RISC-V64 的正式 SDK 与标准库未改动，复用上一已验收版本的完整管理构建、升级与回放记录（各 1,962 次数值对照），本轮另实跑各 966 次新构建数值对照及直接三对象链接回归；额外的重复升级/回放运行尚未列为本轮通过。
