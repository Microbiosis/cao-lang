# 草语言源码解码器

`native-source-decode.cao` 直接匹配 UTF-8 字节，识别 16 个字符组成的
37 种合法指令（36 种核心指令及 ABI 调用 `曹操`），输出展开后的基本操作。
解码器使用共享 UTF-8 字节前缀的决策树；每个节点按字节值递增比较，
命中后进入下一层，叶节点直接输出指令展开。四种 ASCII 空白
只能出现在完整指令之间；非法编码、BOM、未定义组合、拆开的字对或
不完整字节都没有成功回执。

输入是原样源码字节后加 FF；FF 不可能是合法 UTF-8，宿主只在装帧时
拒绝源码里已有的 FF，再加上一个 FF。输出基本操作 `+-<>,.[]NZC`，
最后是 A8。C 表示一个 ABI 调用位置。无 A8 的部分输出无效。

该工具与[合并器](NATIVE-PRIMITIVE-FOLD.md)用于独立语义对照；正式带库降级采用 [native-source-plan](NATIVE-SOURCE-PLAN.md) 直接生成结构化 IR，继而布局和原生编码。

实现由 [字节前缀生成器](../../verification/ir/build-decode.py) 重现，发行 SDK 从草语言源码直接重建。
[词法对照](../../verification/ir/verify-decode.py) 穷举字符对并检查截断、拆字、变异 UTF-8、BOM、空白及长流。
