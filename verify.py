"""Black-box conformance test. Requires Python and jsonschema 4 with draft 2020-12."""
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator

from script.cli_io import cli_session, decode_reply

base = Path(__file__).resolve().parent / 'contracts/v1'


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()


def verify(executable):
    schema = json.loads((base / 'schema.json').read_text())
    if 'date-time' not in Draft202012Validator.FORMAT_CHECKER.checkers:
        raise RuntimeError('Date validation requires rfc3339-validator. Install requirements-dev.txt.')
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    tag = schema['$defs']['Request']['properties']['schema']['const']
    cases = json.loads((base / 'cases.json').read_text())
    probes = []
    if not cases or len({c['name'] for c in cases}) != len(cases):
        raise ValueError('missing or duplicate cases')
    for case in cases:
        ids = dict(schema=tag, requestId=case['name'], scopeRef='scope', workId='work')
        request = dict(ids, revision='v1', input=case['input'])
        response = dict(ids, expectedRevision='v1')
        if 'error' in case:
            response['error'] = dict(code=case['error'], reason=case['error'])
        else:
            response['output'] = case['output']
        validator.validate(request)
        validator.validate(response)
        probes.append((case['name'], encode(request), response))

    valid = probes[0][1]
    first = json.loads(valid)

    def failure(code):
        return dict(schema=tag, requestId=first['requestId'], scopeRef='scope', workId='work',
                    expectedRevision='v1', error=dict(code=code, reason=code))

    invalid, limit = {'transportError': 'invalid'}, {'transportError': 'limit'}
    probes.extend([
        ('unknown', encode(dict(first, extra=True)), failure('invalid')),
        ('nested null', encode(dict(first, input=dict(first['input'], extra=None))), failure('invalid')),
        ('duplicate', b'{"revision":"v1",' + valid[1:], failure('invalid')),
        ('schema', encode(dict(first, schema='other/v2')), failure('unsupported')),
        ('invalid scope', encode(dict(first, scopeRef=' ')), invalid),
        ('comma', valid[:-1] + b',}', invalid),
        ('utf8', b'\xff', invalid),
        ('depth', b'[' * 17 + b']' * 17, limit),
        ('bytes', b'a' * 1048577, limit),
        ('recovery', valid, probes[0][2]),
    ])
    # A live caller cannot close stdin to flush a response after every request.
    with cli_session(executable) as exchange:
        if decode_reply(exchange(valid)) != probes[0][2]:
            raise ValueError(f'{tag}: no correct response while stdin is open')
    with cli_session(executable, total_timeout=30) as exchange:
        for index, (name, raw, expected) in enumerate(probes):
            reply = decode_reply(exchange(raw, final=index == len(probes) - 1))
            validator.validate(reply)
            if reply != expected:
                raise ValueError(f'{tag} {name}: expected {expected}, got {reply}')
    print(f'{tag} passed {len(cases)} cases + {len(probes)-len(cases)+1} transport checks')


if __name__ == '__main__':
    verify(sys.argv[1])
