"""Tests for the skill registry."""

from __future__ import annotations

from pathlib import Path

import pytest

from lab_harness.skills.registry import SkillRegistry, load_skill, load_skill_meta

MALFORMED = {
    "unclosed": b"---\nname: Broken\n",
    "invalid_yaml": b"---\nname: [broken\n---\nbody\n",
    "empty": b"---\n---\nbody\n",
    "not_a_mapping": b"---\njust text\n---\nbody\n",
    "not_utf8": b"---\nname: \xb2\n---\nbody\n",
}

# The project-root skills/ directory contains ahe.md and sot.md.
SKILLS_DIR = Path(__file__).parent.parent / "skills"


# ------------------------------------------------------------------
# load_skill_meta / load_skill (standalone functions)
# ------------------------------------------------------------------


class TestLoadSkillMeta:
    def test_load_skill_meta(self):
        """load_skill_meta parses YAML frontmatter correctly."""
        meta = load_skill_meta(SKILLS_DIR / "ahe.md")
        assert meta is not None
        assert meta.name == "AHE Measurement"
        assert meta.measurement_type == "AHE"
        assert "source_meter" in meta.instruments
        assert meta.version == "1.0"
        assert meta.path == SKILLS_DIR / "ahe.md"

    def test_load_full_skill(self):
        """load_skill returns both meta and body."""
        skill = load_skill(SKILLS_DIR / "ahe.md")
        assert skill is not None
        assert skill.meta.measurement_type == "AHE"
        # Body should contain protocol steps, not frontmatter delimiters
        assert "## Protocol" in skill.steps
        assert "---" not in skill.steps

    def test_load_skill_meta_no_frontmatter(self, tmp_path: Path):
        """Returns None when file has no YAML frontmatter."""
        bad = tmp_path / "bad.md"
        bad.write_text("# No frontmatter here\n", encoding="utf-8")
        assert load_skill_meta(bad) is None

    def test_load_skill_no_frontmatter(self, tmp_path: Path):
        """load_skill also returns None for files without frontmatter."""
        bad = tmp_path / "bad.md"
        bad.write_text("# Nothing\n", encoding="utf-8")
        assert load_skill(bad) is None

    @pytest.mark.parametrize("content", MALFORMED.values(), ids=MALFORMED.keys())
    def test_malformed_frontmatter_is_reported(self, tmp_path: Path, caplog, content: bytes):
        """Malformed frontmatter gives None and a warning naming the file."""
        bad = tmp_path / "bad.md"
        bad.write_bytes(content)
        assert load_skill_meta(bad) is None
        assert load_skill(bad) is None
        assert "bad.md" in caplog.text

    def test_dashes_inside_value_do_not_end_frontmatter(self, tmp_path: Path):
        """Only a '---' line closes the frontmatter."""
        path = tmp_path / "iv.md"
        path.write_text("---\nname: A---B\nmeasurement_type: IV\n---\n\nStep 1\n", encoding="utf-8")
        skill = load_skill(path)
        assert skill is not None
        assert skill.meta.name == "A---B"
        assert skill.meta.measurement_type == "IV"
        assert skill.steps == "Step 1"


# ------------------------------------------------------------------
# SkillRegistry
# ------------------------------------------------------------------


class TestSkillRegistry:
    def test_discover_skills(self):
        """SkillRegistry discovers skills from the skills/ directory."""
        reg = SkillRegistry(skills_dir=SKILLS_DIR)
        skills = reg.discover()
        types = {s.measurement_type for s in skills}
        assert "AHE" in types
        assert "SOT" in types
        assert len(skills) >= 2

    def test_get_skill_by_type(self):
        """registry.get_skill('AHE') returns the AHE skill."""
        reg = SkillRegistry(skills_dir=SKILLS_DIR)
        reg.discover()
        skill = reg.get_skill("AHE")
        assert skill is not None
        assert skill.meta.name == "AHE Measurement"
        assert "## Protocol" in skill.steps

    def test_get_skill_case_insensitive(self):
        """get_skill uppercases the key, so 'ahe' should also work."""
        reg = SkillRegistry(skills_dir=SKILLS_DIR)
        reg.discover()
        assert reg.get_skill("ahe") is not None

    def test_every_listed_type_can_be_loaded(self):
        """Types declared in mixed case ('Delta', 'Hall') are reachable like the others."""
        reg = SkillRegistry(skills_dir=SKILLS_DIR)
        reg.discover()
        types = reg.list_types()
        assert {"Delta", "Hall"} <= set(types)
        for declared in types:
            for spelling in (declared, declared.lower(), declared.upper()):
                skill = reg.get_skill(spelling)
                assert skill is not None, spelling
                assert skill.meta.measurement_type == declared

    def test_list_types(self):
        """list_types returns available measurement types."""
        reg = SkillRegistry(skills_dir=SKILLS_DIR)
        reg.discover()
        types = reg.list_types()
        assert "AHE" in types
        assert "SOT" in types

    def test_missing_skill(self):
        """get_skill for unknown type returns None."""
        reg = SkillRegistry(skills_dir=SKILLS_DIR)
        reg.discover()
        assert reg.get_skill("NONEXISTENT") is None

    def test_discover_empty_dir(self, tmp_path: Path):
        """Discover on an empty directory returns an empty list."""
        reg = SkillRegistry(skills_dir=tmp_path)
        assert reg.discover() == []

    def test_discover_missing_dir(self, tmp_path: Path):
        """Discover on a non-existent directory returns empty and logs warning."""
        reg = SkillRegistry(skills_dir=tmp_path / "no_such_dir")
        assert reg.discover() == []

    def test_discover_skips_malformed_files(self, tmp_path: Path):
        """One broken file does not hide the valid skills."""
        for name, content in MALFORMED.items():
            (tmp_path / f"{name}.md").write_bytes(content)
        (tmp_path / "iv.md").write_text("---\nname: IV\nmeasurement_type: IV\n---\nbody\n", encoding="utf-8")
        reg = SkillRegistry(skills_dir=tmp_path)
        assert [m.measurement_type for m in reg.discover()] == ["IV"]
        assert reg.get_skill("IV") is not None
