"""Typed, read-only views on network.yaml and policy.yaml, plus cross-reference checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import catalog

# Relation between a requesting organisation and a site, and the routing path that goes with it.
RELATION_PATH = {
    "eigen": "lokaal",
    "federatie": "federatie",
    "onderzoek": "extern",
    "commercieel": "extern",
}


@dataclass(frozen=True)
class Organisation:
    id: str
    name: str
    role: str
    gateway_port: int


@dataclass(frozen=True)
class Model:
    id: str
    model_class: str
    gpu_s_per_1k_in: float
    gpu_s_per_1k_out: float

    def ref_gpu_seconds(self, tokens_in: int, tokens_out: int) -> float:
        """Work in reference GPU-seconds for the given number of tokens."""
        return tokens_in / 1000 * self.gpu_s_per_1k_in + tokens_out / 1000 * self.gpu_s_per_1k_out


@dataclass(frozen=True)
class Window:
    start: int
    end: int
    share: float
    reason: str = ""

    def covers(self, hour: float) -> bool:
        return self.start <= hour < self.end


@dataclass(frozen=True)
class Site:
    id: str
    name: str
    kind: str
    owner: str | None
    gpus: int
    speed_factor: float
    models: tuple[str, ...]
    tariff_eur_per_gpu_hour: float
    kwh_per_gpu_hour: float
    accepts_data_classes: tuple[str, ...]
    accepts_tiers: tuple[str, ...]
    max_external_share: float
    properties: frozenset[str]
    availability: tuple[Window, ...]

    def share_at(self, hour: float, extra: tuple[Window, ...] = ()) -> tuple[float, str]:
        """Available share of the site at this hour. Scenario windows (extra) take precedence."""
        for window in (*extra, *self.availability):
            if window.covers(hour):
                return window.share, window.reason
        return 1.0, ""

    def rate(self, hour: float, extra: tuple[Window, ...] = ()) -> float:
        """Capacity in reference GPU-seconds per second."""
        share, _ = self.share_at(hour, extra)
        return self.gpus * self.speed_factor * share

    def gpu_hours(self, ref_gpu_seconds: float) -> float:
        """Actual GPU-hours this site spends on a given amount of reference work."""
        return ref_gpu_seconds / self.speed_factor / 3600


@dataclass(frozen=True)
class Network:
    organisations: dict[str, Organisation]
    models: dict[str, Model]
    sites: dict[str, Site]
    transfer_overhead_s: dict[str, float]

    def relation(self, org_id: str, site: Site) -> str:
        if site.kind == "overheid":
            return "eigen" if site.owner == org_id else "federatie"
        return site.kind

    def model_for(self, site: Site, model_class: str) -> Model | None:
        for model_id in site.models:
            model = self.models[model_id]
            if model.model_class == model_class:
                return model
        return None

    def model_classes(self) -> list[str]:
        return sorted({m.model_class for m in self.models.values()})

    def default_model(self, model_class: str) -> Model:
        for model in self.models.values():
            if model.model_class == model_class:
                return model
        raise KeyError(f"No model of class {model_class!r} in the catalogue")


@dataclass(frozen=True)
class DataClass:
    id: str
    label: str
    allowed_relations: tuple[str, ...]
    commercial_requires: tuple[str, ...]


@dataclass(frozen=True)
class Tier:
    id: str
    label: str
    priority: int
    objective: str
    max_delay_s: float
    price_multiplier: float
    receiving_reserve_share: float


@dataclass(frozen=True)
class TaskRule:
    task: str
    model_class: str
    max_tokens_in_per_request: int | None = None


@dataclass(frozen=True)
class Coordination:
    mode: str
    prefer_local: bool
    min_gain_seconds: float
    min_gain_ratio: float
    max_utilisation: float
    toll_fixed_s: float
    toll_runtime_fraction: float
    defer_when_no_capacity: bool


@dataclass(frozen=True)
class Policy:
    slot_seconds: int
    data_classes: dict[str, DataClass]
    tiers: dict[str, Tier]
    task_models: tuple[TaskRule, ...]
    coordination: Coordination
    currency: str
    tasks: tuple[str, ...] = field(default=())


def build_network(raw: dict) -> Network:
    organisations = {o["id"]: Organisation(**o) for o in raw["organisations"]}
    models = {m["id"]: Model(**m) for m in raw["models"]}
    sites = {}
    for s in raw["sites"]:
        sites[s["id"]] = Site(
            id=s["id"],
            name=s["name"],
            kind=s["kind"],
            owner=s["owner"],
            gpus=s["gpus"],
            speed_factor=s["speed_factor"],
            models=tuple(s["models"]),
            tariff_eur_per_gpu_hour=s["tariff_eur_per_gpu_hour"],
            kwh_per_gpu_hour=s["kwh_per_gpu_hour"],
            accepts_data_classes=tuple(s["accepts_from_others"]["data_classes"]),
            accepts_tiers=tuple(s["accepts_from_others"]["tiers"]),
            max_external_share=s["max_external_share"],
            properties=frozenset(s["properties"]),
            availability=tuple(Window(**w) for w in s["availability"]),
        )
    return Network(organisations, models, sites, dict(raw["transfer_overhead_s"]))


def build_policy(raw: dict) -> Policy:
    coordination = raw["coordination"]
    return Policy(
        slot_seconds=raw["slot_seconds"],
        data_classes={
            d["id"]: DataClass(
                d["id"], d["label"], tuple(d["allowed_relations"]), tuple(d["commercial_requires"])
            )
            for d in raw["data_classes"]
        },
        tiers={
            t["id"]: Tier(
                t["id"],
                t["label"],
                t["priority"],
                t["objective"],
                t["max_delay_s"],
                t["price_multiplier"],
                t["receiving_reserve_share"],
            )
            for t in raw["tiers"]
        },
        task_models=tuple(TaskRule(**r) for r in raw["task_models"]),
        coordination=Coordination(
            mode=coordination["mode"],
            prefer_local=coordination["prefer_local"],
            min_gain_seconds=coordination["min_gain"]["seconds"],
            min_gain_ratio=coordination["min_gain"]["ratio"],
            max_utilisation=coordination["receiving_protection"]["max_utilisation"],
            toll_fixed_s=coordination["switching_toll"]["fixed_s"],
            toll_runtime_fraction=coordination["switching_toll"]["runtime_fraction"],
            defer_when_no_capacity=coordination["defer_when_no_capacity"],
        ),
        currency=raw["settlement"]["currency"],
        tasks=tuple(dict.fromkeys(r["task"] for r in raw["task_models"])),
    )


def cross_check(network_raw: dict, policy_raw: dict) -> list[str]:
    """Return reference errors between network.yaml and policy.yaml (empty when consistent)."""
    errors: list[str] = []

    def unique(kind: str, items: list[dict]) -> set[str]:
        ids = [i["id"] for i in items]
        for dup in sorted({i for i in ids if ids.count(i) > 1}):
            errors.append(f"duplicate {kind} id: {dup}")
        return set(ids)

    org_ids = unique("organisation", network_raw["organisations"])
    model_ids = unique("model", network_raw["models"])
    unique("site", network_raw["sites"])
    class_ids = unique("data class", policy_raw["data_classes"])
    tier_ids = unique("tier", policy_raw["tiers"])
    model_classes = {m["model_class"] for m in network_raw["models"]}
    ports = [o["gateway_port"] for o in network_raw["organisations"]]
    if len(ports) != len(set(ports)):
        errors.append("gateway ports must be unique")

    for site in network_raw["sites"]:
        sid = site["id"]
        if site["kind"] == "overheid" and site["owner"] not in org_ids:
            errors.append(f"site {sid}: owner {site['owner']!r} is not an organisation")
        if site["kind"] != "overheid" and site["owner"] is not None:
            errors.append(f"site {sid}: only 'overheid' sites have an owner")
        for model_id in site["models"]:
            if model_id not in model_ids:
                errors.append(f"site {sid}: unknown model {model_id!r}")
        hosted = [m["model_class"] for m in network_raw["models"] if m["id"] in site["models"]]
        if len(hosted) != len(set(hosted)):
            errors.append(f"site {sid}: hosts more than one model of the same class")
        for dc in site["accepts_from_others"]["data_classes"]:
            if dc not in class_ids:
                errors.append(f"site {sid}: unknown data class {dc!r}")
        for tier in site["accepts_from_others"]["tiers"]:
            if tier not in tier_ids:
                errors.append(f"site {sid}: unknown tier {tier!r}")
        for window in site["availability"]:
            if window["start"] >= window["end"]:
                errors.append(f"site {sid}: availability window must have start < end")

    for rule in policy_raw["task_models"]:
        if rule["model_class"] not in model_classes:
            errors.append(f"task_models: unknown model class {rule['model_class']!r}")
    priorities = [t["priority"] for t in policy_raw["tiers"]]
    if len(priorities) != len(set(priorities)):
        errors.append("tier priorities must be unique")
    return errors


# --- Team change (docs/wijzigingen-starter.md): optional batch planning ------------------------------------
# A policy variant may add a 'planning' section: a deadline per kind of work (instead of one norm per tier),
# a ceiling on those deadlines, promotion of work whose deadline is near, and carrying unfinished work over
# to the next day. Without it (planning is None) the router and simulator behave exactly as in the starter.


@dataclass(frozen=True)
class DeadlineRule:
    tier: str
    max_delay_s: float
    org: str | None = None
    task: str | None = None
    data_class: str | None = None

    def matches(self, org: str, tier: str, task: str, data_class: str) -> bool:
        return (
            self.tier == tier
            and self.org in (None, org)
            and self.task in (None, task)
            and self.data_class in (None, data_class)
        )


@dataclass(frozen=True)
class Planning:
    deadlines: tuple[DeadlineRule, ...] = ()
    max_delay_cap_s: dict[str, float] = field(default_factory=dict)
    promote_tier: str | None = None
    promote_within_s: float = 0.0
    promote_to_priority: int | None = None
    carry_over_tiers: tuple[str, ...] = ()

    def deadline_s(self, org: str, tier: Tier, task: str, data_class: str) -> float:
        """The deadline of a piece of work: the first matching rule, else the tier norm, capped per tier."""
        value = tier.max_delay_s
        for rule in self.deadlines:
            if rule.matches(org, tier.id, task, data_class):
                value = rule.max_delay_s
                break
        cap = self.max_delay_cap_s.get(tier.id)
        return min(value, cap) if cap is not None else value


def build_planning(raw: dict | None, policy: Policy) -> Planning | None:
    """Build the optional planning section of a variant; raises ValueError on unknown tiers or bad values."""
    if not raw:
        return None
    tiers = policy.tiers

    def tier_id(value: str, where: str) -> str:
        if value not in tiers:
            raise ValueError(f"planning.{where}: unknown tier {value!r}")
        return value

    def seconds(item: dict, key: str, where: str) -> float:
        """A duration given as key_s (seconds) or key_h (hours)."""
        if f"{key}_s" in item:
            value = float(item[f"{key}_s"])
        elif f"{key}_h" in item:
            value = float(item[f"{key}_h"]) * 3600
        else:
            raise ValueError(f"planning.{where}: give {key}_h or {key}_s")
        if value <= 0:
            raise ValueError(f"planning.{where}: {key} must be positive")
        return value

    rules = []
    for i, r in enumerate(raw.get("deadlines", [])):
        rules.append(
            DeadlineRule(
                tier=tier_id(r["tier"], f"deadlines[{i}]"),
                max_delay_s=seconds(r, "max_delay", f"deadlines[{i}]"),
                org=r.get("org"),
                task=r.get("task"),
                data_class=r.get("data_class"),
            )
        )
    caps = {
        tier_id(c["tier"], f"max_delay_cap[{i}]"): seconds(c, "max_delay", f"max_delay_cap[{i}]")
        for i, c in enumerate(raw.get("max_delay_cap", []))
    }
    promo = raw.get("promotion") or {}
    promote_tier = tier_id(promo["tier"], "promotion.tier") if promo else None
    promote_to = tiers[tier_id(promo["to_tier"], "promotion.to_tier")].priority if promo else None
    carry = tuple(tier_id(t, "carry_over_tiers") for t in raw.get("carry_over_tiers", []))
    return Planning(
        deadlines=tuple(rules),
        max_delay_cap_s=caps,
        promote_tier=promote_tier,
        promote_within_s=seconds(promo, "within", "promotion") if promo else 0.0,
        promote_to_priority=promote_to,
        carry_over_tiers=carry,
    )


@dataclass(frozen=True)
class World:
    """Everything the router and simulator need, loaded from data/."""

    network: Network
    policy: Policy
    planning: Planning | None = None


def load_world(network_path: Path | None = None, policy_path: Path | None = None) -> World:
    network_raw = catalog.load("network", network_path)
    policy_raw = catalog.load("policy", policy_path)
    errors = cross_check(network_raw, policy_raw)
    if errors:
        raise ValueError("data files are inconsistent:\n  " + "\n  ".join(errors))
    return World(build_network(network_raw), build_policy(policy_raw))
