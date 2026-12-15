# cao-big 0.1.0：任意精度十进制整数库

草语言实现的精确整数加、减、比较。两个输入都是非负十进制整数，减法结果允许为负；**不是浮点库**，没有舍入，也不支持输入负号、小数、乘除或指数记法。

| 独立命令 | 可拼装片段 | 输出 |
| --- | --- | --- |
| `bigadd` | `decimal-add` | 精确的 A + B |
| `bigsub` | `decimal-sub` | 精确的 A − B，必要时带负号 |
| `bigcmp` | `decimal-cmp` | A < B 输出 `-1`，相等输出 `0`，大于输出 `1` |

## 直接运行

输入两行 ASCII 数字，**每行至少一位且必须以 LF 或 CRLF 结束**。可有前导零；输出是无多余前导零的十进制文本，以 LF 结束。空行、空格、EOF 提前、NUL、非 ASCII 数字都拒绝并输出 `ERR`，不输出半个结果。独立命令处理一对操作数，第二行结束后的字节忽略。当前 CLI 需要看输出区分错误，退出码不区分。

Linux x86-64（ARM64、RISC-V 换同名平台目录）：

```sh
./stdlib/big/bin/linux-x64/bigadd < stdlib/big/testdata/carry.txt
printf '5\n8\n' | ./stdlib/big/bin/linux-x64/bigsub
printf '0005\n5\n' | ./stdlib/big/bin/linux-x64/bigcmp
```

Windows PowerShell（用原始重定向）：

```powershell
cmd /c ".\stdlib\big\bin\win64\bigadd.exe < .\stdlib\big\testdata\carry.txt"
```

`carry.txt` 的第一行是 40 个 9、第二行是 1，输出 1 后面跟着 40 个 0。

## 组合与重建

片段直接读写程序的标准输入输出。入口从调用者选定的格开始，要求从该格向右的工作区初始为零；有效输入正好消耗两行，返回时恢复已用工作格为零，并回到入口指针。可依次拼装片段处理后续输入对。坏输入会立即输出 `ERR` 并返回，不保证后续数据位于下一对的开头。此接口**不是**使用第 0～4 格的 `cao-math` 定长数学接口，工作区随位数增长；不得从仍有活跃变量表或其他数据的工作区直接调用。推荐独立运行，或把调用入口移到其他库的存储区右侧。

从仓库根目录验证并按锁文件拼装示例：

```sh
./linux-x64/caolib verify stdlib/big
./linux-x64/caolib build stdlib/big . stdlib/big/examples/demo.lock bignum-demo.cao
./linux-x64/cao bignum-demo.cao bignum-demo
./bignum-demo < stdlib/big/testdata/carry.txt
```

每个十进制数位占用按需增长纸带的一格数据，每位用值 1～10 表示十进制数字 0～9，0 保留作边界。算法从最低有效位处理进位和借位，负结果转换成精确的十进制幅值。没有在程序中写死位数或用宿主语言装载整数；空间与位数线性增长，当前实现反复扫描纸带，时间为二次量级，仍受机器内存和运行时间限制。编译、运行和库管理均不需要脚本。

[验收记录](../../verification/big-0.1.0.txt) · MIT 许可证
