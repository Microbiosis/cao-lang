# 草语言原生库调用

Linux x86-64 的带库构建使用[原生调度入口](../../native-toolchain/driver/README.md)。旧 C 代码生成和 Zig 显式链接入口已移除，不提供兼容回退。普通 Cao16 由纯草语言内核编译；带库程序可用 `曹操` 访问 ABI 绑定。

## `曹操` 如何用

绑定文件第一行是 `CAO-SOURCE-BIND 1 源文件SHA256`；执行 `cao bind-header SOURCE.cao` 得到该行。随后写 `import 包名 版本`（与 ABI 锁一致），再按源码中 `曹操` **静态出现顺序**写 `bind 方法名 结果宽度或- [原始字节参数宽度...]`。静态绑定点可在循环中运行任意次，也可以因分支完全不执行。调用次数不是绑定点的编号。

- 固定标量或 `same`、`void` 的结果用 `-`，固定标量的入参宽度也由声明推导。只有 `bytes` 记录需要显式长度。
- 执行 `曹操` 时，当前纸带位置 p 和 p+1 是调用状态（小端）；p+2 起连续存放入参的原始值。编译器授权的绑定和运行时负责按类型装配参数、验收结果，不写协议帧。
- 成功时状态为零，结果从 p+2 起覆盖；失败时状态非零，原数据不变，指针不移动。不强制终止，所以草语言程序可用自己的循环/分支处理错误。详见 [调用 ABI](../native/PROVIDER.md)。

## 重建第三方构建尚在用的 C 桥

这是维护操作，不是构建应用的用户命令：

```sh
cc -std=c11 -O2 -static -Istdlib/native/include stdlib/link/src/*.c -o cao-bound-frame
```

发行工具 `cao verify-dist SHA256SUMS` 支持分发校验；`cao bind-header`、`cao lock` 和 `cao object-lock` 支持准备绑定及锁。
