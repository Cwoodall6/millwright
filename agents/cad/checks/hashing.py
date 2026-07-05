"""Stable, order-independent hash of a MaterialProfile.

Used to put a `material_profile_hash` in the JSON report so regression
tests can diff just the inputs.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json

from agents.cad.checks.types import MaterialProfile


def hash_material_profile(profile: MaterialProfile) -> str:
    payload = json.dumps(dataclasses.asdict(profile), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]
