"""Organisatieagents en werkitems voor het gesimuleerde Mesa-prototype.

Een Item is een bundel uit de dataset, geen zelfstandig handelende Mesa-agent.
Alle compute wordt intern gemeten in referentie-GPU-uren.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import mesa

if TYPE_CHECKING:
    from .model import InferenceNetwork

EPS = 1e-9


@dataclass(slots=True)
class Item:
    """Eén datasetbundel met eigen beleidskenmerken en voortgang gedurende meerdere uren.

    work/remaining zijn referentie-GPU-uren. Tijden zijn absolute uren sinds 1 januari.
    Een lager prioriteitsgetal gaat voor. requests is de omvang van de bundel, niet een itemteller.
    """

    id: str
    owner: str
    arrival_hour: int
    requests: int
    task: str
    model_class: str
    urgency: str
    classification: str
    priority: int
    work: float
    deadline_hour: float
    # Totale tokens van de bundel, na toepassing van de jaarfactor. Geen waarden per verzoek.
    tokens_in: int = 0
    tokens_out: int = 0
    tie_breaker: float = 0.0
    remaining: float = field(init=False)
    status: str = "wachtend"
    provider: str | None = None
    started_hour: int | None = None
    completed_hour: int | None = None
    charge_eur: float = 0.0
    reason: str = ""

    def __post_init__(self):
        if self.work <= 0 or self.requests <= 0:
            raise ValueError("Een item moet positief rekenwerk en verzoeken bevatten")
        self.remaining = self.work


class OverheidsAgent(mesa.Agent):
    """Autonome afnemer/aanbieder: maakt items, publiceert aanbod en onderhandelt prijs.

    De strategieparameters zijn expliciete hypotheses, geen metingen van bestuursmacht.
    De router kan een aanbod accepteren, maar geen extra capaciteit afdwingen.
    """

    strategy_defaults = {"bargaining_discount": 0.0, "scarcity_markup": 0.0}

    def __init__(self, model: InferenceNetwork, organisation: dict, site: dict, settings: dict):
        super().__init__(model)
        self.org_id = organisation["id"]
        self.name = organisation["name"]
        self.site = site
        self.settings = {**self.strategy_defaults, **settings}
        self.speed = float(site["speed_factor"])
        self.max_share = float(settings.get("max_share", site["max_external_share"]))
        self.model_classes = {model.models[mid]["model_class"] for mid in site["models"]}
        self.capacity = self.available = self.shared = self.offer = 0.0
        self.pressure = 0.0
        # Deze tellers zijn cumulatief. Uurtellers worden bij iedere nieuwe aanbieding gereset.
        self.operating_cost_eur = self.fixed_cost_eur = 0.0
        self.paid_eur = self.received_eur = 0.0
        self.executed_own = self.executed_other = 0.0
        self.capacity_total = 0.0
        self.queue_peak_items = 0
        self.queue_peak_work = 0.0
        self.queue_samples = self.queue_sum_items = 0
        self.queue_sum_work = 0.0
        self.queue_items = 0
        self.queue_work = 0.0
        self.hour_executed_own = self.hour_executed_other = 0.0

    def create_items(self, rows: list[dict], factors: dict[str, float]) -> list[Item]:
        """Eén item per eigen datasetrij; de rij kan meerdere verzoeken bundelen."""
        items = []
        for row in rows:
            if row["org"] == self.org_id:
                item = self.model.make_item(row, factors[self.org_id + "/" + row["tier"]])
                if item is not None:
                    items.append(item)
        return items

    def publish_offer(self, own_work: float) -> None:
        """Eigen backlog bepaalt hoeveel van het harde deelplafond wordt aangeboden."""
        share = 1.0
        for window in self.site.get("availability", []):
            if window["start"] <= self.model.hour % 24 < window["end"]:
                share = float(window["share"])
                break
        self.capacity = float(self.site["gpus"]) * self.speed * share
        self.available = self.capacity
        self.shared = 0.0
        self.hour_executed_own = self.hour_executed_other = 0.0
        self.pressure = min(1.0, own_work / self.capacity) if self.capacity else 1.0
        self.offer = min(self.capacity * self.max_share,
                         max(0.0, self.capacity - own_work * self.settings["own_protection"]))
        self.capacity_total += self.capacity
        self.fixed_cost_eur += self.capacity / self.speed * self.settings["fixed_eur_per_gpu_hour"]

    def quote(self, buyer: OverheidsAgent, item: Item) -> float:
        """Prijs per echte GPU-uur: schaarsteopslag, onderhandelde korting en tierfactor."""
        offer_price = float(self.site["tariff_eur_per_gpu_hour"]) * (
            1 + self.settings["scarcity_markup"] * self.pressure)
        negotiated = offer_price * max(self.settings["min_price_fraction"],
                                       1 - buyer.settings["bargaining_discount"])
        return negotiated * self.model.tiers[item.urgency]["price_multiplier"]

    def accepts(self, item: Item) -> tuple[bool, str]:
        """Lokale gateway: harde toestemmingen, onafhankelijk van prijs en onderhandeling."""
        if item.model_class not in self.model_classes:
            return False, "model ontbreekt"
        relation = "eigen" if item.owner == self.org_id else "federatie"
        if relation not in self.model.data_classes[item.classification]["allowed_relations"]:
            return False, "dataclassificatie verbiedt bestemming"
        if item.owner == self.org_id:
            return True, "eigen organisatie"
        acceptance = self.site["accepts_from_others"]
        if item.classification not in acceptance["data_classes"]:
            return False, "ontvanger accepteert dataclass niet"
        if item.urgency not in acceptance["tiers"]:
            return False, "ontvanger accepteert urgentie niet"
        return True, "toegestaan binnen federatie"


class Gemeente(OverheidsAgent):
    strategy_defaults = {"bargaining_discount": 0.00, "scarcity_markup": 0.00}


class Ministerie(OverheidsAgent):
    strategy_defaults = {"bargaining_discount": 0.10, "scarcity_markup": 0.20}


class Uitvoeringsorganisatie(OverheidsAgent):
    strategy_defaults = {"bargaining_discount": 0.15, "scarcity_markup": 0.30}


class Provincie(OverheidsAgent):
    strategy_defaults = {"bargaining_discount": 0.05, "scarcity_markup": 0.10}


AGENT_TYPES = {"gemeente": Gemeente, "ministerie": Ministerie,
               "uitvoeringsorganisatie": Uitvoeringsorganisatie, "provincie": Provincie}
