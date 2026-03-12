"""Map jobs to lead types using configurable keyword rules.

Matching is done by specificity: longer (more specific) phrases are checked first,
so e.g. 'business developer' is classified as business/sales, not IT development.
"""

from pathlib import Path
from typing import Optional

import yaml

from src.spider.base import Job

# Default path to lead rules relative to project root
DEFAULT_RULES_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "lead_rules.yaml"


class LeadMapper:
    """Apply lead_rules.yaml to jobs: match keywords -> lead_type + inferred_need.
    Keywords are matched longest-first so specific phrases (e.g. 'business developer')
    win over generic ones ('developer').
    """

    def __init__(self, rules_path: Optional[Path] = None):
        self.rules_path = rules_path or DEFAULT_RULES_PATH
        # (keyword, lead_type, inferred_need) sorted by len(keyword) descending
        self._sorted_matches: list[tuple[str, str, str]] = []
        self._load_rules()

    def _load_rules(self) -> None:
        if not self.rules_path.exists():
            self._sorted_matches = []
            return
        with open(self.rules_path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        flat: list[tuple[str, str, str]] = []
        for lead_type, config in (data.get("lead_types") or {}).items():
            if not isinstance(config, dict):
                continue
            keywords = config.get("keywords") or []
            inferred_need = config.get("inferred_need") or ""
            for kw in keywords:
                kw = (kw or "").strip()
                if kw:
                    flat.append((kw.lower(), lead_type, inferred_need))
        # Longest keyword first so "business developer" matches before "developer"
        self._sorted_matches = sorted(flat, key=lambda x: -len(x[0]))

    def map_job(self, job: Job) -> Optional[tuple[str, str]]:
        """
        Return (lead_type, inferred_need) for the first matching keyword.
        Title and description are searched; longest matching phrase wins.
        """
        text = " ".join(
            filter(
                None,
                [job.title, job.description_raw],
            )
        ).lower()
        if not text:
            return None
        for keyword, lead_type, inferred_need in self._sorted_matches:
            if keyword in text:
                return (lead_type, inferred_need)
        return None
