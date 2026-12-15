# 数值标准库：算术 → 张量 → 几何

草语言编译器不增加操作字对。Cao 通过已有的通用 ABI（曹操）调用以下两个新服务；实现属于原生标准库 cao-unified 0.4.0，不是纯 Cao 源码库。算术继续使用原 number 服务，没有新增重复的标量加减乘。张量元素使用已有的 i16 与 Cao-F16 编码；几何直接吃、吐同一张量格式。

## 张量记录（十六进制标签 17）

按字节依次为：

    17 | dtype:u8 | rank:u8 | dim:u16le[rank] | value:2-byte[count]

- dtype 03 为 i16，04 为 Cao-F16。rank 为 1–4，维度非零，元素总数不超过 2048。行主序，最右侧维变化最快。
- 不填充、不广播、不自动转换类型。不接受混合 dtype、无效 F16、重复轴、超量形状或记录尾部多余数据。
- 降到 0 阶时直接返回已有的带标签标量，不制造第二套标量格式。接口仍使用原生 ABI 的参数长度及错误状态；错误不覆盖结果。
- i16 逐元素结果检查溢出，求和/缩并以有符号 64 位累加、只检查最终结果。F16 沿用标量舍入，缩并逐个乘、逐个加，按轴索引升序，不是融合乘加，不承诺浮点结合律。
- 形状错误返回状态 03，类型错误 05，非法编码 02，算术失败 06，资源上限 08。访问不到的方法返回 01。

## 服务 10：张量

| 方法 | 参数 | 结果 |
| --- | --- | --- |
| tensor.add / tensor.mul / tensor.sub | A、B，类型与形状相同 | 同形逐元素加、乘、减 |
| tensor.reshape | A、标签 12 的 u16 维度向量 | 新形状，总元素数必须相同，数据顺序不变 |
| tensor.permute | A、标签 11 的 u8 轴顺序向量 | 轴按输入顺序重排；二维转置用 [1,0] |
| tensor.sum | A、标签 01 的 u8 轴号 | 沿轴求和，去掉该轴 |
| tensor.contract | A、B、标签 01 的 A 轴号、B 轴号 | 缩并两条等长轴；结果保留 A 的其余轴，再接 B 的其余轴 |

轴号从 0 开始。矩阵乘法是 contract(A,B,1,0)，向量点积是 contract(A,B,0,0)，无需新建平行的矩阵、向量库。原 number 中的 u8 向量/矩阵入口接收不同格式，不作为这套张量接口的别名。

## 服务 11：几何

| 方法 | 参数 | 结果 |
| --- | --- | --- |
| geometry.orient2 | 三个长度为 2 的 i16 点张量 A、B、C | (B−A)×(C−A) 的符号：07 FF/00/01 |
| geometry.orient3 | 四个长度为 3 的 i16 点张量 A、B、C、D | det(B−A,C−A,D−A) 的符号：07 FF/00/01 |
| geometry.segment_intersects2 | i16 点 A、B、C、D | 闭线段 AB 与 CD 是否相交；涵盖端点、共线重叠、零长度 |
| geometry.triangle_contains2 | i16 点 A、B、C、P | P 是否在三角形 ABC 内或边界；退化三角形返回 03 |
| geometry.affine2 | 2×3 系数张量 M、长度为 2 的点 P，dtype 一致 | M·[Px, Py, 1]，返回同 dtype 的长度 2 张量 |

精确谓词只接 i16 坐标，用有符号 64 位中间值，覆盖 i16 全域。F16 仅用于仿射变换的近似结果，不参与精确相交或方向判定。

## 原生示例

    ./linux-x64/cao build image stdlib/native/image/linux-x64/cao-seed stdlib/native/image/linux-x64/cao-seed.lock ./tensor-geometry examples/native/tensor-geometry.cao examples/native/tensor-geometry.caobind stdlib/native/abi.tsv stdlib/native/abi.lock
    ./tensor-geometry < examples/native/tensor-geometry.bin | od -An -tx1

输入仿射矩阵 [[2,0,4],[0,3,-1]] 和点 [2,3]。应用先算点 [8,8]，再把同一份张量直接传给 tensor.sum，得到带 i16 标签的 16。出错时状态仍写在原生调用约定的前两个纸带格。

    00 00 17 03 01 02 00 08 00 08 00 00 00 03 10 00
