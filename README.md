# UniXNU-star (Xiaomi 11 Ultra / SM8350)

UniXNU Format-2 device repository for **Xiaomi 11 Ultra** (`star`, `M2102K1C`, Qualcomm SM8350 / Snapdragon 888, 12 GB RAM / 256 GB UFS), targeting **iOS 16.7.16 (`20H392`, Darwin 22.6.0 / XNU 8796.141.3, `arm64`, 4 KiB pages)**.

- Companion UEFI firmware: [lsqgg/uefi-star](https://github.com/lsqgg/uefi-star) (Project Silicium / Mu_Basecore).
- Booted non-destructively via `fastboot boot boot.img` alongside Android in dual-boot (dedicated GPT `iosroot` HFS+ partition).

## Current Hardware Status (Verified on `M2102K1C`)

| Subsystem | Status | Notes |
| --- | --- | --- |
| UEFI -> DarwinBoot -> XNU 8796 | Working | 8-core SMP (`cpus=8 sweetsmp=1`), GICv3, CNTV timer |
| Display (`AppleCLCD` / FB) | Working | 1440x3200 continuous splash FB, SpringBoard & apps render, full 24-bit passthrough |
| Hardware Backlight & Blanking | Working | SM8350 DSI0 TPG DMA FIFO MIPI DCS `0x51` 11-bit OLED dimming (`0x004..0x7ff`), `0x53 0x28` smooth dimming, `0x28`/`0x29` true display off/on |
| Touch & Physical Keys | Working | Goodix/SPI touch & power/volume keys (`sweetkeys=1`) |
| Storage (UFS 3.1 HFS+) | Working | Persistent `rd=ufsroot0 ufsroot=iosroot ufsrw=1 rootrw=1` dual-boot |
| Battery Telemetry | Working | SM8350 SPMI + QG/GLINK battery reporting (`sweetbattery=35`) |
| Hardware RTC | Working | PMK8350 SPMI `0x61` RTC (`0x6146`/`0x6148`) + per-device `sweetrtcoff=` calibration + NTP |
| USB-ECM Networking (`en0`) | Working | `IOEthernetInterface` + `IONetworkStack` (`192.168.7.2/24`), `configd` managed, NAT/DNS/HTTPS verified |
| SSH (Dropbear) | Working | Key-only root SSH over `192.168.7.2:22` (persisted on `iosroot`) |
| Wallpaper persistence | WIP | Lock/Home wallpaper may render white until investigated further |
| Native Wi-Fi / BT / Audio / GPU | Not yet | QCA6490 PCIe0, audio DSP, ALS, Adreno 660 acceleration |

## USB-ECM Networking & Live Console Logs

After booting iOS into SpringBoard, connect USB (`1209:0001` CDC-ECM) to a Linux host (or WSL2 via `usbipd attach --wsl`) and run:

```bash
# Bring up 192.168.7.1/24 + IPv4 NAT and exit immediately:
sudo python3 tools/star-usb-net.py --once

# Or bring up NAT + DHCP + capture UDP 5140 kernel console logs for 120s:
sudo python3 tools/star-usb-net.py boot.log 120
```

Once `en0` is up, the device is reachable at `192.168.7.2`.

## Calibrating Hardware RTC (`sweetrtcoff`)

PMK8350's hardware RTC counter is monotonic per device. On first boot with `sweetusblog=1`, read `counter=<C>` from the `STAR46 RTC:` log line, compute `offset = current_unix_epoch - C`, and pass `sweetrtcoff=<offset>` in `unixnu.toml` (or `board.toml`).
