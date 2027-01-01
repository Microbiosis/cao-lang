# Win64 原始可写 COFF 与 CMX 每节重定位容量

原始 AMD64 COFF 入口的可写单对象解析器（非 CMX，必须具有数据
或 BSS 节）不再限定 1 MiB 输入、64 个符号、4 KiB 字符串表。
先验证实际文件 U32 长度、连续节及重定位表和 18 字节符号行
表示，然后按实际行数映射符号与名字索引。原有行号、入口/辅助
记录语义不变，独立堆排序按名字精确去重；无哈希碰撞假设。

原始可写解析器与 CMX 多对象解析器的每节 256 重定位配额一并
取消。实际 COFF U16 计数和 10 字节行决定确切表边界；保留
普通节特征、合法类型、实际节与符号范围、非重叠位置及加数检查。
不支持扩展 relocation-count overflow 记录，不修改 ABI/锁格式，
不把取消行数配额描述成无限制加载。旧纯只读单对象汇编路径仍
有固定 1 MiB/64 符号/4 KiB 字符串/256 重定位的独立限制；
CMX 单节大小、16 节、64 KiB 链接映像、256 ASLR DIR64 站点、
unwind 表及六个短导入仍分别受限。原始可写布局保持原有 CWP2
约束。

## 验收

```sh
python3 verification/win64-raw-writable-capacity/verify.py --receipt /tmp/raw.json
python3 verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --receipt /tmp/sdk.json
```

[实际验收与旧版对照](acceptance.json)：63/64/65 符号，
255/256/257/4096/10000 真实 REL32 读取，每一处均由实际程序执行，
原始/CMX 入口与独立 PE writer 产物和结果一致。联合大型对象
1,343,674 字节、16,388 行、983,044 字节字符串表，4,096 次实际
跨节数据读取使用第 16,387 行；执行返回 3。单独验证字符串
4095/4096/4097/1,048,577 字节。1,344,301 字节原生 CWB3 及文件
工作区锁完成 fresh/reviewed/replay，篡改拒绝且不留下新输出。
14 类错误输入包括后部重复名字、辅助行重定位、截断、重叠、
扩展记录标志、跨界以及快照与符号分配失败。旧小对象的载体
与新版逐字节相同。

可选 `--prior` 为含上一代 provider 和 multi-link 的目录。
旧边界同输入 21 组交错执行 CPU/RSS 记录仅说明小对象无明显
性能退化，不宣称真实 Windows OS 速度改善；大表原地排序降低
去重最坏时间复杂度至 O(n log n)。

[双代 SDK 回归](sdk-rebuild.json) 在匹配 Win64 ABI harness 中
以空 PATH 从 Cao 源码重新生成编译器及十一件原生工具。
Linux x64、ARM64/RISC-V64 不改动发行工具，分别复查已验收
重建对、重新运行跨平台回归，见 [记录](cross-regression.txt)。
未在真实 Windows OS、实体 ARM/RISC-V 板卡验收。
