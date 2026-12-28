"""Record the terminal app, preserving each one-second update as a screen."""
import fcntl
import os
import pty
import select
import struct
import subprocess
import termios
import time

pid, fd = pty.fork()
if pid == 0:
    fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', 21, 112, 0, 0))
    os.environ.pop("NO_COLOR", None)
    os.environ.update(TERM="xterm-256color", COLORTERM="truecolor")
    os.execl("../bs", "bs", "--tui")

data = bytearray()
start = time.monotonic()
try:
    for tick in range(36):
        deadline = start + tick + .85
        while select.select([fd], [], [], max(0, deadline - time.monotonic()))[0]:
            data.extend(os.read(fd, 65536))
        if tick >= 28:
            svg = subprocess.check_output(["out/vt"], input=data)
            subprocess.run(["rsvg-convert", "-z", "2", "-o", f"out/camera/tty-{tick}.png"],
                           input=svg, check=True)
finally:
    os.write(fd, b'q')
    os.close(fd)
    os.waitpid(pid, 0)
