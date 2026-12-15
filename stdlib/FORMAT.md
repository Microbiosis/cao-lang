# 草语言库格式 v1

元数据用 ASCII，字段用一个实际 TAB 分隔，行尾用 LF，最后一行也须有 LF。无空行、注释或 BOM。下文 ⇥ 代表 TAB。

## 索引与清单

根目录含 `LICENSE` 和 `cao.package`。源码路径从类型与名字推导：

- `fragment` → `fragments/{name}.cao`
- `tool` → `tools/{name}.cao`
- `example` → `examples/{name}.cao`

名字以 ASCII 小写字母开头，后续只用小写字母、数字或连字符，最长 64 字符；同种类型下名字不可重复。版本为 SemVer 文本，最长 64 字符。在 Windows 不要用设备保留名作为文件名。

`pack` 从索引计算清单。例如索引 `cao.index`：

```text
CAO-INDEX⇥1
package⇥cao-std⇥0.1.0
file⇥fragment⇥add8
```

生成 `cao.package`：

```text
CAO-PACKAGE⇥1
package⇥<包名>⇥<版本>
license⇥<许可证 SHA-256>
file⇥<类型>⇥<名称>⇥<原始字节 SHA-256>
```

`file` 行有 1–128 条；哈希为 64 个小写十六进制字符。安装只复制清单所列源码、许可证和清单，不复制配方或锁。

## 工作区与版本锁

发布使用 cao.registry 注册包，.workspace 指定精确的包、版本和要拼装的片段。caolib deps-lock 写出 .resolved（包含源文件与清单哈希），deps-check 和 deps-build 只接受匹配项。完整命令与一个可编译的工作区见 [管理器](manager/README.md)；标准库运行的字节接口见 [原生标准库数据契约](native/SPEC.md)。包元数据不承担运行时协议翻译。
