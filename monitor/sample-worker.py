"""Sample member processes in this worker's PID namespace every five seconds."""
from collections import deque
import grp
import json
import os
from pathlib import Path
import pwd
import socket
import time

users = {pwd.getpwnam(name).pw_uid for name in grp.getgrnam("dft-users").gr_mem}
clock_ticks = os.sysconf("SC_CLK_TCK")
page_size = os.sysconf("SC_PAGE_SIZE")
target = Path("/var/lib/dft-dashboard") / (socket.gethostname() + ".json")
samples = deque(maxlen=61)
previous = {}
last = time.monotonic()
while True:
    current = {}
    rss = 0
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            if path.stat().st_uid not in users:
                continue
            fields = path.read_bytes().rsplit(b") ", 1)[1].split()
            current[(path.parent.name, fields[19])] = int(fields[11]) + int(fields[12])
            rss += int(fields[21]) * page_size
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    now = time.monotonic()
    if samples or now - last > 1:
        ticks = sum(value - previous[key] for key, value in current.items() if key in previous)
        cpu = round(100 * ticks / clock_ticks / (now - last), 1)
        samples.append([int(time.time()), cpu, round(rss / 1048576, 1)])
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(list(samples)))
        temp.replace(target)
    last, previous = now, current
    time.sleep(5)
