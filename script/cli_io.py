"""Bounded, lockstep JSON Lines transport for local CLI checks on macOS."""
from contextlib import contextmanager
import json
import os
import select
import subprocess
import time

MAX_BYTES = 1 << 20
TIMEOUT = 5


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('duplicate CLI response key')
    return obj


def decode_reply(line):
    return json.loads(line.decode('utf-8'), object_pairs_hook=_unique_object)


def _wait(stream, deadline, *, writing=False):
    left = deadline - time.monotonic()
    readers, writers = ([], [stream]) if writing else ([stream], [])
    if left <= 0 or not any(select.select(readers, writers, [], left)):
        raise TimeoutError('CLI exchange deadline exceeded')


@contextmanager
def cli_session(command, *, total_timeout=None):
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0) as child:
        try:
            os.set_blocking(child.stdin.fileno(), False)
            os.set_blocking(child.stdout.fileno(), False)
            end = time.monotonic() + total_timeout if total_timeout is not None else float('inf')

            def exchange(request, *, final=False):
                # One deadline covers a blocked writer and every fragment, even a slow trickle.
                deadline = min(end, time.monotonic() + TIMEOUT)
                pending = memoryview(request if final else request + b'\n')
                while pending:
                    _wait(child.stdin, deadline, writing=True)
                    pending = pending[os.write(child.stdin.fileno(), pending):]
                if final:
                    child.stdin.close()  # Exercise an input line terminated only by EOF.

                line = bytearray()
                while True:
                    _wait(child.stdout, deadline)
                    chunk = os.read(child.stdout.fileno(), min(65536, MAX_BYTES + 1 - len(line)))
                    if not chunk:
                        raise ValueError('CLI ended before response LF')
                    line.extend(chunk)
                    if b'\n' in chunk:
                        if chunk.find(b'\n') != len(chunk) - 1:
                            raise ValueError('unexpected extra CLI output')
                        return line
                    if len(line) > MAX_BYTES:
                        raise ValueError('CLI response exceeds 1 MiB')

            yield exchange
            child.stdin.close()
            if child.wait(timeout=min(TIMEOUT, max(0, end - time.monotonic()))):
                raise ValueError('CLI exit failure')
            if child.stdout.read(1) != b'':
                raise ValueError('unexpected trailing CLI output')
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()
