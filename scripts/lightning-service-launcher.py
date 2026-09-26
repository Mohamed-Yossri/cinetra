#!/usr/bin/env python3
"""Start Cinetra under the studio user with Lightning's managed environment.

The system service does not inherit Studio secrets. Lightning's init process
does, so this root-owned launcher reads its environment at start, then drops
privileges before executing the application. Never print that environment.
"""

import os
import pwd
from pathlib import Path


PROJECT = Path("/teamspace/studios/this_studio")
ACCOUNT = "mohamedyelwaly"


def main() -> None:
    if os.geteuid() != 0:
        raise SystemExit("The installed Lightning launcher requires root.")
    account = pwd.getpwnam(ACCOUNT)
    environment = os.environ.copy()
    for entry in Path("/proc/1/environ").read_bytes().split(b"\0"):
        if b"=" not in entry:
            continue
        key, value = entry.split(b"=", 1)
        environment[os.fsdecode(key)] = os.fsdecode(value)
    environment.update(
        HOME=account.pw_dir,
        USER=account.pw_name,
        LOGNAME=account.pw_name,
        CINETRA_HTTPS="1",
    )
    os.initgroups(account.pw_name, account.pw_gid)
    os.setgid(account.pw_gid)
    os.setuid(account.pw_uid)
    os.chdir(PROJECT)
    os.execve("/usr/bin/bash", ["bash", str(PROJECT / "scripts/start-app.sh")], environment)


if __name__ == "__main__":
    main()
