# Sony Xperia XZ1 (G8341 / `poplar`) 真机硬件档案

> 采集时间：2026-12-01  
> 设备序列号：`BH9006TL8Y` | 型号：`G8341` (`poplar` / `SoMC Poplar-ROW`)  
> 当前底层系统：LineageOS (`4.4.302-whatawurst+`, Android 13 / TQ3A)  
> 引导版本：`1306-5035_X_Boot_MSM8998_LA2.0_P_114`（与 `ios-xperia-xz1c` 的 `P_114` XBL 完全一致！）

---

## 1. 与 `ios-xperia-xz1c` (`lilac`) / `ios-poplar` 的关键硬件对照

| 子系统 | G8341 (`poplar`) 真机实测值 | `ios-xperia-xz1c` (`lilac`) | 复用结论 |
| :--- | :--- | :--- | :--- |
| **SoC / CPU** | Qualcomm MSM8998 (4×Kryo 280 Silver `0..3` + 4×Kryo 280 Gold `0x100..0x103`, ARMv8.0 无 LSE, 4KB 页) | 完全一致 | **100% 复用** |
| **XBL 引导版本** | `P_114` (`1306-5035_X_Boot_MSM8998_LA2.0_P_114`) | `P_114` / `O82` | **热重启进 Fastboot 寄存器完全一致** (`0x146bf764` + cookie `0x146bfb14=0xDEADD00D`) |
| **物理内存 (4GB)** | 低段 `0x80000000~0xffafffff`（含保留区）；高段 `0xffd00000~0x17e4bffff` | 相同 4GB 布局 | XNU 高段映射 `0x102000000` (大小 `0x7a000000`) 直接可用 |
| **显存 (Splash FB)** | `splash_region@0x9d400000` (36 MiB), `mdss_mdp@0x0c900000`, `Continuous splash enabled` | `0x9d400000` | 基址一致；**分辨率不同**：G8341 为 **1080×1920**（lilac 为 720×1280） |
| **面板信息** | `lcdid_adc=228`, `Panel Name = 9`, `1080×1920@60Hz` | 720×1280 | Stage 1 由 `con_autodetect()` 实时读 MDP 管线寄存器确认 bpp/stride |
| **持久日志 (pstore)** | `pstore_reserve_mem_region@0xffc00000` (1 MiB) | `0xffc00000` | 重启不丢内存日志，排错神器 |
| **触控 IC** | **`clearpad` (Synaptics F12)**，挂在 **`i2c-5` 地址 `0x2c`** (`5-002c`) | Synaptics ClearPad F12 | **同家族驱动！** 仅需核对 I2C 总线号与 1080×1920 坐标映射 |
| **GPU & SMMU** | `kgsl-3d0@0x05000000` (Adreno 540), `smmu-kgsl@0x05040000` | 完全一致 | **Adreno 540 Freedreno GLES + Metal 管线可直接复用！** |
| **PMIC / SPMI** | `PM8998 v2.0 @ SID0`, `PMI8998 v2.1 @ SID2`, SPMI `@ 0x0800f000` | 完全一致 | 按键 (`qpnp_pon` + `gpio-keys`)、WLED 背光同源 |
| **看门狗 / 电源** | `msm-watchdog@0x17817000`, `pshold@0x010ac000` | 完全一致 | `wdt.c` 直接复用 |
| **USB 控制器** | `dwc3@0x0a800000` | 完全一致 | USB 串口调试/截图驱动可直接复用 |
| **UFS 闪存** | Samsung `KLUCG4J1` (64 GB, **4KB 逻辑块**), `ufshc@0x01da4000`, `ufsice@0x01db0000` | 同款 4KB 逻辑块 UFS | 分区表详见下表 |

---

## 2. G8341 UFS 关键分区地图（🚨 红线标注）

> 逻辑块大小 `4096 B`（1 个 4K 块 = 8 个 512B 扇区）。`sysfs` 报告的 `start` / `size` 单位为 **512B 扇区**。

| 分区 | 设备节点 | 起始 512B 扇区 | 起始 4K 块 (LBA) | 大小 | 安全等级 |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **`TA`** | `sda1` | `48` | `6` | 2 MiB | **⛔ 绝对禁区（索尼硬件加密/DRM/校准区）** |
| **`xbl` / `xblbak`** | `sdb1` / `sdc1` | `48` | `6` | 4 MiB | **⛔ 绝对禁区（一级引导）** |
| **`abl` / `ablbak`** | `sda11` / `sda12` | `51248` | `6406` | 1.5 MiB | **⛔ 绝对禁区（Fastboot/引导）** |
| **`persist` / `modemst1/2`** | `sda33` / `sda49` / `sda50` | — | — | — | **⛔ 绝对禁区（射频/传感器校准）** |
| **`boot`** | `sda38` | `522840` | `65355` | 64 MiB | 已只读备份至 `device_dump/stock_los_boot.img`；前期仅用 `fastboot boot` 不刷写 |
| **`appslog`** | `sda58` | `1666080` | **`208260`** | 16 MiB | 与 `ios-xperia-xz1c` 的 `APPSLOG_LBA = 208260` **完全一致** |
| **`userdata`** | `sda66` | `16086056` | `2010757` | ~51.9 GiB | 未来 Stage 5 存放 iOS 16.7.16 HFS+ 根文件系统（Stage 1~4 完全不碰） |

---

## 3. Boot 镜像格式（从 `stock_los_boot.img` 实测解析）

- Header Version：`0` | Page Size：`4096`
- `kernel_offset = 0x8000` | `ramdisk_offset = 0x1000000` | `tags_offset = 0x100`
- 内核打包格式：**`gzip(Image) + 原始多 DTB (boot_appended.dtb, 1,815,726 B)`**
  - 内含 4 个串联的 FDT（`491,511 B` + `326,899 B` + `498,656 B` + `498,660 B`），Sony ABL 会按主板 ID 自动匹配 `poplar` DTB 并把地址通过 `x0` 寄存器交给我们的 `shim`。
