"""Beleidsmodel voor de LLM-picker: gedeelde GPU-capaciteit tussen vier overheden (GESIMULEERD).

Opgezet volgens XLRM:
  X  externe factoren   -> Scenario (vraagfactor, uitval, piek bij één organisatie)
  L  hefbomen           -> Beleid (capaciteitsplafond, batchvenster)
  R  relaties           -> de regels van de picker in InferentieNetwerk.step()
  M  metrics            -> InferentieNetwerk.metrics()

Tijdstap: één kwartier (900 s). Horizon: een week of een maand.
Rekenwerk in referentie-GPU-seconden; uitkomsten over volume in tokens (tokens_in + tokens_out).

Regels van de picker (governance-document, met de keuzes uit het teamgesprek):
 1. Volgorde: categorie (kritiek, interactief, batch), dan prioriteit 1-3, dan aankomst, dan kortste werk.
 2. Capaciteitsplafond (afnameplafond): niet-kritiek werk gebruikt per organisatie hooguit `plafond` van
    de capaciteit. Het deel daarboven blijft vrij voor kritiek werk. Kritiek mag 100% gebruiken.
 3. Batchvenster (aan/uit): als aan, draaien batches alleen doordeweeks 17:00-07:00 en in het weekend,
    gelijk verdeeld over de resterende vensterkwartieren tot de deadline, en hooguit 90% van de capaciteit.
 4. Deadline-escalatie: een batch die het binnen de vensters niet meer redt, mag ook overdag draaien.
 5. Pre-emption: kritiek gaat altijd voor; een batch die daardoor stilvalt wordt gelogd.
 6. Spreiding: werk dat niet bij de eigen organisatie past, gaat naar de overheid met de laagste bezetting.
 7. Overflow: alleen openbare data mag naar de externe markt (één actor, onbeperkte capaciteit). Batch
    gaat alleen extern als de deadline in gevaar is. Persoonsgegevens blijven binnen het netwerk.
 8. Storing/uitval: capaciteit valt weg; het werk van die organisatie volgt de regels hierboven.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import mesa

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "vraag.csv.gz"
SLOT_S = 900
SLOTS_PER_DAY = 96
EPS = 1e-9
TIER_RANK = {"kritiek": 0, "interactief": 1, "batch": 2}

# Fictieve starterdata (data/network.yaml): GPU's x snelheid = referentie-GPU's per organisatie.
ORGANISATIES = {"ministerie": 6 * 1.0, "uitvoering": 12 * 1.25, "provincie": 4 * 1.0, "gemeenten": 2 * 1.0}
EXTERN_SNELHEID = 32 * 1.25  # alleen gebruikt om een doorlooptijd bij de externe markt te schatten


# ----------------------------------------------------------------------------------------------- L
@dataclass(frozen=True)
class Beleid:
    """Hefbomen. De standaardwaarden zijn de NULMETING (eigen inschatting, zie README)."""
    plafond: float = 1.0          # afnameplafond: deel van de capaciteit voor niet-kritiek werk
    batchvenster: bool = False    # batches uitstellen naar avond/nacht/weekend
    venster_start_u: int = 17
    venster_eind_u: int = 7
    batch_max_aandeel: float = 0.9   # regel 4 uit het document: batch hooguit 90% in het venster
    escalatie_drempel: float = 0.5   # aanname: escaleer als een batch >50% van de eigen capaciteit per
                                     # vensterkwartier nodig heeft om de deadline te halen

    @property
    def naam(self) -> str:
        return f"plafond {self.plafond:.0%}, batchvenster {'aan' if self.batchvenster else 'uit'}"


# ----------------------------------------------------------------------------------------------- X
@dataclass(frozen=True)
class Scenario:
    naam: str
    vraagfactor: float = 1.0                       # alle vraag x factor (aantal verzoeken en tokens)
    uitval: tuple[str, float, float] | None = None  # (organisatie, van dag, tot dag) capaciteit = 0
    piek: tuple[str, str, float] | None = None     # (organisatie, categorie, factor) werkdagen 08-20


def scenarios(horizon_dagen: int) -> dict[str, Scenario]:
    """Vier scenario's. Uitval: di-do in de week, de hele tweede week in de maand."""
    uitval = (1, 4) if horizon_dagen <= 7 else (7, 14)
    return {
        "S0 nulmeting": Scenario("S0 nulmeting"),
        "S1 uitval ministerie": Scenario("S1 uitval ministerie", uitval=("ministerie", *uitval)),
        "S2 druk (vraag x2)": Scenario("S2 druk (vraag x2)", vraagfactor=2.0),
        "S3 piek uitvoering": Scenario("S3 piek uitvoering", piek=("uitvoering", "interactief", 2.5)),
    }


# ------------------------------------------------------------------------------------------ agents
@dataclass(slots=True)
class Item:
    id: str
    org: str
    tier: str
    priority: int
    data_class: str
    arrival_s: float
    work: float
    tokens: float
    deadline_s: float | None = None
    remaining: float = field(init=False)
    escalated: bool = False
    completed_s: float | None = None
    last_slot_alloc: dict = field(default_factory=dict)

    def __post_init__(self):
        self.remaining = self.work

    @property
    def sort_key(self):
        return (TIER_RANK[self.tier], self.priority, self.arrival_s, self.work)


class Organisatie(mesa.Agent):
    """Een overheidsorganisatie met eigen GPU-capaciteit (referentie-GPU-seconden per kwartier)."""

    def __init__(self, model, naam: str, ref_gpus: float):
        super().__init__(model)
        self.naam, self.ref_gpus = naam, ref_gpus
        self.cap = self.used = self.used_batch = 0.0
        self.used_kritiek = 0.0

    def nieuwe_stap(self, uitgevallen: bool):
        self.cap = 0.0 if uitgevallen else self.ref_gpus * SLOT_S
        self.used = self.used_batch = self.used_kritiek = 0.0

    def ruimte(self, tier: str, beleid: Beleid, venster: bool) -> float:
        if tier == "kritiek":
            limit = self.cap
        elif tier == "batch" and beleid.batchvenster and venster:
            limit = min(beleid.plafond, beleid.batch_max_aandeel) * self.cap
        else:
            limit = beleid.plafond * self.cap
        return max(0.0, limit - self.used)


class ExterneMarkt(mesa.Agent):
    """Externe marktpartijen als één actor met onbeperkte capaciteit (aanname uit het document)."""

    def __init__(self, model):
        super().__init__(model)
        self.naam = "extern"


# ------------------------------------------------------------------------------------------- model
_CACHE: dict = {}


def lees_vraag(path: Path = DATA) -> list[dict]:
    if path not in _CACHE:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            _CACHE[path] = list(csv.DictReader(fh))
    return _CACHE[path]


class InferentieNetwerk(mesa.Model):
    def __init__(self, beleid: Beleid = Beleid(), scenario: Scenario = Scenario("S0 nulmeting"),
                 horizon_dagen: int = 7, data: Path = DATA, seed: int = 1):
        super().__init__(rng=seed)
        self.beleid, self.scen, self.horizon_dagen = beleid, scenario, horizon_dagen
        self.n_slots = horizon_dagen * SLOTS_PER_DAY
        self.slot = 0
        self.orgs = {n: Organisatie(self, n, g) for n, g in ORGANISATIES.items()}
        self.extern = ExterneMarkt(self)
        rows = lees_vraag(data)
        self.start = dt.datetime.fromisoformat(rows[0]["date"])
        self.aankomst = defaultdict(list)
        for r in rows:
            day = (dt.date.fromisoformat(r["date"]) - self.start.date()).days
            if day >= horizon_dagen:
                break
            self.aankomst[day * SLOTS_PER_DAY + int(r["slot"])].append(r)
        # Venster per kwartier, plus het aantal (venster)kwartieren dat nog volgt: voor de batchverdeling.
        self.venster = [self._in_venster(s) for s in range(self.n_slots + 30 * SLOTS_PER_DAY)]
        self.venster_cum = [0]
        for v in self.venster:
            self.venster_cum.append(self.venster_cum[-1] + v)
        self.pending: list[Item] = []
        self.done: list[Item] = []
        self.ts = defaultdict(list)       # tijdreeksen per kwartier
        self.preemptions: list[dict] = []
        self.tokens_bij = defaultdict(float)  # verwerkte tokens per uitvoerder ('extern' apart)
        self.tokens_gedeeld = 0.0             # tokens uitgevoerd door een ándere overheid

    # -- hulpfuncties --------------------------------------------------------------------------------
    def _in_venster(self, s: int) -> bool:
        moment = self.start + dt.timedelta(seconds=s * SLOT_S)
        if moment.weekday() >= 5:
            return True
        u = moment.hour
        return u >= self.beleid.venster_start_u or u < self.beleid.venster_eind_u

    def _vensterslots(self, van: int, tot_s: float) -> int:
        """Aantal kwartieren vanaf `van` vóór de deadline waarin de batch mag draaien."""
        tot = min(len(self.venster), max(van, int(tot_s // SLOT_S)))
        if not self.beleid.batchvenster:
            return max(0, tot - van)
        return self.venster_cum[tot] - self.venster_cum[van]

    def _maak_item(self, r: dict) -> Item:
        f = self.scen.vraagfactor
        if self.scen.piek:
            org, tier, factor = self.scen.piek
            moment = self.start + dt.timedelta(seconds=self.slot * SLOT_S)
            if r["org"] == org and r["tier"] == tier and moment.weekday() < 5 and 8 <= moment.hour < 20:
                f *= factor
        deadline = None
        if r["deadline"]:
            deadline = (dt.datetime.fromisoformat(r["deadline"]) - self.start).total_seconds()
        return Item(id=r["workload_id"], org=r["org"], tier=r["tier"], priority=int(r["priority"]),
                    data_class=r["data_class"], arrival_s=self.slot * SLOT_S,
                    work=float(r["ref_gpu_seconds"]) * f,
                    tokens=(int(r["tokens_in"]) + int(r["tokens_out"])) * f, deadline_s=deadline)

    def _vraag_deze_stap(self, it: Item, now_s: float) -> float:
        """Hoeveel werk een item deze stap wil. Batch: gelijk verdeeld tot de deadline (regel 3/4)."""
        if it.tier != "batch":
            return it.remaining
        left = self._vensterslots(self.slot, it.deadline_s)
        nominaal = self.orgs[it.org].ref_gpus * SLOT_S
        if not it.escalated and (left == 0 or it.remaining / left > self.beleid.escalatie_drempel * nominaal):
            it.escalated = True
        if not self.beleid.batchvenster:
            return it.remaining  # zo snel mogelijk: het naïeve gedrag van de nulmeting
        if it.escalated:
            alle = max(1, int(it.deadline_s // SLOT_S) - self.slot)
            return it.remaining if now_s >= it.deadline_s else it.remaining / alle
        if not self.venster[self.slot]:
            return 0.0
        return it.remaining / max(1, left)

    # -- één kwartier --------------------------------------------------------------------------------
    def step(self):
        now = self.slot * SLOT_S
        uit = self.scen.uitval
        dag = self.slot / SLOTS_PER_DAY
        for o in self.orgs.values():
            o.nieuwe_stap(bool(uit and o.naam == uit[0] and uit[1] <= dag < uit[2]))
        for r in self.aankomst.get(self.slot, []):
            self.pending.append(self._maak_item(r))
        self.pending.sort(key=lambda i: i.sort_key)
        venster = self.beleid.batchvenster and self.venster[self.slot]
        extern_work = extern_tokens = 0.0
        tier_used = defaultdict(float)
        for it in self.pending:
            want = min(it.remaining, self._vraag_deze_stap(it, now))
            if want <= EPS:
                if it.tier == "batch" and it.last_slot_alloc:
                    it.last_slot_alloc = {}
                continue
            alloc, finish = {}, now
            # eigen organisatie eerst, dan de overheid met de laagste bezetting (regel 6)
            others = sorted((o for o in self.orgs.values() if o.naam != it.org and o.cap > 0),
                            key=lambda o: o.used / o.cap)
            for o in [self.orgs[it.org], *others]:
                if want <= EPS:
                    break
                piece = min(want, o.ruimte(it.tier, self.beleid, venster))
                if piece <= EPS:
                    continue
                o.used += piece
                if it.tier == "batch":
                    o.used_batch += piece
                if it.tier == "kritiek":
                    o.used_kritiek += piece
                finish = max(finish, now + o.used / (o.ref_gpus))
                alloc[o.naam] = piece
                want -= piece
            # overflow naar de externe markt: alleen openbaar, batch alleen bij deadlinegevaar (regel 7)
            if want > EPS and it.data_class == "openbaar" and (it.tier != "batch" or it.escalated):
                alloc["extern"] = want
                extern_work += want
                finish = max(finish, now + want / EXTERN_SNELHEID)
                want = 0.0
            # pre-emption (regel 5): batch liep vorig kwartier, nu niet meer terwijl kritiek daar draaide
            if it.tier == "batch":
                for org in it.last_slot_alloc:
                    if org in self.orgs and org not in alloc and self.orgs[org].used_kritiek > 0:
                        self.preemptions.append({"tijd_s": now, "batch": it.id, "organisatie": org,
                                                 "oorzaak": "kritiek werk", "opnieuw_ref_gpu_s": 0.0})
                it.last_slot_alloc = alloc
            for org, piece in alloc.items():
                tok = it.tokens * piece / it.work
                self.tokens_bij[org] += tok
                tier_used[it.tier] += piece if org != "extern" else 0.0
                if org == "extern":
                    extern_tokens += tok
                elif org != it.org:
                    self.tokens_gedeeld += tok
                it.remaining -= piece
            if it.remaining <= EPS * max(1.0, it.work):
                it.remaining, it.completed_s = 0.0, min(finish, now + SLOT_S)
        still = []
        for it in self.pending:
            (self.done if it.completed_s is not None else still).append(it)
        self.pending = still
        cap = sum(o.cap for o in self.orgs.values())
        used = sum(o.used for o in self.orgs.values())
        self.ts["tijd"].append(self.start + dt.timedelta(seconds=now))
        self.ts["gpu_gebruik_pct"].append(100 * used / cap if cap else 0.0)
        self.ts["gpu_gebruik_t.o.v._nominaal_pct"].append(
            100 * used / (sum(ORGANISATIES.values()) * SLOT_S))
        for o in self.orgs.values():
            self.ts[f"gebruik_{o.naam}_pct"].append(100 * o.used / (o.ref_gpus * SLOT_S))
        for t in TIER_RANK:
            self.ts[f"gebruik_{t}_pct"].append(100 * tier_used[t] / cap if cap else 0.0)
        self.ts["extern_tokens"].append(extern_tokens)
        self.ts["wachtrij_tokens"].append(sum(i.tokens * i.remaining / i.work for i in self.pending))
        self.slot += 1

    def run(self):
        for _ in range(self.n_slots):
            self.step()
        return self

    # -- M: metrics ----------------------------------------------------------------------------------
    def metrics(self) -> dict:
        g = self.ts["gpu_gebruik_t.o.v._nominaal_pct"]
        mean = sum(g) / len(g)

        def wacht(tier):  # tokengewogen doorlooptijd (aankomst tot klaar) in seconden
            its = [i for i in self.done if i.tier == tier]
            tok = sum(i.tokens for i in its)
            return sum((i.completed_s - i.arrival_s) * i.tokens for i in its) / tok if tok else 0.0

        end_s = self.n_slots * SLOT_S
        batches = [i for i in self.done + self.pending if i.tier == "batch"]
        gemist = [i for i in batches if (i.completed_s is not None and i.completed_s > i.deadline_s + 1)
                  or (i.completed_s is None and i.deadline_s < end_s)]
        total_tokens = sum(self.tokens_bij.values())
        open_niet_batch = sum(i.tokens * i.remaining / i.work for i in self.pending if i.tier != "batch")
        return {
            "piek_t.o.v._gemiddelde_pct": 100 * max(g) / mean if mean else 0.0,
            "piekbelasting_pct": max(g),
            "wachttijd_kritiek_s": wacht("kritiek"),
            "wachttijd_interactief_min": wacht("interactief") / 60,
            "gemiste_batch_deadlines": len(gemist),
            "gemiste_batch_deadlines_tokens": sum(i.tokens for i in gemist),
            "aandeel_extern_tokens_pct": 100 * self.tokens_bij["extern"] / total_tokens if total_tokens else 0.0,
            "benutting_eigen_capaciteit_pct": mean,
            "aandeel_andere_overheid_tokens_pct": 100 * self.tokens_gedeeld / total_tokens if total_tokens else 0.0,
            "pre_emptions": len(self.preemptions),
            "open_tokens_einde_kritiek_interactief": open_niet_batch,
        }
