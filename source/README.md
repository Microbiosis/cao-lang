# 编译器源码和自举

- **`compiler.cao` 是当前主源码**。使用 Cao 16 的复合指令，不是把旧文件换个后缀。
- `bootstrap-four.cao` 是四字符兼容版本，内容与上一版编译器源码相同。只有旧四字符编译器时，先用它生成能识别 Cao 16 的种子，再用种子编译主源码。日常有现版 `cao` 时，直接编译主源码。

## 直接自举

以 Linux x86-64 为例，从仓库根目录运行：

```sh
./linux-x64/cao source/compiler.cao ./cao-g1
./cao-g1 source/compiler.cao ./cao-g2
cmp ./cao-g1 ./cao-g2
```

Windows 可用 `.\win64\cao.exe source\compiler.cao cao-g1.exe`，再用生成的 `cao-g1.exe` 编译下一轮。两个命令不需运行库管理器或外部脚本。

## 这次改了什么

将连续移动、连续加减、读入前清零等能等价展开的指令片段换成 Cao 16 自带的复合指令。例如 `漕·` 代替 16 次向右移动，`曹草` 代替 16 次加一。主源码从 516,673 条降至 83,777 条，UTF-8 字节从 2,863,766 降至 464,540，减少 83.78%。实际使用 15 条不同的复合指令，源码共出现 10 个不同字符；没有为了凑齐字母表插入无用操作。其余指令仍受编译器支持。这次没有改动语言语义或机器码生成逻辑。

用 `caolib expand source/compiler.cao restored.cao` 可以把主源码还原为与 `bootstrap-four.cao` **逐字节相同**的文件。编译器用 16 字符语法直接接受主源码，不需要这一步。可核对 [迁移统计](../verification/source-migration.json) 和 [本次自举结果](../verification/source-migration.txt)。
