"""Gedragscontroles: GPU-seconden/uurstappen, behoud, kostendeling en externe datagrenzen.

De kleine experimenten hebben één GPU: een uur bevat daardoor precies 3600 GPU-seconden.
Uitvoeren vanaf de repo-root: bash scripts/abm.sh check
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import mesa
import shutil
import subprocess
import sys

from abm.agents import (CommercieleAanbieder, Gemeente, Item, Ministerie, Onderzoeksinstantie,
                        OverheidsAgent, Provincie, Uitvoeringsorganisatie)
from abm.model import DEFAULT_DATA_DIR, InferenceNetwork
from abm.model_run import freeze_inputs, run


class AbmTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.provider_path = self.path / 'aanbieders.csv'
        self.demand_path = self.path / 'vraag.csv'
        with (DEFAULT_DATA_DIR/'aanbieders.csv').open(newline='') as handle:
            reader = csv.DictReader(handle)
            self.provider_fields, self.provider_rows = reader.fieldnames, list(reader)
        with (DEFAULT_DATA_DIR/'vraag.csv').open(newline='') as handle:
            reader = csv.DictReader(handle)
            self.demand_fields = reader.fieldnames
            self.demand_rows = [r for r in reader if r['record_type'] == 'day_factor']
        for row in self.provider_rows:
            row['gpus'] = 1 if row['kind'] == 'overheid' else 0
            row['speed_factor'] = 1
            row['max_share'] = 0.25 if row['kind'] == 'overheid' else 1
            row['own_protection'] = 0
            # Alleen testhulpen; deze velden worden niet naar de CSV geschreven.
            row['owner'] = row['provider_id'] if row['kind'] == 'overheid' else None
            row['id'] = row['provider_id']
        self.network = {'sites': self.provider_rows}
        self.events = []

    def model(self, **kwargs):
        with self.provider_path.open('w', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=self.provider_fields, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(self.provider_rows)
        with self.demand_path.open('w', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=self.demand_fields)
            writer.writeheader()
            writer.writerows(self.demand_rows)
        return InferenceNetwork(self.path, sink=lambda kind, row: self.events.append((kind, row)), **kwargs)

    def item(self, owner='gemeenten', *, work=1440, tier='batch', classification='intern', id='a', arrival=0):
        return Item(id=id, owner=owner, arrival_s=arrival, arrival_window_end_s=arrival+3600,
                    requests=10, task='classificeren', model_class='klein', urgency=tier,
                    classification=classification, priority={'kritiek': 1, 'interactief': 2, 'batch': 3}[tier],
                    work=work, deadline_s=arrival+3600+28800)

    def only_provider_has_capacity(self, provider='ministerie'):
        for row in self.provider_rows:
            row['gpus'] = 1 if row['provider_id'] == provider else 0

    def workload(self, id='work', hour=0):
        return {'record_type':'workload', 'id':id, 'organisation':'gemeenten', 'urgency':'interactief',
                'data_class':'intern', 'task':'chat', 'model_class':'middel', 'priority':2, 'hour':hour,
                'requests':23, 'tokens_in':92000, 'tokens_out':9200, 'max_delay_s':60,
                'source':'test', 'fact':'', 'assumption':'Synthetische testbundel.'}

    def test_six_real_mesa_agent_types_and_four_consumers(self):
        model = self.model()
        self.assertIsInstance(model, mesa.Model)
        self.assertEqual(len(model.agents), 6)
        self.assertEqual(len(model.organisations), 4)
        self.assertEqual({type(a) for a in model.agents},
                         {Gemeente, Ministerie, Uitvoeringsorganisatie, Provincie,
                          Onderzoeksinstantie, CommercieleAanbieder})
        self.assertTrue(all(isinstance(a, OverheidsAgent) for a in model.organisations.values()))

    def test_hour_budget_and_year_step_count(self):
        model = self.model()
        model.step()
        self.assertEqual(model.slot_seconds, 3600)
        self.assertEqual(model.year_steps, 8760)
        self.assertEqual(model.elapsed_s, 3600)
        self.assertEqual(model.organisations['ministerie'].capacity, 3600)
        self.assertEqual(len(model.providers), 6)  # Geen extra locaties per modelregel.

    def test_no_future_hour_arrivals_are_pulled_forward(self):
        self.demand_rows += [self.workload('first',0), self.workload('second',1)]
        model = self.model()
        model.step()
        self.assertEqual(model.stats['gemeenten']['created_items'],1)
        model.step()
        self.assertEqual(model.stats['gemeenten']['created_items'],2)

    def test_shared_ceiling_applies_to_all_other_agents_together(self):
        self.only_provider_has_capacity()
        model = self.model(overrides={'ministerie': {'max_share': 0.2}})
        model.add_item(self.item(owner='gemeenten', id='g'))
        model.add_item(self.item(owner='provincie', id='p'))
        model.step()
        provider = model.organisations['ministerie']
        self.assertAlmostEqual(provider.shared, 720)
        self.assertAlmostEqual(sum(i.remaining for i in model.pending), 2160)
        self.assertLessEqual(provider.shared, provider.capacity * provider.max_share)

    def test_even_critical_work_cannot_bypass_zero_sharing(self):
        self.only_provider_has_capacity()
        model = self.model(overrides={'ministerie': {'max_share': 0}})
        item = self.item(tier='kritiek')
        model.add_item(item)
        model.step()
        self.assertIsNone(item.provider)
        self.assertEqual(item.remaining, item.work)
        self.assertEqual(model.organisations['ministerie'].received_eur, 0)

    def test_special_data_never_leaves_own_organisation(self):
        self.only_provider_has_capacity('eu-cloud')
        model = self.model()
        item = self.item(classification='bijzonder', tier='kritiek')
        model.add_item(item)
        model.step()
        self.assertIsNone(item.provider)
        self.assertEqual(model.providers['eu-cloud'].shared, 0)
        self.assertEqual(item.status, 'wachtend')

    def test_partial_work_continues_across_midnight_and_is_charged_once(self):
        self.only_provider_has_capacity()
        model = self.model(overrides={'ministerie':{'max_share':0.2}})
        model.elapsed_s = 23*3600
        item = self.item(work=1440,arrival=23*3600)
        model.add_item(item)
        model.step()
        self.assertAlmostEqual(item.remaining,720)
        self.assertEqual(item.started_s,23*3600)
        model.step()
        self.assertEqual(item.status,'afgerond')
        self.assertAlmostEqual(item.completed_s,86400+720)
        model.finish()
        self.assertEqual(sum(kind=='routes' for kind,_ in self.events),1)
        self.assertEqual(sum(kind=='items' for kind,_ in self.events),1)
        expected = 1440/3600*1.15
        self.assertAlmostEqual(model.organisations['gemeenten'].paid_eur,expected)
        self.assertAlmostEqual(model.organisations['ministerie'].received_eur,expected)

    def test_priority_beats_insertion_order(self):
        model = self.model(mode='local')
        batch = self.item(owner='ministerie', work=3600, id='first')
        critical = self.item(owner='ministerie', work=3600, id='second', tier='kritiek')
        model.add_item(batch)
        model.add_item(critical)
        model.step()
        self.assertEqual(critical.status, 'afgerond')
        self.assertIsNone(batch.started_s)

    def test_own_and_foreign_work_share_one_capacity_budget(self):
        self.only_provider_has_capacity()
        model = self.model(overrides={'ministerie': {'max_share': 1}})
        model.add_item(self.item(owner='ministerie', work=2880, tier='kritiek', id='own'))
        model.add_item(self.item(work=2880, tier='batch', id='other'))
        model.step()
        provider = model.organisations['ministerie']
        self.assertAlmostEqual(provider.step_executed_own, 2880)
        self.assertAlmostEqual(provider.step_executed_other, 720)
        self.assertAlmostEqual(provider.available, 0)

    def test_missing_model_is_explicitly_rejected(self):
        self.provider_rows[:] = [r for r in self.provider_rows if r['model_class'] != 'klein']
        model = self.model()
        item = self.item()
        model.add_item(item)
        self.assertEqual(item.status,'geweigerd')
        self.assertEqual(model.pending,[])
        self.assertEqual(model.stats['gemeenten']['rejected_ref_gpu_seconds'],item.work)
        model.assert_invariants()

    def test_actual_gpu_seconds_and_both_money_sides(self):
        self.only_provider_has_capacity()
        for site in self.network['sites']:
            if site['owner'] == 'ministerie':
                site['speed_factor'] = 2
        model = self.model(overrides={'ministerie': {'max_share': 1}})
        item = self.item(work=900)
        model.add_item(item)
        model.step()
        ledger = model.ledger[('gemeenten', 'ministerie')]
        self.assertEqual(ledger['ref_gpu_seconds'], 900)
        self.assertEqual(ledger['actual_gpu_seconds'], 450)
        self.assertAlmostEqual(ledger['eur'], 450/3600 * 1.15)
        self.assertAlmostEqual(sum(a.received_eur-a.paid_eur for a in model.agents), 0)

    def test_urgency_and_starter_tariffs_do_not_increase_public_cost_recovery(self):
        self.only_provider_has_capacity()
        for site in self.network['sites']:
            if site['kind'] == 'overheid':
                site['external_tariff_eur_per_gpu_hour'] = 9999
        model = self.model(overrides={'ministerie': {'max_share': 1}})
        for tier in ('kritiek', 'interactief', 'batch'):
            model.add_item(self.item(work=100, tier=tier, id=tier))
        model.step()
        self.assertAlmostEqual(model.organisations['ministerie'].received_eur, 300/3600*1.15)
        self.assertAlmostEqual(model.organisations['ministerie'].rate_eur_per_gpu_hour, 1.15)

    def test_public_provider_cannot_recover_more_than_its_costs(self):
        self.only_provider_has_capacity()
        model = self.model(overrides={'ministerie': {'max_share': 1}})
        model.add_item(self.item(work=7200))
        model.step()
        model.step()
        provider = model.organisations['ministerie']
        self.assertAlmostEqual(provider.received_eur, provider.fixed_cost_eur+provider.operating_cost_eur)
        self.assertAlmostEqual(model.summary()['totals']['public_cost_eur'],
                               sum(v['total_cost_after_settlement_eur'] for k, v in model.summary()['organisations'].items()
                                   if k in model.organisations))

    def test_old_market_parameters_are_rejected(self):
        for field in ('scarcity_markup', 'bargaining_discount', 'min_price_fraction', 'max_buy_eur_per_gpu_hour'):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'marktparameters'):
                self.model(overrides={'ministerie': {field: 0.5}})

    def test_offer_can_be_lower_than_hard_sharing_ceiling(self):
        model = self.model(overrides={'ministerie': {'own_protection': 1, 'max_share': 0.5}})
        model.add_item(self.item(owner='ministerie', work=7200))
        model.step()
        self.assertEqual(model.organisations['ministerie'].offer, 0)

    def test_research_night_window_and_batch_only_acceptance(self):
        self.only_provider_has_capacity('onderzoek-ai')
        model = self.model()
        research = model.providers['onderzoek-ai']
        self.assertTrue(research.accepts(self.item())[0])
        self.assertFalse(research.accepts(self.item(tier='interactief'))[0])
        self.assertFalse(research.accepts(self.item(classification='vertrouwelijk'))[0])
        research.publish_offer(0)
        self.assertEqual(research.capacity, 3600)
        model.elapsed_s = 8*3600
        research.publish_offer(0)
        self.assertEqual(research.capacity, 0)
        model.elapsed_s = 20*3600
        research.publish_offer(0)
        self.assertEqual(research.capacity, 3600)

    def test_research_costs_are_separate_from_federation_and_commercial(self):
        self.only_provider_has_capacity('onderzoek-ai')
        model = self.model()
        model.add_item(self.item(work=900))
        model.step()
        totals = model.summary()['totals']
        self.assertAlmostEqual(totals['research_eur'], 0.25*1.15)
        self.assertEqual(totals['federation_eur'], 0)
        self.assertEqual(totals['commercial_eur'], 0)
        self.assertAlmostEqual(totals['public_cost_eur'], totals['research_eur'])

    def test_commercial_bill_has_no_network_markup_or_invented_internal_cost(self):
        self.only_provider_has_capacity('eu-cloud')
        model = self.model()
        model.add_item(self.item(work=900))
        model.step()
        s = model.summary()
        self.assertAlmostEqual(s['totals']['commercial_eur'], 0.25*4.50)
        self.assertAlmostEqual(s['totals']['external_eur'], 0.25*4.50)
        self.assertEqual(s['totals']['federation_eur'], 0)
        self.assertAlmostEqual(s['totals']['public_cost_eur'], 0.25*4.50)
        self.assertIsNone(s['organisations']['eu-cloud']['operating_cost_eur'])
        self.assertEqual(s['organisations']['eu-cloud']['settlement_basis'], 'external_tariff')

    def test_commercial_provider_must_have_required_data_guarantees(self):
        model = self.model()
        provider = model.providers['eu-cloud']
        self.assertTrue(provider.accepts(self.item())[0])
        self.assertFalse(provider.accepts(self.item(classification='vertrouwelijk'))[0])
        provider.site['properties'] = ['eu_jurisdiction', 'zdr']
        self.assertFalse(provider.accepts(self.item())[0])  # intern vereist ook no_training.

    def test_federation_mode_excludes_both_external_provider_types(self):
        self.only_provider_has_capacity('eu-cloud')
        model = self.model(mode='federation')
        item = self.item()
        model.add_item(item)
        model.step()
        self.assertIsNone(item.provider)
        self.assertTrue(all(a.kind == 'overheid' for a in model.router.candidates(item)[0]))

    def test_completion_time_can_be_inside_an_hour(self):
        model = self.model(mode='local')
        item = self.item(owner='ministerie', work=120)
        model.add_item(item)
        model.step()
        self.assertEqual(model.elapsed_s, 3600)
        self.assertAlmostEqual(item.completed_s, 120)
        self.assertAlmostEqual(item.started_s, 0)

    def test_item_fields_come_from_dataset_and_deadline_rules(self):
        model = self.model()
        row = {'id':'example','organisation':'uitvoering','urgency':'batch','task':'classificeren',
               'model_class':'klein','priority':3,'data_class':'bijzonder','requests':100,
               'tokens_in':150000,'tokens_out':2000,'max_delay_s':48*3600}
        item = model.make_item(row,2)
        self.assertEqual(item.requests,200)
        self.assertEqual(item.tokens_in,300000)
        self.assertEqual(item.tokens_out,4000)
        self.assertEqual(item.priority,3)
        self.assertEqual(item.deadline_s,3600+48*3600)
        self.assertAlmostEqual(item.work,(300000*0.02+4000*0.2)/1000)
        self.assertIsNone(model.make_item(row,0))

    def test_calendar_factors_keep_the_earlier_assumptions(self):
        model = self.model()
        self.assertEqual(model.day_factors['2027-01-01']['ministerie/interactief'],0.08*0.5)
        factor = model.day_factors['2027-04-26']['uitvoering/interactief']
        self.assertEqual(factor,round(1.015**(3+25/31)*1.05*(1.8+(3-1.8)*8/13)*1.4,4))

    def test_invalid_share_is_rejected(self):
        for share in (-0.1, 1.1, float('nan')):
            with self.subTest(share=share), self.assertRaises(ValueError):
                self.model(overrides={'ministerie': {'max_share': share}})

    def test_same_input_seed_gives_same_summary(self):
        a, b = self.model(), self.model()
        for model in (a, b):
            model.add_item(self.item())
            model.step()
        self.assertEqual(a.summary(), b.summary())

    def test_csv_export_covers_every_item_once_and_snapshot_is_replayable(self):
        self.demand_rows += [self.workload()]
        self.model()
        frozen = freeze_inputs(self.path,self.path/'inputs',0.2)
        a = run(frozen,'local',2,123,self.path/'local')
        b = run(frozen,'sharing',2,123,self.path/'sharing')
        self.assertEqual(a['totals']['demand_ref_gpu_seconds'],b['totals']['demand_ref_gpu_seconds'])
        self.assertEqual(a['totals']['created_requests'],b['totals']['created_requests'])
        with gzip.open(self.path/'sharing'/'items.csv.gz','rt') as handle:
            items = list(csv.DictReader(handle))
        self.assertEqual(len(items),b['totals']['created_items'])
        for item in items:
            count = int(item['requests'])
            self.assertAlmostEqual(float(item['tokens_in_per_request']),int(item['tokens_in'])/count)
            self.assertAlmostEqual(float(item['work_per_request_ref_gpu_seconds']),float(item['work_ref_gpu_seconds'])/count)
        self.assertTrue(all(v==1 for v in Counter(i['id'] for i in items).values()))
        replay = InferenceNetwork(frozen)
        self.assertTrue(all(a.max_share==0.2 for a in replay.organisations.values()))
        self.assertEqual(b['schema_version'],3)
        with (self.path/'sharing'/'organisations-hourly.csv').open() as handle:
            hourly = list(csv.DictReader(handle))
        self.assertEqual({int(r['hour']) for r in hourly},{0,1})
        self.assertEqual(len(hourly),12)

    def test_copied_six_file_folder_runs_without_repository_inputs(self):
        standalone = self.path/'standalone'
        standalone.mkdir()
        for name in ('agents.py','model.py','model_run.py','README.md','aanbieders.csv','vraag.csv'):
            shutil.copyfile(DEFAULT_DATA_DIR/name,standalone/name)
        output = self.path/'standalone-output'
        completed = subprocess.run([sys.executable,str(standalone/'model_run.py'),'--mode','sharing',
                                    '--hours','1','--out',str(output)],cwd=standalone,
                                   capture_output=True,text=True,timeout=30)
        self.assertEqual(completed.returncode,0,completed.stderr)
        self.assertTrue((output/'sharing'/'summary.json').exists())

    def test_missing_day_factor_is_not_silently_replaced(self):
        self.demand_rows.pop()
        with self.assertRaisesRegex(ValueError,'dagfactoren'):
            self.model()

    def test_conflicting_capacity_between_model_rows_is_rejected(self):
        self.provider_rows[0]['gpus'] = 999
        with self.assertRaisesRegex(ValueError,'tegenstrijdige'):
            self.model()

    def test_missing_provenance_is_rejected(self):
        self.provider_rows[0]['source'] = ''
        with self.assertRaisesRegex(ValueError,'bron'):
            self.model()

    def test_duplicate_csv_headers_are_rejected(self):
        self.provider_fields.append('gpus')
        with self.assertRaisesRegex(ValueError, 'dubbele kolomnamen'):
            self.model()


if __name__ == '__main__':
    unittest.main()
