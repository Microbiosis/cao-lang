# UA1 固定验收向量

- `session.in.bin` / `session.out.bin`：一轮二进制会话，测试数值加法、变量跨帧保存、管道字节取反。
- `parallel-invert.cvm` / `parallel-invert.out`：可执行 CVM2，由原汇编器从 `../fragments/parallel-invert.cao` 生成。运行时并行库结果交给管道库，再通过 hosted SYS 输出一个原始字节 `FB`。这里是二进制数据，不是 ASCII 文本 “FB”。
