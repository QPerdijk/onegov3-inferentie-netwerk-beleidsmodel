"""Agents en werkitems voor het gesimuleerde netwerk, nieuw geschreven door Codex.

Rekenwerk is intern altijd referentie-GPU-seconden, onafhankelijk van de stapgrootte.
Een GPU-seconde is een hoeveelheid werk, geen belofte over de doorlooptijd van een verzoek.

HERKOMST: parent class, vier overheidsrollen en twee aanbiedertypen zijn de teamopdracht.
Mesa levert alleen de Agent-basis. Acceptatieregels volgen starter data/policy.yaml en de
providergegevens uit data/network.yaml, hier expliciet als CSV ingelezen. De aanbodformule is
door mij bedacht (dus een aanname). Winstprikkels zijn op verzoek van Bruce verwijderd.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import mesa

if TYPE_CHECKING:
    from .model import InferenceNetwork

EPS = 1e-8  # Numerieke afrondtolerantie in GPU-seconden, geen domeinparameter of wachttijdnorm.


@dataclass(slots=True)
class Item:
    """Eén datasetbundel. Tijden zijn seconden sinds 1 januari; work/remaining zijn referentiewerk.

    requests en tokens zijn totalen van de bundel. Een lager prioriteitsgetal gaat voor.
    De uurstap komt van Bruce. Alle bundels gelden als aankomst aan het uurbegin, een modelaanname.
    De norm geldt als extra vertraging na het einde van dat aankomstvenster, zoals bij de starter.
    """

    id: str
    owner: str
    arrival_s: float
    arrival_window_end_s: float
    requests: int
    task: str
    model_class: str
    urgency: str
    classification: str
    priority: int
    work: float
    deadline_s: float
    tokens_in: int = 0
    tokens_out: int = 0
    tie_breaker: float = 0.0
    remaining: float = field(init=False)
    status: str = "wachtend"
    provider: str | None = None
    started_s: float | None = None
    completed_s: float | None = None
    charge_eur: float = 0.0
    reason: str = ""

    def __post_init__(self):
        if self.work <= 0 or self.requests <= 0:
            raise ValueError("Een item moet positief rekenwerk en verzoeken bevatten")
        self.remaining = self.work


class OrganisatieAgent(mesa.Agent):
    """Gedeelde eigenschappen voor vier overheidsrollen en twee typen externe aanbieders.

    Autonomie zit in het vrijgegeven capaciteitsaanbod. Overheid en onderzoek rekenen kosten door;
    een commerciële leverancier heeft een extern factuurtarief. Het netwerk voegt geen opslag toe.
    """

    def __init__(self, model: InferenceNetwork, organisation: dict, site: dict, settings: dict):
        super().__init__(model)
        self.org_id = organisation["id"]
        self.name = organisation["name"]
        self.kind = site["kind"]
        self.site = site
        self.settings = settings
        self.speed = float(site["speed_factor"])
        self.max_share = float(settings.get("max_share", site["max_external_share"]))
        self.model_classes = {model.models[mid]["model_class"] for mid in site["models"]}
        # Capaciteit, aanbod en gebruikt werk zijn referentie-GPU-seconden per stap.
        self.capacity = self.available = self.shared = self.offer = 0.0
        self.rate = self.capacity_total = 0.0
        self.operating_cost_eur = self.fixed_cost_eur = self.energy_kwh = 0.0
        self.paid_eur = self.received_eur = 0.0
        self.executed_own = self.executed_other = 0.0
        self.step_executed_own = self.step_executed_other = 0.0
        self.queue_items = self.queue_peak_items = self.queue_samples = self.queue_sum_items = 0
        self.queue_work = self.queue_peak_work = self.queue_sum_work = 0.0

    @property
    def settlement_basis(self) -> str:
        return "external_tariff" if self.kind == "commercieel" else "cost_recovery"

    @property
    def rate_eur_per_gpu_hour(self) -> float:
        """Vast bedrag per echte GPU-uur, zonder urgentie-, schaarste- of machtsfactor.

        Vaste kosten worden naar gebruikte capaciteit toegerekend. De aanbieder draagt zelf de vaste
        kosten van ongebruikte capaciteit. De interne kostprijs van de commerciële partij is onbekend.
        """
        if self.kind == "commercieel":
            return float(self.site["tariff_eur_per_gpu_hour"])
        return self.settings["fixed_eur_per_gpu_hour"] + self.settings["operating_eur_per_gpu_hour"]

    def create_items(self, rows: list[dict], factors: dict[str, float]) -> list[Item]:
        """Maak alleen de eigen datasetbundels; externe aanbieders hebben nu geen eigen vraagdata."""
        items = []
        for row in rows:
            if row["organisation"] == self.org_id:
                item = self.model.make_item(row, factors[self.org_id + "/" + row["urgency"]])
                if item is not None:
                    items.append(item)
        return items

    def publish_offer(self, own_work: float) -> None:
        """Bereken werkbudget uit rekenkracht per seconde en de duur van de simulatiestap."""
        hour = (self.model.elapsed_s % 86400) / 3600
        share = 1.0
        for window in self.site.get("availability", []):
            if window["start"] <= hour < window["end"]:
                share = float(window["share"])
                break
        self.rate = float(self.site["gpus"]) * self.speed * share
        self.capacity = self.rate * self.model.slot_seconds
        self.available = self.capacity
        self.shared = self.step_executed_own = self.step_executed_other = 0.0
        # Mijn eenvoudige aanbodregel: een harde bovengrens plus een reserve voor eigen vraag.
        # own_protection staat zichtbaar in de CSV; het model leert deze bereidheid niet zelf.
        self.offer = min(self.capacity * self.max_share,
                         max(0.0, self.capacity - own_work * self.settings["own_protection"]))
        self.capacity_total += self.capacity
        if self.kind != "commercieel":
            # Vaste kosten gelden voor beschikbare capaciteit, ook wanneer die niet wordt gebruikt.
            self.fixed_cost_eur += self.capacity / self.speed / 3600 * self.settings["fixed_eur_per_gpu_hour"]

    def relation(self, item: Item) -> str:
        if item.owner == self.org_id:
            return "eigen"
        return "federatie" if self.kind == "overheid" else self.kind

    def accepts(self, item: Item) -> tuple[bool, str]:
        """Lokale gateway: model, datagrens, provideracceptatie en commerciële waarborgen."""
        if item.model_class not in self.model_classes:
            return False, "model ontbreekt"
        relation = self.relation(item)
        data_rule = self.model.data_classes[item.classification]
        if relation not in data_rule["allowed_relations"]:
            return False, "dataclassificatie verbiedt bestemming"
        if relation == "commercieel":
            missing = set(data_rule["commercial_requires"]) - set(self.site.get("properties", []))
            if missing:
                return False, "commerciële waarborg ontbreekt: " + ", ".join(sorted(missing))
        if relation == "eigen":
            return True, "eigen organisatie"
        acceptance = self.site["accepts_from_others"]
        if item.classification not in acceptance["data_classes"]:
            return False, "ontvanger accepteert dataclass niet"
        if item.urgency not in acceptance["tiers"]:
            return False, "ontvanger accepteert urgentie niet"
        return True, "toegestaan: " + relation


class OverheidsAgent(OrganisatieAgent):
    """Gedeelde parent class voor de vier overheidsrollen, zonder winstprikkels."""


class Gemeente(OverheidsAgent):
    """Gemeentelijke organisatie, met eigen capaciteit, modellen en deelplafond."""


class Ministerie(OverheidsAgent):
    """Ministerie, met dezelfde expliciete kostenregels als andere publieke deelnemers."""


class Uitvoeringsorganisatie(OverheidsAgent):
    """Uitvoeringsorganisatie; bijzondere gegevens blijven binnen de eigen organisatie."""


class Provincie(OverheidsAgent):
    """Provincie, met configureerbare beschikbaarheid en bescherming van eigen vraag."""


class Onderzoeksinstantie(OrganisatieAgent):
    """Aanbieder met kostenverrekening en de beschikbaarheidsvensters uit de dataset."""


class CommercieleAanbieder(OrganisatieAgent):
    """Externe leverancier met opgegeven factuurtarief; geen gesimuleerde winststrategie."""


AGENT_TYPES = {"gemeente": Gemeente, "ministerie": Ministerie,
               "uitvoeringsorganisatie": Uitvoeringsorganisatie, "provincie": Provincie,
               "onderzoek": Onderzoeksinstantie, "commercieel": CommercieleAanbieder}
