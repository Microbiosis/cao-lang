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

用 caolib deps-build . examples/libraries/demo.workspace examples/libraries/demo.resolved rebuilt.cao 重建。

[变量库](../../stdlib/vars/README.md) · [函数库](../../stdlib/fn/README.md) · [类型库](../../stdlib/types/README.md) · [集成验收](../../verification/libraries-integration.txt)
