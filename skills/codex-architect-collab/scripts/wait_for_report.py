#!/usr/bin/env python3
"""Zero-polling Linux inotify watcher for Codex delivery reports (tasks/Txx-report.md).

Exits 0 immediately once the target report file is newly created/closed or atomically
moved into place (with non-zero size and mtime newer than --after-mtime-ns).
"""

import argparse
import ctypes
import ctypes.util
import os
import select
import struct
import sys
import time
from pathlib import Path


IN_CLOEXEC = 0o2000000
IN_NONBLOCK = 0o0004000
IN_CLOSE_WRITE = 0x00000008
IN_MOVED_TO = 0x00000080
EVENT_HEADER = struct.Struct("iIII")


def _ready(path: Path, after_mtime_ns: int) -> bool:
    try:
        st = path.stat()
    except FileNotFoundError:
        return False
    return st.st_size > 0 and st.st_mtime_ns > after_mtime_ns


def watch_file(target: Path, after_mtime_ns: int, timeout_sec: float) -> int:
    target = target.resolve()
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)

    libc_name = ctypes.util.find_library("c") or "libc.so.6"
    libc = ctypes.CDLL(libc_name, use_errno=True)

    fd = libc.inotify_init1(IN_CLOEXEC | IN_NONBLOCK)
    if fd < 0:
        err = ctypes.get_errno()
        print(f"inotify_init1 failed: {os.strerror(err)}", file=sys.stderr)
        return 2

    try:
        wd = libc.inotify_add_watch(
            fd,
            os.fsencode(str(parent)),
            IN_CLOSE_WRITE | IN_MOVED_TO,
        )
        if wd < 0:
            err = ctypes.get_errno()
            print(f"inotify_add_watch failed on {parent}: {os.strerror(err)}", file=sys.stderr)
            return 2

        # Re-check after arming watch to eliminate startup race window.
        if _ready(target, after_mtime_ns):
            st = target.stat()
            print(f"READY {target} size={st.st_size} mtime_ns={st.st_mtime_ns}", flush=True)
            return 0

        deadline = time.monotonic() + timeout_sec if timeout_sec > 0 else None
        target_name = os.fsencode(target.name)

        while True:
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            if remaining is not None and remaining <= 0.0:
                print(f"TIMEOUT waiting for {target}", file=sys.stderr)
                return 1

            rlist, _, _ = select.select([fd], [], [], remaining)
            if not rlist:
                print(f"TIMEOUT waiting for {target}", file=sys.stderr)
                return 1

            buf = os.read(fd, 65536)
            offset = 0
            while offset + EVENT_HEADER.size <= len(buf):
                _, _, _, name_len = EVENT_HEADER.unpack_from(buf, offset)
                offset += EVENT_HEADER.size
                raw_name = buf[offset : offset + name_len].rstrip(b"\x00")
                offset += name_len
                if raw_name == target_name and _ready(target, after_mtime_ns):
                    st = target.stat()
                    print(f"READY {target} size={st.st_size} mtime_ns={st.st_mtime_ns}", flush=True)
                    return 0
    finally:
        os.close(fd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="Report file path to wait for (e.g. tasks/T02-report.md)")
    parser.add_argument(
        "--after-mtime-ns",
        type=int,
        default=-1,
        help="Require target st_mtime_ns strictly greater than this value (default: auto-capture current mtime if file exists, else 0)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=1800.0,
        help="Max seconds to wait before exiting 1 (default: 1800; 0 = wait indefinitely)",
    )
    args = parser.parse_args()

    after_ns = args.after_mtime_ns
    if after_ns < 0:
        try:
            after_ns = args.target.stat().st_mtime_ns
        except FileNotFoundError:
            after_ns = 0

    return watch_file(args.target, after_ns, args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
