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

这条复现路径以 Linux x86-64 为目标。能交叉生成其他目标机器码，并不等于那些宿主已完成同样的 SDK 自举。
