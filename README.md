# Keep Presence (Wayland edition)

This program **moves the mouse** or presses a key when it detects that you are **away** from your computer.

It does nothing if you are using your computer, making it useful for **tricking your machine into thinking you are still using it**.

This fork of [carrot69/keep-presence](https://github.com/carrot69/keep-presence) works on **Wayland** (tested target: Kubuntu 26.04 with KDE Plasma) as well as on X11.

## Demo

[![Demo](https://raw.githubusercontent.com/carrot69/keep-presence/master/demo/demo.gif)](https://github.com/carrot69/keep-presence)

## Table of Contents

- [How it works](#how-it-works)
- [Installation (Kubuntu / Ubuntu)](#installation-kubuntu--ubuntu)
- [Optional arguments](#optional-arguments)
- [FAQ](#faq)
    - [Does it work on Wayland?](#does-it-work-on-wayland)
    - [Is reading /dev/input safe?](#is-reading-devinput-safe)
    - [How can I stop the program after a certain amount of time?](#how-can-i-stop-the-program-after-a-certain-amount-of-time)
    - [Launch Keep-Presence on Startup](#launch-keep-presence-on-startup)
- [Supporting the project](#supporting-the-project)

# How it works

Wayland does not let normal programs read the global mouse position or inject input, which is why the
original pynput-based version could not work there. This version works at the Linux kernel input level instead:

- **Idle detection:** it watches your real keyboards, mice, touchpads and touchscreens (`/dev/input/event*`)
  and only remembers *when* the last event happened. What you type is never stored or logged.
- **Actions:** it creates a virtual input device through `/dev/uinput`. The compositor (KWin on KDE)
  sees its events as coming from a real mouse/keyboard, so the session idle timer, the screen locker and
  apps that track your presence all see activity.

# Installation (Kubuntu / Ubuntu)

```
git clone https://github.com/JulenDuran/keep-presence-wayland.git

cd keep-presence-wayland

./install-wayland.sh
```

`install-wayland.sh` needs `sudo` once. It:

1. installs `python3-evdev` from apt,
2. loads the `uinput` kernel module now and at every boot,
3. adds a udev rule so the `input` group can use `/dev/uinput`,
4. adds your user to the `input` group.

**Log out and log back in** (or reboot) so the new group takes effect, then run:

```
python3 src/keep-presence.py
```

## Optional arguments

```
-h, --help                        show this help message and exit
            
-s SECONDS, --seconds SECONDS     Define in seconds how long to wait after a user is
                                  considered idle. Default 300.

-p PIXELS, --pixels PIXELS        Set how many pixels the mouse should move. Default 1.

-c, --circular                    Move mouse in a circle. Default move diagonally (and back).

-m MODE, --mode MODE              Available options: keyboard, mouse, both (mouse & keyboard) and scroll. 
                                  Default is mouse. 
                                  This is the action that will be executed when the user is idle. 
                                  If keyboard is selected, the program will press the shift key. 
                                  If mouse is selected, the program will move the mouse. 
                                  If both is selected, the program will do both actions.

-r START STOP, --random START STOP
                                  Usage: two numbers (ex. -r 3 10). Execute actions based on a 
                                  random interval between start and stop seconds. 
                                  Note: Overwrites the seconds argument.

```

## FAQ: 

### Does it work on Wayland?

Yes. It uses `evdev`/`uinput` instead of pynput, so it does not depend on X11 at all and works the same
on Wayland and X11 sessions. See [How it works](#how-it-works).

### Is reading /dev/input safe?

Being in the `input` group lets programs you run read raw input devices. keep-presence only uses the
event timestamps to know whether you are active, but any other program running as your user gets the same
access. If that is a concern on a shared machine, undo it with `sudo gpasswd -d $USER input`.

### How can I stop the program after a certain amount of time?

Linux offers the timeout command, which allows you to set a maximum runtime for any command.

Example:

```
timeout 30s python3 src/keep-presence.py
```

### Launch Keep-Presence on Startup:

1. KDE Plasma: open *System Settings → Autostart*.
2. Click *Add… → Add Application…* or *Add Login Script…*.
3. Use a command such as `python3 /path/to/keep-presence-wayland/src/keep-presence.py --circular --seconds 180 --pixels 1`.
4. Change the command to fit your needs.

**Using Systemd:**

Alternatively, you can use a systemd **user** service (`~/.config/systemd/user/keep-presence.service`)
and enable it with `systemctl --user enable --now keep-presence`.

# Supporting the project:

If you've found Keep Presence to be helpful, you can buy the original author a coffee, thanks!

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/keep_presence)
