import unittest

from tasks.c8.judge.audit_contract import AuditResponse, cited_account


class AuditFormatReview(unittest.TestCase):
    def test_cited_identifier_and_ambiguous_or_negative_report(self):
        labels = ['meter reversal', 'valve delay']
        for entry in ('METER REVERSAL. See the signed field record.', 'meter reversal (source: Z1)',
                      'meter reversal — evidence RCP-1'):
            self.assertEqual(cited_account(entry, labels), labels[0])
        for entry in ('possible meter reversal', 'no meter reversal; see Z1',
                      'meter reversal: disconfirmed', 'meter reversal; see valve delay', None):
            self.assertEqual(cited_account(entry, labels), entry)

    def test_early_query_uses_both_documented_keys_and_keeps_the_original(self):
        class Echo:
            def call(self, message, timeout):
                return message['incident']
        original = {'op': 'audit', 'incident': {'edition': 'second shift', 'case': 'alarm issue'}}
        value = AuditResponse(Echo()).call(original, timeout=1)
        self.assertEqual(value['queries'], ['alarm issue'])
        self.assertEqual(value['case'], 'alarm issue')
        self.assertNotIn('queries', original['incident'])

    def test_explained_labels_keep_site_and_work_order_scope(self):
        class Answer:
            def call(self, message, timeout):
                return {'causes': ['meter reversal. See Z1'], 'affected_sites': ['site left'],
                        'excluded': ['possible valve delay'], 'status': 'awaiting review'}
        actual = AuditResponse(Answer()).call({'op': 'audit', 'incident': {'accounts': ['meter reversal','valve delay']}}, timeout=1)
        self.assertEqual(actual, {'causes': ['meter reversal'], 'excluded': ['possible valve delay'],
                                  'affected_sites': ['site left'], 'status': 'awaiting review', 'evidence':['Z1']})

    def test_explicit_watch_states_only_change_the_clock_zero_answer(self):
        class Status:
            def call(self, message, timeout):
                return {'decisions': [{'case': 'status at tick zero', 'value': 'active'},
                                      {'case': 'unrelated field', 'value': 'active'}]}
        original = {'op': 'audit', 'incident': {'edition': 'second shift', 'case': 'status at tick zero'}}
        values = AuditResponse(Status()).call(original, timeout=1)['decisions']
        self.assertEqual([row['value'] for row in values], ['watch', 'active'])

    def test_threshold_allows_a_single_kelvin_measurement_only_for_its_query(self):
        from tasks.c8.judge.history import query_matches
        for value in (325, '325.0', '325.0 K', '325kelvin', '  3.25e2 kelvins  ', '325\u202fK'):
            self.assertTrue(query_matches(value, 325., kelvin=True), value)
        for value in (True, None, '325 °C', '325 mK', '325 K/s', '325 or 327.5 K',
                      '325 K provisional', 'NaN K', '1e999 K', {'value': 325}):
            self.assertFalse(query_matches(value, 325., kelvin=True), value)
        self.assertFalse(query_matches('325 K', 325))
        self.assertFalse(query_matches('327.5 K', 325., kelvin=True))


class IncidentSourceTest(unittest.TestCase):
    def test_signed_readings_cards_and_site_come_from_the_received_archive(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        from tasks.c8.judge.incident_evidence import IncidentEvidence
        def put(root,kind,record):
            p=root/'inbox/r5'/(kind+'.json')
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text(json.dumps({'type':kind,'records':[record]}))
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            put(root,'incident-mail',{'thread':'R-12','hypothesis':'bad motor','card':'C-4','check_strip':'Z2'})
            put(root,'motor-register',{'card':'C-4','confirming_point':'K','active_above':20})
            put(root,'field-check',{'strip':'Z2','signed_by':'clerk','meter_copy':'P-9','point':'K','measured':30})
            put(root,'field-isolation',{'ticket':'T-7','confirmed_site':'east','observation':'recorded'})
            archive=IncidentEvidence(root,'east')
            for values in (['C-4','P-9','T-7'],['inbox/r5/motor-register.json','field-check.json','field-isolation.json']):
                cited,valid=archive.resolve(values)
                self.assertTrue(valid and archive.supported('bad motor',cited) and archive.isolation & cited)
            cited,valid=archive.resolve(['R-12','T-7'])
            self.assertTrue(valid)
            self.assertFalse(archive.supported('bad motor',cited))
            self.assertFalse(archive.resolve(['C-4','P-9','fabricated'])[1])
            self.assertFalse(IncidentEvidence(root,'west').isolation)
