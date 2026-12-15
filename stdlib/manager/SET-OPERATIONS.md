# 库条目的交集、并集、差集和补集

caolib 0.8.0 把一个库的**清单条目**看成集合。条目的身份由三个字段决定：

    类别（fragment / tool / example） + 条目名 + 源码的 SHA-256

三项都一致才算同一个条目；同名同类别但源码字节不同，算作两个不同的条目并标出冲突。两个源码功能看似相同，但哈希不同，也不会被自动去重。集合跟踪的是文件和身份，不判断语义等价、ABI 兼容或依赖版本是否匹配。

## 比较已有的两个库

在仓库根目录执行，其他平台使用相应目录的 caolib：

    ./linux-x64/caolib set-union stdlib/math stdlib/signed
    ./linux-x64/caolib set-intersect stdlib/math stdlib/signed
    ./linux-x64/caolib set-diff stdlib/math stdlib/signed

分别返回 A∪B、A∩B 和 A∖B。结果是 Tab 分列的清单，entry 行是成员，conflict 行只报告同名同类别的不同内容。查询不改原库，不安装或执行其中的源码。输入包的许可证和每个文件哈希都先校验。

## 补集先指定全集

    ./linux-x64/caolib set-complement <全集库> <子集库>

计算 U∖A，并要求 A 的每个条目**原样存在于 U**。只同名但 SHA-256 不同，不算子集；不满足就报 NotSubset。如果只是比较两个任意库，请用 set-diff，不要求子集关系。

## 把集合结果另建为一个包

本例把 17 个无符号数学条目和 16 个有符号整数条目合成一个有 33 条条目的新包，再查询相对于此全集的补集，得到原来的 16 个有符号条目：

    ./linux-x64/caolib set-pack union stdlib/math stdlib/signed integer-toolkit 0.1.0 ./integer-toolkit
    ./linux-x64/caolib verify ./integer-toolkit
    ./linux-x64/caolib set-complement ./integer-toolkit stdlib/math

set-pack 支持 union、intersect、diff、complement。它只复制选中的源码，重新生成 cao.index 和 cao.package；只写入新目录，不覆盖或改动原库。若输出里同名同类别的两个版本不能共存、许可证字节不同、集合为空，或原包声明了依赖，就拒绝直接重打包。需要整合有依赖的库时，仍用 [多包工作区与统一锁](README.md)。按集合打包不会自动拼装出可运行程序；选定条目之后仍按 ABI 和配方构建。

[运行验证](../../verification/caolib-0.8.0.txt)
