# Cao 16：扩展指令进入正式编译器

涉及旧方言或旧引导的内容仅为历史；旧文件见 [迁移前快照](https://github.com/Microbiosis/cao-lang/tree/1f42dccf68d9eb8385724f804d998383bc563261)，不属于本候选。

正式源码扩展名仍是 `.cao`。新版 `cao` 直接解析 `草·？艹曹操屮槽䒑糙嘈襙曺漕艚螬`，含 36 条已定义指令；不要求改用 `.caox`，也无需先调用 `caolib expand`。旧的 `.caox` 文件同样能直接作为输入。原来的四字符程序和 10 条指令仍然兼容。

```sh
./linux-x64/cao examples/sixteen.cao ./sixteen
./sixteen
```

Windows PowerShell：

```powershell
.\win64\cao.exe .\examples\sixteen.cao .\sixteen.exe
.\sixteen.exe
```

示例输出 `20`。输入仍是严格的 UTF-8，每两字一条指令。现版允许在完整指令之间使用 ASCII 空格、Tab、LF 和 CR（含 CRLF），不允许拆开双字符指令，也不接受 BOM。`曺` 和 `曹` 不合并。

## 怎么编译

```text
16 字符 .cao（也兼容旧 .caox）
    → cao 内部 UTF-8 分词与两字指令解析
    → 复合指令在内存中降级为原有指令，不生成中间文件
    → 原有优化与机器码生成
    → ELF / PE
```

这不是外部包装器。新版前端内置于编译器，[当前主源码](../source/compiler.cao) 已经使用扩展指令。如果只有最早的四字符编译器，先编译 [四字符兼容引导源码](https://github.com/Microbiosis/cao-lang/tree/1f42dccf68d9eb8385724f804d998383bc563261)，再用生成的编译器处理当前主源码。`caolib` 仍是可选的库管理器：支持校验与拼装 36 条指令，但直接编译一个文件不需要它。`caolib expand` 保留给需要兼容旧编译器的场合。

[10 条基础指令](LANGUAGE.md) · [前 16 条复合指令](https://github.com/Microbiosis/cao-lang/tree/1f42dccf68d9eb8385724f804d998383bc563261) · [再加入的 10 条指令](https://github.com/Microbiosis/cao-lang/tree/1f42dccf68d9eb8385724f804d998383bc563261)
