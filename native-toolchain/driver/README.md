# Linux x86-64 原生构建入口

标准库：

```sh
env -i PATH=/nonexistent ./native-toolchain/experimental/linux-x64/cao-bound-schedule \
  --native-bound . ./tensor examples/native/tensor-geometry.cao examples/native/tensor-geometry.caobind
./tensor < examples/native/tensor-geometry.bin
```

已锁定的第三方 ELF：

```sh
env -i PATH=/nonexistent ./native-toolchain/experimental/linux-x64/cao-bound-schedule \
  --native-bound --provider-object . ./ember-app \
  examples/native/static-provider.cao examples/native/ember-provider.caobind \
  examples/native/provider/ember.tsv examples/native/provider/ember.lock \
  examples/native/provider/ember.o examples/native/provider/ember-object.lock
printf '\001' | ./ember-app | od -An -tx1
```

草语言机器码文本提供者使用同样的参数顺序，但去掉 `--provider-object`，并提供文本及其对象锁。Ember 预期输出 `44 06 ff ff`。

这里不再发行旧 C 启动器、独立 C ELF 链接入口或旧的 C 生成模式。当前仅第三方路径调用内部 `cao-bound-frame build image-plan`；标准库构建和 CPD1 ELF 对象处理均由草语言调度。这不是整套工具链已经脱离 C 的声明。普通编译请参见[根目录示例](../../README.md)。
