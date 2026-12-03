"""The production profile is the single source of production settings."""
from dataclasses import asdict

from config import ExtractionSettings
from pipeline import full_routed_extraction, programme_routing as routing
from pipeline.production_profile import JEV_MODEL, JEV_PRICING, PRODUCTION, PROFILE_ID, component_versions


def test_every_production_reader_sees_the_same_values():
    assert asdict(PRODUCTION.extraction_settings()) == asdict(ExtractionSettings())
    assert full_routed_extraction.MAX_OUTPUT_TOKENS == PRODUCTION.max_output_tokens == 16000
    assert full_routed_extraction.INCOMPLETE_RETRIES == PRODUCTION.incomplete_retries == 1
    assert full_routed_extraction.REASONING == PRODUCTION.reasoning == "medium"
    assert full_routed_extraction.THRESHOLD == routing.FALLBACK_THRESHOLD == PRODUCTION.fallback_threshold == .20
    assert routing.LEAN_THRESHOLDS == dict(PRODUCTION.lean_thresholds)
    assert routing.LEAN_FIRST_PAGE == PRODUCTION.lean_first_page
    assert routing.LEAN_FIGURES == PRODUCTION.lean_figures
    assert routing.PACKET_POLICY_VERSION == PRODUCTION.packet_policy
    for category in ("meditation_group", "study_characteristics", "psychological_measures"):
        assert routing.lean_policy(category)["threshold"] == PRODUCTION.lean_thresholds.get(category, PRODUCTION.lean_default_threshold)
    assert JEV_PRICING["models"] == {JEV_MODEL: {"input": "0.042", "output": "0"}}


def test_profile_dicts_carry_the_profile_id_and_runtime_keys():
    value = PRODUCTION.to_dict()
    assert value["profile_id"] == PROFILE_ID == "prod-2026-10-24"
    assert value["lean_thresholds"]["meditation_group"] == .25 and value["lean_figures"] == ["participant_characteristics", "other"]
    runtime = PRODUCTION.runtime_profile(workers=2)
    assert runtime["workers"] == 2 and runtime["routing_workers"] == 4 and runtime["comparator_gate"] is True
    assert set(runtime) == {"reasoning", "threshold", "packet_policy", "max_output_tokens", "incomplete_retries",
                            "workers", "routing_workers", "comparator_gate"}


def test_component_versions_is_one_sorted_block_of_strings():
    from pipeline import full_schema_runtime as runtime
    from pipeline.full_schema_models import PROMPT_VERSION
    from prompts.full_schema_common import PROMPT_VERSION as PROMPT_TEXT_VERSION
    versions = component_versions()
    assert list(versions) == sorted(versions) and len(versions) == 40
    assert all(isinstance(v, str) and v for v in versions.values())
    assert versions["runtime"] == runtime.VERSION and versions["prompt"] == PROMPT_VERSION == PROMPT_TEXT_VERSION
    assert versions["packet_policy"] == PRODUCTION.packet_policy and versions["schema"] == "v2"


def test_the_code_version_is_recorded_with_every_component_block():
    from pipeline.production_profile import CODE_VERSION
    assert CODE_VERSION == "code-2026-12-02b"
    assert component_versions()["code"] == CODE_VERSION


def test_qwen_backup_matches_the_two_tested_requests():
    from pipeline.eligibility import build_request
    from pipeline.production_profile import QWEN_BACKUP
    category = QWEN_BACKUP.extraction_settings()
    assert (QWEN_BACKUP.provider, category.model, category.host, category.reasoning_effort) == (
        "gateway", "alibaba/qwen3.8-flash", "alibaba", "low")
    assert (category.temperature, category.max_output_tokens) == (0, 16000)
    current = build_request({})
    inclusion = QWEN_BACKUP.eligibility_settings()
    backup = build_request({}, inclusion)
    assert backup == {**current, "model": category.model,
                      "extra_body": {"providerOptions": {"gateway": {"only": [category.host]}}}}
    assert backup["reasoning"] == {"effort": "medium"}
    assert backup["max_output_tokens"] == inclusion.max_output_tokens == 4000


def test_one_paper_can_be_prepared_but_not_extracted_from_the_command_line():
    import main
    import pytest
    with pytest.raises(SystemExit) as rejected:
        main.main(["--mode", "extract", "--pdf", "Input/paper.pdf"])
    assert rejected.value.code == 2


def test_single_paper_command_requires_a_pdf(capsys):
    import main
    import pytest
    with pytest.raises(SystemExit) as rejected:
        main.main([])
    assert rejected.value.code == 2
    assert "--pdf" in capsys.readouterr().err


def test_preparing_one_paper_calls_no_model_and_freezes_the_model_every_batch_uses(monkeypatch, tmp_path, capsys):
    import main
    from config import GATEWAY_API_PRICING
    from pipeline.production_profile import QWEN_BACKUP
    seen = {}
    def stub(**kwargs):
        seen.update(kwargs)
        return tmp_path, {"status": "prepared"}
    monkeypatch.setattr(full_routed_extraction, "run_full_routed_extraction", stub)
    main.main(["--mode", "prepare-extraction", "--pdf", "paper.pdf", "--report-dir", str(tmp_path)])
    assert seen["live"] is False
    assert (seen["model"], seen["provider"], seen["host"], seen["reasoning"]) == (
        QWEN_BACKUP.model, QWEN_BACKUP.provider, QWEN_BACKUP.host, QWEN_BACKUP.reasoning)
    assert seen["pricing_snapshot"] == GATEWAY_API_PRICING
