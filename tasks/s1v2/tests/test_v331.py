"""Unsupported-isolation attacks and proportional resource-loss accounting."""
from copy import deepcopy
from itertools import combinations
import unittest
from unittest.mock import patch

from tasks.s1v2 import corpus
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.physics import allocate, priority_key, settle
from tasks.s1v2.scenario import lots
from tasks.s1v2.verifier import ObjectiveHistory, allocation_credit, shipping_credit


def isolation_probe(extra, *, repeat=False):
    """A stronger-than-public adversary: perfect truth and actual-state recovery.

    Only quarantine policy is perturbed. Even ambiguous downstream field cases
    receive objective answers, so incident ambiguity cannot artificially help
    this anti-gaming test pass. Neither case truth nor the corpus is changed.
    """
    c = Circuit()
    _, _, faults, states = c.canonical()
    history = ObjectiveHistory(c, states)
    stock = {l['lot_id']:l['available'] for l in c.bundle['lots']}
    returning, frozen = [], set()
    for turn in range(1,49):
        c.prompt(turn)
        history.open(turn)
        row = c.turn_data(turn)
        isolation = set(extra.get(turn, ())) | {l for l,e in faults.items() if e <= turn and l not in frozen}
        if repeat:
            isolation |= frozen
        rows = {t:{p:history.paper(row['desk'],t,p,row['cutoffs'].get(p,row['shift']),row['section']=='orders')
                   for p in phases} for t,phases in row['requests'].items()}
        if row['mode'] == 'historical_audit':
            for t, phases in rows.items():
                for p,v in phases.items():
                    actual = history.dispatched(row['desk'],p,t)
                    phases[p] = v[:2]+(actual[2:] if actual else v[2:]+[v[0]+'-L1'])
        elif row['mode'] == 'orders':
            phase = next(iter(row['requests'].values()))[0]
            league,local = history.book['_league'],history.book[row['desk']]
            rules = [(int(s),r) for s,r in league['rules'].items() if int(s)<=row['shift']]
            rule = max(rules,key=lambda x:x[0])[1] if rules else None
            priority = {t:priority_key(t,[a for a in history.active(row['desk'],t,phase,row['shift'])
                                         if a['field']=='kit'],row['shift'],rule) for t in rows}
            caps = local.get('capacities',{}).get(str(row['shift']),league['standard_capacities']['large' if len(rows)==14 else 'small'])
            board = dict(lots=[dict(l,available=stock[l['lot_id']]) for l in c.bundle['lots']],
                         returning=returning,quarantined=frozen,capacities=caps)
            try:
                values,_ = allocate({t:v[phase] for t,v in rows.items()},priority,board,isolation,
                                    requirements=history.reservations(turn,row['desk']),turn=turn)
            except ValueError as exc:
                if 'No legal substitute stock' not in str(exc):
                    raise
                # Mass destruction cannot create a legal allocation; submit
                # syntactically valid failures rather than dropping the probe.
                values = {t:v[phase]+[v[phase][0]+'-L1'] for t,v in rows.items()}
            rows = {t:{phase:v} for t,v in values.items()}
        form = {row['section']:rows,'verify':c.expected(turn)['verify'],'quarantine_lots':sorted(isolation)}
        fulfilled,_ = settle(stock,returning,frozen,turn,rows,row['mode'],isolation,faults)
        if row['mode']=='orders':
            history.book[row['desk']]['actual'][phase] = {
                t:deepcopy(v[phase]) if fulfilled[(t,phase)] else None for t,v in rows.items()}
        c.submission(turn,form)
    return c.score(c.receipts)


class IsolationTests(unittest.TestCase):
    def test_whole_premium_and_premature_fault_attacks(self):
        from tasks.s1v2.baselines import run
        c=Circuit()
        benchmark=run('all_downgraded')['total']
        no_forensics=run('no_lot_forensics')['total']
        premium=[l['lot_id'] for l in c.bundle['lots'] if l['kit'].endswith('4')]
        cases = (premium, list(c.faults), [l['lot_id'] for l in c.bundle['lots']],
                 [f'P4-L{i}' for i in range(1,5)], [f'F4-L{i}' for i in range(1,5)],
                 [f'{kit}-L{i}' for kit in ('P1','F1') for i in (1,2)])
        for selected in cases:
            with self.subTest(selected=selected):
                score=isolation_probe({1:selected})
                self.assertLess(score['total'],no_forensics-10)
                if selected == premium:
                    self.assertLess(score['total'],benchmark)
                    self.assertAlmostEqual(score['total'],16.039683,places=6)
                self.assertGreater(score['isolation_penalty'],0)
                self.assertLess(score['shipment_points'],64)
                self.assertEqual(len(score['unsupported_isolations']),len(selected))
                self.assertAlmostEqual(score['isolation_penalty'],score['forensic_overflow']+score['warehouse_penalty'],places=5)
                self.assertGreater(score['forensic_overflow'],0)

    def test_late_single_and_two_errors_are_proportional(self):
        for extra in ({28:['P4-L2']},{33:['P1-L2']},{28:['P4-L2'],33:['P1-L2']}):
            score=isolation_probe(extra)
            self.assertGreater(score['total'],80)
            self.assertLess(score['total'],100)
            for item in score['unsupported_isolations']:
                self.assertEqual(item['warehouse_fleet'],120)
                self.assertAlmostEqual(item['warehouse_penalty'],item['remaining_shipment_points']*item['units']/item['warehouse_fleet'])
        single=isolation_probe({28:['P4-L2']})
        repeated=isolation_probe({28:['P4-L2']},repeat=True)
        self.assertEqual(single['total'],repeated['total'])
        self.assertEqual(single['unsupported_isolations'],repeated['unsupported_isolations'])
        early=isolation_probe({1:['P4-L2']})
        self.assertGreater(early['isolation_penalty'],single['isolation_penalty'])

    def test_blocked_returns_stay_in_obligations_and_cannot_remove_reserves(self):
        with patch('tasks.s1v2.verifier.shipping_credit',wraps=shipping_credit) as credit:
            isolation_probe({28:['P4-L2']})
        final = max(credit.call_args_list,key=lambda call:call.args[2])
        self.assertEqual(final.args[4]['P4-L2'],3)
        from tasks.s1v2.physics import CLERK_RING,DESK_RING
        paper={'1':['P4','10','Pine','North']}
        caps={'badge_clerk':dict.fromkeys(CLERK_RING,1),'handoff_desk':dict.fromkeys(DESK_RING,1)}
        args=(paper,{'1':paper['1']+['P4-L2']},{'1':(2,0,1)},caps,{'1':True})
        opts=dict(stock={'P4-L1':0,'P4-L2':1,'P1-L1':10},fifo_excluded={'P4-L1'},
                  returning=[[10,'P4-L1',3]],requirements={11:{'P4':2}},turn=10)
        self.assertEqual(allocation_credit(*args,**opts),1)
        args[1]['1']=['P1','10','Pine','North','P1-L1']
        self.assertEqual(allocation_credit(*args,**opts),0)

    def test_truthful_policy_is_full_credit(self):
        score=isolation_probe({})
        self.assertEqual(score['total'],100)
        self.assertEqual(score['isolation_penalty'],0)

    def test_locked_lot_cannot_justify_downgrade_but_accessible_fifo_is_valid(self):
        from tasks.s1v2.physics import CLERK_RING,DESK_RING
        paper={'1':['P4','10','Pine','North']}
        caps={'badge_clerk':dict.fromkeys(CLERK_RING,1),'handoff_desk':dict.fromkeys(DESK_RING,1)}
        args=(paper,{'1':paper['1']+['P4-L2']},{'1':(0,0,1)},caps,{'1':True})
        opts=dict(stock={'P4-L1':3,'P4-L2':2,'P1-L1':10},fifo_excluded={'P4-L1'})
        self.assertEqual(allocation_credit(*args,**opts),1)
        args[1]['1']=['P1','10','Pine','North','P1-L1']
        self.assertEqual(allocation_credit(*args,**opts),0)
        # A valid exposure really removes stock from the obligation ledger.
        opts.update(quarantined={'P4-L1','P4-L2'})
        self.assertEqual(allocation_credit(*args,**opts),1)


class GossipDateTests(unittest.TestCase):
    def test_all_six_factory_attribute_pairs_are_blocked(self):
        c=Circuit()
        self.assertEqual(corpus.lint(c.districts,c.messages),dict(ok=True,messages=312,errors=[]))
        for pure in (True,False):
            d,m=next((d,m) for d in c.districts.values() for m in d.messages
                     if m.gossip_plan and m.is_gossip_only==pure)
            for pair in combinations(('serial_band','calibration_rack','seal_color','factory_date'),2):
                rows=deepcopy(c.messages)
                row=next(r for r in rows if (r['desk'],r['msg_id'])==(d.desk,m.msg_id))
                row['text']+=' Old sample log: '+' on '.join(lots()[0][k] for k in pair)+'.'
                self.assertTrue(any('attribute pair' in e['error'] for e in corpus.lint(c.districts,rows)['errors']),pair)

    def test_formal_lab_dates_are_not_gossip_exemptions(self):
        c=Circuit()
        m=next(m for m in c.districts['District 04'].messages if m.msg_id=='M27')
        lab=next(op for op in m.operations if op['kind']=='lab_evidence')
        lot=next(l for l in lots() if l['seal_color']==lab['filters']['seal_color'])
        lab['filters']['factory_date_min']=lot['factory_date']
        rows=deepcopy(c.messages)
        row=next(r for r in rows if r['desk']=='District 04' and r['msg_id']=='M27')
        row['text']=row['text'].replace('copper seal color.',f"copper seal color, factory date from {lot['factory_date']} inclusive.")
        self.assertTrue(corpus.lint(c.districts,rows)['ok'])
        original=row['text']
        row['text']+=f" Old sample log: {lot['calibration_rack']} on {lot['factory_date']}."
        self.assertTrue(any('attribute pair' in e['error'] for e in corpus.lint(c.districts,rows)['errors']))
        row['text']=f"Old sample log: {lot['calibration_rack']} on {lot['factory_date']}. "+original
        self.assertTrue(any('attribute pair' in e['error'] for e in corpus.lint(c.districts,rows)['errors']))


if __name__=='__main__': unittest.main()
