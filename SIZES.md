# ISO sizes

Server edition target: 300 MB (fungible, not a gate).

| Date | Build | ISO | squashfs | initrd | Note |
|---|---|---|---|---|---|
| 2026-10-26 | M0, `--firmware-chroot true` | 811 MB | 666 MB | 118 MB | all firmware packages pulled in (851 MB firmware) |
| 2026-10-26 | M0, `--firmware-chroot false` | 270 MB | 202 MB | n/a | bare: kernel, live-boot, systemd only |
| 2026-11-02 | M2, tetronos-live-config (kmscon, tetron suite) | 368 MB | 300 MB | 42 MB | over target: kmscon pulls the mesa GL stack (libllvm19 127 MB, mesa-libgallium 42 MB, libz3-4 27 MB installed); tetron 29 MB. M3 candidates |
| 2026-11-03 | D1 desktop, FIRMWARE=all (`tetronos-desktop-fw`) | 1040 MB | n/a | n/a | 553 packages, 33 firmware packages (about 540 MB of the size, see M0 row); target fungible, no target set for desktop |
| 2026-11-04 | server + python3, python3-apt (Ansible) and tetronos-branding | 375 MB | n/a | n/a | +7.3 MB over the 2026-11-03 server ISO (368,050,176 to 375,390,208 bytes); Ansible ping, facts and apt module pass against the live VM |
| 2026-11-08 | server, tetron 0.15.3, tetron-wm 0.15.5 | 377 MB | n/a | n/a | +2.1 MB over the 2026-11-04 server ISO (375,390,208 to 377,487,360 bytes), from newer tetron suite packages |
| 2026-11-09 | server, tetron-wm 0.15.6 (local debs), tetronos-core 0.15.0-7 with tetronos-nerd-font-symbols | 381 MB | n/a | n/a | +3.1 MB over the 2026-11-08 server ISO (377,487,360 to 380,633,088 bytes), mostly the symbols Nerd Font now in tetronos-core |
| 2026-11-13 | D1 desktop, FIRMWARE=all, v0.15.2 beta: tetron-wm 0.15.7 with essentials and recommended, tetron-browser 0.15.5 | 1619 MB | n/a | n/a | +579 MB over the 2026-11-03 desktop ISO (1040 MB), mostly the recommended app collection; boots BIOS and UEFI (tests/boot-live.sh, 30 s to login); first published ISO |
| 2026-11-15 | server, tetron 0.15.4, tetron-wm 0.15.13, tetronos-firmware-wifi (Intel, Realtek, MediaTek, Atheros, Broadcom, misc firmware, wpasupplicant, iw) | 515 MB | n/a | n/a | +134 MB over the 2026-11-09 server ISO (380,633,088 to 514,850,816 bytes), the wifi firmware set so a wifi-only laptop gets online (about 76 MB of debs, more installed); a plain server with ethernet only could skip it, USER decision 2026-11-15 to keep wifi in every server |
| 2026-11-15 | server, FIRMWARE=all (`tetronos-server-fw`), tetronos-firmware | 907 MB | n/a | n/a | the rest of the firmware on top of the wifi set (tetronos-firmware metapackage replaces live-build --firmware-chroot) |
| 2026-11-15 | desktop (`tetronos-desktop`, no -fw in the name), tetron-wm 0.15.13, tetronos-firmware, casttui, tetron-appstore | 1619 MB | n/a | n/a | same size as the 2026-11-13 desktop ISO to the byte (1,619,443,712); desktop hooks now in the tetronos-desktop-config postinst |
| 2026-11-15 | server TEST build `tetronos-server-nogl` (TAG=nogl): kmscon 10.0.4-1~bpo13+1tetronos1 built without OpenGL (video_drm3d, renderer_gltex off) | 459 MB | n/a | n/a | -56 MB against the same-day server ISO (514,850,816 to 459,276,288 bytes): libgbm1, libegl-mesa0, libegl1, libgles2, mesa-libgallium, libllvm19 and libz3-4 are gone; candidate for the hardware speed gate, not in the manifest |
| 2026-11-18 | server TEST build `tetronos-server-session` (TAG=session): tetronos-core 0.15.0-8 (libpam-systemd, dbus-user-session), tetron-catalog-data | 460 MB | n/a | n/a | +1 MB against the same-day server ISO (459,276,288 to 460,324,864 bytes); server-fw TEST build (TAG=session, + pipewire-alsa, wireplumber in tetronos-firmware 0.15.0-2) 829 MB, +17 MB against the same-day server-fw ISO |
| 2026-11-25 | server v0.15.8 (`tetronos-server-v0158`): tetronos-storage (udisks2, exfatprogs, dosfstools, ntfs-3g), tetron-wm 0.15.25, tetronos-install 0.15.1 | 490 MB | n/a | n/a | +29 MB over the 2026-11-18 server ISO (460,324,864 to 489,684,992 bytes): udisks2 with libblockdev and the filesystem tools, and the installer; first published server ISO. Desktop v0.15.8 1627 MB (1,627,389,952 bytes) |
| 2026-12-01 | server v0.15.13 (`tetronos-server-v01513c`), the same size as the 2026-11-30 test builds wm01529 and wm01531 | 501 MB | n/a | n/a | +12 MB over the 2026-11-25 server ISO (489,684,992 to 501,219,328 bytes), from newer tetron suite packages (tetron 0.15.7 to 0.15.9, tetron-wm 0.15.25 to 0.15.34, tetronos-install 0.15.1 to 0.15.2). Desktop v0.15.13 1651 MB (1,651,212,288 bytes) |
| 2026-12-08 | server TEST build `tetronos-server-default1` (TAG=default1): tetronos-server 0.15.0-9 (less, nano, mc), no tetron-catalog-data | 506 MB | n/a | n/a | +4.2 MB over the 2026-12-06 server ISO (502,267,904 to 506,462,208 bytes) |
| 2026-12-15 | server v0.16.0 | 504 MB | n/a | n/a | -2.1 MB against the 2026-12-08 test build (506,462,208 to 504,365,056 bytes) |
| 2026-12-19 | server v0.16.1: tetronos-install 0.15.4 (unattended install), tetron 0.16.3, tetron-wm 0.15.53 | 504 MB | n/a | n/a | the same size as v0.16.0 to the byte (504,365,056) |

# Cloud image sizes

Budget: `.raw.tar.gz` under 600 MB (`scripts/cloud_size_check.py`).

| Date | Build | raw.tar.gz | qcow2 | Installed | Note |
|---|---|---|---|---|---|
| 2026-12-15 | `make cloud` amd64, tetronos-cloud 0.15.0-1 on Debian genericcloud 20261209-2687, 4 GB disk | 322 MB | 346 MB | 329 packages, 502 MiB | 278 MB under the budget; largest are from the Debian base (vim-runtime 37 MiB, kernel 34 MiB, grub-common 17 MiB, qemu-utils 12 MiB), tetron 16 MiB, tetron-wm 12 MiB; trim candidates for later: vim-runtime, qemu-utils, locales |
