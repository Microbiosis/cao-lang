# 整库去重：caolib 0.9.0

集合运算比较库里的**条目**；注册表去重比较**整份包**，以「包名 + 完整版本号」为身份。

    ./linux-x64/caolib registry-audit .
    ./linux-x64/caolib registry-dedup . ./clean-local-registry

第一个命令只检查和报告。第二个命令在新目录创建干净的离线注册表和包，不删除或改写原目录。可直接用它：

    ./linux-x64/caolib deps-check ./clean-local-registry stdlib/compute/examples/row-dot.workspace stdlib/compute/examples/row-dot.resolved
    ./linux-x64/caolib deps-build ./clean-local-registry stdlib/compute/examples/row-dot.workspace stdlib/compute/examples/row-dot.resolved row-dot.cao

ARM64、RISC-V 64 与 Windows x64 换用对应版本的 caolib。生成的目录只含注册表、已登记的包源码、许可证、清单、依赖声明和检查报告。不会复制预编译程序、未登记的附件或开发文件。

## 去重规则

- **同名同版本且内容相同**：确认清单字节与依赖声明字节一致，并逐项校验许可证和源码。保留路径字典序最前的一份；重复登记同一路径也去除。输出不依赖原登记顺序。
- **同名同版本但内容不同**：报告 conflict，并拒绝生成去重目录。不会随机挑一份，也不会覆盖。
- **同名不同版本**：不是重复，保留。解析工作区时仍由依赖求解器选择每个包的单一版本。
- **同一份内容使用了不同包名**：报告 alias 供检查。包名可能被别人的项目或锁引用，不自动改名或合并。

现有包的文件未改动时，去重目录生成的注册表可以直接使用原工作区与锁；锁不绑定文件夹路径。发现篡改的源码或许可证时校验会失败，不能用去重掩盖校验错误。目标目录必须是新目录。

[0.9.0 验证记录](../../verification/caolib-0.9.0.txt) · [库条目集合运算](SET-OPERATIONS.md)
