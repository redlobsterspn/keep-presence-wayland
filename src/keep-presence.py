#!/usr/bin/env python3
"""
keep-presence (Wayland edition)

Moves the mouse, scrolls or presses Shift when it detects that you are away.
It does nothing while you are using your computer.

Unlike the original pynput-based version, this one works on Wayland (KDE Plasma,
GNOME, ...) as well as on X11, because it works at the kernel input level:

  * Idle detection: reads the timestamps of events coming from your real input
    devices (/dev/input/event*). Event contents are never stored or logged.
  * Actions: injects events through a virtual input device (/dev/uinput), which
    the compositor (KWin) treats exactly like a real mouse/keyboard.

Requirements: python3-evdev and access to /dev/uinput and /dev/input/*
(run install-wayland.sh once, then log out and back in).
"""

import argparse
import random
import select
import sys
import time
from datetime import datetime

try:
    import evdev
    from evdev import UInput, ecodes
    from evdev.uinput import UInputError
except ImportError:
    print("Error: the 'evdev' Python module is missing.\n"
          "Install it with:  sudo apt install python3-evdev")
    sys.exit(1)

VIRTUAL_DEVICE_NAME = "keep-presence virtual input"
RESCAN_DEVICES_EVERY_SECONDS = 10
ACTIVITY_EVENT_TYPES = {ecodes.EV_KEY, ecodes.EV_REL, ecodes.EV_ABS}

# Keys/buttons that identify a device a human actually uses
# (keyboards, mice, touchpads, touchscreens, tablets).
HUMAN_INPUT_CODES = {
    ecodes.KEY_A, ecodes.KEY_SPACE, ecodes.KEY_ENTER,
    ecodes.BTN_LEFT, ecodes.BTN_TOUCH, ecodes.BTN_TOOL_FINGER, ecodes.BTN_TOOL_PEN,
}

# Order of directions used by circular mode (same as the original program).
DIRECTIONS = [(1, 1), (-1, 1), (-1, -1), (1, -1)]

PERMISSION_HELP = (
    "Run install-wayland.sh once (it needs sudo), then log out and log back in.\n"
    "It adds your user to the 'input' group and gives that group access to /dev/uinput."
)


def get_now_timestamp():
    return datetime.now().strftime("%H:%M:%S")


def log(*parts):
    print(get_now_timestamp(), *parts, flush=True)


def parse_args():
    parser = argparse.ArgumentParser(
        description="This program moves the mouse or press a key when it detects that you are away. "
                    "It won't do anything if you are using your computer. "
                    "Useful to trick your machine to think you are still working with it. "
                    "Works on Wayland and X11.")

    parser.add_argument(
        "-s", "--seconds", type=int, default=300,
        help="Define in seconds how long to wait after a user is considered idle. Default 300.")

    parser.add_argument(
        "-p", "--pixels", type=int, default=1,
        help="Set how many pixels the mouse should move. Default 1.")

    parser.add_argument(
        "-c", "--circular", action="store_true",
        help="Move mouse in a circle. Default move diagonally (and back).")

    parser.add_argument(
        "-m", "--mode", default="mouse", choices=["mouse", "keyboard", "both", "scroll"],
        help="Available options: keyboard, mouse, both (mouse & keyboard) and scroll; default is mouse. "
             "This is the action that will be executed when the user is idle: "
             "If keyboard is selected, the program will press the shift key. "
             "If mouse is selected, the program will move the mouse. "
             "If both is selected, the program will do both actions.")

    parser.add_argument(
        "-r", "--random", type=int, nargs=2, metavar=("START", "STOP"),
        help="Usage: two numbers (ex. -r 3 10). "
             "Execute actions based on a random interval between start and stop seconds. "
             "Note: Overwrites the seconds argument.")

    args = parser.parse_args()

    if args.seconds <= 0:
        parser.error("--seconds must be greater than 0")
    if args.pixels <= 0:
        parser.error("--pixels must be greater than 0")
    if args.random:
        start, stop = args.random
        if start <= 0 or start > stop:
            parser.error("--random needs two positive numbers, the first one lower or equal than the second one")

    return args


def is_human_input_device(device):
    """True for keyboards, mice, touchpads, touchscreens... False for sensors and our own device."""
    if device.name == VIRTUAL_DEVICE_NAME:
        return False
    if ecodes.INPUT_PROP_ACCELEROMETER in device.input_props():
        return False
    capabilities = device.capabilities()
    if ecodes.EV_REL in capabilities:
        return True
    keys = set(capabilities.get(ecodes.EV_KEY, []))
    return bool(keys & HUMAN_INPUT_CODES)


class ActivityMonitor:
    """Keeps track of the last time a real input device produced an event."""

    def __init__(self):
        self.devices = {}  # fd -> InputDevice
        self.last_activity = time.monotonic()
        self.last_scan = 0.0

    def rescan(self):
        known_paths = {device.path for device in self.devices.values()}
        for path in evdev.list_devices():
            if path in known_paths:
                continue
            try:
                device = evdev.InputDevice(path)
                is_human = is_human_input_device(device)
            except OSError:
                continue
            if is_human:
                self.devices[device.fd] = device
            else:
                device.close()
        self.last_scan = time.monotonic()

    def _drop(self, fd):
        device = self.devices.pop(fd, None)
        if device is not None:
            try:
                device.close()
            except OSError:
                pass

    def wait(self, timeout):
        """Wait up to `timeout` seconds while recording user activity."""
        deadline = time.monotonic() + timeout
        while True:
            now = time.monotonic()
            if now - self.last_scan >= RESCAN_DEVICES_EVERY_SECONDS:
                self.rescan()
            remaining = deadline - now
            if remaining <= 0:
                return

            readable, _, _ = select.select(list(self.devices), [], [],
                                           min(remaining, RESCAN_DEVICES_EVERY_SECONDS))
            for fd in readable:
                device = self.devices.get(fd)
                if device is None:
                    continue
                try:
                    for event in device.read():
                        if event.type in ACTIVITY_EVENT_TYPES:
                            self.last_activity = time.monotonic()
                except BlockingIOError:
                    pass
                except OSError:  # device unplugged
                    self._drop(fd)

    def close(self):
        for fd in list(self.devices):
            self._drop(fd)


class KeepAwakeActions:
    """Injects input through a virtual uinput device."""

    def __init__(self, args):
        self.move = args.mode in ("mouse", "both")
        self.press_shift = args.mode in ("keyboard", "both")
        self.scroll = args.mode == "scroll"
        self.pixels = args.pixels
        self.circular = args.circular
        self.direction = 0

        capabilities = {
            # BTN_LEFT/BTN_RIGHT make libinput treat the device as a pointer.
            ecodes.EV_KEY: [ecodes.KEY_LEFTSHIFT, ecodes.BTN_LEFT, ecodes.BTN_RIGHT],
            ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y, ecodes.REL_WHEEL],
        }
        self.ui = UInput(capabilities, name=VIRTUAL_DEVICE_NAME)
        # Give the compositor a moment to pick up the new device.
        time.sleep(1)

    def _emit(self, event_type, code, value):
        self.ui.write(event_type, code, value)
        self.ui.syn()

    def _move_relative(self, dx, dy):
        self.ui.write(ecodes.EV_REL, ecodes.REL_X, dx)
        self.ui.write(ecodes.EV_REL, ecodes.REL_Y, dy)
        self.ui.syn()

    def move_mouse(self):
        sign_x, sign_y = DIRECTIONS[self.direction]
        dx, dy = sign_x * self.pixels, sign_y * self.pixels
        self._move_relative(dx, dy)
        if self.circular:
            self.direction = (self.direction + 1) % len(DIRECTIONS)
            log("Moved mouse", (dx, dy))
        else:
            # Go back so the pointer does not drift across the screen over time.
            time.sleep(0.05)
            self._move_relative(-dx, -dy)
            log("Moved mouse", (dx, dy), "and back")

    def mouse_wheel_scroll(self):
        for _ in range(2):
            self._emit(ecodes.EV_REL, ecodes.REL_WHEEL, -1)
            time.sleep(0.02)
        log("Mouse wheel scrolled")

    def press_shift_key(self):
        self._emit(ecodes.EV_KEY, ecodes.KEY_LEFTSHIFT, 1)
        time.sleep(0.02)
        self._emit(ecodes.EV_KEY, ecodes.KEY_LEFTSHIFT, 0)
        log("Shift key pressed")

    def run(self):
        if self.move:
            self.move_mouse()
        if self.scroll:
            self.mouse_wheel_scroll()
        if self.press_shift:
            self.press_shift_key()

    def close(self):
        self.ui.close()


def print_settings(args):
    print("--------")
    if args.mode in ("keyboard", "both"):
        log("Keyboard is enabled")
    if args.mode == "scroll":
        log("Mouse wheel scroll is enabled")
    if args.mode in ("mouse", "both"):
        log("Mouse is enabled, moving", args.pixels, "pixels", "(circularly)" if args.circular else "")
    if args.random:
        log("Random timing is enabled.")
    else:
        log("Running every", args.seconds, "seconds")
    print("--------")


def main():
    args = parse_args()

    def next_threshold():
        if args.random:
            delay = random.randint(args.random[0], args.random[1])
            log(f"Delay: {delay}")
            return delay
        return args.seconds

    try:
        actions = KeepAwakeActions(args)
    except (OSError, UInputError) as error:
        print(f"Error: cannot create the virtual input device (/dev/uinput): {error}\n{PERMISSION_HELP}")
        sys.exit(1)

    monitor = ActivityMonitor()
    monitor.rescan()
    if not monitor.devices:
        actions.close()
        print(f"Error: cannot read any input device in /dev/input.\n{PERMISSION_HELP}")
        sys.exit(1)

    log("Watching", len(monitor.devices), "input devices")
    print_settings(args)

    threshold = next_threshold()
    last_action_time = None

    try:
        while True:
            idle = time.monotonic() - monitor.last_activity
            if idle >= threshold:
                log("Idle detection")
                actions.run()
                last_action_time = time.monotonic()
                # Our own events come from the virtual device and are ignored by the monitor,
                # so restart the idle counter by hand.
                monitor.last_activity = last_action_time
                threshold = next_threshold()
                print("--------")
                continue

            monitor.wait(threshold - idle)

            if last_action_time is not None and monitor.last_activity > last_action_time:
                log("User activity detected")
                print("--------")
                last_action_time = None

    except KeyboardInterrupt:
        print("\nBye bye ;-)")
    finally:
        monitor.close()
        actions.close()


if __name__ == "__main__":
    main()
