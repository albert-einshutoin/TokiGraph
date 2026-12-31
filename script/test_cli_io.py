"""Exercise both checkers against real, disposable child processes."""
import json
from pathlib import Path
import signal
import subprocess
import sys
import unittest
from unittest.mock import patch

import bench
import verify
from script import cli_io


def child(body):
    return [sys.executable, '-I', '-S', '-c', 'import sys, time\nsys.stdin.buffer.readline()\n' + body]


class CLITransportTests(unittest.TestCase):
    def test_unterminated_reply_times_out_and_is_reaped(self):
        popen = subprocess.Popen
        processes = []

        def record(*args, **kwargs):
            processes.append(popen(*args, **kwargs))
            return processes[-1]

        for check in (verify.verify, bench.bench):
            with self.subTest(check=check.__name__), patch.object(cli_io, 'TIMEOUT', 0.5):
                with patch.object(subprocess, 'Popen', side_effect=record):
                    with self.assertRaisesRegex(TimeoutError, 'deadline'):
                        check(child("print('{', end='', flush=True)\ntime.sleep(3)"))
                self.assertEqual(processes[-1].returncode, -signal.SIGKILL)

    def test_progress_does_not_renew_deadline(self):
        command = child("for _ in range(15):\n print(' ',end='',flush=True)\n time.sleep(0.08)\nprint('{}')")
        with patch.object(cli_io, 'TIMEOUT', 0.5), self.assertRaisesRegex(TimeoutError, 'deadline'):
            with cli_io.cli_session(command) as exchange:
                exchange(b'{}')

    def test_response_limit_excludes_lf(self):
        with cli_io.cli_session(child("print('{}' + ' ' * (1048576 - 2))")) as exchange:
            self.assertEqual(cli_io.decode_reply(exchange(b'{}')), {})
        with self.assertRaisesRegex(ValueError, 'exceeds 1 MiB'):
            with cli_io.cli_session(child("print(' ' * 1048577, end='', flush=True)\ntime.sleep(3)")) as exchange:
                exchange(b'{}')

    def test_incomplete_extra_and_failed_exit(self):
        for body in ("print('{}',end='')", "print('{}\\n{}')", "print('{}')\nsys.exit(2)"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                with cli_io.cli_session(child(body)) as exchange:
                    exchange(b'{}')

    def test_duplicate_last_value_matches_the_fixture(self):
        case = json.loads(Path('contracts/v1/cases.json').read_text())[0]
        expected = dict(schema='graph/query/v1', requestId=case['name'], scopeRef='scope',
                        workId='work', expectedRevision='v1', output=case['output'])
        response = json.dumps(expected)
        for key in ('requestId', 'sourceRevision'):
            # An escaped name and its literal spelling are the same JSON property.
            duplicate = f'"\\u{ord(key[0]):04x}{key[1:]}":"wrong","{key}":'
            raw = response.replace(f'"{key}":', duplicate, 1)
            self.assertNotEqual(raw, response)
            self.assertEqual(json.loads(raw), expected)
            for check in (verify.verify, bench.bench):
                with self.subTest(key=key, check=check.__name__), self.assertRaisesRegex(ValueError, 'duplicate'):
                    check(child(f"print({raw!r})"))
