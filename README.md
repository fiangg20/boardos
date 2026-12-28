<div align="center">

<img src="boardos.png" width="128" alt="BoardOS logo">

# BoardOS

**A lightweight, gaming-ready Linux system built on Arch. Keep Windows, add BoardOS, and pick one at every boot.**

![Build](../../actions/workflows/build.yml/badge.svg)
![Base](https://img.shields.io/badge/base-Arch%20Linux-1793d1)
![Desktop](https://img.shields.io/badge/desktop-KDE%20Plasma-1d99f3)
![Boot](https://img.shields.io/badge/dual%20boot-supported-2ea44f)
![Platform](https://img.shields.io/badge/platform-x86__64-555)

[**Download**](../../releases/latest) · [Features](#why-boardos) · [Install](#install) · [Gaming](#gaming) · [Try it in a VM](#try-it-in-a-virtual-machine) · [FAQ](#faq)

</div>

> [!NOTE]
> BoardOS is in early development. Dual boot is new and has not yet been verified on physical hardware. Try it in a virtual machine first, and back up your files before installing.

## Why BoardOS

You want a Linux desktop that is ready for games without spending a weekend setting it up, and you do not want to give up Windows to get it.

- **Keep Windows.** Install into unallocated space. Existing partitions are left in place.
- **Ready to play.** The installer sets up Steam, Lutris, Wine, GameMode, MangoHud and Gamescope.
- **Tuned kernel.** Ships with `linux-zen`, a kernel aimed at desktop responsiveness.
- **Lean desktop.** A trimmed KDE Plasma session in dark mode, with file indexing turned off.
- **Graphics picked for you.** The installer detects your GPU and adds the matching driver.
- **Yours to change.** Root access, passwordless `sudo`, and no locked or read-only system.
- **Rolling release.** Install once, then update with `sudo pacman -Syu`.
- **Try before you install.** The USB drive boots into a full live desktop.

## What's inside

| Area | Included |
|---|---|
| Base | Arch Linux, `linux-zen`, systemd-boot, ext4 |
| Desktop | KDE Plasma, SDDM, Konsole, Dolphin, Kate, Ark, Firefox |
| Gaming | Steam, Lutris, Wine, Winetricks, GameMode, MangoHud, Gamescope |
| Audio | PipeWire with ALSA, PulseAudio and JACK support |
| Network | NetworkManager, Wi-Fi, Bluetooth |
| Memory | zram swap with zstd, up to 8 GB |
| Power and storage | Power profiles, weekly SSD TRIM |
| Development | `base-devel`, `git`, `nano` |

## Requirements

| | |
|---|---|
| Processor | 64-bit Intel or AMD |
| Memory | 8 GB recommended |
| Storage | Dual boot: at least 40 GB of unallocated space. Full install: a disk of 40 GB or more |
| Firmware | UEFI with Secure Boot turned off |
| Partition table | GPT for dual boot |
| Network | Internet connection during installation |

For a few large games, plan on 100 GB or more.

### Graphics

| GPU | Driver |
|---|---|
| AMD | Mesa RADV |
| Intel | Mesa ANV |
| NVIDIA GTX 16 series, RTX 20 series and newer | `nvidia-open` (selected automatically) |
| NVIDIA GTX 10 series and older | `nouveau`, with limited gaming performance |

## Install

### 1. Create the USB drive

1. Download the ISO from the [latest release](../../releases/latest).
2. If it is split into parts, join them.

   Windows (Command Prompt):

   ```bat
   copy /b BoardOS.iso.part00+BoardOS.iso.part01 BoardOS.iso
   ```

   Linux:

   ```bash
   cat BoardOS.iso.part* > BoardOS.iso
   ```

3. Write the ISO to a USB drive with [Rufus](https://rufus.ie) (DD Image mode) or [balenaEtcher](https://etcher.balena.io).

### 2. Choose a mode

| Mode | What happens | Use it when |
|---|---|---|
| **1. Dual boot** | BoardOS goes into unallocated space. Existing partitions are kept | You want to keep Windows |
| **2. Erase** | The whole disk you choose is wiped | The disk is empty or you no longer need its contents |

> [!WARNING]
> Erase mode removes **everything** on the selected disk, including Windows and your files. It asks you to type `ERASE` before doing anything.

### 3. Prepare Windows (dual boot only)

1. Back up your important files.
2. If BitLocker is on, save your recovery key. Windows may ask for it after the boot setup changes.
3. Turn off Fast Startup: **Control Panel → Power Options → Choose what the power buttons do**.
4. Open **Disk Management**, right-click your Windows partition, choose **Shrink Volume**, and free at least 40 GB. Leave the space **unallocated**. Do not format it.
5. Turn off Secure Boot in your firmware settings.

### 4. Run the installer

1. Boot the USB drive in **UEFI** mode.
2. Connect to the internet.
3. Open **Install BoardOS** on the desktop. A graphical setup guides you through it. For a text-only install, run `sudo board-install` in Konsole.
4. Choose a mode and a disk, then set your username, password and time zone.
5. Type `INSTALL` or `ERASE` to confirm.
6. When you see `Done`, shut down, remove the USB drive and power on.

## How dual boot works

- BoardOS creates its own 1 GB boot partition and a root partition in the free space.
- Only the boot loader is added to the existing Windows EFI partition, so a small EFI partition is not a problem.
- A boot menu appears for 5 seconds. BoardOS is the default, and Windows Boot Manager is listed next to it.
- The hardware clock is kept in local time, so Windows keeps showing the correct time.

The installer stops if the disk already has a Linux extended boot partition. Remove your old Linux partitions first.

### Going back to Windows only

1. In your firmware settings, move **Windows Boot Manager** to the top of the boot order.
2. Check that Windows starts.
3. In Disk Management, delete the two BoardOS partitions and extend your Windows partition.

## After installing

Update the system:

```bash
sudo pacman -Syu
```

Install an application:

```bash
sudo pacman -S <package-name>
```

## Tuning

Installed systems include these defaults:

| Setting | Value |
|---|---|
| I/O scheduler | `none` for NVMe, `mq-deadline` for other SSDs and eMMC, `bfq` for hard drives |
| GameMode | Raises game priority (`renice=10`) |
| Logs | Limited to 200 MB |
| Package cache | Cleaned weekly by `paccache.timer` |
| Boot | Does not wait for the network |

Use `board-tune` to inspect or change settings:

```bash
board-tune status
board-tune profile performance
board-tune priority <pid> -5
board-tune io sda bfq
board-tune swappiness 100
```

`io` and `swappiness` changes are reset at reboot. To make your own permanent, add files under `/etc/udev/rules.d/` or `/etc/sysctl.d/`. Kernel parameters are on the `options` line of `/boot/loader/entries/boardos.conf`; keep a copy before editing it.

## Gaming

In Steam, enable Proton under **Settings → Compatibility**. To get GameMode and a performance overlay, set a game's launch options to:

```bash
gamemoderun mangohud %command%
```

On integrated graphics, render at 720p and upscale with FSR (change `1920` and `1080` to match your screen):

```bash
gamemoderun gamescope -w 1280 -h 720 -W 1920 -H 1080 -F fsr -f -- mangohud %command%
```

Check [ProtonDB](https://www.protondb.com) to see how a game runs before you rely on it.

### Roblox

The Windows version of Roblox is not supported on Linux. [Sober](https://sober.vinegarhq.org) is an unofficial, experimental runtime for the Android version:

```bash
sudo pacman -S flatpak
flatpak install flathub org.vinegarhq.Sober
```

## Try it in a virtual machine

This runs BoardOS with [QEMU](https://www.qemu.org) on Windows. It only uses a virtual disk file, so your real drives are not touched. Run it in PowerShell from the folder that holds the ISO:

```powershell
$qemu = "C:\Program Files\qemu"
& "$qemu\qemu-img.exe" create -f qcow2 test.qcow2 60G
& "$qemu\qemu-system-x86_64.exe" -machine q35 -accel "whpx,kernel-irqchip=off" -accel tcg -m 4G -smp 4 `
  -drive "if=pflash,format=raw,readonly=on,file=$qemu\share\edk2-x86_64-code.fd" `
  -drive "file=test.qcow2,if=virtio" -cdrom BoardOS.iso -boot d `
  -device "virtio-vga,xres=1920,yres=1080" -usb -device usb-tablet `
  -audiodev "dsound,id=snd0" -device intel-hda -device "hda-duplex,audiodev=snd0"
```

A virtual machine has no real 3D acceleration here, so do not judge game performance from it.

## Security

BoardOS favors control over lockdown, and you should know what that means:

- `sudo` does not ask for a password, so any program running as your user can gain full control of the system.
- The root account is enabled and gets the same password as your user.

To require a password for `sudo` after installing, run `sudo visudo -f /etc/sudoers.d/10-wheel` and remove `NOPASSWD:`.

## Build it yourself

The ISO is built by GitHub Actions from the official `archiso` release profile.

1. Fork this repository.
2. Open **Actions**, choose **Build ISO**, then **Run workflow**.
3. Download the result from your fork's **Releases** page.

```
build.sh                      builds the ISO and contains the installer
board-setup.py                graphical setup
boardos.png                   system icon
.github/workflows/build.yml   build and release pipeline
```

## FAQ

**Will installing BoardOS delete Windows?**
Not in dual boot mode. Erase mode deletes everything on the disk you select.

**Can BoardOS and Windows share one disk?**
Yes. Use dual boot mode.

**The installer says there is not enough unallocated space.**
Shrink your Windows partition further. The free space must be one continuous block of at least 40 GB.

**Windows starts without showing the boot menu.**
Open your firmware boot menu or settings and move the Linux boot manager above Windows Boot Manager.

**Will all my Windows games run?**
Many run through Proton or Wine, but not all. Games with kernel-level anti-cheat often refuse to run on Linux.

**Can I use AUR packages?**
Yes. `base-devel` and `git` are installed, so you can build them or add an AUR helper.

**Is this an official Arch Linux product?**
No. BoardOS is an independent project and is not affiliated with or endorsed by Arch Linux.

**Something broke. What now?**
Open an [issue](../../issues) with your hardware details and the error message.

## Credits

<img src="bases.png" width="64" alt="Bases icon">

Made by **Base Architect**, a **Bases** project.

Built on [Arch Linux](https://archlinux.org) and [archiso](https://gitlab.archlinux.org/archlinux/archiso), with [KDE Plasma](https://kde.org). The logo is the `developer_board` icon from Google's [Material Symbols](https://fonts.google.com/icons), licensed under Apache 2.0.

---

<div align="center">

**Ready to try it?** [Download the latest ISO](../../releases/latest) and boot it in a virtual machine.

</div>
