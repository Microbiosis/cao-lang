# 一起调用变量、函数和类型库

这个草语言示例从标准输入读两个两字节小端整数，先分别存进变量，再把第二个参数检查转换为 `u8`。随后按函数编号 1 调用加法，检查进位，保存结果并重新读出，最后打印十进制。

| 输入 | 输出 |
|---|---|
| 1000、30 | `1030` |
| 1000、256 | `range`：第二个数不在 0～255 |
| 65535、1 | `overflow`：和放不进 u16 |

Linux x86-64：

```sh
./examples/libraries/bin/linux-x64/checked-add < examples/libraries/example.bin
```

Windows PowerShell：

```powershell
cmd /c ".\examples\libraries\bin\win64\checked-add.exe < .\examples\libraries\example.bin"
```

ARM64 和 RISC-V Linux 使用对应目录。用原生编译器从源码重建：`./linux-x64/cao examples/libraries/demo.cao checked-add`。也可先让库管理器从两段关闭所有循环的源码拼装：`./linux-x64/caolib build stdlib/vars . examples/libraries/demo.lock rebuilt.cao`。所有逻辑都在 `.cao` 里，没有运行时脚本。

[变量库](../../stdlib/vars/README.md) · [函数库](../../stdlib/fn/README.md) · [类型库](../../stdlib/types/README.md) · [集成验收](../../verification/libraries-integration.txt)
