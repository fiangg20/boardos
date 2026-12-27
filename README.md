<div align="center">

<img src="assets/boardos.png" width="128" alt="BoardOS logo">

# BoardOS

**A lightweight, gaming-ready Linux system built on Arch. Yours from the first boot to the last file.**

![Build](../../actions/workflows/build.yml/badge.svg)
![Base](https://img.shields.io/badge/base-Arch%20Linux-1793d1)
![Desktop](https://img.shields.io/badge/desktop-KDE%20Plasma-1d99f3)
![Arch](https://img.shields.io/badge/platform-x86__64-555)

[**Download**](../../releases/latest) · [Install](#install) · [Build it yourself](#build-it-yourself) · [FAQ](#faq)

</div>

> [!NOTE]
> BoardOS is in early development. Try it in a virtual machine before installing it on a computer you rely on.

## Why BoardOS

- **Ready to play.** Steam, Lutris, Wine, GameMode, MangoHud and Gamescope are set up by the installer.
- **Tuned kernel.** Ships with `linux-zen`, a kernel aimed at desktop responsiveness.
- **Lean desktop.** A trimmed KDE Plasma session in dark mode, with file indexing turned off.
- **Full control.** Root access, passwordless `sudo`, and no locked or read-only system.
- **Rolling release.** Install once, then update with `sudo pacman -Syu`.

## What’s inside

| Area | Included |
|---|---|
| Base | Arch Linux, `linux-zen`, systemd-boot, ext4 |
| Desktop | KDE Plasma, SDDM, Konsole, Dolphin, Kate, Ark, Firefox |
| Gaming | Steam, Lutris, Wine, Winetricks, GameMode, MangoHud, Gamescope |
| Audio | PipeWire with ALSA, PulseAudio and JACK support |
| Network | NetworkManager, Bluetooth |
| Memory | zram swap with zstd, up to 8 GB |
| Power and storage | Power profiles, weekly SSD TRIM |

## Requirements

| | |
|---|---|
| Processor | 64-bit Intel or AMD |
| Memory | 8 GB recommended |
| Storage | 40 GB minimum, the whole disk is used |
| Firmware | UEFI with Secure Boot turned off |
| Network | Internet connection during installation |

### Graphics

| GPU | Driver |
|---|---|
| AMD | Mesa RADV |
| Intel | Mesa ANV |
| NVIDIA GTX 16 series, RTX 20 series and newer | `nvidia-open` (selected automatically) |
| NVIDIA GTX 10 series and older | `nouveau`, with limited gaming performance |

## Install

> [!WARNING]
> The installer **erases the entire disk you choose**. Dual boot on the same disk is not supported. Back up your files first.

1. Download the ISO from the [latest release](../../releases/latest).
2. If it is split into parts, join them:

   ```bat
   copy /b BoardOS.iso.part00+BoardOS.iso.part01 BoardOS.iso
   ```

   ```bash
   cat BoardOS.iso.part* > BoardOS.iso
   ```

3. Write the ISO to a USB drive with [Rufus](https://rufus.ie) (DD Image mode) or [balenaEtcher](https://etcher.balena.io).
4. Turn off Secure Boot and boot the USB drive in UEFI mode.
5. Open **Install BoardOS** on the desktop and follow the prompts.

## Security

BoardOS favors control over lockdown, and you should know what that means:

- `sudo` does not ask for a password, so any program running as your user can gain full control of the system.
- The root account is enabled and gets the same password as your user.

To require a password for `sudo` after installing, run `sudo visudo -f /etc/sudoers.d/10-wheel` and remove `NOPASSWD:`.

## Build it yourself

The ISO is built by GitHub Actions from the official `archiso` release profile.

1. Fork this repository.
2. Open **Actions**, choose **Build ISO**, then **Run workflow**.
3. Download the result from your fork’s **Releases** page.

```
build.sh                      builds the ISO and contains the installer
boardos.png                   system icon
.github/workflows/build.yml   build and release pipeline
```

## FAQ

**Is this an official Arch Linux product?**
No. BoardOS is an independent project and is not affiliated with or endorsed by Arch Linux.

**Will all my Windows games run?**
Many run through Proton or Wine, but not all. Games with kernel-level anti-cheat often refuse to run on Linux.

**Can I use AUR packages?**
Yes. `base-devel` and `git` are installed, so you can build them or add an AUR helper.

**Something broke. What now?**
Open an [issue](../../issues) with your hardware details and the error message.

## Credits

Built on [Arch Linux](https://archlinux.org) and [archiso](https://gitlab.archlinux.org/archlinux/archiso), with [KDE Plasma](https://kde.org). The logo is the `developer_board` icon from Google’s [Material Symbols](https://fonts.google.com/icons), licensed under Apache 2.0.
