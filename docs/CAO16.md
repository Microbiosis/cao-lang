# Cao 16：扩展指令进入正式编译器

涉及旧方言或旧引导的内容仅为历史；旧文件见 [迁移前快照](https://github.com/Microbiosis/cao-lang/tree/1f42dccf68d9eb8385724f804d998383bc563261)，不属于当前发行路径。

正式源码扩展名仍是 `.cao`。新版 `cao` 直接解析 `草·？艹曹操屮槽䒑糙嘈襙曺漕艚螬`，含 36 条已定义指令；不要求改用 `.caox`，也无需先调用 `caolib expand`。`cao` 按文件内容解析，不按扩展名选择语法：改名不会改变指令含义。`caolib 2.0` 只接受当前的 `.cao` 工作流，不接收 `.caox` 文件。原来的四字符程序和 10 条指令仍然兼容。

```sh
./bootstrap/linux-x64/cao linux-x64 examples/sixteen.cao ./sixteen
./sixteen
```

Windows PowerShell：

```powershell
.\bootstrap\win64\cao.exe win64 .\examples\sixteen.cao .\sixteen.exe
.\sixteen.exe
```

示例输出 `20`。输入仍是严格的 UTF-8，每两字一条指令。现版允许在完整指令之间使用 ASCII 空格、Tab、LF 和 CR（含 CRLF），不允许拆开双字符指令，也不接受 BOM。`曺` 和 `曹` 不合并。

## 怎么编译

```text
16 字符 .cao
    → cao 内部 UTF-8 分词与两字指令解析
    → 复合指令在内存中降级为原有指令，不生成中间文件
    → 原有优化与机器码生成
    → ELF / PE
```

这不是外部包装器。新版前端内置于编译器，[当前主源码](../source/compiler.cao) 已经使用扩展指令。当前主源码由随包的原生 G0 直接自举；四字符过渡引导仅保存在历史快照里。`caolib` 仍是可选的库管理器：支持校验与拼装 36 条指令，但直接编译一个文件不需要它。`caolib expand` 可查看当前源码的指令展开，不参与编译。

[10 条基础指令](LANGUAGE.md) · [前 16 条复合指令](https://github.com/Microbiosis/cao-lang/tree/1f42dccf68d9eb8385724f804d998383bc563261) · [再加入的 10 条指令](https://github.com/Microbiosis/cao-lang/tree/1f42dccf68d9eb8385724f804d998383bc563261)

带库源码的 `曹操` 由 ABI 绑定声明指定目标；日常普通编译不需要管理器，带库构建看 [平台状态](STATUS.md) 与 [原生库调用](../stdlib/link/README.md)。
