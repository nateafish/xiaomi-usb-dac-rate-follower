# Nezha OS4.0.0.28 音频库适配

## 固件与验证范围

2026 年 10 月 1 日，从 Xiaomi 官方完整包 `nezha-ota_full-OS4.0.0.28.XPACNXM-user-17.0-b3f8cb1894.zip` 按需提取 `system`、`system_ext` 和 `vendor` 中的六个音频库。下载的每个 OTA 数据块均与 payload manifest 中的 SHA-256 一致；未下载整个 ZIP，也未验证整个 ZIP 的校验值。

官方包地址为：

```text
https://bigota.d.miui.com/OS4.0.0.28.XPACNXM/nezha-ota_full-OS4.0.0.28.XPACNXM-user-17.0-b3f8cb1894.zip
```

包内 metadata 记录的设备为 `nezha`，SDK 为 `37`，安全补丁日期为 `2026-09-01`。其实际 incremental 为 `17OS4.0.260920.215924700.QCPECN.S`，完整 fingerprint 为：

```text
Xiaomi/nezha/nezha:17/CP2A.260605.016/17OS4.0.260920.215924700.QCPECN.S:user/release-keys
```

`v0.8.7` 已通过该固件的离线验证，尚未完成设备播放测试。本次未向手机推送文件、安装模块或重启音频服务。

## 框架指令变化

旧模块在 `SwAudioOutputCollection item layout` 检查处中止。新版框架中的函数地址、日志字符串地址和部分寄存器分配发生变化，旧版完整指令签名无法匹配。

输出集合条目、设备向量、设备类型、`SwAudioOutputDescriptor::mProfile` 和 `IOProfile` 名称字段的相关布局保持一致。`selectOutput` 回调前，保存 `AudioPolicyManager*` 的寄存器由 `x21` 改为 `x22`，但回调的 `x0` 至 `x4` 参数含义不变；现有路由 payload 保存并使用这些参数，无需修改汇编。LATEST_MAX 生命周期、动态默认采样率及 Qualcomm 参数和传输 hook 的既有 payload 也通过了新版库验证。

四份 Android 17 use-case 配置保留旧版签名，并增加独立核对过的新版候选。`elfpatcher find` 用 `|` 分隔候选，在同一搜索范围内统计唯一地址。所有候选均无命中，或出现两个不同地址时，中止安装；不会靠版本号强行选择地址，也没有扩大原有通配范围。

## 新版文件偏移

以下数值为原始 ELF 文件偏移，仅供核对。安装器仍按指令签名、动态符号和 PLT 重新定位，并检查分支目的地与代码空洞。

| 库 | 修补位置 | 文件偏移 |
| --- | --- | --- |
| `libaudiopolicymanagerdefault.so` | `selectOutput` 回调 | `0x5841c` |
| 同上 | 播放器包名过滤入口 | `0xd6ca0` |
| 同上 | LATEST_MAX 最后停止分支 | `0xd60c0` |
| 同上 | LATEST_MAX 活跃采样率分支 | `0xd6650` |
| 同上 | 空闲采样率调用点 | `0xd8884` |
| 同上 | HIFI 动态默认采样率 | `0x6b160` |
| 同上 | USB 采样率发送分支 | `0x7fa28` |
| 同上 | 路由及生命周期代码空洞起点 | `0xc63dc` |
| `libaudioflinger.so` | MixerThread 同步分支 | `0x1b232c` |
| `libdev_usb.so` | USB 采样率表起点 | `0x715c` |
| `libaudiocorehal.qti.so` | 参数采样率交接 hook | `0x22fb38` |
| 同上 | 传输工作线程 hook | `0x22eda4` |
| 同上 | 无锁交接代码空洞起点 | `0x17acf0` |

## 原始库标识

Build ID 只用于诊断，不作为安装放行条件。

| 原始库 | 字节数 | Build ID |
| --- | ---: | --- |
| `libaudiopolicymanagerdefault.so` | 953392 | `037a3c4064f69972b0d408f77cd20474` |
| `libaudiopolicycomponents.so` | 755984 | `c9af4149daa25be108ff230982b1a422` |
| `libaudiopolicymanagerimpl.so` | 702272 | `9c5d5d231d58ff131f8faa05deddbd16` |
| `libaudioflinger.so` | 3005096 | `6037494a6f003d000bfd0beee232a149` |
| `libdev_usb.so` | 201256 | `85df7610aedee92c55b3d9614f16fbc2` |
| `libaudiocorehal.qti.so` | 2918712 | `4641b93332a702e9d3932b05311e65fc` |

SHA-256 与相对提取目录的路径如下：

```text
1ea0a7aa758b965f3e4aa66e2446e4b6b130217beec7530d6627a222b74190d5  system/lib64/libaudiopolicymanagerdefault.so
9d0a5efcb6516713afaa3fab624e5a0b72503445f18f63c22d996c4929c1b5e9  system/lib64/libaudiopolicycomponents.so
a48b94d1081b10678e5c117b4483c86c37d8156a4fda39d4db8e70a3be7d385b  system_ext/lib64/libaudiopolicymanagerimpl.so
2860ea9251841ec3829c547522eae5673bc6d8885526f42f31d982df05d50f78  system/lib64/libaudioflinger.so
d36085dbf0e4f7979ee6b94540b216d949d0f74ab0cda385fdfd5cfc8cd0c296  vendor/lib64/libdev_usb.so
a5fc1a94a266a12caa0dd8a8af4f4b5035e0bb4f451b3a6930d5d5e80315a1d8  vendor/lib64/hw/libaudiocorehal.qti.so
```

## 离线结果与复验

新版六库检查通过，四个修补库的大小不变。第二次应用的 SHA-256 与第一次完全一致；分别损坏 Qualcomm 参数 hook 和传输 hook 后，验证器均拒绝继续。原有 Android 17 本地库也通过同一新版模块的回归验证。

构建还执行候选签名测试，覆盖旧候选、新候选、同地址去重、不同地址歧义、单候选多命中、零命中、非法候选及非执行段排除。原有 Android 16/17 payload、采样率交接、USB 路由和安装状态模型测试通过。

本地原始库保留在忽略目录 `port/nezha-os4-28/audio/`；固件 metadata 和提取来源记录位于 `port/nezha-os4-28/`。复验命令为：

```sh
ANDROID_NDK_HOME=/path/to/android-ndk \
ANDROID17_AUDIO_ROOT=port/nezha-os4-28/audio \
ANDROID17_BASELINE=nezha-sm8850-canoe.conf \
bash scripts/build.sh
```

刷入前仍需删除现有模块并重启，再安装新版。不要覆盖升级，也不要在运行中的音频服务上直接替换共享库。
