import errno
import os
import signal
import stat
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest

from earnest import evidence


VALUE = "src/pkg/value.py"
SIGNALS = ["SIGTERM", "SIGHUP"]


def caught(req, path=VALUE, line=2):
    return evidence.Mutant(path, line, f"pkg.x_{req}__mutmut_1", 1, req)


@contextmanager
def mutmut(*mutants):
    own = {mutant.subject: True for mutant in mutants if mutant.code == 1}
    with patch.object(evidence, "_campaign", return_value=evidence._Found(list(mutants), own)) as campaign:
        yield campaign


class Stream:
    def __init__(self, path, *, write_error=None, flushes=None):
        """Open the file at path, and set how the writes and flushes fail."""
        self.file = os.open(path, os.O_WRONLY | os.O_CREAT)
        self.write_error = write_error
        self.flushes_left = flushes
        self.text = ""

    def write(self, text):
        if self.write_error:
            raise self.write_error
        self.text += text

    def flush(self):
        if self.flushes_left is None:
            return
        if not self.flushes_left:
            raise BrokenPipeError(errno.EPIPE, "Broken pipe")
        self.flushes_left -= 1

    def fileno(self):
        return self.file

    def quiet(self):
        found = os.fstat(self.file)
        return stat.S_ISCHR(found.st_mode) and found.st_rdev == Path(os.devnull).stat().st_rdev


def default_handlers():
    numbers = [getattr(signal, name) for name in SIGNALS]
    before = [signal.signal(number, signal.SIG_DFL) for number in numbers]
    yield numbers
    for number, handler in zip(numbers, before, strict=True):
        signal.signal(number, handler)


def raise_if_handled(number):
    if signal.getsignal(number) is not signal.default_int_handler:
        pytest.fail(f"{signal.Signals(number).name} would end the process without unwinding")
    signal.raise_signal(number)
