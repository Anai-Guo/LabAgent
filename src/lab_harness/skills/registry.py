"""Skill registry - discovers and loads measurement protocol skills."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

SKILLS_DIR = Path(__file__).parent.parent.parent.parent / "skills"


@dataclass
class SkillMeta:
    """Level 0: skill metadata only (for progressive disclosure)."""

    name: str
    description: str
    measurement_type: str
    instruments: list[str]
    version: str
    path: Path


@dataclass
class Skill:
    """Level 1: full skill content."""

    meta: SkillMeta
    steps: str  # markdown body


def _split_frontmatter(path: Path) -> tuple[dict, str] | None:
    """Return (frontmatter, body), or None if the file has no usable frontmatter."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError as exc:
        logger.warning("Ignoring skill file %s: not valid UTF-8 (%s)", path, exc)
        return None
    if not lines or lines[0].rstrip() != "---":
        return None
    # The closing delimiter is a line of its own; "---" inside a value does not count.
    end = next((i for i, line in enumerate(lines[1:], start=1) if line.rstrip() == "---"), None)
    if end is None:
        logger.warning("Ignoring skill file %s: frontmatter is not closed with '---'", path)
        return None
    try:
        front = yaml.safe_load("\n".join(lines[1:end]))
    except yaml.YAMLError as exc:
        logger.warning("Ignoring skill file %s: invalid YAML frontmatter (%s)", path, exc)
        return None
    if not isinstance(front, dict):
        logger.warning("Ignoring skill file %s: frontmatter is not a set of 'key: value' pairs", path)
        return None
    return front, "\n".join(lines[end + 1 :]).strip()


def load_skill_meta(path: Path) -> SkillMeta | None:
    """Parse YAML frontmatter from a skill markdown file.

    Returns None if the frontmatter is missing or malformed.
    """
    parsed = _split_frontmatter(path)
    if parsed is None:
        return None
    return _build_meta(parsed[0], path)


def _build_meta(front: dict, path: Path) -> SkillMeta:
    return SkillMeta(
        name=front.get("name", path.stem),
        description=front.get("description", ""),
        measurement_type=front.get("measurement_type", ""),
        instruments=front.get("instruments", []),
        version=front.get("version", "1.0"),
        path=path,
    )


def load_skill(path: Path) -> Skill | None:
    """Load full skill content."""
    parsed = _split_frontmatter(path)
    if parsed is None:
        return None
    front, body = parsed
    return Skill(meta=_build_meta(front, path), steps=body)


class SkillRegistry:
    """Discovers and manages measurement protocol skills."""

    def __init__(self, skills_dir: Path | None = None):
        self.skills_dir = skills_dir or SKILLS_DIR
        self._cache: dict[str, SkillMeta] = {}  # keyed by upper-cased measurement type

    def discover(self) -> list[SkillMeta]:
        """Level 0: discover all skills, return metadata only."""
        self._cache.clear()
        if not self.skills_dir.exists():
            logger.warning("Skills directory not found: %s", self.skills_dir)
            return []
        for path in sorted(self.skills_dir.glob("*.md")):
            meta = load_skill_meta(path)
            if meta:
                self._cache[str(meta.measurement_type).upper()] = meta
        return list(self._cache.values())

    def get_skill(self, measurement_type: str) -> Skill | None:
        """Level 1: load full skill by measurement type (case-insensitive)."""
        meta = self._cache.get(measurement_type.upper())
        if meta is None:
            return None
        return load_skill(meta.path)

    def list_types(self) -> list[str]:
        """Return available measurement types, spelled as in the skill files."""
        if not self._cache:
            self.discover()
        return [meta.measurement_type for meta in self._cache.values()]
