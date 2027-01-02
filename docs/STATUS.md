# 草语言：当前能力与验收

更新：2027-01-02。本页只记录现有能力、验收边界与缺口；具体协议和测试在对应技术文档。

## 1. 架构与自举

- [Linux x64 单提供者 ELF 符号与重定位行容量](../verification/linux-x64-provider-row-count/README.md)：取消 43,690 符号及重定位行额度，实际尺寸分配，完整 U32 重定位符号索引，私有回执 11→13 字节。真实 70,011 符号、70,000 重定位、实际索引 70,010，执行读取末尾重定位槽，原生和 caolib 一致；10 类异常拒绝。现存 U32 帧/镜像及相对位移限制保留。
- [Linux x64 单提供者 ELF 普通节计数](../verification/linux-x64-provider-section-count/README.md)：CSE/CSM/CRP/CPO 全链解除 256 节额度，头回执升级至 9 字节（旧 8 字节拒绝），范围堆排序替代逐节二次扫描。实测 65,279 节真实 ELF（大部分为非空非分配节）、活代码高索引及 4.24 MB 节帧，原生与 caolib 真实锁定构建运行一致，11 类异常拒绝。扩展编号及类型等限制保留；当时独立符号/重定位行数限额已在后续解除。
- [Linux x64 多对象 ELF 普通节计数](../verification/linux-x64-elf-section-count/README.md)：预链接器 64 节、DSO 自动扫描 4,096 节人为上限解除；真实 65,279 节、活代码节 65,273 和重定位、符号表高位索引，静态及动态直接/原生工作区/caolib 运行一致；11 类异常拒绝。单提供者 CSE/CSM/CRP 当时 256 节限制已在后续解除，扩展编号仍独立。
- [Linux x64 DSO 程序头与动态表容量](../verification/linux-x64-dso-segments/README.md)：解除 256 程序头与 64 KiB 动态表人为限额；真实 300 程序头、131,072 字节动态表、第 4,097 行起的真实动态标签，直接/固定哈希/原生工作区及 caolib 构建运行一致，14 类异常拒绝；普通 U16 程序头字段和实际加载段边界保留，PN_XNUM 扩展编号未支持。
- [Linux x64 DSO 动态符号与版本定义容量](../verification/linux-x64-dso-loader-count/README.md)：解除实际 loader-view 65,536 动态符号及 2,048 版本定义额度；GNU/SysV 哈希按真实映射、U32 字段与链边界验证，版本按 15 位索引一次校验和查找。真实 GNU/SysV/双哈希 300,001 符号、末行高位调用与 2,052 版本定义实跑；去节头、raw/pin、原生工作区与 caolib 精确一致，19 类畸形输入拒绝。锁格式不变，其他 ELF/ABI 容量仍独立。

- [Linux x64 自动 DSO 发现与声明式组合锁动态容量](../verification/linux-x64-auto-dso-count/README.md)：解除自动 raw/pin 快照、导入/SONAME/已使用标记和声明式 DSO 角色/组合锁八槽额度；ET_REL 实际符号与重定位记录、基名哈希索引和精确版本匹配；保留唯一匹配、SHA 快照、格式与资源边界。实际 4,097 导入、257 DSO 原始/pin/显式结果一致，原生工作区及 caolib raw/pin 实跑；33 个声明式 DSO、末端版本化数据 GOT、CAO-COHORT2 审核重放及 9 DSO+归档 CAO-COHORT4 通过。原八槽输出精确一致。

- [Linux x64 显式动态导入动态容量](../verification/linux-x64-dynamic-import-count/README.md)：显式 --dynamic 解除八导入/DSO 数量和 prelink 每对象 256 符号/重定位行额度；高位 U32 标记、实际 ELF 字符串/符号/哈希/RELA/版本/DYNAMIC/GOT 布局、实际映像映射。真实 1,025 导入、257 不同 DSO 执行，151,720 字节 ELF 与原生工作区、caolib 一致；旧八导入保持精确字节，33 版本 DSO 与高位对象 GOT 独立实跑。自动 --shared/--shared-pin 和声明式 DSO 发现与组合锁的八槽额度仍独立待升级；保留真实格式与资源约束。

- [Win64 CMX 普通 COFF 与 BigObj 节号扩展](../verification/win64-bigobj/README.md)：普通 LLVM COFF 支持完整 0xfeff 非保留节号，BigObj v2 使用 56 字节头、20 字节符号行与 U32 节号；保留保留值、GUID、跨度、辅助行及全宽关联 COMDAT 验证。真实普通 65,279 节与 BigObj 65,538 节、131,081 符号行实跑 88；高位 REL32、CMX2 换基址间接调用、归档提取与声明式锁/审核/caolib 一致；20 类负例。原始单对象仍限普通 COFF，ABI/CWP/CWB 不变；Linux Win64 ABI harness，非 Windows OS。

- [Win64 普通 COFF 扩展重定位与原生流式重建器](../verification/win64-extended-relocations/README.md)：原始及 CMX 统一校验 U16 溢出标志、实际 U32 首记录计数和完整非重叠跨度；首记录仅计数，不参与重定位，原普通 65,535 行保持。真实 LLVM 单节 65,537 REL32、65,537 ADDR64 换基址及 65,538 .pdata 重定位（21,846 procedure）实跑。原生锁、审查重放与 caolib 一致；重建器 64 KiB 读块与实际输出增长解除旧 2 MiB 源和 65,535 字节 PE 额度，旧代先重建新小种子，再重建 65,536 字节工作区工具；6,315,727 字节源码发射 1,050,624 字节 PE 实跑远跳转。保留既有签名映像与格式边界；53 项拒绝。Linux Win64 ABI harness，非 Windows OS。
- [Win64 短导入可变名称与 CWP9/CWPA](../verification/win64-variable-import-names/README.md)：解除 31 字节符号/DLL 名称额度，精确切片键、实际长度规范化、可变记录与独立写入校验；保留原 CWP4/5/7/8 合法输出精确字节。真实 32 字节 Kernel32 导入、LLVM dlltool 归档、1,048,577 字节测试专用导入符号、65,537 字节测试 DLL 名称和 4,097 个变长导入实跑。1,025/65 字节归档导入锁、caolib 重放一致；24 项实跑、28 类拒绝。Linux Win64 ABI harness，不是 Windows OS。
- [Win64 COFF 动态符号／节名](../verification/win64-coff-name-capacity/README.md)：原始 CWP1/2 与 CMX 去除 63 字节符号名额度，CMX 分组节名使用已校验快照切片；真实 LLVM 4,097 字节名称、1,048,577 字节符号与节名跨对象／归档实跑 42，实际 8,389,097 字节归档包、1,025 字节名称锁重放及 caolib 一致。每符号及索引 100→60 字节，节及跨度 168→120；32,767 节同输入 CPU 54.94→43.81 ms、RSS 19,456→16,648 KiB。CWP/ABI/CWB 不变；短导入 31 字节字段仍独立。Linux Win64 ABI harness，非 Windows OS。
- [Win64 短导入精确索引](../verification/win64-import-index/README.md)：名称／DLL+序号实际键堆排序、二分查询、归档候选按对象符号索引查找；独立 CWP7/8 写入器也进行精确去重，保留所有实际 IAT 顺序、旧载荷及锁。16,385 个显式与归档选中导入实跑，1,445,376 字节 PE 与上一版完全一致。4,097 同输入 12 次 CPU 中位数：显式 306.48→13.95 ms（约22倍），归档 557.92→19.99 ms（约28倍），独立写入器 45.06→3.49 ms（约13倍）；11 类负例。Win64 Linux ABI harness，非 Windows OS。
- [Win64 最终短导入动态容量](../verification/win64-import-capacity/README.md)：取消固定六导入和旧名称池额度，按实际 IAT/ILT、描述符与名称规划 .idata；CWP7/8 按页移动 RX/RW 及 DIR64，保留 SDK IAT 及旧合法 CWP4/5 精确字节。7 个真实 DLL 名称函数/数据导入、4,097 个测试专用混合名称/序号导入（299,796 字节 .idata、364,032 字节 PE、RVA 0x4b000）、46/47 跨 4 KiB、257 个归档选中导入及 caolib 锁重放实跑均通过。实际容量及分配失败检查保留。Linux Win64 ABI harness，非 Windows OS；大规模 DLL 为测试专用映射。
- [Win64 CMX 动态归档成员容量](../verification/win64-archive-capacity/README.md)：取消归档 4,096 全局记录以及普通对象、短导入候选固定表，按验证后的实际候选动态分配，保留所有未选中候选结构校验与原顺序递归选择。普通和短导入各 16,385 成员实际链接执行；4,096 个未选中对象后 129 个活成员全部提取；混合 8,194 个成员加元数据的单归档与分归档、原生工作区及 caolib 锁重放一致。当时 ABI/CWP/CWB 不变，六个最终短导入额度已由 CWP7/8 后续解除；Linux Win64 ABI harness，非真实 Windows OS。
- [Win64 CMX 单对象动态节表](../verification/win64-section-capacity/README.md)：取消固定 16 节额度，按实际节数分配节表和跨度索引、按节记录辅助元数据、迭代记忆化关联 COMDAT 根，跨度与全局稳定布局堆排序。真实 LLVM 普通 COFF 达 32,767 节、65,536 符号行，实际调用高位函数并读取高位可写节退出 49；4,097 节声明式原生构建/审核/重放/caolib 一致，4,092 个关联节及归档提取通过。旧 15/16 节输出字节一致、17 节新版通过。保留普通 COFF 正有符号 16 位节号、现有节类别与其他独立边界，非 BigObj；Linux Win64 ABI harness，非真实 Windows OS。
- [Win64 CWP6 解栈元数据动态容量](../verification/win64-unwind-capacity/README.md)：取消 256 procedure 固定额度，按实际 .xdata 生成记录起点位索引、完整三元组堆排序；.pdata 按实际页数校验布局，以较小真实区段作旋转临时空间。两份原始 LLVM COFF 共 43,688 行（每份 21,844 行、65,532 条节内重定位），524,256 字节 .pdata 与 349,504 字节 .xdata 逐项验证，2,536,960 字节 PE 实际调用末端函数并读 RW 退出 49；反序记录输出字节一致。4,097 行声明式工作区、锁/caolib 实跑一致，13 页额外映像边界与异常输入拒绝通过。当时普通 COFF 单节 U16（后续支持扩展计数）、固定地址非处理器版本1解栈格式等独立限制保留；Linux Win64 ABI harness，仅验证正常调用和解栈元数据，不等同 Windows OS 堆栈解栈实测。
- [Win64 DIR64 重定位元数据动态容量](../verification/win64-dir64-capacity/README.md)：取消 CMX2/CWP3/CWP5 固定 256 记录额度，按实际选中 COFF ADDR64 表分配记录向量、堆排序；实际页块字节数决定 .reloc 原始和虚拟 extent，独立 PE 写入器按精确需要扩大载荷。跨两个对象 65,537 个真实 DIR64 记录（单节 65,535 + 2），CWP3 与 CWP5 换基址实跑 42，CWP5 进一步实跑 131,070 记录（两个反序输入节各 65,535）；4,097 独立页、49,164 字节重定位目录、16,825,856 字节 PE 实跑；1,025 记录声明式工作区与 caolib 映像一致。U32 帧、signed 2 GiB 以及单节 U16 真实 COFF 格式仍检查；当时的 256 unwind 行额度随后解除；六短导入等独立边界保留。ABI/CWP/CWB 不变；Linux Win64 ABI harness，非真实 Windows OS。
- [Win64 CWP3–6 特性映像动态容量](../verification/win64-feature-image-capacity/README.md)：ASLR、导入、组合及 unwind 共用动态布局，移除旧 64 KiB 映像、65,534 字节单节与 COMMON 和 ±128 KiB 加数额度，额外虚拟页与文件头宽度独立校验；明确保留直接 PE 写入尾部空间。CWP5 七记录 4,197,888 字节 PE（20,992,000 字节加载映像）在不同基址实跑 42，锁与声明式原生构建、caolib 复现一致；CWP6 3,149,312 字节 PE 实跑 53 并核对高 RVA 解栈数据；256 独立重定位页块实跑，257 拒绝。当时的 256 DIR64 记录额度已由后续升级解除；当时的 256 解栈记录额度随后解除；六短导入等独立限制保留。ABI/CWP/CWB 不变；Linux Win64 ABI harness，未在真实 Windows OS 验收。
- [Win64 普通 CMX1 多对象动态映像](../verification/win64-cmx-image-capacity/README.md)：取消普通固定 CWP1/CWP2 的 64 KiB 链接映像／65,534 字节单节与 COMMON 额度；选定节经共享 64 位 PE 布局校验后一次按实际文件载荷分配，BSS 只占虚拟空间；大跨对象 REL32、超过旧 128 KiB 的节内加数、独立归档和声明式对象锁一致。五对象 4,196,864 字节 PE（20,987,904 字节加载映像）实跑，近 2 GiB 只验算术。CWP3–6 特性映像额度在后续阶段解除。ABI/CWP/CWB 不变；Linux Win64 ABI harness，非真实 Windows OS。

- [Win64 原始可写 CWP2 动态映像](../verification/win64-writable-image-capacity/README.md)：普通原始 .text/.rdata/.data/.bss 取消各节 65,534 字节额度，独立 CWP2→PE 与直接路径共用 64 位全映像预布局与精确帧校验。实跑 4,196,864 字节 PE，2,097,153 字节代码、1,048,577 只读、1,048,579 初始化可写及 16,777,219 字节 BSS；远跳转、读写、BSS 零初始化通过。近 2 GiB BSS 只验格式算术（非实跑），再增一字节拒绝。ABI/CWP/CWB 不变；普通 CMX 映像在下一阶段解除，导入/ASLR/unwind 映像额度仍独立。Linux Win64 ABI harness，非真实 Windows OS。

- [Win64 只读 PE 加载映像动态容量](../verification/win64-readonly-image-capacity/README.md)：原始只读 .text/.rdata 解除 1 MiB/64 KiB 固定节额度，独立 CWP1→PE 读入使用实际快照，64 位预布局校验 PE32+ 对齐与 signed REL32。2,097,153 字节 .text 与 1,048,577 字节 .rdata 在同一实际映像执行远端跳转/读数据；直接、分阶段、锁、原生工作区与 caolib 结果一致。ABI/CWP/CWB 不变；CWP2 可写节额度后续解除；普通 CMX 映像在后续阶段解除，导入/ASLR 限制仍独立。Linux Win64 ABI harness，非真实 Windows OS。

- [Win64 原始只读 COFF 统一解析内核](../verification/win64-raw-readonly-capacity/README.md)：正式原始只读和可写入口共用动态 U32 符号/字符串表、独立排序索引和普通 U16 重定位校验；CWP1/CWP2 与 CWB3 不变。纯 .text 及 .text/.rdata 均实跑 16,388 符号、4,096 高位引用和 10,000 真实 REL32；原始只读对象可超过 1 MiB。旧只读加载映像和独立 PE carrier 读取额度后续解除；CMX 节/映像/导入限制仍独立。Linux Win64 ABI harness，非真实 Windows OS。

- [Win64 原始可写 COFF 与 CMX 重定位容量](../verification/win64-raw-writable-capacity/README.md)：可写单对象解除固定 1 MiB 快照、64 符号、4 KiB 字符串表，按真实 U32 文件和 18 字节行分配，以独立堆排序索引核查重复；原始可写及 CMX 每节重定位按普通 COFF U16 计数、真实节范围与非重叠位置处理。实测 1,343,674 字节单对象、16,388 符号、4,096 实际重定位；另实跑单节 10,000 处实际 REL32 和独立超过 1 MiB 字符串表。CWP/CWB 与 ABI 不变，旧纯只读单对象解析在后续升级统一；节/映像、ASLR 站点/导入限制仍独立。Linux Win64 ABI harness，非真实 Windows OS。

- [Win64 原生 CMX COFF 符号与字符串表动态容量](../verification/win64-symbol-capacity/README.md)：按实际文件长度分配符号行，稳定保留辅助记录与重定位行号，独立堆排序名称索引及二分查找；取消 256 符号、16 KiB 字符串表限制，支持规范 U32 ULEB128 符号索引。16,388 符号行、360,502 字节字符串表、实际高位重定位和显式/归档/声明式锁重放成功。CMX/CWB 与 ABI 不变；当时旧非 CMX 单对象及每节固定重定位额度后续部分解除；独立节、镜像及导入限制仍保留。Linux Win64 ABI harness，非真实 Windows OS。

- [线性代数精确行列式](../verification/linalg-wide-determinant/README.md)：cao-linalg 1.13.0 将方法 38 扩展至 1–8 阶同类方阵，采用分层子集递推、160 位精确整数中间量以及 i64 最终溢出检测；不改变公开 ABI、结果标签或方法号。

- [Linux x64 原始 ELF 预解析宽字段](../verification/linux-x64-provider-wide-fields/README.md)：三份纯草语言回执的节表偏移、符号名偏移和 RELA 位置由 u24 升至 u32；同步驱动及 CSE5/CRP4 消费者，RELA 预检回执按真实行数核验。实测 33,555,852 字节原始 ELF 三种偏移均超过 16,777,215，正式锁定带库构建执行。
- [Linux x64 原生提供者事务动态容量](../verification/linux-x64-provider-transaction-capacity/README.md)：取消原始对象、CSM/CSE/CRP/CPO 处理、CPR1/查询计划及镜像终结的固定 1 MiB 额度，按实际快照和帧布局分配。普通直接单对象 2 MiB 高位重定位，四对象 16 MiB 实际合并载荷，声明式源包与 DSO 实跑。U32 帧、镜像/相对重定位及当时独立原始 ELF u24 预解析字段仍受检查（后续解除）。
- [Linux x64 普通绑定载荷容量](../verification/linux-x64-bound-payload-capacity/README.md)：移除预链接器 16 KiB 固定预算、逐节同额限制、旧分段预算及冗余计数；独立 ET_REL 按实际布局，当时正式绑定使用下游 1 MiB 原始合并 ELF 载体边界（后续解除）。直接、caolib、声明式源包/归档及 DSO 实跑，以精确锁和实际重定位为准。
- [Linux x64 独立 ET_EXEC 有效加载容量](../verification/linux-x64-writable/README.md)：固定 16 KiB 加载预算改为按实际文件布局分配字节、重定位占位图和输出，BSS/COMMON 不占文件内存；布局算术、固定低地址 canonical VA 和各重定位宽度继续检查。原始锁定四对象及多对象直接入口实跑超过 1 MiB 只读、代码和可写初始化数据、16 MiB BSS。当时普通/绑定 ET_REL 仍保留 16 KiB 额度（后续解除）。
- [Linux x64 单个 ELF 目标文件快照容量](../verification/linux-x64-object-byte-capacity/README.md)：取消固定 32 KiB 目标文件快照和 64 KiB 归档成员额度，按实际文件大小分配独立快照，检查完整长度及 SHA-256，普通、归档、DSO 与声明式工作区共用同一实际资源边界。实测 1,049,568 和 16,778,208 字节真实 ET_REL 的符号表、重定位表与节表均超过旧额度；保留独立加载段、ELF 表结构及 ABI 限制。

- [Linux x64 声明式 DSO 源码产物容量](../verification/linux-x64-declared-dso-byte-capacity/README.md)：解除声明式 DSO 源码发射后固定 0xffffff 字节检查，与显式 DSO 入口统一为真实文件尺寸、SHA-256 位长度、ELF 结构和系统资源约束；原组合锁格式不变。20,174 字节 Cao 源码实际发射 16,782,032 字节无节表 DSO，导入数据文件偏移 16,781,312，双代原生 author/replay、原始 pin 输出一致；超过旧限额的有效输入、旧边界与后部数据升级均通过。

- [Linux x64 显式 DSO 文件容量](../verification/linux-x64-dso-byte-capacity/README.md)：解除显式 DSO 自动发现、SHA pin 与原生显式锁定工作区的固定 16 MiB / 0xffffff 字节文件额度；对真实文件长度做私有快照及按尺寸映射，校验完整读取与 EOF，保留 SHA 长度、ELF 结构和系统资源约束。真实 16,791,040 字节无节表 DSO，实际导入变量文件偏移 16,789,504，八个函数/数据/版本导入和三个对象正常运行，显式原始、锁定、pin 输出完全一致，旧边界及负例通过。本轮当时的声明式 DSO 源码产物额度已由后续版本解除；八最终导入/八 DSO 及其他目标格式限制仍独立。


- [Linux x64 声明式 DSO/归档容量](../verification/linux-x64-managed-dso-capacity/README.md)：解除 DSO 声明式普通对象、归档发现、递归抽取及 CAO-COHORT 2/4 的八对象/八归档额度，组合锁使用规范十进制；修复超过 999 的 DSO 源码序号路径。128 个可达包、1,001 个普通对象与两个 DSO、65,270 字节计划、120,677 字节依赖锁、130,671 字节组合锁实跑及审核重放一致。混合 65 普通对象 + 64 归档的 129 选中对象与两个 DSO、旧八对象原格式一致。保留八最终动态导入、八 DSO、单对象及有效载荷边界；当时声明式 DSO 产物文件大小后续已解除。

- [Linux x64 声明式静态归档动态容量](../verification/linux-x64-managed-archive-capacity/README.md)：可达依赖中的归档和普通对象以实际数量分配，原生构建器使用独立 argv 传递源发射快照，自动递归闭包、对象锁与私有清理按实际选中数展开；CAO-COHORT 3 对象/归档数采用规范十进制，旧锁保持原字节。127 个可达包、1,001 个真实归档与选中对象、65,140 字节计划、120,395 字节依赖锁、195,569 字节组合锁完成实际构建和审核重放；另验单归档 13 个活对象、33 普通对象与 32 归档的 65 对象静态混合闭包，旧八对象记录精确一致。此次静态验收的混合 DSO 路径已在后续独立扩容；实际对象、源编译和载荷边界仍独立。

- [Linux x64 显式静态归档动态容量](../verification/linux-x64-static-archive-capacity/README.md)：原生归档解析按实际文件、候选、引用及所需对象分配；解除固定八归档、八显式闭包对象、8 MiB、4096 记录和 256 引用额度，保持每对象锁及最高优先级定义规则。1,001 个独立归档的全部 1,001 个对象参与实际递归链接，42,071 字节选择器、130,499 字节组合锁，fresh/reviewed 与原始对象逐字节一致；有效 4,104 记录、9,611,040 字节归档分别跨旧边界，旧八对象锁保持一致。声明式自动归档与 DSO、每对象和链接载荷等独立限制不变。大型原生 bound 驱动通过现有流式草语言发射器重建。

- [Linux x64 声明式普通对象工作区容量](../verification/linux-x64-managed-object-capacity/README.md)：依赖锁生产、可达片段发现、CSP1 验证、对象与锁路径、组合锁和构建参数按实际数量动态分配；普通对象不再受固定八槽限制；127 个可达包、1,001 个真实独立对象（1,002 个源码角色），65,135 字节 CSP1、122,649 字节依赖锁、130,499 字节组合锁完成 fresh/reviewed 原生实跑；旧八对象逐字节一致、有效九对象旧代拒绝，七类负例通过。旧小组合锁原格式不变；混合归档/DSO 及实际 ELF、ABI、资源限制仍独立。工作区重建器使用现有草语言流式发射器重建增大的构建驱动，移除一个中间发射产物。

- [独立 Linux 原生 range 求解容量](../verification/standalone-range-capacity/README.md)：解除 12,000 遍历/清单加载固定额度，采用精确名称分组索引和独立 512 次候选重试保护。x64 真实选择 12,002 包、24,002 依赖、1,824,526 字节锁；旧代拒绝，新代由最高循环版本回溯成功，真实应用与审批重放逐字一致。ARM/RV 1,024 包实跑，三架构 511/512 次备用候选通过、第 513 次拒绝无残留；72 个小图差分与原 SDK 回归通过。CDP2、对象角色计划及目标格式/资源仍独立。ARM/RV 为 QEMU，Windows 未变更。

- [默认 caolib 求解容量与独立重试保护](../verification/caolib-search-capacity/README.md)：取消 12,000 总遍历/版本缓存配额，改以实际输入分配和独立 512 次有效候选重试保护。x64 实际选中 12,002 包、24,002 依赖声明、1,824,526 字节精确锁，旧代拒绝、新代锁定/校验/构建并运行输出 1；12,001 个不同 CVR3 查询获原生门控精确锁。三个 Linux 目标 511/512 次重试成功、第 513 次拒绝；保留原生帧、单独 range/CDP2、资源与目标格式边界。四目标 Zig 管理器独立重编；ARM/RV 为 QEMU、Windows 仅交叉构建。

- [ARM64/RISC-V64 原生对象角色计划动态容量](../verification/armrv-object-plan-capacity/README.md)：解除独立 1,000 角色文件名限制，使用完整十进制源计划和缓存名称，按 CBL3/CMS1/CMR1 真实字段边界与精确 EOF 校验。双目标 999/1,000/1,001 角色计划实际解析；1,002 角色真实对象调用链 fresh/reviewed、原顺序锁与 CMS1/CMR1 精确校验，输出 1021。大对象测试显式使用实际 x64 Cao 交叉编译，目标原生工具及输出程序在 QEMU 运行；小规模 17/33 角色完整匹配原生编译/重放和三位后源码样本精确对照通过。x64/Win64 对象 ABI 独立约束不变。
- [普通 CSP1 重放计划动态容量](../verification/csp1-plan-capacity/README.md)：默认 caolib、原生 author/精确/range/审查锁生产、实际重放及驱动失败清理协调解除 128 片段和三位文件名固定额度。格式不变，实际大小及精确 EOF 验证，有序重复 use 保留，1000 起用完整十进制文件名。x64 实跑 4,098 片段快照（266,375 字节计划、371,553 字节锁），ARM/RV 实跑 1,026 片段（66,695 字节计划、93,318 字节锁）；保留原始编译器/ABI，对象角色计划的独立限制不变。三目标实际源码应用、两代九个原生工具重建、四目标 Zig 管理器独立重编通过。ARM/RV 为 QEMU，Windows 管理器仅交叉构建。

- [默认 caolib 工作区与有序 use 动态容量](../verification/caolib-workspace-capacity/README.md)：普通文件实际大小与精确 EOF、动态需求/use 向量、CDL2 精确行核验、CEP1 分批效果校验，取消 64 KiB/128 行工作区固定额度。x64 实跑 4,097 distinct、4,098 use、1,024 根需求、351,422 字节工作区及 623,136 字节锁；ARM/RV 实跑 1,026 use、1,024 根需求及 156,192 字节锁。默认/原生门控锁、源和实际可执行程序一致，离线复建、晚期效果拒绝及四目标独立 Zig 重编通过。当时独立 CSP1 普通计划仍限 128 片段，下一轮已解除；当时默认 12,000 求解工作量保护随后重构；目标格式和资源限制仍独立。ARM/RV 为 QEMU，Windows 管理器仅交叉构建。

- [Win64 CMX 对象数量动态容量](../verification/win64-object-cohort-capacity/README.md)：移除固定 16 顶层记录、原生管理清单及展开后对象/导入合计限制，按实际对象和选中节动态分配、按名称排序并核验锁。129 个活对象显式/归档构建、65 个 CMX2 对象换基址、65 对象原生 managed fresh/reviewed/replay 及 65 对象/导入组合实际执行；U32 帧、6 短导入及独立 COFF/归档限制仍有效；当时 64 KiB 普通加载映像限制后续解除。Linux Win64 ABI harness，非真实 Windows OS。
- [Win64 原生工作区与使用条目动态容量](../verification/win64-workspace-capacity/README.md)：工作区按实际字节读取并先哈希，动态有序 use 向量与名称组/清单索引直接绑定效果与摘要，解除 64 KiB/128 行固定额度，保留重复和顺序。4,096 实际片段、4,099 use、1,024 根需求、361,694 字节工作区及 633,631 字节锁；另实跑 16,385 use、1,409,080 字节工作区、2,572,773 字节锁。两组 managed COFF fresh/reviewed/replay 都退出 29，双代源码重建及 29 项拒绝通过。U32 帧、路径/资源、失败搜索预算与对象 ABI 独立。Linux Win64 ABI harness，非真实 Windows OS。

- [Win64 原生依赖图与锁动态容量](../verification/win64-graph-capacity/README.md)：移除 48 已选包、2,048 需求、64 KiB 锁/审批缓冲；按名称组索引、动态选择栈与需求向量、稀疏边拓扑验证及动态精确锁写出，独立限制 512 失败搜索分支而非成功图规模。4,096 实际选包、12,282 需求、634,992 字节锁，深层冲突回溯后真实 managed COFF 应用退出 29，双代源码重建与新旧容量边界验收通过。原磁盘格式不变；工作区固定输入/使用额度已在后续升级解除；U32 构建锁长度、对象 ABI 仍独立。Linux Win64 ABI harness，非真实 Windows OS。

- [Win64 原生注册表动态容量](../verification/win64-registry-capacity/README.md)：独立 resolve/check/compose 和 managed 构建从实际注册表长度及候选行数分配；路径与身份双次原地堆排序、在名称分组内按原优先级求解。4,097 个实际包目录、474,200 字节随机顺序注册表，真实 COFF 应用退出 29，旧审核版本及新版本精确重放；128 条/74,257 字节、超过 1 MiB 注册表和 22 项拒绝通过。原格式不变；已选图与依赖锁容量后续解除；工作区输入/使用固定额度后续解除，失败搜索工作量与对象 ABI 仍独立。Linux Win64 ABI harness 验收，非真实 Windows OS。

- [Win64 原生单包元数据动态容量](../verification/win64-package-metadata/README.md)：独立 resolve/check/compose 与集成 managed 构建按实际清单、依赖长度和条目分配，使用精确 kind/name 索引及完整快照 SHA-256。实际 34 包、129 条依赖、4,099 文件/效果项、575,224 字节清单与 340,228 字节依赖，fresh/reviewed/replay 原生 COFF 应用一致退出 29；旧边界、回溯、拒绝篡改、分配失败及覆盖通过。当时独立 Win64 注册表约束后续解除，依赖图及锁缓冲也已在后续升级解除，工作区输入及使用条数、对象 ABI 独立。Linux Win64 ABI harness 验收，非真实 Windows OS。

- [caolib 单包元数据动态容量](../verification/caolib-package-metadata/README.md)：索引、清单、依赖与集合打包按实际文件和条目分配，精确 kind/name 索引与分批版本验证保留原格式和安全拒绝。三个 Linux 目标真实包签发、安装、锁、离线复制、源码构建、原生配置与应用执行超过旧 64 KiB/128 条限制；Windows 管理器交叉构建而未进行 OS 实测。该轮独立 Win64 原生解析后续另行升级，工作区/构建条目与 ABI 约束未改变。

- [Linux 原生单包清单与依赖元数据容量](../verification/native-package-metadata/README.md)：签发、安装、注册、exact/range/reviewed 共用按实际文件大小及行数分配的元数据表、精确 kind/name 索引和私有快照，移除固定 128 行、64 KiB 元数据额度。三个 Linux 目标真实签发、安装、注册和构建 1,025 文件/效果项与 1,024 依赖声明，索引 77,247 字节、清单 143,947 字节、依赖 163,251 字节；x64 另验 4,097 文件/效果项、575,051 字节清单与 416,179 字节依赖。晚期选中片段执行、审查重放和重复/篡改拒绝通过。独立 Zig caolib 元数据随后升级；Win64 单包解析元数据随后升级，普通计划与对象 ABI 仍需分开处理；ARM/RV 为 QEMU。

- [原生本地包注册事务容量](../verification/native-registry-capacity/README.md)：公开 SDK、包注册构建与模拟器嵌套调用按实际参数数分配，取消固定 48 包及注册构建的 64 KiB 工作区复制上限；包身份与输入路径精确索引，生成目录名跨 999 后使用完整十进制，保留旧注册表和锁格式。三个 Linux 目标真实 1,024 包签发、安装、注册、锁定、编译、执行和审查重放，工作区 79,834 字节、注册表 87,988 字节、锁 213,159 字节；x64 4,096 包、319,450 字节工作区及 852,135 字节锁。错误审批、重复身份和占用输出拒绝并清理私有事务。当时单包元数据 64 KiB/128 条（Linux 原生后续解除）、普通计划及对象 ABI、实际系统参数与资源仍独立；ARM/RV 为 QEMU，未做 Windows OS 实测。

- [独立原生工作区依赖图容量](../verification/standalone-native-graph/README.md)：原生 exact/range/reviewed 与公开构建入口按实际输入长度、候选、选中包、稀疏边和需求向量分配，解除固定 48 包、2,048 需求及 x64 小注册表/依赖锁等额度；显式回溯与图遍历保留 SemVer、原锁格式、顺序和效果约束。三个 Linux 目标实跑 1,024 选中包与 4,083 条依赖、213,159 字节锁，x64 4,096 选中包与 16,371 条依赖的 852,135 字节锁也通过；实际 ABI 对象构建另验大依赖闭包。x64 工作区 SDK 新增 source-built 分块发射器，以真实 Cao 编译器逐块编译及校对，绕过单个大型发射器的普通 32,766 IR 记录边界而不改变普通编译器边界。12,000 次求解工作量保护、单包清单/普通计划 128 条、原生单包签发安装、当时的注册事务（随后解除）、对象布局与 ABI 仍为独立约束。ARM/RV 为 QEMU，未进行 Windows OS 实测。

- [原生 CDP2 独立版本求解器](../verification/native-solver-capacity/README.md)：移除 CDP1 固定 16 槽/32 候选位掩码，采用按实际约束分配的稀疏候选列表、原生增量交集和非递归回溯栈、循环检测；宿主独立核验完整依赖闭包及原始版本约束。三个 Linux 目标实际 1,024 选中包、1,088 可选记录的全原生配置通过锁定、验证和运行；x64 同名 1,024 版本实跑，三目标独立求解器 4,096 槽、4,097 候选及非法帧验收，x64 错误回执拒绝通过。ARM/RV ELF 保持 64 KiB 段对齐，QEMU 实测而非物理 64 KiB 内核实测。旧 CDP1 工具须重建，磁盘锁不变；原先的 100,000 搜索步限制由后续 [CDP2 索引式搜索升级](../verification/cdp2-search-capacity/README.md) 解除；保留 512 次真正备选尝试保护。Win64 求解器入口仍不支持。

- [原生 CDG3 稀疏依赖图证书](../verification/native-graph-certificate/README.md)：取消 CDG2 固定 48 节点及平方邻接矩阵。管理器按实际边数构造消去排列，由纯草语言独立验证全部原始依赖边、最大环残留闭包和精确回执；无静默回退。x64/ARM64/RISC-V64 真实 1,024 已选包通过完整原生配置的锁定、核验、构建和应用实跑；x64 4,071 条依赖的交汇图、循环回溯、旧 CDG2 工具拒绝，以及三目标 1,024 包混合 ABI 应用通过。磁盘锁格式不变，CDG2 工具须重建；该轮独立 CDP1 求解器仍有固定容量，后续 CDP2 已解除。Windows 仅交叉构建。

- [原生 CDL2 锁写出动态容量](../verification/native-lock-stream/README.md)：流式类型行协议取代固定 48 包计数的 CDL1，按实际锁字段长度校验精确输出；CLC1 锁比较帧取消 192 KiB 固定额度。三个 Linux 目标实际 1,024 个已选包、212,300 字节锁、425,439 字节比较帧通过；1024 包混合库 ABI 应用实跑，旧磁盘锁格式不变、旧 CDL1 写出器须重建。当时 CDG2/CDP1 和独立原生图求解容量不变（CDG2 随后由 CDG3 取代）。Windows 仅交叉构建。

- [caolib 默认依赖图动态容量](../verification/caolib-graph-capacity/README.md)：取消 48 已选包/64 KiB 锁与离线注册表的固定额度，显式动态回溯栈、名称/锁定版本索引、非递归图遍历，保持锁格式与求解顺序。三个 Linux 目标实际 1,024 个已选包（212,300 字节锁）完成锁定、检查、离线复制、构建与 ABI 实跑；100 个小图对照与 4,085 条依赖的大图、循环/搜索工作量保护通过。Windows 管理器仅交叉构建，当时 CDG2/CDL1、CDP1、独立原生工作区图容量另行升级（CDL1 已由 CDL2 取代）。

- [caolib 与 Linux 原生注册表动态容量](../verification/caolib-registry-capacity/README.md)：按实际文件、流和候选数分配，取消独立管理器和 Linux 原生扫描器 128 候选/64 KiB 固定额度；身份与路径精确索引、原始行与原生回执绑定。x64/ARM64/RISC-V64 1,024 个真实候选，默认及原生门控锁、源、应用实跑；扫描器 16,384 行元数据流。Windows 管理器仅交叉构建；该轮独立 CDP1 求解器容量未变（后续 CDP2 已解除），原生 x64 工作区/包签发容量另行升级。

- ARM64/RISC-V64 [原生工作区注册表动态容量](../verification/armrv-registry-capacity/README.md)：原生精确/范围解析与审查重放按实际注册表文件大小和候选行数分配，取消原先 128 候选与 64 KiB 注册表缓冲，按键和路径核验重复。双目标 1,024 行/85,828 字节真实注册表选中最后的最高兼容版本，正式 fresh/reviewed 程序输出 42，七项异常拒绝；精确版本锁与计划跨旧边界一致、程序输出 01；220 源码块、8 双代工具、17/33 角色与每目标 1,961 数值对照通过。当时 48 已选依赖包、2,048 需求、独立 caolib 注册表扫描及 x86-64 重放注册表额度仍待升级（随后分别解除），包签发/注册事务容量独立。

- ARM64/RISC-V64 [依赖锁按实际格式分配](../verification/armrv-dependency-lock/README.md)：移除固定 64 KiB 依赖锁缓冲，依据现有合法字段、48 依赖包与 1,000 计划名派生检查范围，按实际输入分配并验证精确 EOF。双目标 274,465 字节/1,000 角色元数据、新锁和审查计划精确；243 独立链接角色正式带库 fresh/reviewed 实跑 67,288 字节锁，结果 262，篡改拒绝；290 源码块、12 双代工具及 SDK 回归通过。注册表、软件包清单、工作区/依赖声明、计划名称等独立边界仍保留。

- ARM64/RISC-V64 [工作区角色动态向量](../verification/armrv-workspace-role-vector/README.md)：取消自动发现/CMS1 生产者固定 16 角色额度，已验证锁与计划按实际角色数动态构造、CMS1 分块核验与私有缓存清理。真实 17 自动角色、33 三显式 ABI 角色的 fresh/reviewed 带库程序输出 36/52，双目标 600 角色锁与 CSP1 计划精确（62,405/39,005 字节，非 600 对象正式执行）；当时 701 角色预期锁 72,798 字节跨 64 KiB 元数据边界明确拒绝（现已解除）。CMS1 实际传输组件跨 16/32 KiB 至 40,808 字节测试通过；12 个匹配目标双代工具、288 个源码块及 SDK 相关回归通过。当时 48 依赖包、单包 128 行、私有计划三位名称仍为独立约束；依赖包及 64 KiB 元数据锁额度随后解除。

- ARM64/RISC-V64 [选中对象动态向量](../verification/armrv-selected-vector/README.md)：解除链接器 16 个选中 ELF 的固定额度，按实际对象增长描述符并动态分配最终代码/数据布局；保留 U32 记录与映像边界和固定 ABI。双目标分别实跑 129 个跨对象调用（显式、归档）与 69 个混合代码/数据对象，32 个独立指针目标；17 选中三角色正式工作区 fresh/reviewed 及 caolib 验收，140 个匹配目标双代源码块与 SDK 全回归通过。当时自动发现工作区/CMS1 独立角色额度仍为 16（本轮已解除）。

- ARM64/RISC-V64 [CMR1 归档容器解耦](../verification/armrv-cmr1-containers/README.md)：原始 CMR1 成员数量由实际 U32 字节长度和完整成员边界约束，不再把未选中的归档容器计入 14 个提供者 ELF 槽。该阶段显式提供者 ELF 限 14、最终选中对象限 16（随后取消），当时自动发现工作区的独立角色数限 16；锁格式不变。双目标 1024 成员（1023 个归档容器）实际链接与旧紧凑映像一致，17 成员三角色工作区经原生及 caolib 新锁与审查重放通过，16 选中正例、17 选中拒绝，140 个双代源码块及 SDK 回归通过。

- 普通 Win64 自举编译器[文件输入缓冲](../verification/compiler-win-input-buffer/README.md)：增加4 KiB输入页，保持文件输出缓冲与原始流即时语义。完整632,513字节编译器源码的真实ABI读调用632,515→157次；短正数读取、读取失败与越界、NUL、跨页边界及错误清理通过。四目标普通编译器均有文件输入输出缓冲。实际剩余普通自举16字节槽832→583，镜像529,920字节不变；Linux Win64 ABI测试，非Windows OS。

- ARM64/RISC-V64 [归档按需解析](../verification/armrv-archive-demand/README.md)：每轮递归提取先查询已选对象的导入一次，仅对未解析强导入找候选，取原始归档顺序最早成员。保留锁与符号语义、16个选中对象及当时的14个提供者成员限制。512已解析导入、257候选及末尾额外需求的QEMU宿主CPU中位耗时减少90.1%/88.6%，小样例有开销；正式64已解析导入、65候选管理构建实跑86及旧锁、篡改拒绝通过。

- 普通自举编译器[共用镜像前缀与一次目标分类](../verification/compiler-prefix-sharing/README.md)：Linux ELF 头及两段相同零区共享发射；保持四目标运行时字节、选择语义和原后续程序纸带状态。256种选择独立追踪、257项实际原始流/458项文件编译逐字节对照；结构化 IR 减806条，普通 x64 自举结束标记提前12,448字节，余量从54增至832槽。追加700个冷输出实际编译并执行新编译器，旧源码同负载拒绝；900仍拒绝。固定529,920字节容器及 ABI 未改变。

- 普通 Win64 自举编译器[文件输出缓冲](../verification/compiler-win-file-buffer/README.md)：4 KiB 实际缓冲，Linux Win64 ABI 测试中相同固定镜像的 WriteFile 调用从 529,920 降至 130 次，短写及失败删除新输出，原始流即时响应。小示例 CPU 中位耗时减少55.4%，其他输入有升有降；IR 增322条，当时普通固定容器含结束标记只余54个槽，后续共用前缀重构已增至832；当时Win64文件输入仍逐字节处理，后续已增加输入缓冲。非 Windows OS 性能。

- 普通 x86-64 自举编译器[文件模式缓冲](../verification/compiler-file-buffer/README.md)：4 KiB 输入、输出缓冲替代逐字节系统调用，原始流仍即时响应；固定 529,920 字节容器与语法不变，映射新增8 KiB。五组相同输入实际 CPU 中位用时减少5.3%–61.8%，各对 RSS 中位数相同；发射逻辑增加276个结构化 IR 记录，容器余量仍需继续优化。458项普通编译差分与边界测试、x64 85/24双代和65项正式SDK、其他目标原生工具回归通过。

- ARM64/RISC-V64 [符号区间索引](../verification/armrv-interval-index/README.md)：按池和偏移独立排序，通过相邻区间校验重叠及二分定位重定位归属；复用已有解析表，不新增解析或持久分配，原有符号 ID、ABI 与锁格式不变。2,048 个函数和 4,096 个命名指针槽的精确旧新对照，ARM/RV QEMU 宿主 CPU 中位用时分别下降 56.6%/51.1% 和 80.9%/61.3%；138 个双代实际源码块、各 1,962 次线代与高计数管理和旧锁都通过。非实体硬件性能。

- ARM64/RISC-V64 [重定位位点索引](../verification/armrv-reloc-index/README.md)：原始 RELA 位点排序与一次占用校验，AArch64 就近高位扫描、RISC-V 精确高位二分，保留共享高位、RELAX、原有 ABI 与锁格式。实际 4,096 条打乱 RELA 的测试中，两目标 QEMU 宿主 CPU 中位用时分别减少 96.2% 和 98.1%；小输入有轻微开销，不推断实体硬件速度。

- 普通自举编译器内核的[直线纸带归约](../verification/compiler-core/README.md)：直接优化 `source/compiler.cao`，减少 20,072 个展开基础操作、658 条结构化 IR 和 235 个 x64 自举机器码槽；语法、ABI 和固定发行容器保持不变。四目标编译器双代固定点及 x64 85/24 产物、65 项正式链接/工作区配置通过；ARM/RV SDK 各十项工具完成跨主机双代重建与对应 QEMU 实跑，Win64 ABI 11 项工具双代重建及带库回归通过。性能有升有降，不宣称整体加速。
- `source/compiler.cao`：前端、中端和原生机器码后端。
- Linux x86-64 带库编译采用[单阶段源码到结构化 IR](../source/tools/NATIVE-SOURCE-PLAN.md)，共享 UTF-8 前缀解析、流式归约、循环和绑定结构校验合一，直接输出 A4/A7 骨架，随后布局及原生编码；内部单元布局按位移编码成本重排，[生成阶段源指令减少 21.4%](../verification/ir/README.md#结构化-ir-的内部单元布局)。四目标[结构化 IR 一致性](../verification/ir/source-plan-acceptance.json)与[正式带库入口](../verification/ir/source-plan-official-bound-acceptance.json)。ARM64/RISC-V64 为 QEMU，Windows 为 Linux Win64 ABI。
- [UTF-8 残值代价分派](../verification/ir/README.md#utf-8-残值代价分派)：正式源码规划的四类配对样例 CPU 耗时下降 20.7–54.1%，语法、结构化 IR 与 ABI 不变；完整带库构建对照有升有降，不能推论全流程提速。
- [协议 03 UTF-8 原位残值分派](../verification/ir/README.md#协议03原位残值分派)：取消每一兄弟比较的残值复制，原有字节语法、IR 与 ABI 不变。生成源码指令减少 7.8%；七类规划样例 CPU 时间减少 17.2–75.3%，正式降级有升有降，完整带库构建压力样例改善 11.1%。四目标规划器双代重建，ARM64/RISC-V64 为 QEMU、Win64 为 Linux ABI 环境。
- [协议 03 输出格与纸带布局精简](../verification/ir/README.md#协议03输出格与纸带布局精简)：保持固定输出格零值，重排现有 14 格块；规划生成源码 9,291 → 8,429 条指令，减少 9.3%，实际结构化 IR 和机器帧不变。四目标双代规划器与正式带库路径验收，局部耗时变化有升有降，不宣称普遍提速。
- [源码流式规划协议 03](../source/tools/NATIVE-SOURCE-PLAN.md)：取消固定 4 MiB 基础操作展开预算，实际 IR、机器码、循环及 ABI 容量仍独立核验；完整带库入口的 SHA 快照现按 64 位消息位数检查，不再采用 u24 字节长度。正式带库实测 4,194,716 条展开操作，输出与原短程序一致；直接降级实测 33,554,432 条展开操作（旧上限八倍），仅生成 14 字节机器帧；历史 1 MiB 镜像槽曾使 41,942 条单字节输出记录拒绝；动态布局升级后不再受该固定容量限制。该轮未改变普通原生编译及当时的工作区拼接限制。
- [原生 SHA 快照宽长度与融合压缩](../verification/ir/wide-sha-public.json)：16,777,639 字节合法源码通过正式带库构建，生成并运行与旧短程序一致的 ELF；旧锁对应源码被同长度篡改后拒绝输出。1,090 次确定性随机／长度对照（含 64 MiB 样本）及 62 项 SDK 回归通过；仅变更 x86-64 快照及哈希工具，双代增量重建一致，其他工具沿用已验收的相同产物。该轮未改动当时的固定应用槽。
- [动态原生应用镜像](../verification/ir/dynamic-image-public.json)：在 Linux x86-64 带库正式入口消除固定 1 MiB 应用槽及 20 位循环跨度。按实际 IR 与机器码分配，验证 signed rel32 分支、u32 镜像相对元数据、ELF 段范围和绑定表，单提供者与标准库实跑 5.39 MB 镜像及长循环；多对象 RW/动态导入路径突破旧 1 MiB 槽和 4 MiB 后链接限制。普通编译器安装槽、提供者对象/绑定、其他目标后端及工作区资源边界仍独立存在；管理入口已实跑 1.30 MB 动态 ELF 和六个独立平衡源码片组成的 5.42 MB 动态 ELF；当时单片 1,075,434 字节源码因 StreamTooLong 被拒绝；后续包管理器升级已经解除。该变化不改变 Cao16、源绑定或库 ABI，但需成套升级 SDK；旧镜像工具的固定槽假设不能消费新的紧凑应用。
- [源码包与工作区动态容量](../verification/workspace-replay/manager-payload-acceptance.json)：移除 caolib 固定 256 KiB 单片、64 KiB 许可证、4 MiB 拼装与转换额度；单片 5,269,738 字节、1,100,000 字节许可证、5.40 MB 真实带库 ELF。原生 Linux 包签发/安装/注册/重放按实际资源流式快照，验证 4,210,709 字节单片及 134,217,729 字节注册表源；原生 x64 多对象带库工作区实跑超过 5 MB。Win64 独立 native resolve/check/compose 实测 5,242,974 字节，在 Linux Win64 ABI harness 上验收，该轮尚保留 CWB3 的 4096 字节应用源字段及对象格式限制。ARM/RV 为 QEMU；Zig caolib 四目标构建可复现，Win64 caolib 本身只交叉构建，未在 Windows OS 运行。
- [Win64 CWB3 源字段随帧长验收](../verification/windows-x64-cwb3-wide-source-abi-acceptance.json)：移除锁生成、锁验证、原生工作区、管理器中的 4096 字节应用源码独立额度；源字段按剩余帧长校验，PE 输出前缀以原始帧基址定位。1,047,824 字节源码（95,232 对有效增减指令）形成精确 1 MiB 锁帧，经原生 author/locked、工作区 fresh/reviewed/replay 及 caolib 正式入口运行，返回 32；另有 90,206 字节三对象 managed 工作区跑通，返回 46。该轮整帧 1 MiB 尚是独立缓冲区限制，超过一字节明确拒绝，CWB3 ABI 元数据、COFF 约束未放宽；并非通用任意草源码编译。Win64 仅 Linux ABI harness，不宣称 Windows OS 验收；[62 项 x64 SDK 回归](../verification/workspace-replay/win-cwb3-sdk-regression.json) 与 26,360 次数值对照全部通过。
- [Win64 CWB3 整帧动态容量](../verification/windows-x64-cwb3-dynamic-frame-abi-acceptance.json)：从固定 1 MiB 整帧缓冲改为实际文件/标准输入的分块快照及几何增长；锁生成、审查、重放和 PE 输出独立分配，整帧 U32 长度加和溢出明确拒绝，SHA 长度和填充索引用 64 位。1 MiB+1 精确锁帧、5,242,881 和 16,777,217 字节源码实际 author/fresh/reviewed/replay/caolib 路径均运行返回 32；5,767,262 字节三对象原生 managed 工作区返回 46，锁字节一致。验证截断、篡改、错误长度、超对象容量及模拟分配失败不发布文件；稀疏 4 GiB 文件在读取前按 U32 表示边界拒绝。当前独立对象/COFF 结构限制、U32 整帧表示及系统实际资源仍有效；并非通用任意源码编译。Windows 仅 Win64 ABI fixture 环境，非 Windows OS；[62 项 SDK 回归](../verification/workspace-replay/win-dynamic-frame-sdk-regression.json) 与 26,360 次数值对照全部通过。
- [Win64 CMX1/CMX2 对象集合动态容量](../verification/windows-x64-coff-wide-cmx-abi-acceptance.json)：移除原生链接输入及管理对象集合固定 1 MiB 缓冲、原生对象发射源码固定额度与 caolib 显式对象 64 KiB 限额。5,303,782 字节 CMX1、5,303,789 字节 CMX2（含 DIR64、换基址）、6,606,341 字节七指令源码发射包通过，旧锁重放及 23 项异常拒绝；U32 整帧、当时的 16 活对象与 64 KiB 普通 CMX 加载镜像限制后续解除；独立节/符号/归档约束分阶段处理。非任意 Win64 程序编译；Linux Win64 ABI 验收，非真实 Windows OS。
- [ARM64/RISC-V64 bundled source length](../verification/workspace-replay/README-target.md#bundled-emitter-source-lengths)：原生工作区针对 CMS1 捆绑中经审查的源文件不再复制到固定 64 KiB 原始 CBL3 源缓冲，只读取实际 U32 长度并保留 CSP1 SHA-256 及原生对象。两个目标实测 65,536 → 131,073 字节绑定源，CMS1 长度和哈希、旧锁重建、同长度篡改拒绝均通过。当时未改变未经捆绑的 CBL3 原始源码（后续已解除固定限额）、64 KiB CMR1 对象集合及 ABI 等独立限制。
- [ARM64/RISC-V64 原始 CBL3 源容量](../verification/armrv-wide-cbl3/README.md)：取消原生链接器、原生工作区和 caolib 的固定 64 KiB 原始源额度；锁格式保留独立非零 U32 源长度、64 位总长与 SHA 填充计数；工作区逐块核对并传送私有锁帧。直接 16,777,217 字节源码记录实跑；原生与 caolib 三对象正式带库实测 65,535/65,536/65,537/131,073 字节源码，旧锁复建、新锁授权、同长度篡改及截断拒绝通过。原始编译器资源、ABI、当时的 64 KiB ELF/CMR1 对象额度及 CPL1/CBL1/CBL2 旧协议仍独立；组合对象额度后续单独升级。
- [ARM64/RISC-V64 CMR1 组合对象容量](../verification/armrv-wide-cmr1/README.md)：取消独立的固定 64 KiB 聚合额度，派生实际 14 成员×单成员 64 KiB 与头部上限 917,568 字节；私有工作区按成员流式构造及精确验锁。该阶段的单对象及派生聚合额度后续已解除，节/池、ABI、重定位和对象数量限制仍独立。
- [ARM64/RISC-V64 单对象与归档容量](../verification/armrv-wide-object/README.md)：消除固定 64 KiB 对象/归档缓存和旧 917,568 字节聚合额度；普通 ELF、归档、CMR1 按实际 U32 长度、成员及偏移校验；发现与重放使用私有文件和固定分块缓冲。当时加载节/池、16 个选中对象、14 个提供者成员、ABI 与真实系统资源仍分别限制；64 个归档候选限制已由动态索引解除，原始 CMR1 容器数随后解耦。
- [ARM64/RISC-V64 原生加载池动态布局](../verification/armrv-dynamic-pools/README.md)：取消每个对象固定 4 KiB 代码、只读、读写与 BSS/COMMON 数据额度。先检查原始 ELF 节及对齐，再按实际初始化区分配、NOBITS 仅布局，合并映像按 U32 相对地址与真实重定位位宽校验。16 个选中对象、U16 成对低位距离及 ABI 仍独立。旧 48 槽限制随后被动态表替代。
- [ARM64/RISC-V64 动态符号与重定位表](../verification/armrv-dynamic-tables/README.md)：按完整校验的 ELF 符号和 RELA 行数分配，取消固定 48/96 槽与 64 位使用位图。
- [ARM64/RISC-V64 符号索引](../verification/armrv-indexed-symbols/README.md)：原始记录顺序不变，按名称建有序索引，二分查找导出符号；ELF 导入行号使用直接索引，局部函数、数据与常量行号使用二分。
- [原生线性代数 1.12.0 连续矩阵内积](../verification/linalg-flat-inner/README.md)：方法 46 按类型分派一次、连续 i64 归约，四目标统一契约，Linux x86-64 4×4/8×8 内积 CPU 时间降低56.7–87.3%；不增加指令或 ABI。
- [原生线性代数 1.11.0 行列归约内核](../verification/linalg-row-staging/README.md)：方法 10/47 大形状共享预解码行列，保留小形状直读、原有 ABI 和精确原子输出。四目标 269,568 次全形状及 8,404,992 次全标量矩阵乘向量对照通过；Linux x86-64 实测 4×4/8×8 矩阵乘法 CPU 时间减少 52.0–67.1%，8×8 矩阵乘向量减少 9.2–21.4%，两个小样例慢 7.0–7.6%；固定栈增加 232 字节，非全流程提速。
- 历史（协议 02，已由 03 取代）：[精确预算的十六进制倒计数](../verification/ir/README.md#精确预算的十六进制倒计数)：模式 02 改用 13 组双位计数，不增加纸带大小、语法或 ABI；1,080,000 字节实测源码规划 CPU 耗时下降 17.1%，完整源码降级下降 12.3%，输出完全一致。4 MiB 精确边界与混合权重边界均通过；小源码及整套构建不能据此推断提速。
- [有界最短指令路径](../verification/ir/README.md#有界最短指令路径)：正式源码规划生成器内的 128 格最短移动编码，14,621 → 14,175 条草语言指令；实际语义不变，完整构建耗时有升有降。
- [UTF-8 分派局部化与单元布局精简](../verification/ir/README.md#utf-8-分派局部化与单元布局精简)：15,845 → 14,621 条生成指令；正式路径取消三个废弃逻辑块，四目标规范骨架与原语法、ABI 保持一致。
- [源码计划比较状态局部化](../verification/ir/README.md#比较状态局部化)：16,680 → 15,845 条内部生成指令；全量字节比较、嵌套回调及四目标语义验证。编译器核心无一般变量类型系统，ABI 带类型契约；未引入新语法。
- 独立[规范 IR](../source/tools/NATIVE-SOURCE-IR.md)与[结构校验](../source/tools/NATIVE-STRUCTURE-LAYOUT.md)作为诊断及语义对照；普通编译器的正式语法及内部 IR 保持不变。
- `source/runtime/*.cao`：原生 SDK 组件与发射源码；可读 C/汇编开发参考仍保留。
- 普通编译、工具双代重建、带库应用、完整管理器自举分别验收。Byte emitter 重建不证明高层实现已全部迁入草语言。

## 2. 平台矩阵

| 能力 | Linux x86-64 | Linux ARM64 / RISC-V64 | Windows x64 |
|---|---|---|---|
| 普通编译 | ELF64 | ELF64 | PE32+ |
| 自举 | 完整 86 链接 + 23 工作区产物双代重建匹配（大型驱动改流式重建） | 每架构 11 项完整双代曾通过；后续增量验收 | 旧版 Windows OS 双代 12 项；新版 Linux Win64 ABI 双代 12 项 |
| 静态链接 | 显式独立对象动态容量（实测 257），声明式普通对象动态容量（实测 1,001）；显式 GNU/BSD 归档闭包动态容量（实测 1,001）；声明式静态归档自动发现动态容量（实测 1,001）；显式 DSO 自动发现动态容量（实测129）；声明式 DSO 普通对象（实测1,001）及混合归档（实测129）按实际数量分配；RO/RW/BSS、弱/COMMON/ABS/SIZE、8/16 位绝对常量（对象兼容扩展） | 按实际选中对象动态扩展（实测 129），每对象按已校验 ELF 符号及 RELA 行数分配附加命名函数、数据/导入槽与各类调用或数据重定位，ABI 角色自动识别、GNU/BSD ar 动态候选索引及限定递归选取（已取消固定 64 候选成员与固定 16 已选对象额度）；强弱函数/数据符号、可选弱 ABS32/64 指针、SHN_ABS 全局绝对常量、COMMON 暂定存储、RO/RW/BSS、PREL32、ABS32/64、地址/访存配对、ARM64 SIMD/FP B/H/S/D/Q 缩放访存与 LDRSW、单指令 LD_PREL_LO19 字面量加载、规范静态 GOT、尾调用及条件分支；RISC-V64 支持软浮点 RV64C 固定地址压缩分支/跳转重定位和规范 RELAX 伴随记录（不缩短指令）、RV64 F/D 浮点访存 FLW/FLD/FSW/FSD 地址配对（仍为整数 ABI） | COFF 对象动态容量（实测129），每对象最多16节；LLVM 原始 COFF（含空节、交错重定位、文件辅助记录与 .llvm_addrsig、固定地址 v1 unwind 元数据）、REL32、绝对/RVA/节相对、弱别名、COMMON 暂定存储、分组节、受限 COMDAT（含已选归档成员）、归档递归选取 |
| 动态链接 | 显式及自动导入/DSO 按实际数量（自动实测 4,097 / 257，声明式 33）；版本、函数/数据、可选弱函数调用、GOT 及可写绝对指针、受限 IE TLS、1/2/4/8 字节标量 COPY | 未支持通用动态链接 | 最多 6 命名或序号函数/数据导入，与选中 COFF 数量独立计数，短导入归档选取，IAT、函数 thunk，显式 DIR64 ASLR |
| 原生数值库 | 方法目录 88 项（统一分派清单 77 项）；独立 `cao-number` 三十项整数运算及 `cao-linalg` 十三项带类型向量/矩阵方法（含 u8/u16/i16 矩阵加减、普通与逐元素乘法、转置、精确行列式、矩阵迹、Frobenius 内积与矩阵乘向量） | 独立 `cao-number` 包三十项 16 位整数运算；`cao-linalg` 十三项带类型向量/矩阵方法（含 u8/u16/i16 矩阵加减、普通与逐元素乘法、转置、精确行列式、矩阵迹、Frobenius 内积与矩阵乘向量，管理工作区实跑） | `cao-number` 三十项 16 位整数运算；`cao-linalg` 十三项带类型向量/矩阵方法（含 u8/u16/i16 矩阵加减、普通与逐元素乘法、转置、精确行列式、矩阵迹、Frobenius 内积与矩阵乘向量） |
| 一键构建 | 原生依赖、普通对象、静态归档及 DSO 源码包混合发现、锁定及链接 | 原生依赖、对象与归档动态角色发现、CMS1/CMR1 构建和静态链接（依赖锁按实际大小分配；私有计划名与其他元数据边界仍在） | 原生依赖及 COFF 对象/静态归档/短导入清单、组合锁、复建 |
| 实跑口径 | Linux x86-64 原生 | 匹配架构 QEMU，非实体板卡 | 2026-12-23 旧版真实 Windows；后续 Linux Win64 ABI 测试，不代表 Windows OS |

## 3. 证据与使用入口

| 目标 | 技术文档 | 代表性验收回执 |
|---|---|---|
| Linux x86-64 | [原生驱动](../native-toolchain/driver/README.md) | [完整 SDK](../verification/linux-x64-sdk-replay/full-sdk-replay-2026-12-25.json)、[可选弱函数调用](../verification/linux-x64-sdk-replay/dynamic-weak-call-acceptance.json)、[可选弱初始化指针](../verification/linux-x64-sdk-replay/dynamic-weak-initialized-acceptance.json)、[混合 COPY](../verification/linux-x64-sdk-replay/dynamic-copy-mixed-acceptance.json)、[字节/半字 COPY](../verification/linux-x64-sdk-replay/dynamic-copy-narrow-acceptance.json)、[归档选取](../verification/linux-x64-sdk-replay/archive-ranking-acceptance.json)、[窄绝对重定位双代](../verification/linux-x64-sdk-replay/narrow-absolute-acceptance.json)、[混合对象与归档](../verification/workspace-replay/x64-managed-mixed-archive-acceptance.json)、[混合归档与 DSO](../verification/workspace-replay/x64-managed-archive-dso-acceptance.json)、[整数库](../verification/linux-x64-integer/minmax-acceptance.json)、[线性代数](../verification/linux-x64-linalg/u16-vector-acceptance.json) |
| ARM64 / RISC-V64 | [SDK 复现](../verification/workspace-replay/README-target.md) | [完整双代](../verification/workspace-replay/fresh-armrv-rebuild-2026-12-25.json)、[48 槽双代与回归](../verification/workspace-replay/armrv-wide-sdk-acceptance.json)、[GNU/BSD ar 归档选取](../verification/armrv-trio/bsd-archive-selection-acceptance.json)、[已定义弱符号](../verification/armrv-trio/defined-weak-acceptance.json)、[可选弱指针](../verification/armrv-trio/optional-weak-acceptance.json)、[绝对常量](../verification/armrv-trio/shn-abs-acceptance.json)、[COMMON 双代](../verification/armrv-trio/common-acceptance.json)、[静态 GOT](../verification/armrv-trio/got-address-acceptance.json)、[原生尾调用](../verification/armrv-trio/tail-branch-acceptance.json)、[条件分支](../verification/armrv-trio/conditional-branch-acceptance.json)、[RV64C 压缩重定位](../verification/armrv-trio/rvc-acceptance.json)、[RV64 RELAX 记录](../verification/armrv-trio/relax-hints-acceptance.json)、[RV64 F/D 浮点访存](../verification/armrv-trio/fp-address-acceptance.json)、[RISC-V64 SDK 增量双代](../verification/workspace-replay/rvc-incremental-sdk-acceptance.json)、[ARM64 ADR 地址](../verification/armrv-trio/adr-address-acceptance.json)、[ARM64 SIMD/FP 访存](../verification/armrv-trio/simd-address-acceptance.json)、[ARM64 字面量加载](../verification/armrv-trio/literal-address-acceptance.json)、[32 位绝对地址](../verification/armrv-trio/absolute32-acceptance.json)、[数值库](../verification/armrv-trio/integer-minmax-acceptance.json)、[线性代数](../verification/armrv-trio/u16-vector-acceptance.json) |
| Windows x64 | [COFF/PE](../verification/fixtures/win64-coff-provider/MULTI-LINK.md) | [旧版 OS](../verification/windows-x64-coff-acceptance-20261223.json)、[编译器原始 COFF](../verification/windows-x64-compiler-coff-abi-acceptance.json)、[LLVM 地址显著性元数据](../verification/windows-x64-coff-addrsig-abi-acceptance.json)、[PE unwind 元数据](../verification/windows-x64-coff-unwind-abi-acceptance.json)、[COMMON 双代](../verification/windows-x64-coff-common-abi-acceptance.json)、[静态及导入归档双代](../verification/windows-x64-coff-static-archive-abi-acceptance.json)、[六导入双代](../verification/windows-x64-coff-wide-import-abi-acceptance.json)、[归档 COMDAT 双代](../verification/windows-x64-coff-archive-comdat-abi-acceptance.json)、[16 项对象/导入闭包](../verification/windows-x64-coff-sixteen-sdk-acceptance.json)、[整数库及双代 SDK](../verification/windows-x64-integer-sdk-acceptance.json)、[整数有序选择](../verification/windows-x64-integer-minmax-abi-acceptance.json)、[线性代数](../verification/windows-x64-linalg-u16-vector-abi-acceptance.json) |
| 库与工作区 | [统一 ABI](../stdlib/native/SPEC.md)、[库管理](../stdlib/manager/README.md) | [x64 对象/DSO](../verification/workspace-replay/x64-managed-dso-acceptance.json)、[ARM/RV 角色自动识别](../verification/workspace-replay/auto-roles-acceptance.json) |

先前的逐阶段技术记录保留在 [完整历史状态快照](https://github.com/Microbiosis/cao-lang/blob/70fa4b45bd87479777ee4bffd25b8e8ff716fd24/docs/STATUS.md) 和各专项回执，避免重复抄写。

## 4. 还未完成

- 全量 `caolib` 高层草语言自举和完整原生 SDK 闭环。
- Linux x86-64 任意 ELF 重定位、完整 TLS、PIE、更广泛的通用动态链接。
- ARM64/RISC-V64 通用动态链接和实体板卡验收。
- Windows 更广泛的 COMDAT/其他导入归档格式、DLL 输出、TLS/unwind、任意 COFF/PE 及新版 Windows OS 实机验证。
- 运行时动态库仍由宿主装载器解析；构建期锁不固定其运行期字节。

## 5. 复现

按 [源码自举](../source/README.md) 使用上一代原生工具重建并验证新一代。原生路径不调用外部 C 工具链；验收脚本独立于日常构建。

Windows 实机验收：`python verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --require-windows --receipt NEW.json`。ARM/RV 目标验收采用匹配架构 QEMU。验收范围以实际回执为准。
