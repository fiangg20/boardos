<img src="boardos.png" width="96" alt="BoardOS logo">

# BoardOS

Arch Linux with KDE Plasma and the `linux-zen` kernel, set up for playing games. The installer adds Steam, Lutris, Wine, GameMode, MangoHud, Gamescope and a graphics driver for your card. It can sit next to Windows.

<!-- Write two or three lines in your own words here: why you made BoardOS. -->

**Still early.** The live USB boots on an HP laptop (Ryzen 3 3250U, Vega 3). Installing to a real disk, dual boot included, has not been tested on real hardware yet. Back up anything you care about.

[Download the latest ISO](../../releases/latest)

## You need

- A 64-bit Intel or AMD PC with UEFI, Secure Boot off
- 40 GB or more: a whole disk, or unallocated space for dual boot (GPT)
- 8 GB of RAM is comfortable
- Internet while installing

NVIDIA GTX 16 / RTX 20 and newer get `nvidia-open`. Older NVIDIA cards get `nouveau`, which is slow for games.

## Make the USB stick

If the release comes in parts, join them first:

```bat
copy /b BoardOS.iso.part00+BoardOS.iso.part01 BoardOS.iso
```

On Linux it is `cat BoardOS.iso.part* > BoardOS.iso`.

Write the ISO with [Rufus](https://rufus.ie) in **DD Image** mode, or with [balenaEtcher](https://etcher.balena.io). This erases the stick.

## Install

Boot the stick, connect to the internet and open **Install BoardOS**. There is a text version too: `sudo board-install`.

You pick one of two modes:

- **Dual boot** puts BoardOS in unallocated space and keeps your existing partitions.
- **Erase** wipes the whole disk you select, Windows and files included.

### Before dual booting

1. Back up your files.
2. Save your BitLocker recovery key if BitLocker is on.
3. Turn off Fast Startup in Windows.
4. In Disk Management, shrink the Windows partition by at least 40 GB and leave that space unallocated.

BoardOS makes its own 1 GB boot partition and only adds a boot loader to the Windows EFI partition. You get a 5 second menu with both systems. The installer stops if it finds an old Linux boot partition on the disk.

To go back to Windows only, put Windows Boot Manager first in the firmware boot order, check that Windows starts, then delete the two BoardOS partitions.

## Keeping files on the live USB

The live system forgets everything at shutdown unless you give it a partition.

1. At the boot menu press `e`, add `copytoram=y` and boot.
2. Find the stick with `lsblk`. Be sure it is the stick and not your internal drive.
3. Run `sudo cfdisk /dev/sdX`, make a partition in the free space and write it.
4. Run `sudo mkfs.ext4 -L BOARDOSDATA /dev/sdXN`, using the new partition.
5. Reboot, press `e` and add `copytoram=y cow_label=BOARDOSDATA`.

You have to add this at every boot. Writing a new ISO to the stick removes the partition. Cheap sticks are slow and can fail under heavy installs, so do not keep your only copy of anything there.

## Games

Turn on Proton in Steam under **Settings > Compatibility**. A useful launch option:

```bash
gamemoderun mangohud %command%
```

On integrated graphics, try rendering at 720p and upscaling:

```bash
gamemoderun gamescope -w 1280 -h 720 -W 1920 -H 1080 -F fsr -f -- mangohud %command%
```

Some anti-cheat games will not run. Check [ProtonDB](https://www.protondb.com).

For Roblox there is [Sober](https://sober.vinegarhq.org), which is unofficial:

```bash
sudo pacman -S flatpak
flatpak install flathub org.vinegarhq.Sober
```

## board-tune

Installed systems have a small script for performance settings:

```bash
board-tune status
board-tune profile performance
board-tune priority <pid> -5
board-tune io sda bfq
board-tune swappiness 100
```

`io` and `swappiness` reset at reboot.

## A note on security

`sudo` does not ask for a password, and root gets the same password as your user. To make `sudo` ask, run `sudo visudo -f /etc/sudoers.d/10-wheel` and remove `NOPASSWD:`.

## Try it in QEMU (Windows)

This only writes to a virtual disk file. Run it in PowerShell from the folder with the ISO:

```powershell
$qemu = "C:\Program Files\qemu"
& "$qemu\qemu-img.exe" create -f qcow2 test.qcow2 60G
& "$qemu\qemu-system-x86_64.exe" -machine q35 -accel "whpx,kernel-irqchip=off" -accel tcg -m 4G -smp 4 `
  -drive "if=pflash,format=raw,readonly=on,file=$qemu\share\edk2-x86_64-code.fd" `
  -drive "file=test.qcow2,if=virtio" -cdrom BoardOS.iso -boot d `
  -device "virtio-vga,xres=1920,yres=1080" -usb -device usb-tablet `
  -audiodev "dsound,id=snd0" -device intel-hda -device "hda-duplex,audiodev=snd0"
```

Do not judge game performance from a virtual machine.

## Building

GitHub Actions builds the ISO: fork, open **Actions**, run **Build ISO**, then download from **Releases**. `build.sh` does the work and `board-setup.py` is the graphical installer.

## Credits

<img src="bases.png" width="48" alt="Bases icon">

Made by Base Architect, a Bases project. Built on [Arch Linux](https://archlinux.org) and archiso. BoardOS is not affiliated with Arch Linux. The logo is `developer_board` from [Material Symbols](https://fonts.google.com/icons) (Apache 2.0).
