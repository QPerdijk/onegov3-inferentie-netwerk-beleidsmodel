"""Beleidsmodel voor de LLM-picker: gedeelde GPU-capaciteit tussen vier overheden (GESIMULEERD).

Opgezet volgens XLRM:
  X  externe factoren   -> Scenario (vraagfactor, uitval, piek bij één organisatie)
  L  hefbomen           -> Beleid (headroom, batchvenster, groottebeleid)
  R  relaties           -> de regels van de picker in InferentieNetwerk.step()
  M  metrics            -> InferentieNetwerk.metrics()

Tijdstap: één kwartier (900 s). Horizon: een week of een maand. Capaciteit en werk in referentie-GPU-
seconden; volumes in tokens (tokens_in + tokens_out).

Regels van de picker:
 1. Volgorde: categorie (kritiek, interactief, batch), dan prioriteit 1-3, dan (groottebeleid) de
    grootteklasse van de prompt, dan aankomst (FIFO).
 2. Interactief (chat) wordt direct verwerkt en mag alleen door kritiek worden ingehaald. De eigen chat
    en kritiek mogen 100% van de eigen capaciteit gebruiken.
 3. Headroom: batchwerk, en werk dat een organisatie voor ánderen uitvoert, vult hooguit (1 - headroom)
    van de capaciteit. De rest blijft vrij voor eigen chat en kritiek.
 4. Batchvenster (aan/uit): batches alleen doordeweeks 17:00-07:00 en in het weekend, gelijk verdeeld
    over de resterende vensterkwartieren tot de deadline, hooguit 90% van de capaciteit.
 5. Deadline-escalatie: een batch die het in de vensters niet meer redt, mag ook overdag draaien.
 6. Pre-emption: kritiek gaat altijd voor; een batch die daardoor stilvalt wordt gelogd.
 7. Spreiding: past werk niet bij de eigen organisatie, dan naar de overheid met de laagste bezetting
    die het model (klein/middel/groot/embedding), de dataklasse en de categorie aanbiedt
    (abm/aanbieders.csv). Gemeenten hebben geen `middel`: hun chat draait altijd bij een ander.
 8. Overflow naar twee externe actoren met eindige capaciteit (abm/aanbieders.csv): eerst onderzoek-ai
    (alleen batch, niet 08-20 uur, kostprijs), dan eu-cloud (alles, EUR 4,50 per GPU-uur). Alleen
    openbare data mag extern; `bijzonder` blijft bij de eigen organisatie. Batch alleen extern als de
    deadline in gevaar is.
 9. Uitval: capaciteit valt weg; het werk van die organisatie volgt de regels hierboven.
    Referentie "geen delen" (Beleid.delen=False): regel 7 vervalt, werk blijft bij de eigen organisatie of
    gaat (als de dataklasse het toestaat) naar extern.
10. Kosten: wie werk laat uitvoeren betaalt per GPU-uur van de uitvoerder: overheid en onderzoek-ai
    EUR 0,15 + 1,00 (kostprijs), eu-cloud EUR 4,50 (demo-aannames uit abm/aanbieders.csv).

Wachttijd van een verzoek (kritiek en interactief): verzoeken komen verspreid binnen het kwartier aan.
Wordt een verzoek in zijn aankomstkwartier bediend, dan is de doorlooptijd de rekentijd van één prompt
plus wachten in de rij van de GPU's, geschat met de M/M/c-benadering van Sakasegawa bij de bezetting
van dat kwartier. Schuift het door naar een later kwartier, dan komt daar k x 900 - 450 s bij.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import math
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

ALLE_DATA = ("openbaar", "intern", "vertrouwelijk")
ALLE_CAT = ("kritiek", "interactief", "batch")


@dataclass(frozen=True)
class Spec:
    """Aanbieder zoals in abm/aanbieders.csv (fictief)."""
    soort: str                 # overheid, onderzoek, commercieel
    gpus: int
    snelheid: float
    modellen: tuple
    data: tuple = ALLE_DATA
    categorie: tuple = ALLE_CAT
    dicht_van_tot: tuple | None = None   # uren waarin niet beschikbaar
    eur_per_gpu_uur: float = 0.15 + 1.00


AANBIEDERS = {
    "ministerie": Spec("overheid", 6, 1.0, ("klein", "middel", "embedding")),
    "uitvoering": Spec("overheid", 12, 1.25, ("klein", "middel", "groot", "embedding")),
    "provincie": Spec("overheid", 4, 1.0, ("klein", "middel", "embedding")),
    "gemeenten": Spec("overheid", 2, 1.0, ("klein", "embedding"), data=("openbaar", "intern"),
                      categorie=("interactief", "batch")),
    "onderzoek-ai": Spec("onderzoek", 16, 1.5, ("klein", "middel", "groot"), data=("openbaar", "intern"),
                         categorie=("batch",), dicht_van_tot=(8, 20)),
    "eu-cloud": Spec("commercieel", 32, 1.25, ("klein", "middel", "groot", "embedding"),
                     data=("openbaar", "intern"), eur_per_gpu_uur=4.50),
}
ORGANISATIES = {n: (a.gpus, a.snelheid) for n, a in AANBIEDERS.items() if a.soort == "overheid"}
EXTERN = [n for n, a in AANBIEDERS.items() if a.soort != "overheid"]   # in volgorde: goedkoopste eerst
NOMINAAL = sum(g * s for g, s in ORGANISATIES.values())  # 27 referentie-GPU's bij de overheden
EXTERN_MAG = ("openbaar",)    # besluit: alleen openbare data naar externe partijen (spec staat ook intern toe)
OVERDRACHT_S = {"overheid": 0.5, "extern": 1.0}   # aanname: netwerkvertraging bij uitvoering elders
NORM_S = {"kritiek": 5.0, "interactief": 10.0}    # kritiek: document; interactief: aanname "vrijwel direct"
GROOTTEKLASSE = (2_000, 8_000)  # tokens per prompt: klein <= 2.000 < middel <= 8.000 < groot
KLEINE_BATCH_S = 2 * 3600       # batch kleiner dan 2 referentie-GPU-uur telt als klein
GROOTTEBELEID = ("geen", "klein eerst", "klein eerst + kleine batch direct")


# ----------------------------------------------------------------------------------------------- L
@dataclass(frozen=True)
class Beleid:
    """Hefbomen. De standaardwaarden zijn de NULMETING (eigen inschatting, zie README)."""
    headroom: float = 0.0         # deel van de capaciteit dat vrij blijft van batch en werk voor anderen
    batchvenster: bool = False    # batches uitstellen naar avond/nacht/weekend
    grootte: int = 0              # index in GROOTTEBELEID
    venster_start_u: int = 17
    venster_eind_u: int = 7
    batch_max_aandeel: float = 0.9
    escalatie_drempel: float = 0.5   # aanname: escaleer als een batch >50% van de eigen capaciteit per
                                     # vensterkwartier nodig heeft om de deadline te halen
    delen: bool = True               # False = "ieder voor zich": geen werk naar andere overheden
                                     # (referentie zonder samenwerking; extern blijft volgens de dataregels)

    @property
    def naam(self) -> str:
        if not self.delen:
            return "geen delen (ieder voor zich)"
        return (f"headroom {self.headroom:.0%}, venster {'aan' if self.batchvenster else 'uit'}, "
                f"{GROOTTEBELEID[self.grootte]}")

    @property
    def kort(self) -> str:
        if not self.delen:
            return "geen delen"
        g = ["FIFO", "klein1e", "klein1e+batch"][self.grootte]
        return f"H{self.headroom * 100:.0f} | {'venster' if self.batchvenster else '-'} | {g}"


# ----------------------------------------------------------------------------------------------- X
@dataclass(frozen=True)
class Scenario:
    naam: str
    vraagfactor: float = 1.0
    uitval: tuple[str, float, float] | None = None  # (organisatie, van dag, tot dag)
    piek: tuple[str, str, float] | None = None     # (organisatie, categorie, factor) werkdagen 08-20
    extra_gpus: tuple = ()                         # ((organisatie, aantal), ...) extra capaciteit
    extra_modellen: tuple = ()                     # ((organisatie, modelklasse), ...) bv. gemeenten middel


def scenarios(horizon_dagen: int) -> dict[str, Scenario]:
    uitval = (1, 4) if horizon_dagen <= 7 else (7, 14)
    return {
        "S0 nulmeting": Scenario("S0 nulmeting"),
        "S1 uitval ministerie": Scenario("S1 uitval ministerie", uitval=("ministerie", *uitval)),
        "S2 aangifte (chat uitv. x1,5)": Scenario("S2 aangifte (chat uitv. x1,5)",
                                                  piek=("uitvoering", "interactief", 1.5)),
        "S3 druk (vraag x2)": Scenario("S3 druk (vraag x2)", vraagfactor=2.0),
    }


# ------------------------------------------------------------------------------------------ agents
@dataclass(slots=True)
class Item:
    id: str
    org: str
    tier: str
    priority: int
    data_class: str
    model_class: str
    arrival_s: float
    work: float
    tokens: float
    requests: int
    deadline_s: float | None = None
    job: "Opdracht | None" = None
    remaining: float = field(init=False)
    escalated: bool = False
    completed_s: float | None = None
    last_slot_alloc: dict = field(default_factory=dict)

    def __post_init__(self):
        self.remaining = self.work

    @property
    def prompt_tokens(self) -> float:
        return self.tokens / self.requests

    @property
    def grootteklasse(self) -> int:
        if self.tier == "batch":
            return 0 if self.job.work < KLEINE_BATCH_S else 2
        t = self.prompt_tokens
        return 0 if t <= GROOTTEKLASSE[0] else (1 if t <= GROOTTEKLASSE[1] else 2)


@dataclass(slots=True)
class Opdracht:
    """Een batchopdracht, opgeknipt in stukken (Items) van hooguit 1 referentie-GPU-uur."""
    id: str
    org: str
    deadline_s: float
    work: float = 0.0
    remaining: float = 0.0
    escalated: bool = False
    stukken: list = field(default_factory=list)

    @property
    def completed_s(self):
        if any(s.completed_s is None for s in self.stukken):
            return None
        return max(s.completed_s for s in self.stukken)


class Aanbieder(mesa.Agent):
    """Een aanbieder van GPU-capaciteit: een overheid (ook vrager) of een externe partij."""

    def __init__(self, model, naam: str, spec: Spec, extra_gpus: int = 0, extra_modellen=()):
        super().__init__(model)
        self.naam, self.spec = naam, spec
        self.gpus, self.snelheid = spec.gpus + extra_gpus, spec.snelheid
        self.modellen = set(spec.modellen) | set(extra_modellen)
        self.ref_gpus = self.gpus * self.snelheid
        self.cap = self.used = self.used_kritiek = self.used_batch = 0.0

    @property
    def overheid(self) -> bool:
        return self.spec.soort == "overheid"

    def nieuwe_stap(self, uitgevallen: bool, uur: int):
        dicht = self.spec.dicht_van_tot and self.spec.dicht_van_tot[0] <= uur < self.spec.dicht_van_tot[1]
        self.cap = 0.0 if (uitgevallen or dicht) else self.ref_gpus * SLOT_S
        self.used = self.used_kritiek = self.used_batch = 0.0

    def mag(self, it: Item) -> bool:
        """Aanbod en acceptatieregels: model, categorie, dataklasse; bijzonder alleen bij de eigen organisatie."""
        if it.org == self.naam:
            return it.model_class in self.modellen
        if it.data_class == "bijzonder":
            return False
        if not self.overheid and it.data_class not in EXTERN_MAG:
            return False
        return (it.model_class in self.modellen and it.tier in self.spec.categorie
                and it.data_class in self.spec.data)

    def ruimte(self, it: Item, beleid: Beleid, venster: bool) -> float:
        eigen = it.org == self.naam
        if not self.overheid:
            return max(0.0, self.cap - self.used)
        if it.tier == "kritiek" or (it.tier == "interactief" and eigen):
            limit = self.cap
        elif it.tier == "batch" and beleid.batchvenster and venster:
            limit = min(1 - beleid.headroom, beleid.batch_max_aandeel) * self.cap
        else:  # batch, of chat van een andere organisatie
            limit = (1 - beleid.headroom) * self.cap
        return max(0.0, limit - self.used)

    def rij_wachttijd(self, tau: float, tier: str) -> float:
        """Sakasegawa (1977): wachttijd in een M/M/c-rij met c GPU's en bezetting rho.

        Kritiek mag een lopende batch afbreken (pre-emption) en ziet dus alleen kritiek en chat als
        bezetting. Chat mag een lopende batch niet afbreken en ziet de hele bezetting, ook batch.
        """
        if self.cap <= 0:
            return 0.0
        last = self.used - self.used_batch if tier == "kritiek" else self.used
        rho = min(last / self.cap, 0.99)
        c = self.gpus
        return tau * rho ** (math.sqrt(2 * (c + 1)) - 1) / (c * (1 - rho))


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
        extra = dict(scenario.extra_gpus)
        modellen = defaultdict(list)
        for o, mc in scenario.extra_modellen:
            modellen[o].append(mc)
        self.aanbieders = {n: Aanbieder(self, n, sp, extra.get(n, 0), modellen[n]) for n, sp in AANBIEDERS.items()}
        self.orgs = {n: a for n, a in self.aanbieders.items() if a.overheid}
        self.extern = [self.aanbieders[n] for n in EXTERN]
        self.nominaal = sum(o.ref_gpus for o in self.orgs.values())
        rows = lees_vraag(data)
        self.start = dt.datetime.fromisoformat(rows[0]["date"])
        self.aankomst = defaultdict(list)
        for r in rows:
            day = (dt.date.fromisoformat(r["date"]) - self.start.date()).days
            if day >= horizon_dagen:
                break
            self.aankomst[day * SLOTS_PER_DAY + int(r["slot"])].append(r)
        self.venster = [self._in_venster(s) for s in range(self.n_slots + 30 * SLOTS_PER_DAY)]
        self.venster_cum = [0]
        for v in self.venster:
            self.venster_cum.append(self.venster_cum[-1] + v)
        self.pending: list[Item] = []
        self.done: list[Item] = []
        self.jobs: dict[str, Opdracht] = {}
        self.ts = defaultdict(list)
        self.preemptions: list[dict] = []
        self.tokens_bij = defaultdict(float)
        self.tokens_gedeeld = 0.0
        self.gpu_uur = defaultdict(float)     # (vrager, uitvoerder) -> echte GPU-uren
        self.wacht = {"kritiek": [], "interactief": []}   # (wachttijd s, tokens, dag, org) per bediend stuk
        self.zonder_headroom = 0          # aantal organisatie-kwartieren boven 90% bezetting
        self.vol_per_org = defaultdict(int)   # idem, per organisatie
        self.kwartieren_per_org = defaultdict(int)
        self.tokens_paar = defaultdict(float)  # (vrager, uitvoerder) -> tokens
        self.org_kwartieren = 0
        self.max_achterstand = 0.0        # grootste onverwerkte chat+kritiek na een kwartier (ref-GPU-s)

    # -- hulpfuncties --------------------------------------------------------------------------------
    def _in_venster(self, s: int) -> bool:
        moment = self.start + dt.timedelta(seconds=s * SLOT_S)
        if moment.weekday() >= 5:
            return True
        return moment.hour >= self.beleid.venster_start_u or moment.hour < self.beleid.venster_eind_u

    def _vensterslots(self, van: int, tot_s: float) -> int:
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
        job = None
        if r["deadline"]:
            deadline = (dt.datetime.fromisoformat(r["deadline"]) - self.start).total_seconds()
            job = self.jobs.get(r["batch_id"])
            if job is None:
                job = self.jobs[r["batch_id"]] = Opdracht(r["batch_id"], r["org"], deadline)
        it = Item(id=r["workload_id"], org=r["org"], tier=r["tier"], priority=int(r["priority"]),
                  data_class=r["data_class"], model_class=r["model_class"], arrival_s=self.slot * SLOT_S,
                  work=float(r["ref_gpu_seconds"]) * f, tokens=(int(r["tokens_in"]) + int(r["tokens_out"])) * f,
                  requests=max(1, round(int(r["requests"]) * f)), deadline_s=deadline, job=job)
        if job is not None:
            job.work += it.work
            job.remaining += it.work
            job.stukken.append(it)
        return it

    def _sorteer(self, it: Item, now: float):
        """Regel 1. Groottebeleid: kleinere prompts eerst binnen categorie en prioriteit. Veroudering:
        wat al een kwartier wacht, verliest zijn grootteachterstand (geen verhongering van grote prompts)."""
        klasse = 0
        if self.beleid.grootte >= 1 and it.arrival_s >= now:
            klasse = it.grootteklasse
        return (TIER_RANK[it.tier], it.priority, klasse, it.arrival_s, it.id)

    def _job_quotum(self, job: Opdracht, now_s: float) -> float:
        """Hoeveel referentie-GPU-seconden een batchopdracht dit kwartier wil (regels 4 en 5)."""
        left = self._vensterslots(self.slot, job.deadline_s)
        nominaal = self.orgs[job.org].ref_gpus * SLOT_S
        if not job.escalated and (left == 0 or job.remaining / left > self.beleid.escalatie_drempel * nominaal):
            job.escalated = True
        if not self.beleid.batchvenster:
            return job.remaining
        if self.beleid.grootte == 2 and job.work < KLEINE_BATCH_S:
            return job.remaining  # kleine batch direct, binnen de headroom
        if job.escalated:
            alle = max(1, int(job.deadline_s // SLOT_S) - self.slot)
            return job.remaining if now_s >= job.deadline_s else job.remaining / alle
        if not self.venster[self.slot]:
            return 0.0
        return job.remaining / max(1, left)

    def _kandidaten(self, it: Item):
        """Regels 7 en 8: eigen organisatie, dan andere overheden (laagste bezetting), dan extern."""
        eigen = [self.orgs[it.org]] if self.orgs[it.org].mag(it) and self.orgs[it.org].cap > 0 else []
        others = sorted((o for o in self.orgs.values() if o.naam != it.org and o.cap > 0 and o.mag(it)),
                        key=lambda o: o.used / o.cap) if self.beleid.delen else []
        ext = []
        if it.tier != "batch" or it.job.escalated:
            ext = [a for a in self.extern if a.cap > 0 and a.mag(it)]
        return [*eigen, *others, *ext]

    # -- één kwartier --------------------------------------------------------------------------------
    def step(self):
        now = self.slot * SLOT_S
        uit = self.scen.uitval
        dag = self.slot / SLOTS_PER_DAY
        uur = (self.start + dt.timedelta(seconds=now)).hour
        for a in self.aanbieders.values():
            a.nieuwe_stap(bool(uit and a.naam == uit[0] and uit[1] <= dag < uit[2]), uur)
        for r in self.aankomst.get(self.slot, []):
            self.pending.append(self._maak_item(r))
        self.pending.sort(key=lambda i: self._sorteer(i, now))
        quotum = {j.id: self._job_quotum(j, now) for j in {i.job.id: i.job for i in self.pending if i.job}.values()}
        venster = self.beleid.batchvenster and self.venster[self.slot]
        extern_tokens = 0.0
        extern_org = defaultdict(float)   # ref-GPU-seconden extern ingekocht, per vragende organisatie
        tier_used = defaultdict(float)
        bediend = []  # (item, uitvoerder, tokens) voor de wachttijd, na afloop van het kwartier
        for it in self.pending:
            want = it.remaining if it.job is None else min(it.remaining, quotum[it.job.id])
            if want <= EPS:
                if it.tier == "batch":
                    it.last_slot_alloc = {}
                continue
            alloc, finish = {}, now
            for a in self._kandidaten(it):
                if want <= EPS:
                    break
                piece = min(want, a.ruimte(it, self.beleid, venster))
                if piece <= EPS:
                    continue
                a.used += piece
                if it.tier == "kritiek":
                    a.used_kritiek += piece
                if it.tier == "batch":
                    a.used_batch += piece
                finish = max(finish, now + a.used / a.ref_gpus)
                alloc[a.naam] = piece
                want -= piece
            if it.tier == "batch":
                for org in it.last_slot_alloc:
                    if org in self.orgs and org not in alloc and self.orgs[org].used_kritiek > 0:
                        self.preemptions.append({"tijd_s": now, "batch": it.id, "organisatie": org,
                                                 "oorzaak": "kritiek werk", "opnieuw_ref_gpu_s": 0.0})
                it.last_slot_alloc = alloc
            for org, piece in alloc.items():
                a = self.aanbieders[org]
                tok = it.tokens * piece / it.work
                self.tokens_bij[org] += tok
                self.tokens_paar[(it.org, org)] += tok
                self.gpu_uur[(it.org, org)] += piece / a.snelheid / 3600
                if a.overheid:
                    tier_used[it.tier] += piece
                    if org != it.org:
                        self.tokens_gedeeld += tok
                else:
                    extern_tokens += tok
                    extern_org[it.org] += piece
                if it.tier in self.wacht:
                    bediend.append((it, org, tok))
                it.remaining -= piece
                if it.job is not None:
                    it.job.remaining -= piece
                    quotum[it.job.id] -= piece
            if it.remaining <= EPS * max(1.0, it.work):
                it.remaining, it.completed_s = 0.0, min(finish, now + SLOT_S)
        # Wachttijd per bediend stuk, met de bezetting zoals die na dit kwartier bekend is.
        for it, org, tok in bediend:
            k = (now - it.arrival_s) / SLOT_S
            a = self.aanbieders[org]
            tau = it.work / it.requests / a.snelheid
            w = tau + a.rij_wachttijd(tau, it.tier)
            if org != it.org:
                w += OVERDRACHT_S["overheid" if a.overheid else "extern"]
            if k > 0:
                w += k * SLOT_S - SLOT_S / 2
            self.wacht[it.tier].append((w, tok, int(it.arrival_s // 86400), it.org))
        still = []
        for it in self.pending:
            (self.done if it.completed_s is not None else still).append(it)
        self.pending = still
        self.max_achterstand = max(self.max_achterstand,
                                   sum(i.remaining for i in self.pending if i.tier != "batch"))
        cap = sum(o.cap for o in self.orgs.values())
        used = sum(o.used for o in self.orgs.values())
        for o in self.orgs.values():
            if o.cap > 0:
                self.org_kwartieren += 1
                self.zonder_headroom += o.used > 0.9 * o.cap
                self.kwartieren_per_org[o.naam] += 1
                self.vol_per_org[o.naam] += o.used > 0.9 * o.cap
        self.ts["tijd"].append(self.start + dt.timedelta(seconds=now))
        self.ts["gpu_gebruik_pct"].append(100 * used / cap if cap else 0.0)
        self.ts["gpu_gebruik_t.o.v._nominaal_pct"].append(100 * used / (self.nominaal * SLOT_S))
        for a in self.aanbieders.values():
            self.ts[f"gebruik_{a.naam}_pct"].append(100 * a.used / (a.ref_gpus * SLOT_S))
        for t in TIER_RANK:
            self.ts[f"gebruik_{t}_nominaal_pct"].append(100 * tier_used[t] / (self.nominaal * SLOT_S))
        self.ts["extern_tokens"].append(extern_tokens)
        for o in self.orgs:   # gemiddeld aantal referentie-GPU's dat extern draait voor deze organisatie
            self.ts[f"extern_{o}_ref_gpus"].append(extern_org[o] / SLOT_S)
        self.ts["wachtrij_tokens"].append(sum(i.tokens * i.remaining / i.work for i in self.pending))
        self.slot += 1

    def run(self):
        for _ in range(self.n_slots):
            self.step()
        return self

    # -- M: metrics ----------------------------------------------------------------------------------
    @staticmethod
    def gewogen_percentiel(samples, q):
        if not samples:
            return 0.0
        s = sorted(samples)
        tot = sum(x[1] for x in s)
        acc = 0.0
        for w, t, *_ in s:
            acc += t
            if acc >= q * tot:
                return w
        return s[-1][0]

    def onbediend(self, tier, org=None):
        """Werk dat aan het eind van de run nog openstaat en al langer wacht dan de norm.

        Telt mee als 'te laat' (wachttijd = tijd tot het eind van de run). Zonder deze correctie
        zou chat die nergens terecht kan (bijv. bij "geen delen") uit de noemer verdwijnen.
        """
        end_s = self.n_slots * SLOT_S
        return [(end_s - it.arrival_s, it.tokens * it.remaining / it.work, int(it.arrival_s // 86400), it.org)
                for it in self.pending if it.tier == tier and (org is None or it.org == org)
                and end_s - it.arrival_s > NORM_S[tier]]

    def wachttijd_stats(self, tier, org=None):
        s = [x for x in self.wacht[tier] if org is None or x[3] == org] + self.onbediend(tier, org)
        tot = sum(x[1] for x in s)
        gem = sum(w * t for w, t, *_ in s) / tot if tot else 0.0
        binnen = sum(t for w, t, *_ in s if w <= NORM_S[tier]) / tot * 100 if tot else 100.0
        return gem, self.gewogen_percentiel(s, 0.95), binnen

    def gemiste_opdrachten(self) -> list[Opdracht]:
        end_s = self.n_slots * SLOT_S
        return [j for j in self.jobs.values() if (j.completed_s is not None and j.completed_s > j.deadline_s + 1)
                or (j.completed_s is None and j.deadline_s < end_s)]

    def kosten(self) -> dict:
        """Kosten in euro per vragende organisatie, naar soort uitvoerder (regel 10)."""
        uit = {o: {"eigen": 0.0, "andere overheid": 0.0, "onderzoek-ai": 0.0, "eu-cloud": 0.0} for o in self.orgs}
        for (vrager, doener), uren in self.gpu_uur.items():
            eur = uren * self.aanbieders[doener].spec.eur_per_gpu_uur
            soort = "eigen" if vrager == doener else ("andere overheid" if doener in self.orgs else doener)
            uit[vrager][soort] += eur
        return uit

    def metrics_per_org(self) -> dict:
        """Dezelfde metrics per organisatie: {metric: {organisatie: waarde}}.

        Bezetting = gebruik van de eigen GPU's (ook door werk van anderen) t.o.v. de eigen capaciteit.
        Dienstverlening (chat, kritiek, deadlines, extern, kosten) = voor het werk dat de organisatie vraagt.
        """
        uit = defaultdict(dict)
        kosten = self.kosten()
        end_s = self.n_slots * SLOT_S
        gemist = self.gemiste_opdrachten()
        for o in self.orgs:
            g = sorted(self.ts[f"gebruik_{o}_pct"])
            uit["bezetting_gem_pct"][o] = sum(g) / len(g)
            uit["bezetting_p95_pct"][o] = g[int(0.95 * (len(g) - 1))]
            uit["bezetting_piek_pct"][o] = g[-1]
            uit["kwartieren_vol_pct"][o] = 100 * self.vol_per_org[o] / max(1, self.kwartieren_per_org[o])
            uit["chat_binnen_10s_pct"][o] = self.wachttijd_stats("interactief", o)[2]
            uit["chat_p95_s"][o] = self.wachttijd_stats("interactief", o)[1]
            uit["kritiek_binnen_5s_pct"][o] = self.wachttijd_stats("kritiek", o)[2]
            uit["gemiste_deadlines"][o] = sum(1 for j in gemist if j.org == o)
            gevraagd = sum(v for (a, _), v in self.tokens_paar.items() if a == o)
            elders = sum(v for (a, b), v in self.tokens_paar.items() if a == o and b != o and b in self.orgs)
            extern = sum(v for (a, b), v in self.tokens_paar.items() if a == o and b in EXTERN)
            uit["tokens_bij_andere_overheid_pct"][o] = 100 * elders / gevraagd if gevraagd else 0.0
            uit["tokens_extern_pct"][o] = 100 * extern / gevraagd if gevraagd else 0.0
            voor_anderen = sum(u for (a, b), u in self.gpu_uur.items() if b == o and a != o)
            door_anderen = sum(u for (a, b), u in self.gpu_uur.items() if a == o and b != o and b in self.orgs)
            uit["netto_uitgeleend_gpu_uur"][o] = voor_anderen - door_anderen
            uit["kosten_eur"][o] = sum(kosten[o].values())
        return dict(uit)

    def metrics(self) -> dict:
        g = self.ts["gpu_gebruik_t.o.v._nominaal_pct"]
        mean = sum(g) / len(g)
        kantoor = [v for t, v in zip(self.ts["tijd"], g) if t.weekday() < 5 and 8 <= t.hour < 18]
        k_gem, k_p95, k_binnen = self.wachttijd_stats("kritiek")
        i_gem, i_p95, i_binnen = self.wachttijd_stats("interactief")
        total = sum(self.tokens_bij.values())
        extern = sum(self.tokens_bij[n] for n in EXTERN)
        kosten = self.kosten()
        return {
            "piekbelasting_pct": max(g),
            "p95_belasting_pct": sorted(g)[int(0.95 * (len(g) - 1))],
            "piek_t.o.v._gemiddelde_pct": 100 * max(g) / mean if mean else 0.0,
            "kwartieren_zonder_headroom_pct": 100 * self.zonder_headroom / max(1, self.org_kwartieren),
            "wachttijd_kritiek_s": k_gem,
            "kritiek_binnen_5s_pct": k_binnen,
            "wachttijd_interactief_s": i_gem,
            "wachttijd_interactief_p95_s": i_p95,
            "interactief_binnen_10s_pct": i_binnen,
            **{f"chat_{o}_binnen_10s_pct": self.wachttijd_stats("interactief", o)[2] for o in self.orgs},
            "gemiste_batch_deadlines": len(self.gemiste_opdrachten()),
            "batchopdrachten": sum(1 for j in self.jobs.values() if j.deadline_s < self.n_slots * SLOT_S),
            "aandeel_extern_tokens_pct": 100 * extern / total if total else 0.0,
            "aandeel_eu_cloud_tokens_pct": 100 * self.tokens_bij["eu-cloud"] / total if total else 0.0,
            "benutting_eigen_capaciteit_pct": mean,
            "benutting_kantooruren_pct": sum(kantoor) / len(kantoor) if kantoor else 0.0,
            "aandeel_andere_overheid_tokens_pct": 100 * self.tokens_gedeeld / total if total else 0.0,
            "max_achterstand_chat_kritiek_gpu_uur": self.max_achterstand / 3600,
            "pre_emptions": len(self.preemptions),
            "kosten_totaal_eur": sum(sum(k.values()) for k in kosten.values()),
            "kosten_extern_eur": sum(k["onderzoek-ai"] + k["eu-cloud"] for k in kosten.values()),
            "kosten_per_mld_tokens_eur": 1e9 * sum(sum(k.values()) for k in kosten.values()) / total if total else 0.0,
            **{f"kosten_{o}_eur": sum(k.values()) for o, k in kosten.items()},
        }
