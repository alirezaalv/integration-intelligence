from app.agent.skills import SkillRegistry

CATALOG = {"parse_openapi", "parse_document", "search_codebase", "search_knowledge_base", "get_service_catalog",
           "find_similar_integrations", "validate_evidence"}


def test_registry_loads_five_skills_with_known_tools() -> None:
    reg = SkillRegistry()
    assert len(reg.skills) == 5
    for s in reg.skills.values():
        assert set(s.allowed_tools) <= CATALOG


def test_routing_depends_on_inputs() -> None:
    reg = SkillRegistry()
    with_spec = {s.name for s, _ in reg.select("new_integration", {"openapi"}, "payments", True)}
    without = {s.name for s, _ in reg.select("new_integration", set(), "payments", True)}
    assert "api-discovery" in with_spec
    assert "api-discovery" not in without
    assert reg.select("vendor_comparison", {"openapi"}, "payments", True) == []


def test_symlinked_skill_outside_root_ignored(tmp_path) -> None:
    outside = tmp_path / "evil"
    outside.mkdir()
    (outside / "SKILL.md").write_text("---\nname: evil\nallowed_tools: [search_codebase]\n---\nbody")
    root = tmp_path / "skills"
    root.mkdir()
    (root / "evil").symlink_to(outside)
    assert "evil" not in SkillRegistry(root).skills
