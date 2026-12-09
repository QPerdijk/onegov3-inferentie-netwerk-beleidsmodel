"""Zelfstandig Mesa-model, met alleen aanbieders.csv en vraag.csv als invoer.

HERKOMST
- Nieuw geschreven door Codex op verzoek van Bruce/team; geen kopie van de startermotor.
- Dataklassen en hun harde grenzen volgen starter data/policy.yaml#data_classes.
- Tokenwerk volgt starter tooling/inferentienet/model.py#Model.ref_gpu_seconds.
- Uurstappen, organisatieagents en deelplafonds: teamopdracht. Kostendeling: keuze Bruce.
- De lokale-eerst-router en boekhouding zijn mijn implementatiekeuzes; beperkingen staan in README.
"""

from __future__ import annotations

import csv
import datetime as dt
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable

import mesa
from mesa.datacollection import DataCollector

# Zowel 'python model_run.py' in deze map als 'python -m abm.model_run' vanaf de repo-root werkt.
if __package__:
    from .agents import AGENT_TYPES, EPS, Item, OrganisatieAgent
else:
    from agents import AGENT_TYPES, EPS, Item, OrganisatieAgent

DEFAULT_DATA_DIR = Path(__file__).resolve().parent
SLOT_SECONDS = 3600  # Expliciet verzoek Bruce: één uur. Geen lus over iedere afzonderlijke seconde.
PRIORITIES = {'kritiek': 1, 'interactief': 2, 'batch': 3}
# Vereenvoudigde challengeclassificatie, geen wettelijke classificatie of juridische toestemming.
DATA_CLASSES = {
    'openbaar': {'allowed_relations': ['eigen', 'federatie', 'onderzoek', 'commercieel'],
                 'commercial_requires': ['eu_jurisdiction', 'zdr']},
    'intern': {'allowed_relations': ['eigen', 'federatie', 'onderzoek', 'commercieel'],
              'commercial_requires': ['eu_jurisdiction', 'zdr', 'no_training']},
    'vertrouwelijk': {'allowed_relations': ['eigen', 'federatie'], 'commercial_requires': []},
    'bijzonder': {'allowed_relations': ['eigen'], 'commercial_requires': []},
}


def read_csv(path: Path, required: set[str]) -> list[dict]:
    """Lees ook CSV's met een UTF-8-BOM en weiger ongedocumenteerde of onvolledige invoer."""
    with path.open(newline='', encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        if len(reader.fieldnames or []) != len(set(reader.fieldnames or [])):
            raise ValueError(f'{path.name}: dubbele kolomnamen')
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f'{path.name}: kolommen ontbreken: {sorted(missing)}')
        rows = list(reader)
    if not rows:
        raise ValueError(f'{path.name}: geen gegevens')
    for number, row in enumerate(rows, 2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f'{path.name}:{number}: verkeerd aantal CSV-velden')
        if not row.get('source') or not (row.get('fact') or row.get('assumption')):
            raise ValueError(f'{path.name}:{number}: bron en feit/aanname moeten ingevuld zijn')
    return rows


def number(row: dict, key: str, *, integer=False, optional=False) -> float | int | None:
    """Ontbrekende kosten zijn onbekend, geen stilzwijgende nul. Alleen commercieel mag ze leeg laten."""
    if optional and row[key] == '':
        return None
    try:
        value = float(row[key])
    except (ValueError, TypeError) as exc:
        raise ValueError(f'{key}: verwacht een getal bij {row.get("id", row.get("provider_id"))}') from exc
    if not math.isfinite(value) or value < 0 or (integer and not value.is_integer()):
        raise ValueError(f'{key}: verwacht een eindig niet-negatief getal')
    return int(value) if integer else value


class Router:
    """Bemiddelaar tussen lokale gateways. Kosten zijn vergoeding, geen winstdoel."""

    def __init__(self, model: InferenceNetwork):
        self.model = model
        self._eligible = {}

    def candidates(self, item: Item) -> tuple[list[OrganisatieAgent], list[str]]:
        """Cache harde toestemmingen; beschikbaarheid en het aanbod veranderen iedere stap."""
        key = (item.owner, item.model_class, item.urgency, item.classification)
        if key not in self._eligible:
            eligible, excluded = [], []
            for provider in self.model.providers.values():
                if self.model.mode == "local" and provider.org_id != item.owner:
                    continue
                if self.model.mode == "federation" and provider.kind != "overheid":
                    continue
                accepted, reason = provider.accepts(item)
                if accepted:
                    eligible.append(provider)
                else:
                    excluded.append(provider.org_id + ": " + reason)
            self._eligible[key] = eligible, excluded
        return self._eligible[key]

    def choose(self, item: Item) -> tuple[OrganisatieAgent | None, float, str]:
        """Lokaal eerst, daarna de toegestane aanbieder met de laagste verwerkingskosten.

        Deadlines sturen de keuze nog niet: de eerdere review registreert dit als aparte to-do.
        Een begonnen item blijft bij zijn uitvoerder. Er zijn geen kooplimieten of prijsbiedingen.
        """
        candidates, excluded = self.candidates(item)
        if not candidates:
            return None, 0.0, "geen toegestane uitvoerder; " + "; ".join(excluded)
        reasons, offers = list(excluded), []
        for provider in candidates:
            if item.provider and provider.org_id != item.provider:
                continue
            if provider.available <= EPS:
                reasons.append(provider.org_id + ": geen vrije capaciteit")
                continue
            if provider.org_id == item.owner:
                return provider, 0.0, "lokaal: passend model en vrije eigen capaciteit"
            if min(provider.offer - provider.shared, provider.available) <= EPS:
                reasons.append(provider.org_id + ": aanbod of deelplafond bereikt")
                continue
            rate = provider.rate_eur_per_gpu_hour
            offers.append((rate / provider.speed, provider.org_id, provider, rate))
        if not offers:
            return None, 0.0, "; ".join(reasons) or "wachten op vaste uitvoerder"
        _, _, provider, rate = min(offers)
        basis = "extern factuurtarief" if provider.kind == "commercieel" else "kostenverrekening"
        return provider, rate, basis + ": laagste kosten per referentie-GPU-seconde; " + "; ".join(reasons)


class InferenceNetwork(mesa.Model):
    """Doorlopend jaar. Een uur bepaalt het werkbudget; seconden bepalen werk en voortgang."""

    def __init__(self, data_dir: Path = DEFAULT_DATA_DIR, *, mode: str = 'sharing',
                 seed: int | None = None, overrides: dict | None = None,
                 sink: Callable[[str, dict], None] | None = None):
        """Laad uitsluitend de twee CSV's uit data_dir. Er worden geen andere mappen geraadpleegd."""
        if mode not in {'local', 'federation', 'sharing'}:
            raise ValueError('mode moet local, federation of sharing zijn')
        super().__init__(rng=20261209 if seed is None else seed)
        self.seed_value = 20261209 if seed is None else seed
        self.data_dir = Path(data_dir).resolve()
        self.sources = {name: self.data_dir / filename for name, filename in
                        (('providers', 'aanbieders.csv'), ('demand', 'vraag.csv'))}
        self.slot_seconds = SLOT_SECONDS
        self.mode, self.elapsed_s = mode, 0
        self.sink = sink or (lambda kind, row: None)
        self._finished = False
        self.data_classes = DATA_CLASSES
        self.organisations = {}  # Overheidsagents met vraag in de dataset.
        self.providers = {}  # Alle locaties, inclusief onderzoek en commercieel.
        self.models, self.model_specs = {}, {}
        self._load_providers(overrides or {})
        self.rows, self.day_factors = defaultdict(list), defaultdict(dict)
        self._load_demand()
        self.year_hours = self.year_seconds // 3600
        self.year_steps = self.year_hours
        self.pending = []
        self.router = Router(self)
        self.stats, self.groups = defaultdict(Counter), defaultdict(Counter)
        self.flows, self.ledger = defaultdict(Counter), defaultdict(Counter)
        self._calendar_day, self._factors = None, None
        self.datacollector = DataCollector(
            model_reporters={'elapsed_s': 'elapsed_s', 'open_items': lambda m: len(m.pending),
                             'open_ref_gpu_seconds': lambda m: sum(i.remaining for i in m.pending)},
            agent_reporters={'organisation': 'org_id', 'kind': 'kind',
                             'capacity_ref_gpu_seconds': 'capacity', 'offered_ref_gpu_seconds': 'offer',
                             'shared_ref_gpu_seconds': 'shared', 'own_ref_gpu_seconds': 'step_executed_own',
                             'other_ref_gpu_seconds': 'step_executed_other', 'queue_items_before': 'queue_items',
                             'queue_ref_gpu_seconds_before': 'queue_work', 'paid_eur_cumulative': 'paid_eur',
                             'received_eur_cumulative': 'received_eur'})

    def _load_providers(self, overrides: dict):
        """Eén CSV-regel per aanbieder/model. Herhaalde GPU-aantallen tellen slechts één keer.

        De normalisatie voorkomt dat een locatie met vier modellen per ongeluk viermaal zijn
        fysieke capaciteit krijgt. Modelspecifieke tokenkosten zijn gemeenschappelijke referentiekosten.
        """
        required = {'provider_id', 'name', 'role', 'kind', 'gpus', 'speed_factor', 'model_id', 'model_class',
                    'gpu_s_per_1k_in', 'gpu_s_per_1k_out', 'max_share', 'own_protection',
                    'fixed_eur_per_gpu_hour', 'operating_eur_per_gpu_hour', 'external_tariff_eur_per_gpu_hour',
                    'kwh_per_gpu_hour', 'accepts_data_classes', 'accepts_urgencies', 'properties',
                    'window_start_h', 'window_end_h', 'window_share', 'source', 'fact', 'assumption'}
        entries = read_csv(self.sources['providers'], required)
        sites, originals = {}, {}
        model_columns = {'model_id', 'model_class', 'gpu_s_per_1k_in', 'gpu_s_per_1k_out',
                         'source', 'fact', 'assumption'}
        for row in entries:
            key = row['provider_id']
            if not key or row['role'] not in AGENT_TYPES or row['kind'] not in {'overheid', 'onderzoek', 'commercieel'}:
                raise ValueError('Ongeldige aanbieder-ID, rol of soort')
            if (row['kind'] == 'overheid') != (row['role'] in {'gemeente', 'ministerie', 'uitvoeringsorganisatie', 'provincie'}):
                raise ValueError('Aanbiederrol en soort passen niet bij elkaar')
            if row['kind'] != 'overheid' and row['role'] != row['kind']:
                raise ValueError('Externe aanbiederrol en soort verschillen')
            shared = {k: v for k, v in row.items() if k not in model_columns}
            if key in originals and originals[key] != shared:
                raise ValueError(f'{key}: tegenstrijdige locatiegegevens tussen modelregels')
            originals[key] = shared
            model_id, model_class = row['model_id'], row['model_class']
            spec = {'model_class': model_class, 'gpu_s_per_1k_in': number(row, 'gpu_s_per_1k_in'),
                    'gpu_s_per_1k_out': number(row, 'gpu_s_per_1k_out')}
            if not model_id or not model_class or sum(spec[k] for k in ('gpu_s_per_1k_in', 'gpu_s_per_1k_out')) == 0:
                raise ValueError('Model-ID, klasse en positieve referentiekosten zijn vereist')
            if model_id in self.models and self.models[model_id] != spec:
                raise ValueError('Hetzelfde model heeft tegenstrijdige referentiekosten')
            if model_class in self.model_specs and self.model_specs[model_class] != spec:
                raise ValueError('Een modelklasse moet overal dezelfde referentiewerkeenheid gebruiken')
            self.models[model_id], self.model_specs[model_class] = spec, spec
            if key not in sites:
                window = []
                window_fields = ('window_start_h', 'window_end_h', 'window_share')
                if any(row[k] != '' for k in window_fields):
                    start, end, share = (number(row, k) for k in window_fields)
                    if not 0 <= start < end <= 24 or share > 1:
                        raise ValueError('Ongeldig beschikbaarheidsvenster')
                    window = [{'start': start, 'end': end, 'share': share}]
                commercial = row['kind'] == 'commercieel'
                settings = {k: number(row, k, optional=commercial and k.endswith('_gpu_hour')) for k in
                            ('max_share', 'own_protection', 'fixed_eur_per_gpu_hour', 'operating_eur_per_gpu_hour')}
                allowed = {'max_share', 'own_protection', 'fixed_eur_per_gpu_hour', 'operating_eur_per_gpu_hour'}
                if set(overrides.get(key, {})) - allowed:
                    raise ValueError('Oude marktparameters of onbekende overrides worden niet ondersteund')
                settings.update(overrides.get(key, {}))
                site = {'id': key, 'name': row['name'], 'kind': row['kind'], 'owner': key if not commercial and row['kind'] == 'overheid' else None,
                        'gpus': number(row, 'gpus', integer=True), 'speed_factor': number(row, 'speed_factor'), 'models': [],
                        'max_external_share': settings['max_share'], 'kwh_per_gpu_hour': number(row, 'kwh_per_gpu_hour'),
                        'tariff_eur_per_gpu_hour': number(row, 'external_tariff_eur_per_gpu_hour', optional=not commercial),
                        'accepts_from_others': {'data_classes': row['accepts_data_classes'].split(';'),
                                               'tiers': row['accepts_urgencies'].split(';')},
                        'properties': row['properties'].split(';'), 'availability': window}
                sites[key] = (site, settings, row['role'])
            site = sites[key][0]
            if model_id in site['models']:
                raise ValueError('Dubbele aanbieder/modelregel')
            site['models'].append(model_id)
        if set(overrides) - sites.keys():
            raise ValueError('Onbekende deelnemer in overrides')
        for key, (site, settings, role) in sites.items():
            for field in ('max_share', 'own_protection'):
                if not math.isfinite(settings[field]) or not 0 <= settings[field] <= 1:
                    raise ValueError(f'{key}: {field} moet tussen 0 en 1 liggen')
            if site['speed_factor'] <= 0:
                raise ValueError('speed_factor moet positief zijn')
            if site['kind'] != 'commercieel':
                for field in ('fixed_eur_per_gpu_hour', 'operating_eur_per_gpu_hour'):
                    if not math.isfinite(settings[field]) or settings[field] < 0:
                        raise ValueError('Kostcomponenten moeten eindig en niet-negatief zijn')
            org = {'id': key, 'name': site['name']}
            agent = AGENT_TYPES[role](self, org, site, settings)
            self.providers[key] = agent
            if site['kind'] == 'overheid':
                self.organisations[key] = agent

    def _load_demand(self):
        """Twee soorten regels in vraag.csv: dagelijkse bundels en expliciete dagfactoren.

        Het jaarverloop staat volledig in de CSV; er zijn geen verborgen vakantie- of piekregels.
        Alle dagen/organisaties/urgenties moeten aanwezig zijn om stilzwijgende factor 1 te voorkomen.
        """
        required = {'record_type', 'id', 'date', 'organisation', 'urgency', 'data_class', 'task', 'model_class',
                    'priority', 'hour', 'requests', 'tokens_in', 'tokens_out', 'max_delay_s', 'factor',
                    'description', 'source', 'fact', 'assumption'}
        entries = read_csv(self.sources['demand'], required)
        seen, dates = set(), set()
        for row in entries:
            if not row['id'] or row['id'] in seen:
                raise ValueError('Ontbrekend of dubbel vraag-ID')
            seen.add(row['id'])
            if row['organisation'] not in self.organisations or row['urgency'] not in PRIORITIES:
                raise ValueError('Onbekende afnemer of urgentie')
            if row['record_type'] == 'day_factor':
                day = dt.date.fromisoformat(row['date'])
                dates.add(day)
                key = row['organisation']+'/'+row['urgency']
                if key in self.day_factors[row['date']]:
                    raise ValueError('Dubbele dagfactor voor organisatie/urgentie')
                self.day_factors[row['date']][key] = number(row, 'factor')
            elif row['record_type'] == 'workload':
                for key in ('priority', 'hour', 'requests', 'tokens_in', 'tokens_out'):
                    row[key] = number(row, key, integer=True)
                row['max_delay_s'] = number(row, 'max_delay_s')
                if (row['date'] or row['hour'] >= 24 or row['requests'] == 0 or row['max_delay_s'] <= 0
                        or row['priority'] != PRIORITIES[row['urgency']] or row['data_class'] not in DATA_CLASSES
                        or row['model_class'] not in self.model_specs):
                    raise ValueError('Ongeldige workload; zie het CSV-contract in README.md')
                self.rows[row['hour']].append(row)
            else:
                raise ValueError('record_type moet workload of day_factor zijn')
        if not dates or len({d.year for d in dates}) != 1:
            raise ValueError('Dagfactoren moeten precies één volledig kalenderjaar beschrijven')
        year = min(dates).year
        self.start = dt.datetime(year, 1, 1)
        self.year_seconds = int((dt.datetime(year+1, 1, 1)-self.start).total_seconds())
        expected = {o+'/'+t for o in self.organisations for t in PRIORITIES}
        for offset in range(self.year_seconds//86400):
            date = (self.start.date()+dt.timedelta(days=offset)).isoformat()
            if set(self.day_factors.get(date, {})) != expected:
                raise ValueError(f'{date}: dagfactoren ontbreken of bevatten extra deelnemers')

    def make_item(self, row: dict, factor: float) -> Item | None:
        """Behoud aantallen/tokens; zet modelafhankelijk tokenwerk direct om naar GPU-seconden."""
        if not math.isfinite(factor) or factor < 0:
            raise ValueError("Vraagfactor moet eindig en niet-negatief zijn")
        requests = max(1, round(row["requests"] * factor))
        tokens_in, tokens_out = round(row["tokens_in"] * factor), round(row["tokens_out"] * factor)
        model_class = row['model_class']
        spec = self.model_specs[model_class]
        work = (tokens_in * spec['gpu_s_per_1k_in'] + tokens_out * spec['gpu_s_per_1k_out']) / 1000
        # CSV geeft de vertragingsnorm. De referentie is het einde van het aankomstuur.
        # Individuele aankomsttijden ontbreken: dit is geen bewezen individuele responstijd.
        delay = row['max_delay_s']
        if work <= EPS:
            return None
        date = (self.start + dt.timedelta(seconds=self.elapsed_s)).date()
        window_end = self.elapsed_s + self.slot_seconds
        return Item(id=f"{date}:{row['id']}", owner=row["organisation"], arrival_s=self.elapsed_s,
                    arrival_window_end_s=window_end, requests=requests, task=row["task"],
                    model_class=model_class, urgency=row["urgency"], classification=row["data_class"],
                    priority=row["priority"], work=work,
                    deadline_s=window_end + delay, tokens_in=tokens_in, tokens_out=tokens_out,
                    tie_breaker=self.random.random())

    def counters(self, item: Item):
        """Eén prestatie telt zowel bij de eigenaar als bij zijn urgentie/dataclass."""
        return self.stats[item.owner], self.groups[(item.owner, item.urgency, item.classification)]

    def add_item(self, item: Item):
        """Vraag telt eenmaal. Alleen structureel onuitvoerbaar werk wordt geweigerd."""
        for counters in self.counters(item):
            counters.update(created_items=1, created_requests=item.requests, demand_ref_gpu_seconds=item.work)
        if not self.router.candidates(item)[0]:
            item.status, item.reason = "geweigerd", self.router.choose(item)[2]
            for counters in self.counters(item):
                counters.update(rejected_items=1, rejected_requests=item.requests, rejected_ref_gpu_seconds=item.work)
            self.emit_item(item)
        else:
            self.pending.append(item)

    def execute(self, item: Item, provider: OrganisatieAgent, rate: float, reason: str):
        """Verwerk het passende deel, bereken tijden binnen de stap en boek alleen uitgevoerd werk."""
        foreign = provider.org_id != item.owner
        room = min(provider.available, provider.offer - provider.shared) if foreign else provider.available
        piece = min(item.remaining, max(0.0, room))
        if piece <= EPS:
            return
        actual_s = piece / provider.speed
        actual_h = actual_s / 3600  # Alleen de factuur is per uur; intern blijft werk in seconden.
        charge = actual_h * rate if foreign else 0.0
        used_before = provider.capacity - provider.available
        first = item.started_s is None
        if first:
            item.started_s = self.elapsed_s + used_before / provider.rate
        item.provider, item.status, item.reason = provider.org_id, "in_uitvoering", reason
        item.remaining = max(0.0, item.remaining - piece)
        item.charge_eur += charge
        provider.available = max(0.0, provider.available - piece)
        provider.energy_kwh += actual_h * provider.site["kwh_per_gpu_hour"]
        if provider.kind != "commercieel":
            provider.operating_cost_eur += actual_h * provider.settings["operating_eur_per_gpu_hour"]
        if foreign:
            provider.shared += piece
            provider.executed_other += piece
            provider.step_executed_other += piece
            provider.received_eur += charge
            self.organisations[item.owner].paid_eur += charge
            self.ledger[(item.owner, provider.org_id)].update(ref_gpu_seconds=piece, actual_gpu_seconds=actual_s, eur=charge)
        else:
            provider.executed_own += piece
            provider.step_executed_own += piece
        relation = provider.relation(item)
        flow = self.flows[(item.owner, provider.org_id)]
        flow.update(ref_gpu_seconds=piece, request_equivalents=piece / item.work * item.requests)
        for counters in self.counters(item):
            counters.update(processed_ref_gpu_seconds=piece)
            counters["local_ref_gpu_seconds" if not foreign else "remote_ref_gpu_seconds"] += piece
            if relation != "eigen":
                counters[relation + "_ref_gpu_seconds"] += piece
        if first:
            self.sink("routes", {"item_id": item.id, "arrival_s": item.arrival_s, "routed_s": self.elapsed_s,
                                 "from": item.owner, "to": provider.org_id, "relation": relation,
                                 "urgency": item.urgency, "classification": item.classification,
                                 "model_class": item.model_class,
                                 "settlement_basis": provider.settlement_basis if foreign else "own_costs",
                                 "rate_eur_per_actual_gpu_hour": rate,
                                 "gateway_path": f"{item.owner}/intern -> router -> {provider.org_id}/intern" if foreign else f"{item.owner}/intern",
                                 "reason": reason})
        if item.remaining <= EPS:
            item.remaining = 0.0
            item.status = "afgerond"
            item.completed_s = self.elapsed_s + (used_before + piece) / provider.rate
            late = item.completed_s > item.deadline_s + EPS
            for counters in self.counters(item):
                counters.update(completed_items=1, completed_requests=item.requests,
                                wait_request_seconds=(item.started_s - item.arrival_s) * item.requests,
                                turnaround_request_seconds=(item.completed_s - item.arrival_s) * item.requests,
                                extra_delay_request_seconds=max(0.0, item.completed_s - item.arrival_window_end_s) * item.requests,
                                completed_late_items=int(late), completed_late_requests=item.requests if late else 0)
                counters["remote_completed_requests" if foreign else "local_completed_requests"] += item.requests
            flow.update(completed_items=1, completed_requests=item.requests)
            self.emit_item(item)

    def emit_item(self, item: Item):
        """Stream een item eenmaal; grote jaarlogs hoeven niet volledig in het geheugen."""
        self.sink("items", {"id": item.id, "owner": item.owner, "arrival_s": item.arrival_s,
                            "arrival_window_end_s": item.arrival_window_end_s, "requests": item.requests,
                            "task": item.task, "model_class": item.model_class, "tokens_in": item.tokens_in,
                            "tokens_out": item.tokens_out, "tokens_in_per_request": item.tokens_in / item.requests,
                            "tokens_out_per_request": item.tokens_out / item.requests,
                            "work_per_request_ref_gpu_seconds": item.work / item.requests,
                            "urgency": item.urgency, "classification": item.classification, "priority": item.priority,
                            "deadline_s": item.deadline_s, "work_ref_gpu_seconds": item.work,
                            "remaining_ref_gpu_seconds": item.remaining, "status": item.status,
                            "provider": item.provider, "started_s": item.started_s,
                            "completed_s": item.completed_s, "charge_eur": item.charge_eur, "reason": item.reason})

    def step(self):
        """Vier fasen per uur: vraag, aanbiedingen, verdeling/uitvoering en controle."""
        if self._finished or self.elapsed_s >= self.year_seconds:
            raise ValueError("Deze run is afgerond")
        day = (self.start + dt.timedelta(seconds=self.elapsed_s)).date()
        if day != self._calendar_day:
            self._factors = self.day_factors[day.isoformat()]
            self._calendar_day = day
        # 1. Maak alleen de bundels van dit uur aan. Alle bundels gelden als aankomst aan het uurbegin.
        for agent in self.organisations.values():
            for item in agent.create_items(self.rows[(self.elapsed_s % 86400) // self.slot_seconds], self._factors):
                self.add_item(item)
        # 2. Iedere locatie publiceert vanuit dezelfde begintoestand. Onderzoek kan overdag dicht zijn.
        counts, work = Counter(), Counter()
        for item in self.pending:
            counts[item.owner] += 1
            work[item.owner] += item.remaining
        for agent in self.providers.values():
            agent.queue_items, agent.queue_work = counts[agent.org_id], work[agent.org_id]
            agent.queue_peak_items = max(agent.queue_peak_items, agent.queue_items)
            agent.queue_peak_work = max(agent.queue_peak_work, agent.queue_work)
            agent.queue_samples += 1
            agent.queue_sum_items += agent.queue_items
            agent.queue_sum_work += agent.queue_work
            agent.publish_offer(agent.queue_work)
        # 3. Urgentie en ouderdom bepalen de beurt. Geld of onderhandelingsmacht geven geen voorrang.
        self.pending.sort(key=lambda i: (i.priority, i.arrival_s, i.tie_breaker, i.id))
        for item in self.pending:
            provider, rate, reason = self.router.choose(item)
            if provider:
                self.execute(item, provider, rate, reason)
            elif item.started_s is None:
                item.reason = reason
        # 4. Onvoltooid werk blijft bestaan, ook bij middernacht of een gemiste deadline.
        self.pending = [item for item in self.pending if item.remaining > EPS]
        self.elapsed_s += self.slot_seconds
        self.assert_invariants()
        self.datacollector.collect(self)

    def assert_invariants(self):
        """Werk/aantallen/geld blijven behouden; publieke en onderzoekskosten leveren geen marge op."""
        for agent in self.providers.values():
            used = agent.step_executed_own + agent.step_executed_other
            if used > agent.capacity + EPS or agent.shared > min(agent.offer, agent.capacity * agent.max_share) + EPS:
                raise AssertionError("Capaciteit of deelplafond overschreden")
            if agent.kind != "commercieel" and agent.received_eur > agent.fixed_cost_eur + agent.operating_cost_eur + 1e-6:
                raise AssertionError("Kostenverrekening levert meer op dan de gemaakte kosten")
        demand = sum(s["demand_ref_gpu_seconds"] for s in self.stats.values())
        accounted = (sum(s["processed_ref_gpu_seconds"] + s["rejected_ref_gpu_seconds"] for s in self.stats.values())
                     + sum(i.remaining for i in self.pending))
        if not math.isclose(demand, accounted, abs_tol=1e-4, rel_tol=1e-9):
            raise AssertionError("Rekenwerk verdwenen of dubbel verwerkt")
        created = sum(s["created_items"] for s in self.stats.values())
        finished = sum(s["completed_items"] + s["rejected_items"] for s in self.stats.values())
        if created != finished + len(self.pending):
            raise AssertionError("Item verdwenen of dubbel geteld")
        if not math.isclose(sum(a.paid_eur for a in self.providers.values()),
                            sum(a.received_eur for a in self.providers.values()), abs_tol=1e-6):
            raise AssertionError("Verrekening sluit niet aan")

    def summary(self) -> dict:
        """Scheid interne verrekening, externe inkoop en echte resourcekosten van overheden."""
        def ratio(a, b):
            return a / b if b else None

        per_org = {}
        for org, agent in self.providers.items():
            s = dict(self.stats.get(org, {}))
            pending = [i for i in self.pending if i.owner == org]
            done = s.get("completed_requests", 0)
            demand = s.get("demand_ref_gpu_seconds", 0)
            executed = agent.executed_own + agent.executed_other
            own_requests = self.flows.get((org, org), {}).get("completed_requests", 0)
            other_requests = sum(flow["completed_requests"] for (owner, provider), flow in self.flows.items()
                                 if provider == org and owner != org)
            internal_paid = sum(v["eur"] for (buyer, seller), v in self.ledger.items()
                                if buyer == org and self.providers[seller].kind == "overheid")
            external_paid = sum(v["eur"] for (buyer, seller), v in self.ledger.items()
                                if buyer == org and self.providers[seller].kind != "overheid")
            s.update(kind=agent.kind, settlement_basis=agent.settlement_basis,
                     rate_eur_per_actual_gpu_hour=agent.rate_eur_per_gpu_hour,
                     open_items=len(pending), open_requests=sum(i.requests for i in pending),
                     open_ref_gpu_seconds=sum(i.remaining for i in pending),
                     overdue_open_items=sum(i.deadline_s <= self.elapsed_s for i in pending),
                     mean_wait_s_completed_requests=ratio(s.get("wait_request_seconds", 0), done),
                     mean_turnaround_s_completed_requests=ratio(s.get("turnaround_request_seconds", 0), done),
                     mean_extra_delay_s_completed_requests=ratio(s.get("extra_delay_request_seconds", 0), done),
                     queue_mean_items=ratio(agent.queue_sum_items, agent.queue_samples),
                     queue_peak_items=agent.queue_peak_items,
                     queue_mean_ref_gpu_seconds=ratio(agent.queue_sum_work, agent.queue_samples),
                     queue_peak_ref_gpu_seconds=agent.queue_peak_work,
                     own_demand_local_work_share=ratio(s.get("local_ref_gpu_seconds", 0), demand),
                     own_demand_remote_work_share=ratio(s.get("remote_ref_gpu_seconds", 0), demand),
                     own_demand_local_requests_share=ratio(s.get("local_completed_requests", 0), s.get("created_requests", 0)),
                     own_demand_remote_requests_share=ratio(s.get("remote_completed_requests", 0), s.get("created_requests", 0)),
                     executed_for_own_share=ratio(agent.executed_own, executed),
                     executed_for_others_share=ratio(agent.executed_other, executed),
                     executed_for_own_requests_share=ratio(own_requests, own_requests + other_requests),
                     executed_for_others_requests_share=ratio(other_requests, own_requests + other_requests),
                     utilisation=ratio(executed, agent.capacity_total),
                     capacity_ref_gpu_seconds=agent.capacity_total,
                     unused_ref_gpu_seconds=agent.capacity_total - executed, energy_kwh=agent.energy_kwh,
                     fixed_cost_eur=agent.fixed_cost_eur if agent.kind != "commercieel" else None,
                     operating_cost_eur=agent.operating_cost_eur if agent.kind != "commercieel" else None,
                     paid_eur=agent.paid_eur, received_eur=agent.received_eur, federation_paid_eur=internal_paid,
                     external_eur=external_paid, net_credit_eur=agent.received_eur - agent.paid_eur,
                     total_cost_after_settlement_eur=(agent.fixed_cost_eur + agent.operating_cost_eur + agent.paid_eur
                                                       - agent.received_eur) if agent.kind != "commercieel" else None)
            per_org[org] = s
        totals = {key: sum(s[key] for s in self.stats.values()) for key in
                  ("created_items", "created_requests", "completed_items", "completed_requests", "rejected_items",
                   "rejected_requests", "demand_ref_gpu_seconds", "processed_ref_gpu_seconds", "completed_late_items",
                   "completed_late_requests")}
        payments = {kind: sum(v["eur"] for (_, seller), v in self.ledger.items() if self.providers[seller].kind == kind)
                    for kind in ("overheid", "onderzoek", "commercieel")}
        gov_cost = sum(a.fixed_cost_eur + a.operating_cost_eur for a in self.organisations.values())
        external = payments["onderzoek"] + payments["commercieel"]
        totals.update(open_items=len(self.pending), open_requests=sum(i.requests for i in self.pending),
                      open_ref_gpu_seconds=sum(i.remaining for i in self.pending),
                      overdue_open_items=sum(i.deadline_s <= self.elapsed_s for i in self.pending),
                      federation_eur=payments["overheid"], research_eur=payments["onderzoek"],
                      commercial_eur=payments["commercieel"], external_eur=external,
                      government_resource_cost_eur=gov_cost, public_cost_eur=gov_cost + external,
                      energy_kwh=sum(a.energy_kwh for a in self.providers.values()))
        return {"schema_version": 3, "simulated": True, "mode": self.mode, "hours": self.elapsed_s / 3600,
                "elapsed_s": self.elapsed_s, "slot_seconds": self.slot_seconds, "year": self.start.year,
                "settlement_policy": "cost_recovery_with_external_tariffs", "input_files": ["aanbieders.csv", "vraag.csv"], "organisations": per_org, "totals": totals,
                "groups": [{"owner": key[0], "urgency": key[1], "classification": key[2], **dict(value)}
                           for key, value in sorted(self.groups.items())],
                "flows": [{"from": a, "to": b, "relation": "eigen" if a == b else
                           ("federatie" if self.providers[b].kind == "overheid" else self.providers[b].kind), **dict(v)}
                          for (a, b), v in sorted(self.flows.items())],
                "settlement": [{"debtor": a, "creditor": b, "kind": self.providers[b].kind,
                                "basis": self.providers[b].settlement_basis, **dict(v)}
                               for (a, b), v in sorted(self.ledger.items())]}

    def finish(self):
        """Exporteer de gecensureerde eindstand zonder extra dagen vraag of stilzwijgend leegmaken."""
        if not self._finished:
            for item in self.pending:
                self.emit_item(item)
            self._finished = True
