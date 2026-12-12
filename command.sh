#!/usr/bin/env bash

mkdir -p ~/penumbra-iso
cp -a /usr/share/archiso/configs/releng ~/penumbra-iso/profile

install -Dm755 tools/penumbra-install.sh \
  ~/penumbra-iso/profile/airootfs/usr/local/bin/penumbra-install
install -Dm644 tools/penumbra-install-tui.py \
  ~/penumbra-iso/profile/airootfs/usr/local/lib/penumbra/penumbra-install-tui.py

# ArchISO resets file modes: declare them in the profile.
cat >> ~/penumbra-iso/profile/profiledef.sh <<'EOF'

file_permissions["/usr/local/bin/penumbra-install"]="0:0:755"
file_permissions["/usr/local/lib/penumbra/penumbra-install-tui.py"]="0:0:644"
EOF

# releng already provides most of these; ensure every installer tool is included.
for pkg in arch-install-scripts curl git less iwd parted gptfdisk dosfstools \
           e2fsprogs btrfs-progs util-linux kbd efibootmgr python pciutils; do
  grep -qxF "$pkg" ~/penumbra-iso/profile/packages.x86_64 || \
    printf '%s\n' "$pkg" >> ~/penumbra-iso/profile/packages.x86_64
done

sudo mkarchiso -v \
  -w ~/penumbra-iso/work \
  -o ~/penumbra-iso/out \
  ~/penumbra-iso/profile

