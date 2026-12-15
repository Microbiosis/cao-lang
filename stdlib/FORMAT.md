# 草语言库格式 v1

元数据用 ASCII，字段用一个实际 TAB 分隔，行尾用 LF，最后一行也须有 LF。无空行、注释或 BOM。下文 ⇥ 代表 TAB。

## 索引与清单

根目录含 `LICENSE` 和 `cao.package`。源码路径从类型与名字推导：

- `fragment` → `fragments/{name}.cao`
- `tool` → `tools/{name}.cao`
- `example` → `examples/{name}.cao`

名字以 ASCII 小写字母开头，后续只用小写字母、数字或连字符，最长 64 字符；同种类型下名字不可重复。版本为 SemVer 文本，最长 64 字符。在 Windows 不要用设备保留名作为文件名。

`pack` 从索引计算清单。例如索引 `cao.index`：

```text
CAO-INDEX⇥1
package⇥cao-std⇥0.1.0
file⇥fragment⇥add8
```

生成 `cao.package`：

```text
CAO-PACKAGE⇥1
package⇥<包名>⇥<版本>
license⇥<许可证 SHA-256>
file⇥<类型>⇥<名称>⇥<原始字节 SHA-256>
```

`file` 行有 1–128 条；哈希为 64 个小写十六进制字符。安装只复制清单所列源码、许可证和清单，不复制配方或锁。

## 配方与锁

```text
CAO-RECIPE⇥1
local⇥prefix.cao
use⇥fragment⇥add8
local⇥src/suffix.cao
```

按原顺序拼装，允许重复引用。`local` 相对于显式传入的项目目录；路径由合法名称和 `/` 组成，结尾为 `.cao`；不允许绝对路径、盘符、`..` 或 Windows 设备名。应使用可信的项目和库目录，不把目录当作隔离边界。

`lock` 核对源码后记录以下内容，`build` 按锁重读核对，不重新选版本：

```text
CAO-LOCK⇥1
package⇥<包名>⇥<版本>⇥<完整清单 SHA-256>
local⇥<项目相对路径>⇥<源码 SHA-256>
use⇥<包名>⇥<版本>⇥<类型>⇥<名称>⇥<源码 SHA-256>
```

元数据最多 64 KiB；单源码条目最多 256 KiB；单次拼装最多 128 条、合计不超过 4 MiB。管理器检查 Cao 16 双字符指令与循环配对。源码中的 ASCII 空格、Tab、LF 与 CR 只可出现在完整指令之间。哈希始终覆盖文件原始字节（包括排版），改变缩进后需重新生成相应清单及锁；原编译器仍有自身的程序大小限制。验证通过才写出文件或目录，不覆盖已有目标。退出码：0 成功、1 验证或 I/O 错误、2 用法错误。

## 从源码重建管理器

`manager/main.zig` 是管理器，不是草语言编译器。可用 Zig 0.17.1 重建；预编译版本无需 Zig。

```sh
zig build-exe manager/main.zig -O ReleaseSafe -fstrip -target x86_64-linux-musl -femit-bin=caolib
```

其他构建目标：`aarch64-linux-musl`、`riscv64-linux-musl`、`x86_64-windows`。
