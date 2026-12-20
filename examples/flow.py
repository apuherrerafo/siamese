"""Offline replay. Synthetic decision transcript, real Git commits and Python checks."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.test_flow import Demo, CLI
from examples.meta_harness import receive

FIXTURE = ROOT / 'fixtures/decision.json'
LOGIC = """import sys
def collect(items):
    output = []
    for item in items:
        if ALLOW:
            output.append(item)
    return output

if sys.argv[1] == 'order':
    sys.exit(int(collect(['b','a']) != ['b','a']))
elif sys.argv[1] == 'unique':
    sys.exit(int(collect(['b','b']) != ['b']))
else:
    sys.exit(2)
"""


def selection(d, caller, source=FIXTURE, expect=0):
    args = [sys.executable, '-B', CLI, 'decide', source, '--caller', caller]
    if caller != 'standalone':
        args.extend(['--coordinator', 'Example'])
    run = subprocess.run(args, cwd=d.home, env=d.env, text=True, capture_output=True)
    d.assertEqual(run.returncode, expect, run.stderr)
    return json.loads(run.stdout) if expect == 0 else run.stderr


def prepare(d, caller):
    result = selection(d, caller)
    chosen = result['selection']
    record = chosen['record']
    inv = dict(version=2, caller=caller, attempt=1, limit=2, criteria=record['criteria'])
    if caller != 'standalone':
        inv['coordinator'] = 'Example'
    d.git('branch', 'base-demo')
    d.git('checkout', '-qb', 'review-demo')
    return dict(ticket=record['ticket'], scope=record['choice'], invocation=inv,
                selection=chosen, review_limit=0,
                proof={c: [v['test']] for c, v in record['checks'].items()},
                required={name: [sys.executable, '-B', 'prueba.py', name]
                          for name in ('order', 'unique')},
                pr=dict(id='1', base_repo='demo/collection', head_repo='demo/collection',
                        base_ref='refs/heads/base-demo', head_ref='refs/heads/review-demo',
                        base_sha=d.sha, head_sha=d.sha))


def pin_candidate(d, case, fixed):
    rule = "item not in output" if fixed else "True"
    d.file.write_text(LOGIC.replace('ALLOW', rule))
    d.sha = d.commit()
    case['pr']['head_sha'] = d.sha
    d.case.write_text(json.dumps(case))
    d.card = d.home / (d.sha + '.json')
    return d.pin('check')


def replay(caller, show=True):
    d = Demo()
    d.setUp()
    try:
        case = prepare(d, caller)
        outputs = []
        for fixed in (False, True):
            key = pin_candidate(d, case, fixed)
            pinned = json.loads(d.card.read_bytes())['target']
            state = json.loads(d.cli('advance', key, '--next', 'Inspect results', code=0 if fixed else 1))
            d.assertEqual(state['action'], 'decide' if fixed else 'resolve_failure')
            if fixed:
                d.cli('close', key, 'verified', 'Both checks passed', '--next', 'Review for integration')
            else:
                d.cli('close', key, 'rejected', 'Repeated identifier in output', '--next',
                      'Filter repeated identifiers', '--followup', 'revise')
            out = json.loads(d.cli('handoff', key))
            d.assertEqual(out['target']['selection'], case['selection'])
            d.assertEqual(out['required'], dict(order=0, unique=0 if fixed else 1))
            if caller != 'standalone':
                msg = receive(CLI, d.case, d.card, d.repo, key, pinned, {'revise'})
                d.assertEqual(msg['next_action'], out['recommendation'])
            outputs.append(out)
            if show:
                print(caller, d.sha[:8], out['recipient'], out['verdict'], out['recommendation'],
                      'order=pass', 'unique=' + ('pass' if fixed else 'fail'))
        return outputs
    finally:
        d.doCleanups()


if __name__ == '__main__':
    print('Simulated experts and hosts. Real local Git and checks. No model calls.')
    print('Decision:', json.loads(FIXTURE.read_bytes())['choice'])
    for host in ('standalone', 'harness', 'meta-harness'):
        replay(host)

