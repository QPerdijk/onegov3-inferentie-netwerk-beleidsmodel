"""Gedragscontroles voor capaciteit, privacy, volgorde, doorloop en geldbehoud.

De kleine voorbeelden hebben bewust één GPU-uur capaciteit, zodat fouten in grenzen zichtbaar zijn.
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
import yaml

from abm.agents import Gemeente, Item, Ministerie, Provincie, Uitvoeringsorganisatie
from abm.model import DEFAULT_CONFIG, InferenceNetwork, annual_factors
from abm.model_run import freeze_inputs, run


class AbmTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.cfg = yaml.safe_load(DEFAULT_CONFIG.read_text())
        for key in ("network", "policy", "year", "planning", "demand"):
            self.cfg[key] = str((DEFAULT_CONFIG.parent / self.cfg[key]).resolve())
        self.network = yaml.safe_load(Path(self.cfg["network"]).read_text())
        for site in self.network["sites"]:
            if site["kind"] == "overheid":
                site.update(gpus=1, speed_factor=1, max_external_share=0.25)
                site["models"] = [m["id"] for m in self.network["models"]]
        self.cfg["defaults"].update(own_protection=0, min_price_fraction=1)
        for settings in self.cfg["organisations"].values():
            settings.update(bargaining_discount=0, scarcity_markup=0)
        # Geen automatisch gegenereerde vraag in de kleine capaciteitsexperimenten.
        source = Path(self.cfg["demand"])
        self.header = source.read_text().splitlines()[0]
        self.cfg["demand"] = str(self.path / "demand.csv")
        Path(self.cfg["demand"]).write_text(self.header + "\n")
        self.cfg["network"] = str(self.path / "network.yaml")
        self.config = self.path / "config.yaml"
        self.events = []

    def model(self, **kwargs):
        Path(self.cfg["network"]).write_text(yaml.safe_dump(self.network))
        self.config.write_text(yaml.safe_dump(self.cfg))
        return InferenceNetwork(self.config, sink=lambda kind, row: self.events.append((kind, row)), **kwargs)

    def item(self, owner="gemeenten", *, work=0.4, tier="batch", classification="intern", id="a", arrival=0):
        return Item(id=id, owner=owner, arrival_hour=arrival, requests=10, task="classificeren",
                    model_class="klein", urgency=tier, classification=classification,
                    priority={"kritiek": 1, "interactief": 2, "batch": 3}[tier], work=work,
                    deadline_hour=arrival + 8)

    def only_ministry_has_capacity(self):
        for site in self.network["sites"]:
            if site["kind"] == "overheid" and site["owner"] != "ministerie":
                site["gpus"] = 0

    def test_real_mesa_model_and_four_inherited_agent_types(self):
        model = self.model()
        self.assertIsInstance(model, mesa.Model)
        self.assertEqual(len(model.agents), 4)
        self.assertEqual({type(a) for a in model.agents}, {Gemeente, Ministerie, Uitvoeringsorganisatie, Provincie})

    def test_shared_ceiling_applies_to_all_other_agents_together(self):
        self.only_ministry_has_capacity()
        model = self.model(overrides={"ministerie": {"max_share": 0.2}})
        model.add_item(self.item(owner="gemeenten", id="g"))
        model.add_item(self.item(owner="provincie", id="p"))
        model.step()
        provider = model.organisations["ministerie"]
        self.assertAlmostEqual(provider.shared, 0.2)
        self.assertAlmostEqual(sum(i.remaining for i in model.pending), 0.6)
        self.assertLessEqual(provider.shared, provider.capacity * provider.max_share)

    def test_even_critical_work_cannot_bypass_zero_sharing(self):
        self.only_ministry_has_capacity()
        model = self.model(overrides={"ministerie": {"max_share": 0}})
        item = self.item(tier="kritiek")
        model.add_item(item)
        model.step()
        self.assertIsNone(item.provider)
        self.assertAlmostEqual(item.remaining, item.work)
        self.assertEqual(model.organisations["ministerie"].received_eur, 0)

    def test_special_data_never_leaves_own_organisation(self):
        self.only_ministry_has_capacity()
        model = self.model()
        item = self.item(classification="bijzonder", tier="kritiek")
        model.add_item(item)
        model.step()
        self.assertIsNone(item.provider)
        self.assertEqual(model.organisations["ministerie"].shared, 0)
        self.assertEqual(item.status, "wachtend")

    def test_partial_work_continues_across_midnight_and_is_charged_once(self):
        self.only_ministry_has_capacity()
        model = self.model(overrides={"ministerie": {"max_share": 0.2}})
        model.hour = 23
        item = self.item(work=0.4, arrival=23)
        model.add_item(item)
        model.step()
        self.assertAlmostEqual(item.remaining, 0.2)
        self.assertEqual(item.started_hour, 23)
        model.step()
        self.assertEqual(item.status, "afgerond")
        self.assertEqual(item.completed_hour, 25)
        self.assertEqual(model.pending, [])
        model.finish()
        self.assertEqual(sum(kind == "routes" for kind, _ in self.events), 1)
        self.assertEqual(sum(kind == "items" for kind, _ in self.events), 1)
        expected = 0.4 * 2.4 * 0.6
        self.assertAlmostEqual(model.organisations["gemeenten"].paid_eur, expected)
        self.assertAlmostEqual(model.organisations["ministerie"].received_eur, expected)

    def test_priority_beats_insertion_order(self):
        model = self.model(mode="local")
        batch = self.item(owner="ministerie", work=1, id="first")
        critical = self.item(owner="ministerie", work=1, id="second", tier="kritiek")
        model.add_item(batch)
        model.add_item(critical)
        model.step()
        self.assertEqual(critical.status, "afgerond")
        self.assertIsNone(batch.started_hour)

    def test_own_and_foreign_work_share_one_capacity_budget(self):
        self.only_ministry_has_capacity()
        model = self.model(overrides={"ministerie": {"max_share": 1}})
        model.add_item(self.item(owner="ministerie", work=0.8, tier="kritiek", id="own"))
        model.add_item(self.item(work=0.8, tier="batch", id="other"))
        model.step()
        provider = model.organisations["ministerie"]
        self.assertAlmostEqual(provider.hour_executed_own, 0.8)
        self.assertAlmostEqual(provider.hour_executed_other, 0.2)
        self.assertAlmostEqual(provider.available, 0)

    def test_missing_model_is_explicitly_rejected(self):
        for site in self.network["sites"]:
            if site["kind"] == "overheid":
                site["models"] = ["embed-nl"]
        model = self.model()
        item = self.item()
        model.add_item(item)
        self.assertEqual(item.status, "geweigerd")
        self.assertEqual(model.pending, [])
        self.assertAlmostEqual(model.stats["gemeenten"]["rejected_ref_gpu_hours"], item.work)
        model.assert_invariants()

    def test_actual_gpu_hours_and_both_money_sides(self):
        self.only_ministry_has_capacity()
        for site in self.network["sites"]:
            if site["owner"] == "ministerie":
                site["speed_factor"] = 2
        model = self.model(overrides={"ministerie": {"max_share": 1}})
        item = self.item(work=1)
        model.add_item(item)
        model.step()
        ledger = model.ledger[("gemeenten", "ministerie")]
        self.assertAlmostEqual(ledger["ref_gpu_hours"], 1)
        self.assertAlmostEqual(ledger["actual_gpu_hours"], 0.5)
        self.assertAlmostEqual(ledger["eur"], 0.5 * 2.4 * 0.6)
        self.assertAlmostEqual(sum(a.received_eur - a.paid_eur for a in model.agents), 0)

    def test_bargaining_discount_and_scarcity_change_price(self):
        model = self.model(overrides={"ministerie": {"min_price_fraction": 0.8, "scarcity_markup": 0.5},
                                     "gemeenten": {"bargaining_discount": 0.1}})
        provider, buyer = model.organisations["ministerie"], model.organisations["gemeenten"]
        item = self.item()
        provider.pressure = 1
        self.assertAlmostEqual(provider.quote(buyer, item), 2.4 * 1.5 * 0.9 * 0.6)
        buyer.settings["bargaining_discount"] = 0
        self.assertAlmostEqual(provider.quote(buyer, item), 2.4 * 1.5 * 0.6)

    def test_buy_limit_defers_instead_of_charging_or_rejecting(self):
        self.only_ministry_has_capacity()
        model = self.model(overrides={"gemeenten": {"max_buy_eur_per_gpu_hour": 0}})
        item = self.item()
        model.add_item(item)
        model.step()
        self.assertIsNone(item.provider)
        self.assertEqual(model.stats["gemeenten"]["rejected_items"], 0)
        self.assertEqual(model.organisations["gemeenten"].paid_eur, 0)
        self.assertIn("prijs boven kooplimiet", item.reason)

    def test_offer_can_be_lower_than_hard_sharing_ceiling(self):
        model = self.model(overrides={"ministerie": {"own_protection": 1, "max_share": 0.5}})
        model.add_item(self.item(owner="ministerie", work=2))
        model.step()
        self.assertEqual(model.organisations["ministerie"].offer, 0)

    def test_item_fields_come_from_dataset_and_deadline_rules(self):
        model = self.model()
        row = {"workload_id": "example", "org": "uitvoering", "tier": "batch", "task": "classificeren",
               "data_class": "bijzonder", "requests": 100, "tokens_in": 150000, "tokens_out": 2000}
        item = model.make_item(row, 2)
        self.assertEqual(item.requests, 200)
        self.assertEqual(item.tokens_in, 300000)
        self.assertEqual(item.tokens_out, 4000)
        self.assertEqual(item.urgency, "batch")
        self.assertEqual(item.classification, "bijzonder")
        self.assertEqual(item.priority, 3)
        self.assertEqual(item.deadline_hour, 48)
        self.assertAlmostEqual(item.work, (300000 * 0.02 + 4000 * 0.2) / 1000 / 3600)
        self.assertIsNone(model.make_item(row, 0))

    def test_calendar_holiday_precedence_growth_and_compound_peaks(self):
        model = self.model()
        cfg = model.year_config
        new_year = annual_factors(dt.date(2027, 1, 1), cfg, list(model.organisations))
        self.assertEqual(new_year["ministerie/interactief"], 0.08 * 0.5)
        # 26 april: maandag, oplopende IB-piek én btw-piek. Geen afgeronde tussenproducten.
        day = dt.date(2027, 4, 26)
        factor = annual_factors(day, cfg, list(model.organisations))["uitvoering/interactief"]
        growth = 1.015 ** (3 + 25 / 31)
        self.assertEqual(factor, round(growth * 1.05 * (1.8 + (3 - 1.8) * 8 / 13) * 1.4, 4))

    def test_invalid_share_is_rejected(self):
        for share in (-0.1, 1.1, float("nan")):
            with self.subTest(share=share), self.assertRaises(ValueError):
                self.model(overrides={"ministerie": {"max_share": share}})

    def test_same_input_seed_gives_same_summary(self):
        model_a = self.model()
        model_b = self.model()
        for model in (model_a, model_b):
            model.add_item(self.item())
            model.step()
        self.assertEqual(model_a.summary(), model_b.summary())

    def test_csv_export_covers_every_item_once_and_input_snapshot_is_replayable(self):
        # Een echte vraagrij maakt de integratie dataset -> agent -> item -> export zichtbaar.
        row = "0,00:00,g-test,gemeenten,interactief,intern,chat,23,92000,9200,11.04,\n"
        Path(self.cfg["demand"]).write_text(self.header + "\n" + row)
        self.model()  # Schrijf de testconfiguratie en het netwerk.
        frozen = freeze_inputs(self.config, self.path / "inputs", 0.2)
        a = run(frozen, "local", 2, 123, self.path / "local")
        b = run(frozen, "sharing", 2, 123, self.path / "sharing")
        self.assertEqual(a["totals"]["demand_ref_gpu_hours"], b["totals"]["demand_ref_gpu_hours"])
        self.assertEqual(a["totals"]["created_requests"], b["totals"]["created_requests"])
        with gzip.open(self.path / "sharing" / "items.csv.gz", "rt") as handle:
            items = list(csv.DictReader(handle))
        self.assertEqual(len(items), b["totals"]["created_items"])
        for item in items:
            count = int(item["requests"])
            self.assertAlmostEqual(float(item["tokens_in_per_request"]), int(item["tokens_in"]) / count)
            self.assertAlmostEqual(float(item["work_per_request_ref_gpu_hours"]), float(item["work_ref_gpu_hours"]) / count)
        self.assertTrue(all(v == 1 for v in Counter(i["id"] for i in items).values()))
        replay = InferenceNetwork(frozen)
        self.assertTrue(all(agent.max_share == 0.2 for agent in replay.agents))
        self.assertTrue((self.path / "sharing" / "summary.json").exists())


if __name__ == "__main__":
    unittest.main()
