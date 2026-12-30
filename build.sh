#!/usr/bin/env bash
#
# Builds the BoardOS ISO. We start from archiso's releng profile and put our
# changes on top of it, so upstream fixes come along for free.
#
# Needs archiso on an Arch system (the Actions workflow does this):
#   bash build.sh
# The ISO ends up in ./out

set -euo pipefail

work=$(mktemp -d)
profile=$work/profile
cp -R /usr/share/archiso/configs/releng "$profile"
root=$profile/airootfs
share=$root/usr/share/boardos
target=$share/rootfs
units=$root/etc/systemd/system

# Extra packages for the live desktop, and the kernel swap.
setup_packages_and_kernel() {
  # zen instead of stock. broadcom-wl is built for the stock kernel, so it goes too.
  sed -i 's/^linux$/linux-zen/; /^broadcom-wl$/d' "$profile/packages.x86_64"
  cat >> "$profile/packages.x86_64" <<'EOF'
plasma-desktop
sddm
konsole
dolphin
plasma-nm
plasma-pa
kscreen
networkmanager
wpa_supplicant
pipewire
pipewire-pulse
pipewire-jack
wireplumber
qt6-multimedia-ffmpeg
noto-fonts
mesa
vulkan-radeon
vulkan-intel
vulkan-nouveau
pciutils
parted
fastfetch
pyside6
EOF

  # boot menus point at the stock kernel by name, fix all of them
  grep -rlE 'vmlinuz-linux|initramfs-linux|Arch Linux install medium' \
      "$profile/efiboot" "$profile/syslinux" "$profile/grub" |
    xargs sed -i '
      s/vmlinuz-linux\b/vmlinuz-linux-zen/g
      s/initramfs-linux\.img/initramfs-linux-zen.img/g
      s/Arch Linux install medium/BoardOS/g
    '

  if [[ -f $root/etc/mkinitcpio.d/linux.preset ]]; then
    mv "$root/etc/mkinitcpio.d/linux.preset" "$root/etc/mkinitcpio.d/linux-zen.preset"
    sed -i 's/vmlinuz-linux\b/vmlinuz-linux-zen/g; s/initramfs-linux\.img/initramfs-linux-zen.img/g' "$root/etc/mkinitcpio.d/linux-zen.preset"
  fi
}

# ISO name, compression and permissions for our scripts.
setup_profile() {
  cat >> "$profile/profiledef.sh" <<'EOF'
iso_name="boardos"
iso_label="BOARDOS"
iso_publisher="BoardOS"
iso_application="BoardOS"
airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '15' '-b' '1M')
file_permissions+=(
  ["/usr/local/bin/board-install"]="0:0:755"
  ["/usr/local/bin/board-live"]="0:0:755"
  ["/usr/local/bin/board-setup"]="0:0:755"
  ["/etc/sudoers.d/10-wheel"]="0:0:440"
)
EOF
}

# Logo, fastfetch and launcher icon. Runs for the live system and the installed one.
brand() {
  install -Dm644 "$PWD/boardos.png" "$1/usr/local/share/icons/hicolor/256x256/apps/boardos.png"
  mkdir -p "$1/etc/xdg/fastfetch" "$1/usr/share/plasma/shells/org.kde.plasma.desktop/contents/updates"
  cat > "$1/etc/xdg/fastfetch/config.jsonc" <<'JSON'
{
  "logo": {
    "type": "iterm",
    "source": "/usr/local/share/icons/hicolor/256x256/apps/boardos.png",
    "width": 18,
    "height": 9,
    "padding": { "top": 1, "right": 3 }
  },
  "modules": ["title", "separator", "os", "kernel", "uptime", "packages", "shell", "de", "terminal", "cpu", "gpu", "memory", "disk"]
}
JSON
  cat > "$1/usr/share/plasma/shells/org.kde.plasma.desktop/contents/updates/boardos.js" <<'JS'
panels().forEach(function (panel) {
    panel.widgets("org.kde.plasma.kickoff").forEach(function (widget) {
        widget.currentConfigGroup = ["General"];
        widget.writeConfig("icon", "boardos");
    });
});
JS
}

# The live USB session.
setup_live() {
  echo boardos > "$root/etc/hostname"
  install -m 755 "$PWD/board-setup.py" "$root/usr/local/bin/board-setup"
  install -Dm644 "$PWD/bases.png" "$root/usr/local/share/boardos/bases.png"

  # NetworkManager handles networking, so drop releng's networkd and iwd units
  find "$units" \( -name 'systemd-networkd*' -o -name 'iwd.service' \
    -o -name 'dbus-org.freedesktop.network1.service' \) -exec rm -rf {} +
  # no SSH server on a live desktop with a passwordless user
  rm -f "$units/multi-user.target.wants/sshd.service"
  ln -sf /usr/lib/systemd/system/NetworkManager.service "$units/multi-user.target.wants/NetworkManager.service"
  ln -sf /usr/lib/systemd/system/sddm.service "$units/display-manager.service"
  ln -sf /etc/systemd/system/board-live.service "$units/multi-user.target.wants/board-live.service"

  # the live user gets created at boot, before the login manager starts
  cat > "$units/board-live.service" <<'EOF'
[Unit]
Description=BoardOS live user
After=systemd-sysusers.service
Before=display-manager.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/board-live

[Install]
WantedBy=multi-user.target
EOF

  cat > "$root/usr/local/bin/board-live" <<'EOF'
#!/usr/bin/env bash
set -e
id board &>/dev/null || useradd -m -G wheel -s /bin/bash board
passwd -d board
install -d -o board -g board /home/board/Desktop
install -m 755 -o board -g board /usr/share/applications/board-install.desktop /home/board/Desktop/
install -d /usr/local/share/applications
sed '0,/^Icon=/s/^Icon=.*/Icon=boardos/' /usr/share/applications/org.kde.konsole.desktop > /usr/local/share/applications/org.kde.konsole.desktop
grep -qx fastfetch /home/board/.bashrc || echo fastfetch >> /home/board/.bashrc
EOF

  # straight to the desktop, no login screen
  cat > "$root/etc/sddm.conf.d/live.conf" <<'EOF'
[Autologin]
User=board
Session=plasma
EOF

  cat > "$root/usr/share/applications/board-install.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Install BoardOS
Exec=/usr/local/bin/board-setup
Icon=boardos
Terminal=false
Categories=System;
EOF

  echo '%wheel ALL=(ALL:ALL) NOPASSWD: ALL' > "$root/etc/sudoers.d/10-wheel"
  cp "$root/etc/sudoers.d/10-wheel" "$target/etc/sudoers.d/10-wheel"
}

# Settings shared with, or copied to, the installed system.
setup_defaults() {
  # dark theme, both live and installed
  cat > "$root/etc/xdg/kdeglobals" <<'EOF'
[KDE]
LookAndFeelPackage=org.kde.breezedark.desktop

[General]
ColorScheme=BreezeDark
EOF
  cp "$root/etc/xdg/kdeglobals" "$target/etc/xdg/kdeglobals"

  # file indexing off. it eats disk and CPU on small machines
  printf '[Basic Settings]\nIndexing-Enabled=false\n' > "$target/etc/xdg/baloofilerc"
  printf '[Theme]\nCurrent=breeze\n' > "$target/etc/sddm.conf.d/theme.conf"
  # swap lives in compressed RAM, which is why swappiness is so high.
  # split_lock_mitigate=0 avoids stutter in a few games.
  printf '[zram0]\nzram-size = min(ram / 2, 8192)\ncompression-algorithm = zstd\n' > "$target/etc/systemd/zram-generator.conf"
  printf 'vm.swappiness = 180\nvm.page-cluster = 0\nkernel.split_lock_mitigate = 0\n' > "$target/etc/sysctl.d/99-gaming.conf"
  mkdir -p "$target/etc/udev/rules.d" "$target/etc/systemd/journald.conf.d" \
    "$target/etc/makepkg.conf.d" "$target/usr/local/bin"

  # pick an I/O scheduler by drive type
  cat > "$target/etc/udev/rules.d/60-ioschedulers.rules" <<'EOF'
ACTION=="add|change", KERNEL=="nvme[0-9]*n[0-9]*", ATTR{queue/scheduler}="none"
ACTION=="add|change", KERNEL=="sd[a-z]*|mmcblk[0-9]*", ATTR{queue/rotational}=="0", ATTR{queue/scheduler}="mq-deadline"
ACTION=="add|change", KERNEL=="sd[a-z]*", ATTR{queue/rotational}=="1", ATTR{queue/scheduler}="bfq"
EOF

  printf '[Journal]\nSystemMaxUse=200M\n' > "$target/etc/systemd/journald.conf.d/size.conf"
  printf 'MAKEFLAGS="-j$(nproc)"\n' > "$target/etc/makepkg.conf.d/jobs.conf"
  printf '[general]\nrenice=10\n' > "$target/etc/gamemode.ini"
}

# Small helper for poking at performance settings.
write_board_tune() {
  cat > "$target/usr/local/bin/board-tune" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'HELP'
Usage: board-tune <command>

  status                    Show kernel, power profile, swappiness and I/O schedulers
  profile <name>            performance, balanced or power-saver
  priority <pid> <nice>     Set process priority, -20 (highest) to 19 (lowest)
  io <disk> <scheduler>     Set the I/O scheduler until reboot, e.g. io sda bfq
  swappiness <0-200>        Set swappiness until reboot
HELP
}

case ${1:-} in
  status)
    echo "Kernel:     $(uname -r)"
    echo "Profile:    $(powerprofilesctl get 2>/dev/null || echo unavailable)"
    echo "Swappiness: $(</proc/sys/vm/swappiness)"
    for f in /sys/block/{sd,nvme,mmcblk,vd}*/queue/scheduler; do
      [[ -e $f ]] || continue
      disk=${f#/sys/block/}
      echo "I/O ${disk%%/*}: $(<"$f")"
    done
    ;;
  profile)
    [[ $# == 2 ]] || { usage; exit 1; }
    powerprofilesctl set "$2"
    ;;
  priority)
    [[ $# == 3 && $2 =~ ^[0-9]+$ && $3 =~ ^-?[0-9]+$ ]] || { usage; exit 1; }
    sudo renice -n "$3" -p "$2"
    ;;
  io)
    [[ $# == 3 && $2 =~ ^[a-z0-9]+$ && -e /sys/block/$2/queue/scheduler ]] || { usage; exit 1; }
    echo "$3" | sudo tee "/sys/block/$2/queue/scheduler" >/dev/null
    ;;
  swappiness)
    [[ $# == 2 && $2 =~ ^[0-9]+$ ]] && ((10#$2 <= 200)) || { usage; exit 1; }
    sudo sysctl "vm.swappiness=$2"
    ;;
  *)
    usage
    ;;
esac
EOF
}

write_os_release() {
  cat > "$target/etc/os-release" <<'EOF'
NAME="BoardOS"
PRETTY_NAME="BoardOS"
ID=boardos
ID_LIKE=arch
BUILD_ID=rolling
ANSI_COLOR="38;2;23;147;209"
LOGO=boardos
EOF
}

write_package_list() {
  # what pacstrap puts on the installed system (GPU extras are added later)
  cat > "$share/packages" <<'EOF'
base
base-devel
linux-zen
linux-firmware
intel-ucode
amd-ucode
sudo
nano
git
fastfetch
networkmanager
wpa_supplicant
bluez
bluez-utils
zram-generator
power-profiles-daemon
python-gobject
pacman-contrib
sof-firmware
plasma-desktop
sddm
konsole
dolphin
ark
kate
plasma-nm
plasma-pa
kscreen
powerdevil
bluedevil
xdg-desktop-portal-kde
pipewire
pipewire-pulse
pipewire-alsa
pipewire-jack
wireplumber
lib32-pipewire
qt6-multimedia-ffmpeg
noto-fonts
noto-fonts-emoji
ttf-liberation
firefox
mesa
lib32-mesa
vulkan-radeon
lib32-vulkan-radeon
vulkan-intel
lib32-vulkan-intel
steam
lutris
wine
winetricks
gamemode
lib32-gamemode
mangohud
lib32-mangohud
gamescope
EOF
}

# board-install: the actual installer.
write_installer() {
  cat > "$root/usr/local/bin/board-install" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
# Also driven by board-setup, which answers these prompts over stdin.
# Keep the question order in sync with it.
((EUID == 0)) || exec sudo "$0" "$@"
trap 'code=$?; ((code)) && echo "Installation stopped. Take a photo of this screen if you need help."; [[ -t 0 ]] && read -rp "Press Enter to close"' EXIT

[[ -d /sys/firmware/efi ]] || { echo "Boot the USB in UEFI mode first."; exit 1; }

until curl -fsI --max-time 8 https://archlinux.org >/dev/null; do
  [[ -t 0 ]] || { echo "No internet connection."; exit 1; }
  read -rp "No internet. Connect WiFi or LAN, then press Enter "
done

# never offer the USB stick we booted from
livedisk=""
livepart=$(findmnt -no SOURCE /run/archiso/bootmnt || true)
[[ -n $livepart ]] && livedisk=$(lsblk -no PKNAME "$livepart" | head -n1 || true)

mapfile -t disks < <(lsblk -dnpo NAME,TYPE | awk -v skip="/dev/$livedisk" '$2 == "disk" && $1 != skip && $1 !~ /zram/ {print $1}')
((${#disks[@]})) || { echo "No usable disk found."; exit 1; }

echo "Install mode:"
echo "  1) Dual boot: keep Windows, use the unallocated space"
echo "  2) Erase a whole disk"
read -rp "Mode number: " mode
[[ $mode == 1 || $mode == 2 ]] || { echo "Invalid number."; exit 1; }

echo "Available disks:"
for i in "${!disks[@]}"; do
  echo "  $((i + 1))) ${disks[i]}  $(lsblk -dno SIZE,TRAN,MODEL "${disks[i]}")"
done
read -rp "Target disk number: " n
for i in "${!disks[@]}"; do
  if [[ $n == "${disks[i]}" ]]; then n=$((i + 1)); fi
done
[[ $n =~ ^[1-9][0-9]*$ ]] && ((n <= ${#disks[@]})) || { echo "Invalid number."; exit 1; }
disk=${disks[n - 1]}

# check everything before asking for a username, so we fail early
if [[ $mode == 1 ]]; then
  [[ $(blkid -o value -s PTTYPE "$disk") == gpt ]] || { echo "Dual boot needs a GPT disk."; exit 1; }
  esp=$(lsblk -lnpo NAME,PARTTYPE "$disk" | awk 'tolower($2) == "c12a7328-f81f-11d2-ba4b-00a0c93ec93b" {print $1; exit}')
  [[ -n $esp ]] || { echo "No EFI system partition found on $disk. Pick the disk that has Windows."; exit 1; }
  if lsblk -lno PARTTYPE "$disk" | grep -qi '^bc13c2ff-59e6-4262-a352-b275fd6f7172$'; then
    echo "This disk already has a Linux boot partition. Delete the old Linux partitions first."
    exit 1
  fi
  sector=$(blockdev --getss "$disk")
  start=$(sgdisk -F "$disk" | tail -n1)
  end=$(sgdisk -E "$disk" | tail -n1)
  (((end - start + 1) * sector >= 40000000000)) || { echo "Not enough unallocated space. Shrink Windows to free at least 40 GB."; exit 1; }
else
  (($(blockdev --getsize64 "$disk") >= 40000000000)) || { echo "The disk must be at least 40 GB."; exit 1; }
fi

read -rp "Username (lowercase): " user
[[ $user =~ ^[a-z_][a-z0-9_-]{0,30}$ && $user != root ]] || { echo "Invalid username."; exit 1; }

while true; do
  read -rsp "Password: " pass; echo
  read -rsp "Repeat password: " again; echo
  [[ -n $pass && $pass == "$again" ]] && break
  echo "Passwords are empty or do not match."
done

read -rp "Time zone [Asia/Jakarta]: " zone
zone=${zone:-Asia/Jakarta}
[[ -f /usr/share/zoneinfo/$zone ]] || { echo "Unknown time zone."; exit 1; }

echo
if [[ $mode == 1 ]]; then
  echo "BoardOS will be installed in the unallocated space on $disk. Existing partitions are kept."
  echo "Back up your files first. If BitLocker is on, keep your recovery key ready."
  word=INSTALL
else
  echo "EVERYTHING ON $disk WILL BE ERASED, including Windows and your files if they are there."
  word=ERASE
fi
read -rp "Type $word to continue: " answer
[[ $answer == "$word" ]] || { echo "Cancelled."; exit 0; }

mapfile -t packages < /usr/share/boardos/packages
gpu=$(lspci | grep -Ei 'vga|3d|display' || true)
if grep -qi nvidia <<<"$gpu"; then
  if grep -qE '(TU|GA|AD|GB)[0-9]{3}' <<<"$gpu"; then
    packages+=(linux-zen-headers nvidia-open-dkms nvidia-utils lib32-nvidia-utils)
  else
    packages+=(vulkan-nouveau lib32-vulkan-nouveau)
  fi
fi

# nothing above this line writes to the disk
umount -R /mnt 2>/dev/null || true
if [[ $mode == 1 ]]; then
  # Windows' EFI partition is usually too small for kernels, so /boot gets
  # its own partition (type ea00) next to root.
  before=$(lsblk -lnpo NAME "$disk" | sort)
  middle=$((start + 1073741824 / sector))
  sgdisk -n "0:$start:$((middle - 1))" -t 0:ea00 "$disk"
  sgdisk -n "0:$middle:$end" -t 0:8304 "$disk"
  partprobe "$disk"
  udevadm settle
  mapfile -t parts < <(comm -13 <(echo "$before") <(lsblk -lnpo NAME "$disk" | sort) | while read -r part; do
    echo "$(<"/sys/class/block/${part##*/}/start") $part"
  done | sort -n | awk '{print $2}')
  ((${#parts[@]} == 2)) || { echo "Could not find the new partitions."; exit 1; }
  bootpart=${parts[0]}
  rootpart=${parts[1]}
  mkfs.fat -F32 "$bootpart"
  mkfs.ext4 -F "$rootpart"
  mount "$rootpart" /mnt
  mount --mkdir -o umask=0077 "$bootpart" /mnt/boot
  mount --mkdir -o umask=0077 "$esp" /mnt/efi
else
  wipefs -af "$disk"
  sgdisk -Z "$disk"
  sgdisk -n1:0:+1G -t1:ef00 -n2:0:0 -t2:8304 "$disk"
  partprobe "$disk"
  udevadm settle
  mapfile -t parts < <(lsblk -lnpo NAME "$disk" | tail -n +2)
  esp=${parts[0]}
  rootpart=${parts[1]}
  mkfs.fat -F32 "$esp"
  mkfs.ext4 -F "$rootpart"
  mount "$rootpart" /mnt
  mount --mkdir -o umask=0077 "$esp" /mnt/boot
fi

# Steam and the lib32 packages need multilib
grep -q '^\[multilib\]' /etc/pacman.conf || printf '\n[multilib]\nInclude = /etc/pacman.d/mirrorlist\n' >> /etc/pacman.conf
pacman -Sy --noconfirm archlinux-keyring

mkdir -p /mnt/etc
echo "KEYMAP=us" > /mnt/etc/vconsole.conf
pacstrap -K -P /mnt "${packages[@]}"

genfstab -U /mnt >> /mnt/etc/fstab
# our config files go on top of the fresh install
cp -R --remove-destination /usr/share/boardos/rootfs/. /mnt/
chmod 440 /mnt/etc/sudoers.d/10-wheel
chmod 755 /mnt/usr/local/bin/board-tune
mkdir -p /mnt/usr/local/share/applications
sed '0,/^Icon=/s/^Icon=.*/Icon=boardos/' /mnt/usr/share/applications/org.kde.konsole.desktop > /mnt/usr/local/share/applications/org.kde.konsole.desktop
echo fastfetch >> /mnt/etc/skel/.bashrc

# Windows expects the hardware clock in local time, hence --localtime for dual boot
ln -sf "/usr/share/zoneinfo/$zone" /mnt/etc/localtime
if [[ $mode == 1 ]]; then
  arch-chroot /mnt hwclock --systohc --localtime
else
  arch-chroot /mnt hwclock --systohc
fi
sed -i 's/^#\(en_US.UTF-8 UTF-8\)/\1/; s/^#\(id_ID.UTF-8 UTF-8\)/\1/' /mnt/etc/locale.gen
arch-chroot /mnt locale-gen
echo "LANG=en_US.UTF-8" > /mnt/etc/locale.conf
echo boardos > /mnt/etc/hostname

arch-chroot /mnt groupadd -f gamemode
arch-chroot /mnt useradd -m -G wheel,gamemode -s /bin/bash "$user"
printf '%s:%s\n' "$user" "$pass" root "$pass" | arch-chroot /mnt chpasswd
arch-chroot /mnt systemctl enable NetworkManager sddm bluetooth fstrim.timer paccache.timer power-profiles-daemon systemd-timesyncd
arch-chroot /mnt systemctl disable NetworkManager-wait-online.service

if [[ $mode == 1 ]]; then
  bootctl --esp-path=/mnt/efi --boot-path=/mnt/boot install
  printf 'default boardos.conf\ntimeout 5\n' > /mnt/efi/loader/loader.conf
else
  bootctl --esp-path=/mnt/boot install
  printf 'default boardos.conf\ntimeout 1\n' > /mnt/boot/loader/loader.conf
fi
mkdir -p /mnt/boot/loader/entries
cat > /mnt/boot/loader/entries/boardos.conf <<ENTRY
title BoardOS
linux /vmlinuz-linux-zen
initrd /initramfs-linux-zen.img
options root=UUID=$(blkid -s UUID -o value "$rootpart") rw quiet loglevel=3
ENTRY

umount -R /mnt
echo
echo "Done. Shut down, remove the USB, then power on again."
EOF
}

setup_packages_and_kernel
setup_profile

mkdir -p "$root/usr/local/bin" "$root/usr/share/applications" \
  "$root/etc/sudoers.d" "$root/etc/sddm.conf.d" "$root/etc/xdg" \
  "$units/multi-user.target.wants" \
  "$target/etc/sudoers.d" "$target/etc/sysctl.d" "$target/etc/systemd" \
  "$target/etc/xdg" "$target/etc/sddm.conf.d"

brand "$root"
brand "$target"
setup_live
setup_defaults
write_board_tune
write_os_release
write_package_list
write_installer

mkarchiso -v -r -w "$work/build" -o "$PWD/out" "$profile"
