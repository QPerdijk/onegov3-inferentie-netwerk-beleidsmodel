"""Mesa-jaarmodel: expliciete routering, lokale aanbiedingsregels en dubbelzijdige verrekening.

Geen afhankelijkheid van engine/ of backend/. De kalenderberekening volgt de eigen eerdere
implementatie in backend/app/year.py, inclusief afronding van de factoren op vier decimalen.
Alle organisaties en gedragsparameters zijn gesimuleerd.
"""

from __future__ import annotations

import csv
import datetime as dt
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable

import mesa
import yaml
from mesa.datacollection import DataCollector

from .agents import AGENT_TYPES, EPS, Item, OverheidsAgent

DEFAULT_CONFIG = Path(__file__).with_name("config.yaml")


def easter(year: int) -> dt.date:
    """Zelfde Meeus/Jones/Butcher-kalender als het eerdere jaarmodel."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    return dt.date(year, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)


def annual_factors(day: dt.date, cfg: dict, orgs: list[str]) -> dict[str, float]:
    """Hergebruikt exact de kalenderregels en afronding van het bestaande jaarmodel."""
    e = easter(day.year)
    king = dt.date(day.year, 4, 27)
    if king.weekday() == 6:
        king -= dt.timedelta(days=1)
    holidays = {dt.date(day.year, 1, 1): "nieuwjaarsdag", e + dt.timedelta(days=1): "tweede-paasdag",
                king: "koningsdag", e + dt.timedelta(days=39): "hemelvaartsdag",
                e + dt.timedelta(days=50): "tweede-pinksterdag",
                dt.date(day.year, 12, 25): "eerste-kerstdag", dt.date(day.year, 12, 26): "tweede-kerstdag"}
    if holidays.get(day) in cfg["holidays"]:
        kind = "feestdag"
    elif day.weekday() >= 5:
        kind = "weekend"
    else:
        kind = {0: "maandag", 4: "vrijdag"}.get(day.weekday(), "werkdag")
    growth = (1 + cfg["growth"]["per_month"]) ** ((day.month - 1) + (day.day - 1) / 31)
    factors = {f"{o}/{t}": growth * cfg["day_types"].get(kind, {}).get(t, 1.0)
               for o in orgs for t in ("kritiek", "interactief", "batch")}
    for event in cfg["seasons"] + cfg["peaks"]:
        start = dt.date.fromisoformat(f"{day.year}-{event['from']}")
        end = dt.date.fromisoformat(f"{day.year}-{event['to']}")
        if not start <= day <= end:
            continue
        for org in [event["org"]] if event.get("org") else orgs:
            for tier, value in event["tiers"].items():
                if isinstance(value, dict):
                    span = (end - start).days
                    fraction = (day - start).days / span if span else 1.0
                    value = value["factor_from"] + (value["factor_to"] - value["factor_from"]) * fraction
                factors[f"{org}/{tier}"] *= float(value)
    return {key: round(value, 4) for key, value in factors.items()}


class Router:
    """Centrale bemiddelaar tussen gesimuleerde lokale gateways, geen zelfstandige agent."""

    def __init__(self, model: InferenceNetwork):
        self.model = model
        self._eligible: dict[tuple, tuple[list[OverheidsAgent], list[str]]] = {}

    def candidates(self, item: Item) -> tuple[list[OverheidsAgent], list[str]]:
        """Cache alleen structurele toestemmingen, nooit capaciteit of prijzen die veranderen."""
        key = (item.owner, item.model_class, item.urgency, item.classification)
        if key not in self._eligible:
            eligible, excluded = [], []
            for provider in self.model.organisations.values():
                if self.model.mode == "local" and provider.org_id != item.owner:
                    continue
                accepted, reason = provider.accepts(item)
                if accepted:
                    eligible.append(provider)
                else:
                    excluded.append(provider.org_id + ": " + reason)
            self._eligible[key] = eligible, excluded
        return self._eligible[key]

    def choose(self, item: Item) -> tuple[OverheidsAgent | None, float, str]:
        """Eigen capaciteit eerst. Anders de goedkoopste toegestane, betaalbare partner."""
        candidates, excluded = self.candidates(item)
        if not candidates:
            return None, 0.0, "geen toegestane uitvoerder; " + "; ".join(excluded)
        buyer = self.model.organisations[item.owner]
        reasons = list(excluded)
        offers = []
        for provider in candidates:
            if item.provider and provider.org_id != item.provider:
                continue  # Werk blijft na eerste uitvoering bij dezelfde organisatie.
            if provider.available <= EPS:
                reasons.append(provider.org_id + ": geen vrije capaciteit")
                continue
            if provider.org_id == item.owner:
                return provider, 0.0, "lokaal: passend model en vrije eigen capaciteit"
            if min(provider.offer - provider.shared, provider.available) <= EPS:
                reasons.append(provider.org_id + ": aanbod of deelplafond bereikt")
                continue
            price = provider.quote(buyer, item)
            limit = buyer.settings["max_buy_eur_per_gpu_hour"] * self.model.tiers[item.urgency]["price_multiplier"]
            if price > limit + EPS:
                reasons.append(provider.org_id + ": prijs boven kooplimiet")
                continue
            offers.append((price / provider.speed, provider.org_id, provider, price))
        if not offers:
            return None, 0.0, "; ".join(reasons) or "wachten op vaste uitvoerder"
        _, _, provider, price = min(offers)
        return provider, price, "federatie: laagste toegestane prijs per referentie-GPU-uur; " + "; ".join(reasons)


class InferenceNetwork(mesa.Model):
    """Uurstappen; prioriteit eerst, daarbinnen oudste aankomst en reproduceerbaar lotnummer."""

    def __init__(self, config: Path = DEFAULT_CONFIG, *, mode: str = "sharing",
                 seed: int | None = None, overrides: dict | None = None,
                 sink: Callable[[str, dict], None] | None = None):
        config = Path(config).resolve()
        self.config = yaml.safe_load(config.read_text())
        if mode not in {"local", "sharing"}:
            raise ValueError("mode moet local of sharing zijn")
        # Mesa initialiseert hiermee zowel zijn eigen RNG als de Python-loting reproduceerbaar.
        super().__init__(rng=self.config["seed"] if seed is None else seed)
        self.mode, self.hour = mode, 0
        self.sink = sink or (lambda kind, row: None)
        self._finished = False
        self.sources = {}
        for name in ("network", "policy", "year", "planning", "demand"):
            self.sources[name] = (config.parent / self.config[name]).resolve()
        self.network = yaml.safe_load(self.sources["network"].read_text())
        policy = yaml.safe_load(self.sources["policy"].read_text())
        self.year_config = yaml.safe_load(self.sources["year"].read_text())
        self.planning = yaml.safe_load(self.sources["planning"].read_text()).get("planning", {})
        self.models = {m["id"]: m for m in self.network["models"]}
        self.tiers = {t["id"]: t for t in policy["tiers"]}
        self.data_classes = {c["id"]: c for c in policy["data_classes"]}
        self.task_rules = policy["task_models"]
        self.start = dt.datetime(self.year_config["year"], 1, 1)
        self.year_hours = int((dt.datetime(self.start.year + 1, 1, 1) - self.start).total_seconds() // 3600)
        self.organisations: dict[str, OverheidsAgent] = {}
        organisation_configs = self.config.get("organisations", {})
        for org in self.network["organisations"]:
            sites = [s for s in self.network["sites"] if s["kind"] == "overheid" and s["owner"] == org["id"]]
            if len(sites) != 1:
                raise ValueError("Eerste versie verwacht één overheidslocatie per organisatie")
            settings = {**self.config["defaults"], **organisation_configs.get(org["id"], {}),
                        **(overrides or {}).get(org["id"], {})}
            agent = AGENT_TYPES[org["role"]](self, org, sites[0], settings)
            for key in ("own_protection", "min_price_fraction", "bargaining_discount"):
                value = agent.settings[key]
                if not math.isfinite(value) or not 0 <= value <= 1:
                    raise ValueError(f"{org['id']}: {key} moet tussen 0 en 1 liggen")
            if not math.isfinite(agent.max_share) or not 0 <= agent.max_share <= 1:
                raise ValueError(f"{org['id']}: max_share moet tussen 0 en 1 liggen")
            for key in ("scarcity_markup", "fixed_eur_per_gpu_hour", "operating_eur_per_gpu_hour", "max_buy_eur_per_gpu_hour"):
                if not math.isfinite(agent.settings[key]) or agent.settings[key] < 0:
                    raise ValueError(f"{org['id']}: ongeldige {key}")
            if not math.isfinite(agent.speed) or agent.speed <= 0 or not math.isfinite(sites[0]["gpus"]) or sites[0]["gpus"] < 0:
                raise ValueError("GPU-aantal moet niet-negatief en speed_factor positief zijn")
            tariff = sites[0]["tariff_eur_per_gpu_hour"]
            if not math.isfinite(tariff) or tariff < 0:
                raise ValueError("Tarief moet eindig en niet-negatief zijn")
            for window in sites[0].get("availability", []):
                if not 0 <= window["start"] < window["end"] <= 24 or not 0 <= window["share"] <= 1:
                    raise ValueError("Ongeldig beschikbaarheidsvenster")
            self.organisations[org["id"]] = agent
        unknown = set(organisation_configs) | set(overrides or {})
        if unknown - self.organisations.keys():
            raise ValueError("Onbekende organisatie in ABM-configuratie")
        self.rows: dict[int, list[dict]] = defaultdict(list)
        with self.sources["demand"].open(newline="") as handle:
            reader = csv.DictReader(handle)
            seen = set()
            for raw in reader:
                row = dict(raw)
                for key in ("slot", "requests", "tokens_in", "tokens_out"):
                    row[key] = int(row[key])
                if row["workload_id"] in seen:
                    raise ValueError("Dubbel workload_id in vraagdata")
                seen.add(row["workload_id"])
                if row["org"] not in self.organisations or row["tier"] not in self.tiers or row["data_class"] not in self.data_classes:
                    raise ValueError("Onbekende organisatie, urgentie of dataclass in vraagdata")
                if not 0 <= row["slot"] < 96 or row["requests"] <= 0 or min(row["tokens_in"], row["tokens_out"]) < 0:
                    raise ValueError("Ongeldige tijd, verzoeken of tokens in vraagdata")
                self.rows[row["slot"] // 4].append(row)
        self.pending: list[Item] = []
        self.router = Router(self)
        self.stats = defaultdict(Counter)
        self.groups = defaultdict(Counter)
        self.flows = defaultdict(Counter)
        self.ledger = defaultdict(Counter)
        self.datacollector = DataCollector(
            model_reporters={"hour": "hour", "open_items": lambda m: len(m.pending),
                             "open_ref_gpu_hours": lambda m: sum(i.remaining for i in m.pending)},
            agent_reporters={"organisation": "org_id", "capacity_ref_gpu_hours": "capacity",
                             "offered_ref_gpu_hours": "offer", "shared_ref_gpu_hours": "shared",
                             "own_ref_gpu_hours": "hour_executed_own", "other_ref_gpu_hours": "hour_executed_other",
                             "queue_items_before": "queue_items", "queue_work_before": "queue_work",
                             "paid_eur_cumulative": "paid_eur", "received_eur_cumulative": "received_eur"})

    def make_item(self, row: dict, factor: float) -> Item | None:
        """Schaal de bundel, kies een model en geef het item zijn eigen urgentie en deadline."""
        if not math.isfinite(factor) or factor < 0:
            raise ValueError("Vraagfactor moet eindig en niet-negatief zijn")
        # Zelfde afronding als apply_overlays() in het eerdere jaarmodel.
        requests = max(1, round(row["requests"] * factor))
        tokens_in, tokens_out = round(row["tokens_in"] * factor), round(row["tokens_out"] * factor)
        model_class = None
        for rule in self.task_rules:
            if rule["task"] == row["task"] and tokens_in / requests <= rule.get("max_tokens_in_per_request", math.inf):
                model_class = rule["model_class"]
                break
        if model_class is None:
            raise ValueError(f"Geen modelregel voor taak {row['task']}")
        spec = next(m for m in self.models.values() if m["model_class"] == model_class)
        work = (tokens_in * spec["gpu_s_per_1k_in"] + tokens_out * spec["gpu_s_per_1k_out"]) / 1000 / 3600
        deadline = float(self.config["service_deadline_h"][row["tier"]])
        for rule in self.planning.get("deadlines", []):
            if all(row.get(k) == rule[k]
                   for k in ("org", "tier", "task", "data_class") if k in rule):
                deadline = float(rule["max_delay_h"])
                break
        for cap in self.planning.get("max_delay_cap", []):
            if cap["tier"] == row["tier"]:
                deadline = min(deadline, float(cap["max_delay_h"]))
        if not math.isfinite(deadline) or deadline <= 0:
            raise ValueError("Deadline moet eindig en positief zijn")
        if work <= EPS:
            return None  # Geen kunstmatige wachtrij voor een bundel zonder rekenwerk.
        date = (self.start + dt.timedelta(hours=self.hour)).date()
        return Item(id=f"{date}:{row['workload_id']}",
                    owner=row["org"], arrival_hour=self.hour, requests=requests, task=row["task"],
                    model_class=model_class, urgency=row["tier"], classification=row["data_class"],
                    priority=self.tiers[row["tier"]]["priority"], work=work,
                    deadline_hour=self.hour + deadline, tokens_in=tokens_in, tokens_out=tokens_out,
                    tie_breaker=self.random.random())

    def counters(self, item: Item):
        """Boek dezelfde prestatie zowel per eigenaar als per urgentie/dataclass."""
        return (self.stats[item.owner], self.groups[(item.owner, item.urgency, item.classification)])

    def add_item(self, item: Item):
        """Registreer de vraag precies eenmaal; onmogelijk werk wordt expliciet geweigerd."""
        for counters in self.counters(item):
            counters.update(created_items=1, created_requests=item.requests, demand_ref_gpu_hours=item.work)
        candidates, _ = self.router.candidates(item)
        if not candidates:
            item.status = "geweigerd"
            item.reason = self.router.choose(item)[2]
            for counters in self.counters(item):
                counters.update(rejected_items=1, rejected_requests=item.requests, rejected_ref_gpu_hours=item.work)
            self.emit_item(item)
        else:
            self.pending.append(item)

    def execute(self, item: Item, provider: OverheidsAgent, price: float, reason: str):
        """Verwerk alleen wat dit uur past en reken uitsluitend daadwerkelijk uitgevoerd werk af."""
        foreign = provider.org_id != item.owner
        room = min(provider.available, provider.offer - provider.shared) if foreign else provider.available
        piece = min(item.remaining, max(0.0, room))
        if piece <= EPS:
            return
        # Een snellere GPU voert dezelfde referentiehoeveelheid in minder echte GPU-uren uit.
        actual = piece / provider.speed
        charge = actual * price if foreign else 0.0
        first = item.started_hour is None
        item.provider = provider.org_id
        item.started_hour = self.hour if first else item.started_hour
        item.status, item.reason = "in_uitvoering", reason
        item.remaining = max(0.0, item.remaining - piece)
        item.charge_eur += charge
        provider.available = max(0.0, provider.available - piece)
        provider.operating_cost_eur += actual * provider.settings["operating_eur_per_gpu_hour"]
        if foreign:
            provider.shared += piece
            provider.executed_other += piece
            provider.hour_executed_other += piece
            provider.received_eur += charge
            self.organisations[item.owner].paid_eur += charge
            self.ledger[(item.owner, provider.org_id)].update(ref_gpu_hours=piece, actual_gpu_hours=actual, eur=charge)
        else:
            provider.executed_own += piece
            provider.hour_executed_own += piece
        flow = self.flows[(item.owner, provider.org_id)]
        flow.update(ref_gpu_hours=piece, request_equivalents=piece / item.work * item.requests)
        for counters in self.counters(item):
            counters.update(processed_ref_gpu_hours=piece)
            counters["remote_ref_gpu_hours" if foreign else "local_ref_gpu_hours"] += piece
        if first:
            self.sink("routes", {"item_id": item.id, "arrival_hour": item.arrival_hour,
                                 "routed_hour": self.hour, "from": item.owner, "to": provider.org_id,
                                 "urgency": item.urgency, "classification": item.classification,
                                 "model_class": item.model_class,
                                 "gateway_path": f"{item.owner}/intern -> router -> {provider.org_id}/intern" if foreign else f"{item.owner}/intern",
                                 "reason": reason})
        if item.remaining <= EPS:
            item.remaining = 0.0
            item.status, item.completed_hour = "afgerond", self.hour + 1
            for counters in self.counters(item):
                counters.update(completed_items=1, completed_requests=item.requests,
                                wait_request_hours=(item.started_hour - item.arrival_hour) * item.requests,
                                turnaround_request_hours=(item.completed_hour - item.arrival_hour) * item.requests,
                                completed_late_items=int(item.completed_hour > item.deadline_hour),
                                completed_late_requests=item.requests if item.completed_hour > item.deadline_hour else 0)
                counters["remote_completed_requests" if foreign else "local_completed_requests"] += item.requests
            flow.update(completed_items=1, completed_requests=item.requests)
            self.emit_item(item)

    def emit_item(self, item: Item):
        """Stroom afgeronde/geweigerde items naar uitvoer, zonder een heel jaar in RAM te houden."""
        self.sink("items", {"id": item.id, "owner": item.owner, "arrival_hour": item.arrival_hour,
                            "requests": item.requests, "task": item.task, "model_class": item.model_class,
                            "tokens_in": item.tokens_in, "tokens_out": item.tokens_out,
                            "tokens_in_per_request": item.tokens_in / item.requests,
                            "tokens_out_per_request": item.tokens_out / item.requests,
                            "work_per_request_ref_gpu_hours": item.work / item.requests,
                            "urgency": item.urgency, "classification": item.classification, "priority": item.priority,
                            "deadline_hour": item.deadline_hour, "work_ref_gpu_hours": item.work,
                            "remaining_ref_gpu_hours": item.remaining, "status": item.status,
                            "provider": item.provider, "started_hour": item.started_hour,
                            "completed_hour": item.completed_hour, "charge_eur": item.charge_eur,
                            "reason": item.reason})

    def step(self):
        """Eén uur: vraag aanmaken, aanbiedingen publiceren, prioriteren, uitvoeren en meten."""
        if self._finished or self.hour >= self.year_hours:
            raise ValueError("Deze run is afgerond")
        day = (self.start + dt.timedelta(hours=self.hour)).date()
        factors = annual_factors(day, self.year_config, list(self.organisations))
        # Fase 1: iedereen maakt zijn eigen werk aan voordat iemand capaciteit mag claimen.
        for agent in self.agents:
            for item in agent.create_items(self.rows[self.hour % 24], factors):
                self.add_item(item)
        # Fase 2: alle agents publiceren op basis van dezelfde toestand aan het begin van het uur.
        # De wachtrij telt openstaande eigen vraag, ook een item dat al gedeeltelijk verwerkt is.
        queue_counts, queue_work = Counter(), Counter()
        for item in self.pending:
            queue_counts[item.owner] += 1
            queue_work[item.owner] += item.remaining
        for agent in self.agents:
            agent.queue_items, agent.queue_work = queue_counts[agent.org_id], queue_work[agent.org_id]
            agent.queue_peak_items = max(agent.queue_peak_items, agent.queue_items)
            agent.queue_peak_work = max(agent.queue_peak_work, agent.queue_work)
            agent.queue_samples += 1
            agent.queue_sum_items += agent.queue_items
            agent.queue_sum_work += agent.queue_work
            agent.publish_offer(agent.queue_work)
        # Fase 3: publieke urgentie gaat voor. Het vaste lotnummer voorkomt voorrang op org-naam.
        # Een gedeeltelijk uitgevoerd item houdt zijn uitvoerder en verbruikt geen tweede kopie.
        self.pending.sort(key=lambda i: (i.priority, i.arrival_hour, i.tie_breaker, i.id))
        for item in self.pending:
            provider, price, reason = self.router.choose(item)
            if provider:
                self.execute(item, provider, price, reason)
            elif item.started_hour is None:
                item.reason = reason
        # Fase 4: draag al het resterende werk over, ook bij middernacht of een gemiste deadline.
        self.pending = [item for item in self.pending if item.remaining > EPS]
        self.hour += 1
        self.assert_invariants()
        self.datacollector.collect(self)

    def assert_invariants(self):
        """Controleer behoud van werk, harde computegrenzen en dubbelzijdige geldboekingen."""
        for agent in self.agents:
            used = agent.hour_executed_own + agent.hour_executed_other
            if used > agent.capacity + EPS or agent.shared > min(agent.offer, agent.capacity * agent.max_share) + EPS:
                raise AssertionError("Capaciteit of deelplafond overschreden")
        demand = sum(s["demand_ref_gpu_hours"] for s in self.stats.values())
        accounted = (sum(s["processed_ref_gpu_hours"] + s["rejected_ref_gpu_hours"] for s in self.stats.values())
                     + sum(i.remaining for i in self.pending))
        if not math.isclose(demand, accounted, abs_tol=1e-7, rel_tol=1e-9):
            raise AssertionError("Rekenwerk verdwenen of dubbel verwerkt")
        if not math.isclose(sum(a.paid_eur for a in self.agents), sum(a.received_eur for a in self.agents), abs_tol=1e-7):
            raise AssertionError("Verrekening sluit niet aan")

    def summary(self) -> dict:
        """Noemers blijven expliciet: eigen vraag, afgeronde verzoeken of uitgevoerde compute."""
        def ratio(a, b):
            return a / b if b else None

        per_org = {}
        for org, agent in self.organisations.items():
            s = dict(self.stats[org])
            pending = [i for i in self.pending if i.owner == org]
            done = s.get("completed_requests", 0)
            demand = s.get("demand_ref_gpu_hours", 0)
            executed = agent.executed_own + agent.executed_other
            own_requests = self.flows.get((org, org), {}).get("completed_requests", 0)
            other_requests = sum(flow["completed_requests"] for (owner, provider), flow in self.flows.items()
                                 if provider == org and owner != org)
            s.update(open_items=len(pending), open_requests=sum(i.requests for i in pending),
                     open_ref_gpu_hours=sum(i.remaining for i in pending),
                     overdue_open_items=sum(i.deadline_hour <= self.hour for i in pending),
                     mean_wait_h_completed_requests=ratio(s.get("wait_request_hours", 0), done),
                     mean_turnaround_h_completed_requests=ratio(s.get("turnaround_request_hours", 0), done),
                     queue_mean_items=ratio(agent.queue_sum_items, agent.queue_samples),
                     queue_peak_items=agent.queue_peak_items,
                     queue_mean_ref_gpu_hours=ratio(agent.queue_sum_work, agent.queue_samples),
                     queue_peak_ref_gpu_hours=agent.queue_peak_work,
                     own_demand_local_work_share=ratio(s.get("local_ref_gpu_hours", 0), demand),
                     own_demand_remote_work_share=ratio(s.get("remote_ref_gpu_hours", 0), demand),
                     own_demand_local_requests_share=ratio(s.get("local_completed_requests", 0), s.get("created_requests", 0)),
                     own_demand_remote_requests_share=ratio(s.get("remote_completed_requests", 0), s.get("created_requests", 0)),
                     executed_for_own_share=ratio(agent.executed_own, executed),
                     executed_for_others_share=ratio(agent.executed_other, executed),
                     executed_for_own_requests_share=ratio(own_requests, own_requests + other_requests),
                     executed_for_others_requests_share=ratio(other_requests, own_requests + other_requests),
                     utilisation=ratio(executed, agent.capacity_total),
                     unused_ref_gpu_hours=agent.capacity_total - executed,
                     fixed_cost_eur=agent.fixed_cost_eur, operating_cost_eur=agent.operating_cost_eur,
                     paid_eur=agent.paid_eur, received_eur=agent.received_eur,
                     net_credit_eur=agent.received_eur - agent.paid_eur,
                     total_cost_after_settlement_eur=agent.fixed_cost_eur + agent.operating_cost_eur + agent.paid_eur - agent.received_eur)
            per_org[org] = s
        totals = {key: sum(s[key] for s in self.stats.values()) for key in
                  ("created_items", "created_requests", "completed_items", "completed_requests", "rejected_items",
                   "rejected_requests", "demand_ref_gpu_hours", "processed_ref_gpu_hours", "completed_late_items",
                   "completed_late_requests")}
        totals.update(open_items=len(self.pending), open_ref_gpu_hours=sum(i.remaining for i in self.pending),
                      open_requests=sum(i.requests for i in self.pending),
                      overdue_open_items=sum(i.deadline_hour <= self.hour for i in self.pending),
                      federation_eur=sum(a.paid_eur for a in self.agents),
                      resource_cost_eur=sum(a.fixed_cost_eur + a.operating_cost_eur for a in self.agents))
        return {"simulated": True, "mode": self.mode, "hours": self.hour, "year": self.start.year,
                "organisations": per_org, "totals": totals,
                "groups": [{"owner": key[0], "urgency": key[1], "classification": key[2], **dict(value)}
                           for key, value in sorted(self.groups.items())],
                "flows": [{"from": a, "to": b, **dict(v)} for (a, b), v in sorted(self.flows.items())],
                "settlement": [{"debtor": a, "creditor": b, **dict(v)} for (a, b), v in sorted(self.ledger.items())]}

    def finish(self):
        """Schrijf ook onvoltooid werk; bij een kortere run eveneens een gecensureerde eindstand."""
        if not self._finished:
            for item in self.pending:
                self.emit_item(item)
            self._finished = True
