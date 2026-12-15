# 数学与计算库依赖

箭头表示左侧在构建时读入右侧源码，或调用此格式/工具；不是运行时动态链接。

    gcd-i16      → [sabs × 2] + [gcd16]  → cao-signed + cao-math
    root-square  → [rsqrt] + [fmul]     → cao-real + cao-float
    row-dot      → [矩阵读入 + 矩阵乘] + [vdot] → cao-matrix + cao-vector
    任意位数命令 → cao-big 独立工具（独立十进制文本接口）
    变量/类型/函数示例 → cao-vars + cao-types + cao-fn
    cao-fn 的部分算术分支内嵌同版 cao-math 指令；不动态读取 math 包

## 三个层次

1. **运行**：目标架构和操作系统；交付的原生程序已包含所用算法。Linux 为 ELF，Windows 为 PE 并使用 Windows 系统 API；不需要加载其他草语言库，也不需要网络、Python 或 Zig。
2. **从库重新构建**：预编译 caolib 按 .lock 读取仓库内的 .cao 材料，逐项核对 SHA-256，再拼成一个 .cao 文件。随后原生 cao 生成机器码。若已有拼好的 .cao，直接用 cao，不必运行 caolib。
3. **开发工具**：重编 caolib 本身才需要 Zig。重编 cao 本身走草语言的自举入口；既有的四平台二进制不要求重新搭建种子工具链。详见 [编译器源码与自举](../../source/README.md)。

## 版本与校验边界

- [catalog.tsv](catalog.tsv) 记录每个相关包的版本、清单路径和 SHA-256。版本不依赖目录名推断。单包的 caolib verify 检查该包的清单、许可和已登记源码。
- [dependencies.tsv](dependencies.tsv) 列出三条程序各自的源码顺序、所属包、版本和校验。三份 examples/*.lock 额外锁定**实际拼装的文件**及其顺序。跨包依赖使用仓库相对路径，将原始文件直接纳入锁，没有复制一套源码。旧 .lock 支持原来的单包根拼装。caolib 0.7.0 新增 .workspace 与 .resolved，可按版本条件选取多包依赖、校验锁并复制到离线目录。catalog.tsv 仅展示清单；求解使用根目录 cao.registry 与各包的 cao.deps。
- 根目录 SHA256SUMS 覆盖整个交付内容。Git 属性保护各文件的校验字节，并让清单、锁、配方统一使用 LF；不要手工转成 CRLF 后继续沿用旧校验值。
- 整数、Cao-F16 和十进制文本是不同接口。跨界要显式转换；例如矩阵 u16 结果交给只接收 u8 的向量点积前，先检查是否超过 255。
- 定长片段要遵守各自的纸带临时区约定。任意精度文本库的工作区随位数增长，不应从含活跃变量表的数据区开始调用。
