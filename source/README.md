# 草语言编译器源码和自举

`compiler.cao` 是草语言编译器的主源码，包含前端、中端和原生机器码后端。只重编这一个文件不能证明带库工具链已自举。Linux x86-64 的 SDK 重建器还会从源码生成原生种子、锁和 ABI 工具、提供者封装器、统一调度和镜像工具。

仓库根目录下，使用空 PATH 和固定的首代编译器：

```sh
ROOT="$PWD"
PATH=/nonexistent "$ROOT/bootstrap/linux-x64/cao" \
  "$ROOT/source/runtime/linux-x64-sdk-rebuild.cao" "$ROOT/make-sdk-rebuild"
PATH=/nonexistent "$ROOT/make-sdk-rebuild" > "$ROOT/sdk-rebuild-g0"
chmod +x "$ROOT/sdk-rebuild-g0"
PATH=/nonexistent "$ROOT/sdk-rebuild-g0" \
  "$ROOT/bootstrap/linux-x64/cao" "$ROOT" "$ROOT/g1"
PATH=/nonexistent "$ROOT/g1/cao-sdk-rebuild" "$ROOT/g1/cao" "$ROOT" "$ROOT/g2"
```

输出目录必须不存在。第二轮验收时，要在独立安装目录换入第一轮生成的原生工具，移除固定首代、历史 C 完整性工具以及旧 C 构建入口。对照两代同名文件，再安装第二代产物，并用它从源码和新第三方提供者重建、实跑应用。锁准备见[原生驱动说明](../native-toolchain/driver/README.md)。

上面的命令是 Linux x86-64 原生 SDK 子集的重建入口；组合工作区验收见 [双代 SDK 复现](../verification/linux-x64-sdk-replay/README.md)。

其他架构现在也有独立的有限原生 SDK 重建路线：

- ARM64/RISC-V64：匹配架构的 `cao-workspace-sdk --rebuild PREVIOUS_SDK REPOSITORY NEW_SDK` 以绝对路径调用上一代编译器和重建器；全套 [目标 SDK 验收](../verification/workspace-replay/README-target.md) 可在对应 QEMU 下运行。
- Windows x64：[COFF SDK 双代重建](../verification/fixtures/win64-coff-provider/MULTI-LINK.md) 旧版 2026-12-23 在原生 Windows 上已验证 G1/G2 各 12 个产物逐字节一致；后续版本以 Linux Win64 ABI 验收，待真实 OS 复验。[真实 OS 回执](../verification/windows-x64-coff-acceptance-20261223.json)。

四目标机器码、工具重建、完整管理器自举与实体设备实跑是不同的事实。可读开发参考 `.reference.c/.S` 仍保留，但受验收的原生工具重建不调用它们；不要把 Cao byte emitter 重建描述为全部高层代码已重写。最新边界见 [平台状态](../docs/STATUS.md)。
