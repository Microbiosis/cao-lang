# 草语言提供者 ELF 重定位记录

Linux x86-64 带库构建从已锁定提供者对象中选取 SHT_RELA 表。
宿主按节表顺序切出原始记录，不解释记录里的地址、类型或加数。
输入是若干个 A5 + 24 字节 ELF64 RELA 条目，最后是 A6；无重定位
的对象也要提交合法空帧。草语言校验本地 PC32/PLT32 的记录格式，
检查位置可用完整 u32 表示（当前原始对象帧范围）、符号索引是非零 u16、加数可用符号扩展
i32 表示，并且 PLT32 的加数必须为 −4。

每条结果为 11 字节、小端：位置 u32、类型 u8、符号索引 u16、加数
i32。全部通过后输出 A8。正式入口在独立原始重定位计算前检查 A6 输入结束标志、实际 25 字节帧记录数、每条 11 字节回执及 A8 完整封口，旧回执不能冒充新版。记录数必须与实际读出的表相符。草语言调度器
根据节表恢复所属节，核对补丁范围、重叠、符号和目标，然后复制由
[草语言计算的位移字节](NATIVE-PROVIDER-REL32.md)。原始 RELA 行的
读取不回退到 C；ABI 匹配和最终镜像交接仍在迁移中。

可用已锁定的第三方 ELF 目标文件测试真实跨节重定位：

```sh
PATH=/nonexistent ./native-toolchain/experimental/linux-x64/cao-bound-schedule --native-bound --provider-object . ./ember-app \
  examples/native/static-provider.cao examples/native/ember-provider.caobind \
  examples/native/provider/ember.tsv examples/native/provider/ember.lock \
  examples/native/provider/ember.o examples/native/provider/ember-object.lock
printf '\001' | ./ember-app | od -An -tx1
```

预期为 `44 06 ff ff`。Ember 的 PC32 数据引用及 PLT32 函数引用
都在此构建中应用，无运行时外部链接器或 C 编译器。预编译
`ember.o` 是已锁定的第三方输入，不是草语言驱动自举的证明。
