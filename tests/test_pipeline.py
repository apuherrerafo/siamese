import json
import unittest
import copy
from examples import flow


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.d = flow.Demo()
        self.d.setUp()
        self.addCleanup(self.d.doCleanups)
        self.record = json.loads(flow.FIXTURE.read_bytes())
        self.source = self.d.home / 'input.json'

    def decision(self, expected=0):
        self.source.write_text(json.dumps(self.record))
        return flow.selection(self.d, 'standalone', self.source, expected)

    def test_routing(self):
        for caller in ('standalone','harness','meta-harness'):
            extra = [] if caller == 'standalone' else ['--coordinator','Flow']
            route = self.d.route('--caller',caller,'--task','decide',*extra)
            self.assertEqual(route['action'],'deliberate')
            self.assertEqual(route['recipient'],'user' if caller=='standalone' else 'coordinator')

    def test_replay(self):
        for caller in ('standalone','harness','meta-harness'):
            first, second = flow.replay(caller, False)
            self.assertEqual(first['verdict'],'rejected')
            self.assertEqual(second['verdict'],'verified')
            self.assertNotEqual(first['key'],second['key'])
            self.assertEqual(first['target']['selection'], second['target']['selection'])

    def test_no_evidence(self):
        self.record = dict(ticket='D',question='Store?',next='Measure latency',pairs=[],
                           limit=0,criteria=['latency'],outcome='insufficient',missing='timing')
        self.assertEqual(self.decision()['action'],'collect_evidence')
        self.record['outcome'] = 'recommended'
        self.decision(2)

    def test_replica(self):
        a,b = self.record['pairs'][0]
        a['challenges'] = a['session']
        self.decision(2)
        a['challenges'] = b['session']
        b['initial'] = a['initial'].upper()
        self.decision(2)

    def test_independence(self):
        self.record['judge']['session'] = self.record['pairs'][0][0]['session']
        self.decision(2)

    def test_multiple_pairs(self):
        team = copy.deepcopy(self.record['pairs'][0])
        for r in team:
            for k in ['session','initial','objection','challenges','lens']:
                r[k] += ' performance'
        self.record['pairs'].append(team)
        self.decision(2)
        self.record['limit'] = 10
        self.assertEqual(self.decision()['calls'],10)

    def test_skip_alternative(self):
        self.record['options'].append('different')
        self.decision(2)

    def test_choice_must_be_assessed_including_new_combinations(self):
        combined = 'A newly combined option'
        self.record['choice'] = combined
        self.decision(2)
        self.record['options'].append(combined)
        self.decision(2)
        self.record['judge']['comparison'][combined] = {'reason': 'Meets both criteria.'}
        self.assertEqual(self.decision()['calls'], 6)

    def test_decision_binding(self):
        d = self.d
        case = flow.prepare(d,'standalone')
        key = flow.pin_candidate(d,case,True)
        case['selection']['record']['choice'] = 'different choice'
        d.case.write_text(json.dumps(case))
        d.cli('check',key,code=2,error='Decision changed')

    def test_criterion_binding(self):
        d = self.d
        case = flow.prepare(d,'standalone')
        case['proof'][self.record['criteria'][1]] = ['order']
        with self.assertRaisesRegex(AssertionError,'Decision check not bound'):
            flow.pin_candidate(d,case,True)

    def test_base_changed_same_head(self):
        d = self.d
        case = flow.prepare(d,'standalone')
        (d.repo/'README.md').write_text('doc')
        intermediate = d.commit()
        key = flow.pin_candidate(d,case,True)
        d.cli('advance',key,'--next','finish')
        d.close(key)
        before = json.loads(d.cli('handoff',key))
        self.assertEqual(len(before['target']['comparison']['files']),2)
        d.git('branch','-f','base-demo',intermediate)
        self.assertEqual(d.git('rev-parse','HEAD'),d.sha)
        self.assertEqual(d.git('diff','--name-only','base-demo...HEAD'),'prueba.py')
        d.cli('handoff',key,code=2,error='PR_REF_CHANGED base')

    def test_dirty_pr(self):
        d = self.d
        key = flow.pin_candidate(d,flow.prepare(d,'standalone'),True)
        (d.repo/'untracked').write_text('local')
        d.cli('check',key,code=2,error='clean tree')

    def test_duplicate_readings(self):
        d = self.d
        d.limit_reviews(3)
        k = d.pin()
        d.run_test(k)
        for a in ('A','B','J'):
            row = d.book(k,a,'judge' if a=='J' else 'perspective')
            d.answer(k,row['slot'],a,a,finding='  VERIFIED   ' if a=='A' else 'verified')
        d.close(k,code=2,error='DUPLICATE_READINGS')
        d.cli('close',k,'insufficient','Repeated readings','--next','Check reviewer provenance')

