"""Policy variants: small YAML overlays on data/network.yaml and data/policy.yaml.

A variant lets the team try a choice (for example stricter receiving protection) without editing the base
files. See config/variants/README.md for the format and the merge rules.
"""

from __future__ import annotations

import copy
from functools import lru_cache
from pathlib import Path
from typing import Any

from inferentienet import catalog
from inferentienet.model import World, build_network, build_planning, build_policy, cross_check

REPO_ROOT = Path(__file__).resolve().parents[2]
VARIANTS_DIR = REPO_ROOT / "config" / "variants"
BASE_ID = "basis"


class VariantError(ValueError):
    """Unknown variant, or a variant that produces invalid data."""


def merge(base: Any, overlay: Any) -> Any:
    """Deep-merge overlay into base. Lists of items with an 'id' merge per id; other lists are replaced."""
    if isinstance(base, dict) and isinstance(overlay, dict):
        result = dict(base)
        for key, value in overlay.items():
            result[key] = merge(base[key], value) if key in base else copy.deepcopy(value)
        return result
    if (
        isinstance(base, list)
        and isinstance(overlay, list)
        and all(isinstance(i, dict) and "id" in i for i in base)
        and all(isinstance(i, dict) and "id" in i for i in overlay)
    ):
        by_id = {item["id"]: item for item in overlay}
        merged = [merge(item, by_id.pop(item["id"])) if item["id"] in by_id else item for item in base]
        return merged + [copy.deepcopy(item) for item in overlay if item["id"] in by_id]
    return copy.deepcopy(overlay)


def _variant_files() -> dict[str, Path]:
    return {p.stem: p for p in sorted(VARIANTS_DIR.glob("*.yaml"))}


def list_variants() -> list[dict]:
    items = [
        {
            "id": BASE_ID,
            "name": "Basis",
            "description": "De regels zoals ze in data/network.yaml en data/policy.yaml staan.",
            "changes": {},
        }
    ]
    for vid, path in _variant_files().items():
        raw = catalog.load_yaml(path) or {}
        items.append(
            {
                "id": vid,
                "name": raw.get("name", vid),
                "description": raw.get("description", ""),
                "changes": {k: raw[k] for k in ("network", "policy", "planning") if k in raw},
            }
        )
    return items


@lru_cache(maxsize=32)
def _load(variant: str) -> tuple[dict, dict, World]:
    network_raw = catalog.load("network")
    policy_raw = catalog.load("policy")
    planning_raw = None
    if variant != BASE_ID:
        files = _variant_files()
        if variant not in files:
            known = ", ".join([BASE_ID, *files])
            raise VariantError(f"unknown variant {variant!r} (known: {known})")
        overlay = catalog.load_yaml(files[variant]) or {}
        network_raw = merge(network_raw, overlay.get("network", {}))
        policy_raw = merge(policy_raw, overlay.get("policy", {}))
        planning_raw = overlay.get("planning")
        errors = catalog.validate("network", network_raw) + catalog.validate("policy", policy_raw)
        if errors:
            raise VariantError(f"variant {variant!r} is invalid:\n  " + "\n  ".join(errors))
    errors = cross_check(network_raw, policy_raw)
    if errors:
        raise VariantError(f"variant {variant!r} is inconsistent:\n  " + "\n  ".join(errors))
    policy = build_policy(policy_raw)
    try:
        planning = build_planning(planning_raw, policy)
    except (KeyError, TypeError, ValueError) as exc:
        raise VariantError(f"variant {variant!r}: invalid planning section: {exc}") from exc
    return network_raw, policy_raw, World(build_network(network_raw), policy, planning)


def planning_raw(variant: str) -> dict | None:
    """The optional planning section of a variant (batch deadlines, promotion, carry-over), as written."""
    if variant == BASE_ID:
        return None
    files = _variant_files()
    if variant not in files:
        return None
    return (catalog.load_yaml(files[variant]) or {}).get("planning")


def load_variant(variant: str = BASE_ID) -> tuple[dict, dict, World]:
    """Return (network_raw, policy_raw, world) for a variant. Cached; restart the API after editing YAML."""
    return _load(variant)


def clear_cache() -> None:
    _load.cache_clear()
