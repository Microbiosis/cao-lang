# 草语言虚拟机 2.0（CVM2）

新版 `examples/cao-vm.cao` 和 `examples/cao-assemble.cao` 都是纯草语言。
虚拟机运行 Cao 16 的全部 36 条指令，包括复合运算、原始字节 I/O、
十进制输出和嵌套循环。预编译工具只需对应平台的可执行文件，
不需要 Python、Node、Zig 或脚本；重编可用仓库现有的原生 `cao`。

```text
Cao 16 源码 ── cao-assemble ──> CVM2 字节码 ── cao-vm ──> 客程序输出
                                   ↑                 │
                          可附加原始输入字节          └─ 双向客纸带、客 PC、循环深度
```

## 直接运行

Linux x64，从仓库根目录：

```sh
./examples/vm/bin/linux-x64/cao-vm < examples/countdown.cvm
./examples/vm/bin/linux-x64/cao-assemble < examples/vm/countdown.cao > countdown.cvm
./examples/vm/bin/linux-x64/cao-vm < countdown.cvm
```

两次都输出 `321`（无换行）。ARM64/RISC-V 64 换对应子目录。
Windows 在 PowerShell 中调用 `cmd.exe` 做二进制重定向：

```powershell
cmd /c ".\examples\vm\bin\win64\cao-vm.exe < .\examples\countdown.cvm"
cmd /c ".\examples\vm\bin\win64\cao-assemble.exe < .\examples\vm\countdown.cao > countdown.cvm"
```

也可直接重编，例如：

```sh
./linux-x64/cao examples/cao-vm.cao ./cao-vm
./linux-x64/cao examples/cao-assemble.cao ./cao-assemble
```

## CVM2 协议

程序头是十六进制 `43 56 4D 02`。每个合法双字符指令映射为一个
字节 `01–24`（见 [36 条映射](opcodes.tsv)）；`FF` 结束代码区。
结尾之后的所有字节都是客程序的 stdin，不被装载器解码。可直接
用 [原始输入示例](testdata/echo.cvm) 验证 `00 FF 80` 无损往返。
旧版没有版本头的 CVM1 必须从源码重新汇编，不混读、不自动转换。

汇编器识别当前 16 字符 UTF-8 源码；只允许在两条指令之间使用
ASCII 空格、Tab、LF 和 CR。NUL 在指令边界视为流结束（宿主
草语言的字节读指令没有单独的 EOF 状态）；半条指令不能这样终止。
汇编器遇非法编码、保留组合或未配对循环时不写结尾 `FF`，
而追加非法码 `00`，供 VM 拒绝；可能已有前缀，不应当成成功。

VM 在执行前验证版本、指令范围、结束标记和循环平衡；非法输入
输出 ASCII `!invalid CVM2` 加换行，且不先执行有效前缀。程序本身
没有独立的 stderr/退出码接口；不要把退出码当作装载成功的凭证。

## 怎样执行

装载时以纯草语言的指令表把复合操作展开为基础指令；解释循环
执行展开后的代码。客纸带按需双向增长、8 位格回绕；两套状态
（客纸带和 VM 自身工作轨）互不覆盖。循环跳转扫描匹配括号，
不是固定 8 位地址。源程序、指针和循环深度都不人为限制到
255；现实仍受内存和执行时间限制。这是解释器，不是安全沙箱，
不适合没有额外超时和资源隔离的不可信代码。

[实跑记录](../../verification/cao-vm-2.0.txt)
