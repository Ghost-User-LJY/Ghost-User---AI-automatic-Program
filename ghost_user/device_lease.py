"""One test process per Android emulator, including CLI and web server runs."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None


class DeviceLease:
    def __init__(self, serial):
        self.file = None
        if fcntl is None:
            return  # The session also prevents duplicate devices within its own process.
        filename = f"ghost-user-{os.getuid()}-{serial}.lock"
        file = (Path(tempfile.gettempdir()) / filename).open("a")
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            file.close()
            raise ValueError(f"{serial} 기기가 다른 Ghost User 프로세스에서 실행 중입니다.") from error
        self.file = file

    def release(self):
        if self.file is not None:
            fcntl.flock(self.file, fcntl.LOCK_UN)
            self.file.close()
            self.file = None
