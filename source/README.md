# 编译器源码和自举

- **`compiler.cao` 是当前主源码**：纯草语言的 Cao 16 指令，真正有多行和循环缩进，现版编译器可以直接读它。这里只换了输入端的空白识别，不改变已有指令的含义和各平台的代码生成。
- `bootstrap-four.cao` 是同一份编译器的无排版、四字符形式。用上一版种子编译器启动时，先用它生成支持多行源码的新种子，再用新种子编译主源码。不要直接用旧的单行编译器编译带排版的主源码。

## 直接自举

从项目根目录用已更新的 Linux x86-64 编译器运行：

```sh
./linux-x64/cao source/compiler.cao ./cao-g1
./cao-g1 source/compiler.cao ./cao-g2
cmp ./cao-g1 ./cao-g2
```

Windows 可用 `.\win64\cao.exe source\compiler.cao cao-g1.exe`，再用生成的 `cao-g1.exe` 编译下一轮。两个命令不需运行库管理器或外部脚本。

如果手头只有上一代编译器：

```sh
./old-cao source/bootstrap-four.cao ./cao-seed
./cao-seed source/compiler.cao ./cao-g1
```

## 排版与规范形式

`caolib format` 只加入换行、缩进和间隔。两个字符是一条指令，空白只能放在完整指令之间；不新增注释或其他字符。历史压缩比例可查[旧版源码迁移记录](../verification/source-migration.txt)，不应用于带排版的新文件。

用 `caolib expand source/compiler.cao restored.cao` 可还原为与 `bootstrap-four.cao` **逐字节相同**的四字符形式；`caolib compact` 可输出无排版的紧凑 Cao 16 形式。正常编译不需要这些步骤。

[多行源码与自举验证](../verification/layout-integration.txt)
