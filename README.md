# 草语言（Cao 16）

草语言是一个娱乐性编程语言项目，包含能自举、能直接生成机器码的编译器、虚拟机和离线标准库。**新版 `cao` 直接编译 16 字符 `.cao`：36 条指令，不再需要先转换方言。** 原四字符源码和旧 `.caox` 输入仍然有效。

## 快速运行

Linux x86-64：

```sh
./linux-x64/cao examples/sixteen.cao ./sixteen
./sixteen
```

Windows x86-64（PowerShell）：

```powershell
.\win64\cao.exe .\examples\sixteen.cao .\sixteen.exe
.\sixteen.exe
```

样例输出 `20`。旧样例 `examples/one.cao` 仍输出 `1`。ARM64 和 RISC-V Linux 分别用 `linux-arm64` 和 `linux-riscv64`。输出文件必须是新文件；若 Linux 解压后丢了执行位，给对应程序执行 `chmod +x`。

## 语言与编译器

源码仅允许 `草·？艹曹操屮槽䒑糙嘈襙曺漕艚螬`，UTF-8、两字一条指令，无空格、换行或 BOM。已定义的指令与格子副作用见 [Cao 16](docs/CAO16.md)。

`cao [目标] 源文件 新输出文件`：支持 `linux-x64`、`linux-arm64`、`linux-riscv64` 和 `win64`，不指定目标时默认本机。编译单个程序不需要脚本、Zig、C 工具链或外部链接器。生成的 RISC-V 可执行文件面向 RV64IM Linux 用户态。

[source/compiler.cao](source/compiler.cao) 是独立编译器主源码，仍只用原版四字符撰写。扩展指令直接在编译器内部降级。没有中间文件，也没有借助 `caolib`。历史上 TypeScript 版的插件式微内核与当前单体编译器并非同一版本。

## 标准库和验证

[stdlib/](stdlib/) 含 7 个可组合模块和离线库管理器。还可以编译 [草语言虚拟机](examples/cao-vm.cao)，输入 `examples/countdown.cvm`，得到 `321`。

[本版验证](verification/cao16-direct.txt) · [上一版四平台实跑](verification/runtime.md) · [历史三轮自举](verification/bootstrap-three-rounds.txt) · [项目演进](docs/HISTORY.md) · [MIT 许可证](LICENSE)
