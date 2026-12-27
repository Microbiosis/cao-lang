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
