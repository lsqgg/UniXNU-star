# UniXNU-star (Xiaomi 11 Ultra / SM8350)

UniXNU Format-2 device repository for **Xiaomi 11 Ultra** (`star`, `M2102K1C`, Qualcomm SM8350 / Snapdragon 888, 12 GB RAM / 256 GB UFS), targeting **iOS 16.7.16 (20H392, Darwin 22.6.0 / XNU 8796.141.3, `arm64`, 4 KiB pages)**.

- Companion UEFI firmware: [lsqgg/uefi-star](https://github.com/lsqgg/uefi-star) (verified on real hardware via `fastboot boot` to Project Silicium BDS).
- Stage 1 builds a non-destructive RAM-boot `boot.img` (`fastboot boot boot.img`, zero partition writes).
