#!/usr/bin/env bash
# One-time setup for keep-presence on Wayland (tested target: Kubuntu 26.04 / KDE Plasma).
# - installs python3-evdev
# - loads the uinput kernel module now and on every boot
# - lets the 'input' group use /dev/uinput
# - adds your user to the 'input' group
set -euo pipefail

TARGET_USER="${SUDO_USER:-$USER}"

echo "==> Installing python3-evdev"
sudo apt-get update
sudo apt-get install -y python3-evdev

echo "==> Loading the uinput kernel module (now and at boot)"
echo uinput | sudo tee /etc/modules-load.d/keep-presence-uinput.conf > /dev/null
sudo modprobe uinput

echo "==> Giving the 'input' group access to /dev/uinput"
echo 'KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"' \
  | sudo tee /etc/udev/rules.d/60-keep-presence-uinput.rules > /dev/null
sudo udevadm control --reload-rules
sudo chgrp input /dev/uinput
sudo chmod 0660 /dev/uinput

echo "==> Adding '$TARGET_USER' to the 'input' group"
sudo usermod -aG input "$TARGET_USER"

echo
echo "Done. Log out and log back in (or reboot) so the new group takes effect."
echo "Then run:  python3 src/keep-presence.py"
