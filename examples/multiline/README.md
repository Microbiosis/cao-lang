# 可以换行的草语言

[count.cao](count.cao) 是真的多行源码，不是网页自动折行。它用循环把第 0 格的三个单位搬到第 1 格，最后打印 3：

```cao
草· 草· 草·
？草
  艹草 草· 艹艹 草艹
？？
艹草 ？艹
```

从项目根目录编译：

```sh
./linux-x64/cao build image stdlib/native/image/linux-x64/cao-seed stdlib/native/image/linux-x64/cao-seed.lock count examples/multiline/count.cao
./count
./linux-x64/caolib format examples/multiline/count.cao count-formatted.cao
```

Windows 换成 `win64/cao.exe` 和 `win64/caolib.exe`，可执行输出用 `count.exe`。完整指令之间可用 ASCII 空格、Tab、LF 或 CRLF；不能把 `草·` 拆成 `草` 和 `·` 两行。全角空格、BOM 和注释并未启用。旧式单行源码不必修改。

主编译器也以多行形式交付：[`source/compiler.cao`](../../source/compiler.cao)。仓库内新库源码可以同样使用换行；历史包里的单行源文件原样保留。
