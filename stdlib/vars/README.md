# cao-vars 0.1.0：变量库

用草语言实现 **16 个可重复读写的无符号 16 位变量槽**。索引可以在运行时改变，一个程序中的多次调用共享变量表，退出后不保留。一个槽可以“未赋值”，与已经写入数值 0 不同。

这提供的是可组合库，不会给编译器添加标识符、`let`、作用域或静态类型。给槽编号起名字是使用者的约定，例如本例中 `x=槽0`、`y=槽1`、`z=槽2`。

## 直接运行

从项目根目录运行：

```sh
./stdlib/vars/bin/linux-x64/demo
```

Windows（PowerShell）：` .\stdlib\vars\bin\win64\demo.exe `。ARM64 或 RISC-V Linux 换对应目录。样例把 1000、30 分别存入 `x`、`y`，取出两值后调用数学库的 `add16`，把结果存入 `z`，再读取并打印 `1030`。可执行文件不依赖任何脚本。

## 片段接口

从纸带第 0 格进入并返回。第 0、1 格为数值（低字节在前），第 2 格为主槽编号或复制的源槽，第 3 格为复制的目标槽；两索引格原样保留。第 4 格返回状态：0 成功，1 索引不在 0～15，2 源槽未赋值。

| 片段 | 行为 |
|---|---|
| `var-set` | 写入主槽，保留数值寄存器；非法索引不修改表 |
| `var-get` | 读取主槽；失败时数值置 0 |
| `var-has` | 数值返回 0 或 1；未赋值不是错误 |
| `var-unset` | 取消主槽的赋值，数值返回 0；反复清除同一槽也成功 |
| `var-copy` | 从第 2 格指定的槽复制至第 3 格指定的槽，返回复制值；任一索引越界或源未赋值时，目标槽不变，自复制有效 |
| `var-reset` | 清空全部槽，数值返回 0；不读取索引 |

第 5～13 格供此库临时使用，调用时应留空，返回均为 0。变量表独占第 320～367 格，按槽存放低字节、高字节和赋值标志；调用 `var-reset` 初始化，勿用其他代码覆盖这段区域。片段不改动其余纸带。数学库使用的第 5～301 格与变量表不相交；调用数学片段后重新设置槽索引即可。

### 用库管理器重建样例

```sh
./linux-x64/caolib verify stdlib/vars
./linux-x64/caolib deps-build . stdlib/vars/examples/demo.workspace stdlib/vars/examples/demo.resolved var-demo.cao
./linux-x64/cao var-demo.cao var-demo
./var-demo
```

统一锁同时校验变量库条目和当前 cao-core 片段，不依赖网络。安装验证过的变量包后，保留 cao-core 和示例统一锁即可重建。Windows 换用 `win64` 目录下的管理器和编译器，输出名用 `.exe`。

## 独立原始字节命令 vars16

它在一次运行中执行多条指令，顺序保存不同的槽。每帧是 6 字节：

```text
op  slot  destination  valueLow  valueHigh  0xA5
```

| op | 行为 |
|---|---|
| 1 | set |
| 2 | get |
| 3 | has |
| 4 | unset |
| 5 | copy |
| 6 | reset |
| 0 | 单字节结束；不再读一帧 |

每条指令返回三个字节：`status valueLow valueHigh`。状态 1/2 与片段相同，状态 3 指未知操作码或坏帧。未知操作码返回 3 后继续；一帧在末尾截断或结束字节错误，返回 3 后停止，不执行该帧。若刚好在帧边界遇到 EOF，正常结束。非零状态时不应使用返回数值。输入和输出都是原始字节，不是十进制字符串。

Linux 运行协议样例：

```sh
./stdlib/vars/bin/linux-x64/vars16 < stdlib/vars/testdata/vars-sample.bin > vars-output.bin
cmp vars-output.bin stdlib/vars/testdata/vars-expected.bin
```

[验收记录](../../verification/vars-0.1.0.txt) · MIT 许可证
