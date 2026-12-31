"""Time one independently built JSON Lines executable with its first golden case on macOS."""
import json
from pathlib import Path
import resource
import sys
import time

from script.cli_io import cli_session, decode_reply


def bench(cli):
    base = Path(__file__).resolve().parent / 'contracts/v1'
    schema = json.loads((base / 'schema.json').read_text())
    case = json.loads((base / 'cases.json').read_text())[0]
    tag = schema['$defs']['Request']['properties']['schema']['const']
    header = dict(schema=tag, requestId=case['name'], scopeRef='scope', workId='work')
    expected = dict(header, expectedRevision='v1', output=case['output'])
    request = json.dumps(dict(header, revision='v1', input=case['input']),
                         ensure_ascii=False, separators=(',', ':')).encode()
    times = []
    with cli_session(cli) as exchange:
        for _ in range(10001):
            start = time.perf_counter_ns()
            reply = exchange(request)
            times.append(time.perf_counter_ns() - start)
            if decode_reply(reply) != expected:
                raise ValueError(f'{tag}: unexpected response')
    first = times.pop(0)
    times.sort()
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    print(f'cli-{tag.split("/")[0]}', first, times[4999], times[9499], times[9899],
          10**13 // sum(times), rss, sep=',')


if __name__ == '__main__':
    bench(sys.argv[1])
