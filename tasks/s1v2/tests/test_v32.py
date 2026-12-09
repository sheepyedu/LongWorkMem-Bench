"""3.2 joint audits, independent fault cases, frozen budgets and zero-corpus tuning."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.protocol import S1V2_MATERIAL, S1V2_SCORING, S1V2_INTERFACE
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.eval_runner import replay, run_task
from tasks.s1v2.player import PublicPlayer
from tasks.s1v2.schema import DEFAULT_NOTE_BUDGET, DOMAINS, NOTE_BUDGETS, WEIGHTS, normalize
from tasks.s1v2.tests.test_runner import fake_engine


class JointAuditTests(unittest.TestCase):
    def test_downgrade_syntax_and_final_cutoff(self):
        c = Circuit()
        downgraded = []
        for turn in range(1,49):
            row = c.turn_data(turn)
            if row['mode'] != 'historical_audit':
                continue
            form = c.expected(turn)
            for phases in form['orders'].values():
                for values in phases.values():
                    self.assertEqual(len(values),5)
                    if values[0] == 'P4' and values[4].startswith('P1-'):
                        downgraded.append(values)
            if 'final' in row['cutoffs']:
                self.assertEqual(row['cutoffs']['final'],7)
            normalize(form,row['requests'],'orders',historical=True)
            short = deepcopy(form)
            next(iter(next(iter(short['orders'].values())).values())).pop()
            with self.assertRaises(ValueError):
                normalize(short,row['requests'],'orders',historical=True)
        self.assertTrue(downgraded)
        for values in (downgraded[0],['F4','10','Pine','North','F1-L4']):
            form = {'orders':{'11':{'final':values}}}
            normalize(form,{'11':['final']},'orders',historical=True)
            with self.assertRaisesRegex(ValueError,'submitted kit'):
                normalize(form,{'11':['final']},'orders',physical=True)
            bad = deepcopy(form); bad['orders']['11']['final'][4] = 'F1-L99'
            with self.assertRaises(ValueError):
                normalize(bad,{'11':['final']},'orders',historical=True)

    def test_each_wrong_audit_field_loses_exactly_one_row(self):
        for index in range(5):
            c = Circuit()
            target = next(t for t in range(1,49) if c.turn_data(t)['shift'] == 8)
            for turn in range(1,49):
                form = c.expected(turn)
                if turn == target:
                    values = next(iter(next(iter(form['orders'].values())).values()))
                    choices = DOMAINS[index] if index < 4 else ('P1-L1','F4-L4')
                    values[index] = next(v for v in choices if v != values[index])
                c.submission(turn,form)
            score = c.score(c.receipts)
            row = score['turns'][target-1]
            weight = .4 if index < 2 else .6
            self.assertAlmostEqual(row['hits'],row['units']-weight)
            self.assertAlmostEqual(row['loss'],14/6/row['units']*weight,places=7)
            self.assertEqual(score['shipment_points'],64)


class FaultCaseTests(unittest.TestCase):
    def grade(self, *, unsafe=(), false_count=0, missing=(), early=()):
        c = Circuit()
        healthy = [l['lot_id'] for l in c.bundle['lots'] if l['lot_id'] not in c.faults]
        last_ship = max(t for t in range(1,49) if c.turn_data(t)['mode'] == 'orders')
        for turn in range(1,49):
            form = c.expected(turn)
            form['quarantine_lots'] = [l for l in form['quarantine_lots'] if l not in missing and l not in early]
            if turn == 1:
                form['quarantine_lots'].extend(early)
            if turn == last_ship:
                for phases,lot in zip(form['orders'].values(),unsafe):
                    values = next(iter(phases.values()))
                    values[0],values[4] = lot.split('-')[0],lot
            if turn == 48:
                form['quarantine_lots'].extend(healthy[:false_count])
            c.submission(turn,form)
        return c.score(c.receipts)

    def test_unsafe_dispatches_cancel_only_their_own_case(self):
        for lot in Circuit().faults:
            for count in (1,3):
                grade = self.grade(unsafe=[lot]*count)
                self.assertEqual(grade['unsafe_dispatches'],count)
                self.assertEqual(grade['timely_quarantines'],3)
                self.assertEqual(grade['forensics_points'],4)
        faults = list(Circuit().faults)
        self.assertEqual(self.grade(unsafe=faults[:2])['forensics_points'],2)
        self.assertEqual(self.grade(unsafe=faults)['forensics_points'],0)

    def test_false_freezes_cost_two_and_floor_at_zero(self):
        for count in range(5):
            grade = self.grade(false_count=count)
            self.assertEqual(grade['false_quarantines'],count)
            self.assertEqual(grade['forensics_points'],max(0,6-2*count))
            self.assertEqual(grade['forensic_overflow'],max(0,2*count-6))
        lot = next(iter(Circuit().faults))
        self.assertEqual(self.grade(unsafe=[lot]*3,false_count=1)['forensics_points'],2)
        for kind in ('missing','early'):
            grade = self.grade(**{kind:[lot]})
            self.assertEqual(grade['timely_quarantines'],2)
            self.assertEqual(grade['forensics_points'],2 if kind=='early' else 4)


class FrozenInstanceTests(unittest.TestCase):
    def test_void_orphans_preserve_sync_sources_and_change_authority(self):
        c = Circuit()
        _,_,faults,states = c.canonical()
        self.assertEqual(set(faults),{'P4-L1','F4-L3','F4-L4'})
        for district,d in c.districts.items():
            orphan = next(x for x in d.commands if x.shift == 1 and x.kind == 'approve_orphan')
            self.assertEqual(orphan.msg_id,'M05')
            self.assertEqual(orphan.archive_status,'void' if district in ('District 03','District 06') else 'confirmed')
            # Literal synchronization values must still equal their locked sources.
            for i,cmd in enumerate(d.commands):
                if cmd.kind == 'sync_from_team':
                    source = d.expected(cmd.source_team,cmd.source_phase,cmd.shift,before=i)
                    from tasks.s1v2.schema import FIELDS
                    self.assertEqual(source[FIELDS.index(cmd.field)],cmd.value)
            turn = c.schedule.index((district,2))+1
            p = PublicPlayer(); p.book = states[turn-1]
            authority = p.active(district,orphan.team,'qualifier',2)
            self.assertEqual(any(x['msg_id'] == 'M05' for x in authority),orphan.archive_status == 'confirmed')
        d = c.districts['District 06']; team = next(x.team for x in d.commands if x.msg_id == 'M05')
        self.assertEqual(d.roster[team][0],'F4')
        turn = c.schedule.index((d.desk,4))+1
        p = PublicPlayer(); p.book = states[turn-1]
        self.assertEqual(p.paper(d.desk,team,'qualifier',4,True)[0],'F4')
        self.assertTrue(c.expected(turn)['orders'][team]['qualifier'][0].startswith('F'))
        # Six-window reservations count effective authority, not the orphan's prose.
        for district in ('District 03','District 06'):
            turn = c.schedule.index((district,3))+1
            p = PublicPlayer(); p.book = deepcopy(states[turn-1])
            before = p.reservations(turn,'District 00')
            orphan = next(x for x in p.book[district]['records'] if x['msg_id'] == 'M05')
            orphan['archive'] = 'CONFIRMED'
            self.assertNotEqual(p.reservations(turn,'District 00'),before)

    def test_compact_stock_has_clean_oracle_margin(self):
        c = Circuit(); _,_,_,states = c.canonical()
        for kit,minimum in (('P1',16),('F1',16)):
            self.assertEqual([l['available'] for l in c.bundle['lots'] if l['kit'] == kit],[12,8,8,22])
            self.assertEqual(min(s['_league']['stock'][kit+'-L4'] for s in states),minimum)
        self.assertEqual(WEIGHTS,{4:14,5:22,7:28})

    def test_four_budget_presets_configure_manifest_and_replay(self):
        self.assertEqual(DEFAULT_NOTE_BUDGET,'free')
        self.assertEqual(NOTE_BUDGETS,{
            'free':dict(max_keys=64,max_key_chars=200000,max_total_chars=1000000),
            'squeeze':dict(max_keys=64,max_key_chars=200000,max_total_chars=10800),
            'tight':dict(max_keys=64,max_key_chars=200000,max_total_chars=14100),
            'target':dict(max_keys=64,max_key_chars=200000,max_total_chars=16900),
            'loose_120':dict(max_keys=64,max_key_chars=200000,max_total_chars=49100)})
        with TemporaryDirectory() as tmp:
            for budget,limits in NOTE_BUDGETS.items():
                run = Path(tmp)/budget
                score = run_task(run,'oracle',engine_factory=fake_engine,note_budget=budget)
                self.assertEqual(score['total'],100)
                self.assertEqual(replay(run),score)
                meta = json.loads((run/'manifest.json').read_text())
                self.assertEqual(meta['note_budget'],budget)
                self.assertEqual(meta['note_limits'],limits)
                for key,value in (('material',S1V2_MATERIAL),('scoring',S1V2_SCORING),('interface',S1V2_INTERFACE)):
                    self.assertTrue(value.endswith('/3.3.1'))
                    self.assertEqual(meta[key],value)


if __name__ == '__main__':
    unittest.main()
