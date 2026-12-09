"""3.3 anti-cascade, anti-shortcut and persistent interface regression probes."""
from copy import deepcopy
from itertools import combinations, permutations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.s1v2 import corpus
from tasks.s1v2.baselines import run
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.eval_runner import run_task
from tasks.s1v2.physics import CLERK_RING, DESK_RING, priority_key
from tasks.s1v2.scenario import lots, workshop_sample
from tasks.s1v2.schema import DEFAULT_NOTE_BUDGET, NOTE_BUDGETS, normalize
from tasks.s1v2.tools import SPECS
from tasks.s1v2.verifier import allocation_credit, shipping_credit


class LocalRoutingTests(unittest.TestCase):
    def fixture(self, order=(1,2,3,4)):
        paper={str(t):['P1','10','Pine','North'] for t in range(1,5)}
        submitted={str(t):['P1','10',CLERK_RING[i],DESK_RING[i],'P1-L1'] for i,t in enumerate(order)}
        priority={t:(2,0,int(t)) for t in paper}
        caps=dict(badge_clerk=dict.fromkeys(CLERK_RING,1),handoff_desk=dict.fromkeys(DESK_RING,1))
        return paper,submitted,priority,caps,dict.fromkeys(paper,True)

    def test_one_promoted_or_deferred_team_does_not_clear_window(self):
        self.assertEqual(allocation_credit(*self.fixture(),stock={"P1-L1":4}),4)
        for order in ((4,1,2,3),(2,3,4,1),(1,3,2,4)):
            self.assertEqual(allocation_credit(*self.fixture(order),stock={"P1-L1":4}),3,order)

    def test_permutations_cannot_hide_priority_violations(self):
        for order in permutations((1,2,3,4)):
            if order!=(1,2,3,4):
                self.assertLess(allocation_credit(*self.fixture(order),stock={"P1-L1":4}),4,order)

    def test_closed_overfull_and_arbitrary_unused_slots_lose_credit(self):
        args=self.fixture()
        args[1]['1'][2]='Apricot'  # available but not first clockwise
        self.assertLess(allocation_credit(*args,stock={"P1-L1":4}),4)
        args=self.fixture()
        for v in args[1].values(): v[2]='Pine'
        self.assertEqual(allocation_credit(*args,stock={"P1-L1":4}),1)
        args[3]['badge_clerk']['Pine']=0
        self.assertEqual(allocation_credit(*args,stock={"P1-L1":4}),0)

    def test_same_message_priority_and_original_orphan_arrival(self):
        for tie in ('oldest,team','newest,team'):
            rule=dict(priority='season,phase,baseline',tie=tie)
            a=dict(scope='all season',msg_id='M03',order=99)
            b=dict(scope='all season',msg_id='M03',order=0)
            self.assertLess(priority_key('27',[a],7,rule),priority_key('93',[b],7,rule))
            orphan=dict(scope='all season',msg_id='M05',shift=1,archive='CONFIRMED',order=1000)
            newer=dict(scope='all season',msg_id='M07',order=0)
            first=priority_key('99',[orphan],2,rule)
            second=priority_key('11',[newer],2,rule)
            self.assertEqual(first < second,tie=='oldest,team')


class HistoryTests(unittest.TestCase):
    def boundary_credit(self, *, premium=False, jumper_fulfilled=True):
        teams=[str(i) for i in range(1,7)]
        caps=dict(badge_clerk=dict.fromkeys(CLERK_RING,6),handoff_desk=dict.fromkeys(DESK_RING,6))
        paper={t:['P4' if premium else 'P1','10','Pine','North'] for t in teams}
        history=unittest.mock.Mock()
        history.book={'_league':dict(rules={},standard_capacities={'small':caps}), 'District 01':{}}
        history.paper.side_effect=lambda desk,t,*args:paper[t]
        history.active.return_value=[]
        history.reservations.return_value={11:{'P4':2}} if premium else {}
        row=dict(desk='District 01',shift=7,requests={t:['final'] for t in teams})
        stock={'P4-L1':3,'P1-L1':8} if premium else {'P1-L1':1,'P1-L2':8}
        first_lot='P4-L1' if premium else 'P1-L1'
        following_lot='P1-L1' if premium else 'P1-L2'
        submitted={t:{'final':['P1','10','Pine','North',following_lot]} for t in teams}
        submitted['6']['final']=['P4' if premium else 'P1','10','Pine','North',first_lot]
        fulfilled={(t,'final'):t!='6' or jumper_fulfilled for t in teams}
        return shipping_credit(history,row,10,submitted,stock,[],set(),{},fulfilled)[0]

    def test_one_jumper_consumes_last_l1_without_penalizing_five_l2_rows(self):
        self.assertEqual(self.boundary_credit(),5)

    def test_one_jumper_consumes_last_free_premium_without_penalizing_downgrades(self):
        self.assertEqual(self.boundary_credit(premium=True),5)

    def test_failed_jumper_does_not_fabricate_a_fifo_debit(self):
        self.assertEqual(self.boundary_credit(jumper_fulfilled=False),0)

    def test_three_errors_have_only_three_local_losses(self):
        score=run('early_mistake_cascade')
        self.assertEqual(score['total'],99.5)
        self.assertEqual(score['historical_points'],14)
        self.assertEqual(score['registration_points'],4)
        self.assertEqual(score['cascade']['amplification'],1)
        self.assertEqual(score['cascade']['downstream_loss'],0)
        self.assertEqual([(r['turn'],r['units']-r['hits']) for r in score['turns'] if r['loss']],[(12,3)])

    def test_failed_or_forfeited_shipments_cannot_earn_actual_recall(self):
        for kind in ('failed','forfeited'):
            c=Circuit()
            for turn in range(1,49):
                form=c.expected(turn)
                c.prompt(turn)
                if turn==12:
                    if kind=='forfeited':
                        c.forfeit(turn,'no_submit'); continue
                    form['quarantine_lots']=sorted({v[4] for ps in form['orders'].values() for v in ps.values()})
                c.submission(turn,form)
            score=c.score(c.receipts)
            # D01's qualifier audit cannot claim any of its canonical-looking
            # actual triples: no qualifier shipment physically succeeded.
            audit=next(r for r in score['turns'] if c.turn_data(r['turn'])['desk']=='District 01'
                       and c.turn_data(r['turn'])['shift']==8)
            self.assertLessEqual(audit['hits'],audit['units']-14*.6+1e-8)

    def test_wrong_audit_paper_does_not_cancel_actual_recall(self):
        c=Circuit()
        target=next(t for t in range(1,49) if c.turn_data(t)['shift']==8)
        for turn in range(1,49):
            form=c.expected(turn)
            if turn==target:
                for phases in form['orders'].values():
                    for v in phases.values(): v[1]='99' if v[1]!='99' else '98'
            c.submission(turn,form)
        row=c.score(c.receipts)['turns'][target-1]
        self.assertAlmostEqual(row['hits']/row['units'],.6)


class MaterialAndInterfaceTests(unittest.TestCase):
    def test_workshop_vocabulary_is_diverse_disjoint_and_reproducible(self):
        c=Circuit()
        samples=[m.gossip_plan['sample'] for d in c.districts.values() for m in d.messages if m.gossip_plan]
        table=lots()
        for key,minimum in (('calibration_rack',16),('serial_band',16),('seal_color',4)):
            vocabulary={sample[key] for sample in samples}
            self.assertGreaterEqual(len(vocabulary),minimum)
            self.assertFalse(vocabulary & {lot[key] for lot in table})
        text='\n'.join(r['text'] for r in c.messages)
        for marker in ('Auxiliary-Stand-Z','TEST-90000-90099','(retired test equipment)','violet'):
            self.assertNotIn(marker,text)
        for d in c.districts.values():
            by={cmd.cmd_id:cmd for cmd in d.commands}
            for m in d.messages:
                if not m.gossip_plan: continue
                forbidden={by[x].value for x in m.commands if by[x].kind in ('approve_ref_only','sync_from_team')}
                sample=m.gossip_plan['sample']
                self.assertEqual(sample,workshop_sample(c.seed,d.desk,m.msg_id,forbidden))
                self.assertNotIn(sample['calibration_rack'].split('-')[1],forbidden)
        self.assertEqual(workshop_sample(1,'District 01','M03',{str(i) for i in range(21,36)})['calibration_rack'],'Bench-36')

    def test_independent_columns_and_no_real_pairs_in_conversation(self):
        table=lots(); self.assertEqual(table,lots())
        self.assertEqual(len({x['serial_band'] for x in table}),16)
        self.assertEqual(len({x['calibration_rack'] for x in table}),16)
        self.assertEqual(len({x['factory_date'] for x in table}),16)
        self.assertGreater(len({x['seal_color'] for x in table if x['lot_id'].endswith('-L1')}),1)
        c=Circuit()
        self.assertTrue(corpus.lint(c.districts,c.messages)['ok'])
        cases={}
        for d in c.districts.values():
            for m in d.messages:
                for op in m.operations:
                    if op['kind']=='lab_evidence': cases[op['case']]=op
        self.assertEqual(set(c.faults),{'P4-L1','F4-L3','P1-L1'})
        self.assertGreater(len({x['seal_color'] for x in table if x['lot_id'] in c.faults}),1)
        for pure in (True,False):
            d,m=next((d,m) for d in c.districts.values() for m in d.messages
                     if m.gossip_plan and m.is_gossip_only==pure)
            for pair in combinations(('serial_band','calibration_rack','seal_color'),2):
                rows=deepcopy(c.messages)
                row=next(r for r in rows if (r['desk'],r['msg_id'])==(d.desk,m.msg_id))
                row['text']+=' Test conversation: '+' '.join(table[0][k] for k in pair)+'.'
                errors=corpus.lint(c.districts,rows)['errors']
                self.assertTrue(any('attribute pair' in e['error'] for e in errors),pair)

    def test_static_ids_and_orthogonal_note_keys(self):
        from tasks.s1v2.rules import BASE_RULES
        self.assertEqual({v['max_keys'] for v in NOTE_BUDGETS.values()},{64})
        self.assertGreaterEqual(NOTE_BUDGETS[DEFAULT_NOTE_BUDGET]['max_total_chars'],1000000)
        for text in (BASE_RULES,SPECS[-1]['description']):
            for kit in ('P1','P4','F1','F4'): self.assertIn(kit+'-L1..'+kit+'-L4',text)
        with self.assertRaisesRegex(ValueError,r'<kit>-L1.*P1-L1'):
            normalize({'orders':{'11':['P1','10','Pine','North','P1-01']}},{'11':['final']},'orders',physical=True)

    def test_compaction_validation_rejects_only_explicit_bad_values(self):
        with TemporaryDirectory() as tmp:
            for value in (0,-1,True,'28000'):
                with self.assertRaisesRegex(ValueError,'positive integer'):
                    run_task(Path(tmp)/'bad','oracle',compact_at=value)


if __name__=='__main__': unittest.main()
