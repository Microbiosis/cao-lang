# 可逆的源码缩减

`caolib compact` 用较短的复合指令表示同一段基础指令。它接受正式 `.cao` 和旧 `.caox`，输出可直接交给当前 `cao` 编译的 `.cao`。`caolib expand` 则输出兼容旧四字符编译器的源码。

Linux x86-64，从包根目录运行：

```sh
./linux-x64/caolib compact source/bootstrap-four.cao ./compiler-small.cao
./linux-x64/caolib expand ./compiler-small.cao ./compiler-expanded.cao
cmp source/bootstrap-four.cao ./compiler-expanded.cao
./linux-x64/cao ./compiler-small.cao ./cao-next
```

Windows 把工具路径换成 `.\win64\caolib.exe` 和 `.\win64\cao.exe`，比较文件可用 `Get-FileHash`。Linux ARM64 和 RISC-V 请用相应目录。只替换管理器也能用，原版 `cao` 二进制没有改。

## 保证与边界

- 缩减前后展开所得的基础指令字节完全相同，不只是样例输出相同；不会重排指令，也不会改变循环和纸带副作用。
- 在现有 26 种复合指令和 10 种基础指令中，选择 **总 UTF-8 字节数最少** 的精确组合；若等长，再选择指令更少的组合。并非任意语义等价程序的全局优化，也不保证已优化的机器码更小或执行更快。
- 对同一基础指令流结果确定。再次缩减同一个结果，不再发生变化。
- 输入及展开结果各限 4 MiB；源文件必须使用合法双字符指令，循环配对。不覆盖原文件或其它已存在的输出。
- 本仓库的四字符引导源码可从 2,863,766 字节压到 464,540 字节（83.78%），且压缩结果等于现有主源码。
