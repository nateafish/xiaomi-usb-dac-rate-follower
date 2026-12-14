# Nezha OS4.0.9.0 音频库适配

## 当前系统与原始库

2026 年 12 月 10 日，通过 USB ADB root 从 Xiaomi 17 Ultra 只读采集六个目标库。设备为 `nezha / SM8850 / canoe`，运行 Android 17（SDK 37）、`OS4.0.9.0.XPACNXM`，Audio Core 为 AIDL v3。系统 incremental 为 `17OS4.0.261202.150443953.QCPECN.S`，vendor incremental 为 `OS4.0.9.0.XPACN`，安全补丁日期为 `2026-11-01`。

只读预检确认模块未安装、未待更新，六个路径均来自原厂只读分区。ADB、init、audioserver 和 Qualcomm 音频服务看到的文件一致；采集前后的版本、boot ID、音频服务 PID 及原库哈希一致。主机副本逐一通过 SHA-256 校验。原始数据与日志保留在忽略目录 `port/nezha-os4-9-0-20261210/`。

与 OS4.0.7.0 相比，策略库、Xiaomi 策略实现、AudioFlinger 和 Qualcomm HAL 已变化，策略组件库及 USB 库相同。v0.8.9 在 IOProfile 名称布局检查处拒绝该固件。

## v0.8.10 的变化

默认采样率的 `pickAudioProfile` 调用已通过 v0.8.9 的函数内定位与 PLT/GOT 核验，无需增加版本候选。其余差异经反汇编核对后分为两类：

- 包名过滤函数中的全局地址和 `memcmp` 调用位移、IOProfile 名称检查中的日志地址、LATEST_MAX 最后停止分支的日志地址变化。补充三处精确签名，保留旧候选；相关寄存器、容器步长、字段偏移及分支结构保持一致。
- 代码空洞前的 `__cfi_slowpath` 调用位移变化。改为只在 `AudioPolicyManager::setVoiceVolume(float,int,bool,int)` 内定位。CFI 类型标识、寄存器、浮点值恢复和返回分支精确匹配；仅将调用指令留给 `assert-plt-call` 解码核验，确认它仍是指向唯一 `__cfi_slowpath` PLT/GOT 绑定的直接 BL。

新版代码空洞为 `[0xc7304, 0xc8000)`，共 3324 字节，可容纳 1340 字节的策略 payload。本固件使用该原有可执行空洞，无需扩大段范围。仍保留空洞容量、占用及混合补丁状态检查。旧固件继续按各自布局选择原有空洞或受检的 PLT 尾部填充区。

## 新版文件偏移

以下数值仅供诊断，实际安装仍动态定位。

| 库 | 位置 | 文件偏移 |
| --- | --- | --- |
| `libaudiopolicymanagerdefault.so` | `selectOutput` 回调 | `0x584dc` |
| 同上 | 播放器包名过滤入口 | `0xd7ca0` |
| 同上 | LATEST_MAX 最后停止分支 | `0xd70c0` |
| 同上 | LATEST_MAX 活跃采样率分支 | `0xd7650` |
| 同上 | 空闲采样率调用点 | `0xd9884` |
| 同上 | HIFI 动态默认采样率 | `0x6bf9c` |
| 同上 | USB 采样率发送分支 | `0x8079c` |
| 同上 | 策略补丁代码起点 | `0xc7304` |
| `libaudioflinger.so` | MixerThread 同步分支 | `0x1b2ae8` |
| `libdev_usb.so` | USB 采样率表 | `0x715c` |
| `libaudiocorehal.qti.so` | 参数采样率交接 hook | `0x22fd9c` |
| 同上 | 传输工作线程 hook | `0x22f008` |
| 同上 | 无锁交接代码空洞 | `0x17acf0` |

## 原始库标识

| 库 | 字节数 | Build ID |
| --- | ---: | --- |
| `libaudiopolicymanagerdefault.so` | 969808 | `c51a198962806280868a3ca6aa4aef82` |
| `libaudiopolicycomponents.so` | 755984 | `c9af4149daa25be108ff230982b1a422` |
| `libaudiopolicymanagerimpl.so` | 702264 | `effe7127a277d61f85f7ad086e208f3e` |
| `libaudioflinger.so` | 3005168 | `be46427cefaf97c19e52c7d86af85b5a` |
| `libdev_usb.so` | 201256 | `85df7610aedee92c55b3d9614f16fbc2` |
| `libaudiocorehal.qti.so` | 2918720 | `84e98d8109f2ca2d867c79ef7bfa3d26` |

```text
7c3be67c4380044060a4f7e0965f0555e89a92b61f8e03dadc01092e076a4298  system/lib64/libaudiopolicymanagerdefault.so
9d0a5efcb6516713afaa3fab624e5a0b72503445f18f63c22d996c4929c1b5e9  system/lib64/libaudiopolicycomponents.so
5f77b5782899db25146cb56d6300fdd14088f19258ec7273b9ec00d449c18b56  system_ext/lib64/libaudiopolicymanagerimpl.so
e880a08b20bd142edc2a116f33a82db1115eaae219129b2606d53c849f937e97  system/lib64/libaudioflinger.so
d36085dbf0e4f7979ee6b94540b216d949d0f74ab0cda385fdfd5cfc8cd0c296  vendor/lib64/libdev_usb.so
83221ee976efd424d756505eddeb7fe4444aa5d31f75d4dc4b37255140e52ad6  vendor/lib64/hw/libaudiocorehal.qti.so
```

## 离线结果

OS4.0.9.0、OS4.0.7.0、OS4.0.5.0、OS4.0.0.28 和早期 Android 17 五组原库均通过两次修补及混合状态拒绝验证。四组旧固件的修补产物 SHA-256 与已发布基线一致。新版四个修补库的长度、程序头和节头均保持不变。

新增 CFI 调用测试覆盖不同链接布局、错误目标、错误分支指令、CFI 类型标识变化和返回指令变化。对新版原库副本还分别修改了 CFI 调用、类型标识、IOProfile 字段、包名过滤函数体、最后停止分支和空洞占用，七种错误输入均被拒绝。原有 payload、路由、采样率交接、PLT 和安装状态测试通过。

2026 年 12 月 10 日，经用户授权通过 USB 使用 SukiSU 安装 v0.8.10，安装器报告成功。待挂载的四个修补库 SHA-256 与离线产物逐一一致。安装期间未重启手机或音频服务；当时运行中的六个库仍为原厂版本。本记录覆盖离线回归和安装校验，未记录重启后的完整 DAC 播放测试。

产物为 `dist/xiaomi-usb-dac-rate-follower-v0.8.10.zip`。离线复验命令：

```sh
ANDROID_NDK_HOME=/path/to/android-ndk \
ANDROID17_AUDIO_ROOT=port/nezha-os4-9-0-20261210/audio \
ANDROID17_BASELINE=nezha-sm8850-canoe.conf \
bash scripts/build.sh
```
