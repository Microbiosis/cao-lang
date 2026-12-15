# 草语言原生源码前端 CaoLink 0.4.0

实际 `.cao` 源码通过这个原生目标编译为 C，再链接成 ELF/Windows PE。常规 Cao16 指令仍是原语义；原生目标额外定义一个通用库调用字对 `曹操`。使用外部绑定声明选择库方法，不在内核写入具体库规则。纯草语言自举编译器与独立 CVM2 不接受这个新字对，不是此处的兼容回退。

x86-64 上也可直接生成 [ELF／PE 机器码](DIRECT-IMAGE.md)，应用构建不需要 Zig。Linux x86-64 不用 Zig 即可[链接受支持的静态提供者对象](STATIC-PROVIDER.md)；本页命令是供其它显式链接的第三方提供者和多目标使用的 C/Zig 路径。

## 一次构建

在仓库根目录，Linux x64（其他主机用对应的前端）：

    ./linux-x64/cao build link zig . x86_64-linux-musl ./out-cao examples/native/cross-library.cao examples/native/cross-library.caobind examples/native/provider/lab
    ./out-cao/cao-program < examples/native/cross-library-on.bin | od -An -tx1

`build link` 接收 Zig 程序路径、库源码根目录、目标、**尚不存在**的输出目录、Cao 文件、绑定文件和零到 31 个提供者前缀。目标为 `x86_64-linux-musl`、`aarch64-linux-musl`、`riscv64-linux-musl` 或 `x86_64-windows-gnu`。Windows 上以 `cao.exe build link` 调用，输出 `cao-program.exe`。宿主需要 Zig 才能构建目标；运行构建后的程序无需 Zig、脚本、虚拟机、旧执行器或网络。

- 前端核对源码哈希、锁定的 ABI 和版本，再生成 `program.c`。
- 对每个第三方提供者，校验 `.c.lock`，只把校验通过的 C 源码快照交给 Zig 链接。内建库源码来自指定的仓库根目录；发行包另有 `SHA256SUMS`。这不是对第三方传递依赖或系统工具链的签名。
- 调试用 `cao emit-c OUTPUT SOURCE.cao [BINDINGS ABI LOCK ...]` 将同一前端的输出写入新 C 文件。普通源码不填绑定和提供者；旧 .caolink 语法不接受。

## `曹操` 如何用

绑定文件第一行是 `CAO-SOURCE-BIND 1 源文件SHA256`；执行 `cao bind-header SOURCE.cao` 得到该行。随后写 `import 包名 版本`（与 ABI 锁一致），再按源码中 `曹操` **静态出现顺序**写 `bind 方法名 结果宽度或- [原始字节参数宽度...]`。静态绑定点可在循环中运行任意次，也可以因分支完全不执行。调用次数不是绑定点的编号。

- 固定标量或 `same`、`void` 的结果用 `-`，固定标量的入参宽度也由声明推导。只有 `bytes` 记录需要显式长度。
- 执行 `曹操` 时，当前纸带位置 p 和 p+1 是调用状态（小端）；p+2 起连续存放入参的原始值。编译器授权的绑定和运行时负责按类型装配参数、验收结果，不写协议帧。
- 成功时状态为零，结果从 p+2 起覆盖；失败时状态非零，原数据不变，指针不移动。不强制终止，所以草语言程序可用自己的循环/分支处理错误。详见 [调用 ABI](../native/PROVIDER.md)。

## 验收样例

[真实 Cao16 源码](../../examples/native/cross-library.cao)只有字对、空格和换行。三个关键路径：

- 第一个循环调用第三方库三次，把 0 变成 21。
- 输入字节为 1 时进入分支，标准库再加 100 并取反，先输出 `86`；输入 0 或 EOF 时跳过。
- 之后故意触发第三方库溢出。错误分支输出状态 `06` 及未被覆盖的 `FF FF`。

发行包有四目标预编译示例，二进制输出记得用 hex 工具查看。在 PowerShell 把原始输入输出放进 `cmd /c`，例如：

    cmd /c ".\examples\native\bin\win64\cross-library.exe < examples\native\cross-library-on.bin > result.bin"
    Format-Hex .\result.bin

输入 1 的期望是 `86 06 FF FF`，输入 0 或 EOF 的期望为 `06 FF FF`。

已预链接的标准库及示例提供者，四个发行目标均可走 [无需 Zig 的直接构建](DIRECT-IMAGE.md)。

## 重建统一驱动

哈希与分发校验已内置。Linux x64 本机可直接用 GCC（或兼容的 C11 工具链），不需要 Zig、脚本或加密库：

```sh
cc -std=c11 -O2 -static -Istdlib/native/include stdlib/link/src/*.c -o cao-local
./cao-local --version
./cao-local verify-dist SHA256SUMS
```

用新名字输出，避免覆盖发行二进制。若本机无静态 C 运行库，可去掉 `-static` 得到本机动态链接驱动；正式发行的 Linux 驱动仍为静态。要复现其他发行目标需系统/交叉 C 工具链；目前三种 Linux 与 Windows 的发行二进制以 Zig 的 C 前端交叉构建，不再运行 `zig build-obj`。明确要求 C 源码提供者参与构建的 `build link` 仍需调用用户指定的 Zig；普通 `build image` 路径从不调用它。

`verify-dist` 以当前目录为根，读取发行版的 `SHA256SUMS`（UTF-8/ASCII、LF，格式为小写哈希、两空格、`./相对路径`，路径采用发行文件的 ASCII 安全集）。它检查清单列出的文件，不扫描额外文件，也不认证清单来源。不应以本地生成的清单来证明来源可信。
