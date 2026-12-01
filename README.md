# poplar-ios — Native iOS 16.7.16 (XNU 8796) Bring-Up for Sony Xperia XZ1 (G8341 / `poplar`)

基于 `zenkernelsam/ios-xperia-xz1c`（同为 Sony Yoshino MSM8998 平台，已实现 iOS 16.7.16 桌面、ClearPad F12 触控、USB 串口调试与 Adreno 540 GPU GLES/Metal）与 `wakanameko/ios-poplar`，面向 **Sony Xperia XZ1 (G8341, 1080×1920)** 的原生 XNU 移植工程。

## 当前进度

- [x] **Stage 0**：真机硬件体检（`G8341 / BH9006TL8Y`，XBL `P_114`，`splash@0x9d400000`，`pstore@0xffc00000`，`clearpad@i2c5-0x2c` / `GPIO 125` / `1080×1920`），详见 [docs/G8341_HARDWARE_BLUEPRINT.md](docs/G8341_HARDWARE_BLUEPRINT.md)。
- [x] **Stage 1**：裸机只读 `poplar-stage1-probe.img` 实机点亮！验证 1080×1920 BGR888 MDP 显存、DTB `0x83200000`、`tg16=0`（需 4KB 页）、19.2MHz 时钟、8 核 Kryo 280 PSCI 全唤醒、GICv3 `0x17B00000` 与 `VTIMER (INTID 19)` 中断。
- [ ] **Stage 2 / 4**：通过 GitHub Actions (`macos-14`) 编译融合 `ios-xperia-xz1c` 全套驱动 + `poplar` 1080×1920 补丁的 XNU 8796 内核。
- [ ] **Stage 5**：制作 iPhone X `iOS 16.7.16 (20H392)` 根镜像并在 XZ1 上点亮桌面与触控。
- [ ] **Stage 6**：移植 Adreno 540 Freedreno GLES / Metal GPU 加速并完善外设驱动。

## GitHub Actions 云端编译 XNU 内核

将本仓库推送至公开 GitHub 仓库后，在 **Actions → Build Poplar XNU Kernel → Run workflow** 即可在 GitHub `macos-14` (Xcode 15) runner 上自动完成：
1. 拉取锁定提交的 `zenkernelsam/ios-xperia-xz1c` 与 Apple OSS `xnu-8796.141.3`；
2. 应用 [xnu/apply_poplar_1080p.py](xnu/apply_poplar_1080p.py) 将显示与触控管线精准适配至 G8341 `1080×1920`；
3. 编译并打包 `poplar-xnu-kernel` Artifact（含 `kernel.development.sweet`、`kernel.sha256`、`poplar-overlay.diff`）。
