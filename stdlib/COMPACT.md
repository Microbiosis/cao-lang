# 当前 Cao 源码紧凑化

compact、expand、format 都读取 .cao。compact 输出精简指令；expand 展开复合指令供比较；format 仅改变排版。它们不是构建的前置步骤。

    ./linux-x64/caolib compact source/compiler.cao ./compiler-small.cao
    ./linux-x64/caolib expand source/compiler.cao ./expanded-direct.cao
    ./linux-x64/caolib expand ./compiler-small.cao ./expanded-roundtrip.cao
    cmp ./expanded-direct.cao ./expanded-roundtrip.cao

旧引导文件和旧压缩实验可在历史快照查阅；本版不依赖它们。
