# Nezha OS4.0.5.0 音频库适配

## 手机当前版本与原始库

2026 年 10 月 26 日，通过已启用 root 的 USB ADB 从连接的 Xiaomi 17 Ultra 只读拉取六个音频库。手机显示的系统版本为 `OS4.0.5.0.XPACNXM`，SDK 为 `37`，系统 incremental 为 `17OS4.0.261020.233138515.QCPECN.S`，vendor incremental 为 `OS4.0.4.1.XPACN`，安全补丁日期为 `2026-10-01`。本次以手机实际版本为目标，没有将其认定为所有发布渠道的最新版本。

采集时，ADB、init、audioserver 和 Qualcomm 音频服务的挂载信息一致：相关文件分别来自只读 EROFS 的 system、system_ext、vendor 分区，未发现这些库的自定义覆盖挂载。读取到的服务映射与原文件设备号、inode 一致。拉取后的 SHA-256 与手机端六个文件逐一相符。

采集时手机已有 `hybrid_mount`，并带有待更新标记；本次没有安装、启用或修改它，也没有安装当前采样率模块、替换设备上的音频库或重启服务。适配和测试只处理电脑上的副本。

原始文件及来源记录保存在忽略目录 `port/nezha-os4-5-0-20261026-1834/`。数据来自手机，不是重新下载的 OTA。

## 四处签名与补丁空间

`v0.8.7` 首次在 Xiaomi IOProfile 名称布局检查处中止。反汇编还确认，HIFI 默认采样率调用、LATEST_MAX 最后停止分支的日志字符串地址，以及原代码空洞前的 CFI 调用发生变化。`v0.8.8` 为这四处增加独立的精确签名，保留旧候选和原有唯一命中要求，没有扩大通配范围。

更重要的变化是原代码空洞缩小。新版空洞从 `0xc6e88` 到 `0xc7000`，只有 376 字节，无法容纳需要 1340 字节的策略补丁。继续使用原地址会覆盖 `__cfi_check`，因此本次没有在该处注入。

新版 `.plt` 在文件偏移 `0xdf780` 结束，下一个读写 LOAD 段从 `0xe0000` 开始，中间有 2176 字节的零填充。补丁占用其中前 1340 字节，即 `0xdf780` 至 `0xdfcbc`。`elfpatcher plt-cave` 只将原有只读可执行 LOAD 段的 `p_filesz` 和 `p_memsz` 从 `0xa7780` 延长到 `0xa7cbc`；文件长度、各段起点、权限和既有节均保持不变，不增加可执行页面，也不修改 CFI 代码。

分配前会检查唯一的 `.plt` 所属段、零填充、地址对齐和其他段、节、ELF 表的边界。占用范围跨越原有最后一个 4 KiB 页面、遇到 BSS、出现可写可执行段或未知占用时，中止修补。重复应用允许已保留的同一范围，但后续注入仍要求 payload 完全一致。

Android 动态链接器按 LOAD 段的文件长度映射内容，并按页面边界处理映射；本次对照了 [Bionic 的 MapSegment、LoadSegments 和 ZeroFillSegment](https://android.googlesource.com/platform/bionic/+/master/linker/linker_phdr.cpp)。这只是加载方式的源码核对，不代表已经在手机上加载并播放验证。

另修正了 ELF 引擎的可执行范围判断：先确认偏移未超出段尾，再计算剩余长度，避免无符号减法将段尾之后的地址误判为可执行范围。

## 当前系统偏移

数值均为原文件偏移，仅供诊断。安装器继续按签名、动态符号和 PLT 定位，不按系统版本号硬编码地址。

| 库 | 修补位置 | 文件偏移 |
| --- | --- | --- |
| `libaudiopolicymanagerdefault.so` | `selectOutput` 回调 | `0x584dc` |
| 同上 | 播放器包名过滤入口 | `0xd6ca0` |
| 同上 | LATEST_MAX 最后停止分支 | `0xd60c0` |
| 同上 | LATEST_MAX 活跃采样率分支 | `0xd6650` |
| 同上 | 空闲采样率调用点 | `0xd8884` |
| 同上 | HIFI 动态默认采样率 | `0x6bf1c` |
| 同上 | USB 采样率发送分支 | `0x804d4` |
| 同上 | 新的策略补丁起点 | `0xdf780` |
| `libaudioflinger.so` | MixerThread 同步分支 | `0x1b23f8` |
| `libdev_usb.so` | USB 采样率表 | `0x715c` |
| `libaudiocorehal.qti.so` | 参数采样率交接 hook | `0x22fb60` |
| 同上 | 传输工作线程 hook | `0x22edcc` |
| 同上 | 无锁交接代码空洞 | `0x17acf0` |

## 原始库校验值

| 原始库 | 字节数 | Build ID |
| --- | ---: | --- |
| `libaudiopolicymanagerdefault.so` | 953424 | `6a3d1814dc3a6ade6edbc5e786ab0c8e` |
| `libaudiopolicycomponents.so` | 755984 | `c9af4149daa25be108ff230982b1a422` |
| `libaudiopolicymanagerimpl.so` | 702272 | `f02ae437a1c4d5098ac459c8c67601ea` |
| `libaudioflinger.so` | 3005024 | `c4a75d8ff6db959b8ecdd2e4f2d508f8` |
| `libdev_usb.so` | 201256 | `85df7610aedee92c55b3d9614f16fbc2` |
| `libaudiocorehal.qti.so` | 2918680 | `86fb012ed62a03ad3ca5d1ae5170d1ee` |

```text
4089b40afd8d367c53e8977314acc02028e346151d9326d2e5ba81cfc8ee6256  system/lib64/libaudiopolicymanagerdefault.so
9d0a5efcb6516713afaa3fab624e5a0b72503445f18f63c22d996c4929c1b5e9  system/lib64/libaudiopolicycomponents.so
f3a9aed6909c4bf2c303e6f09e80d7f9e6d9a0081cf560cf82fd4c4f0f312974  system_ext/lib64/libaudiopolicymanagerimpl.so
7d19255d10a990023eff88e15d2bea29a019cde6ae04a50c85e7ea23a8a2d609  system/lib64/libaudioflinger.so
d36085dbf0e4f7979ee6b94540b216d949d0f74ab0cda385fdfd5cfc8cd0c296  vendor/lib64/libdev_usb.so
ae66c9b405dfb575f23627919e0c147dc5082ed77a30e5fed126984d2a786b3f  vendor/lib64/hw/libaudiocorehal.qti.so
```

## 验证结果与复验

新系统原库、OS4.0.0.28 OTA 原库和已有早期 Android 17 原库均通过同一新版模块的离线修补。四个修补库长度不变，重复应用的 SHA-256 一致。修改策略 payload、Qualcomm 参数 hook 或传输 hook 后，验证器均拒绝继续。旧版本仍使用原来的代码空洞，修补结果与既有记录一致。

PLT 尾部测试覆盖重复保留、已占用填充、文件截断、段与节重叠、ELF 表重叠、BSS、读写权限、地址溢出、对齐错误和多个所属段。新增可执行范围越界测试。原有 payload、USB 路由、采样率交接和安装状态测试照常执行。

复验当前手机原库：

```sh
ANDROID_NDK_HOME=/path/to/android-ndk \
ANDROID17_AUDIO_ROOT=port/nezha-os4-5-0-20261026-1834/audio \
ANDROID17_BASELINE=nezha-sm8850-canoe.conf \
bash scripts/build.sh
```

产物为 `dist/xiaomi-usb-dac-rate-follower-v0.8.8.zip`。本次完成原库适配和离线验证，尚未刷入播放测试。安装时仍保留 KernelSU 的挂载前提和禁止覆盖升级检查。
