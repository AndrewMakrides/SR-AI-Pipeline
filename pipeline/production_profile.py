"""The one place production settings are written.

config.py, the batch runner, the routed extraction entry point, packet selection
and the category eval all read ``PRODUCTION``; a change here is a change
everywhere, and every run records ``PROFILE_ID`` next to the component versions.
This module imports nothing from ``pipeline`` so anything can import it.
"""
from dataclasses import asdict, dataclass, field, replace
from types import MappingProxyType

from config import ExtractionSettings

# Bump when any value below changes; run manifests record it as pipeline_profile.
PROFILE_ID = "prod-2026-10-24"
# The code release a run was made with, bumped by hand whenever pipeline code changes behaviour
# (the way prompt and schema versions are). It is recorded in every protocol and run summary as
# components["code"], so a delivered cell can be traced to the code that produced it without a
# per-file hash list. Dated, with a letter suffix for a second release on one day.
CODE_VERSION = "code-2026-12-02b"
ELIGIBILITY_MAX_OUTPUT_TOKENS = 4000
# Every new batch is prepared for this (prepare_batch's ``backup``). PRODUCTION's own model was retired by its host
# (404 on 2026-11-12); its settings stay because older batches, their offline recovery and the tests read them.
NEW_BATCHES_USE = "qwen"
# Source checks at preparation (pipeline/source_checks.py). They flag a paper for the reviewer and
# never change an answer, except that a repeat download of a processed paper is not prepared again.
# 2026-11-04 Drive pool: the 20 batch-3 articles ran 5 to 26 pages and 25,530 characters or more;
# a 164-page thesis and a 3-page privacy notice (6,904 characters) were not articles. Whole-text word overlap was 1.0 for the three repeat
# downloads found and at most 0.22 between different papers, interlibrary-loan scans included.
SOURCE_MAX_ARTICLE_PAGES = 40
SOURCE_MIN_EXPORT_CHARS = 15000
SOURCE_DUPLICATE_OVERLAP = 0.8

JEV_MODEL = "typesafe-ai/jev-1.14.0"
JEV_PRICING = {
    "version": "vercel-jev-catalog-2026-10-21", "currency": "USD", "verified_on": "2026-10-21",
    "sources": ["https://ai-gateway.vercel.sh/v1/models"],
    "models": {JEV_MODEL: {"input": "0.042", "output": "0"}},
    "note": "Dated pilot catalog rate, reused without a new catalog request; estimate, not invoice.",
}


@dataclass(frozen=True)
class ProductionProfile:
    # Extraction model and sampling (ExtractionSettings carries the same values).
    model: str = "deepseek-ai/DeepSeek-V4.1-Flash"
    reasoning: str = "medium"
    temperature: float = 0.0
    # A reasoning runaway spends the whole budget and returns nothing; the longest completed
    # call across the 2026-10-23 evals used 14k output tokens, so 16k with one fresh attempt
    # loses nothing and a temperature 0.6 trial was less stable with no fewer loops.
    # The fresh attempt runs at low reasoning effort (extraction._request), because at
    # temperature 0 an identical retry reproduced the loop (Alhawatmeh 2024, 2026-10-24).
    max_output_tokens: int = 16000
    incomplete_retries: int = 1
    timeout_s: float = 120.0
    max_retries: int = 2
    # Pools: routing workers finish before extraction workers begin.
    workers: int = 4
    routing_workers: int = 4
    # Lean Jev packets (lean-packets-v1.1): Jev-selected blocks only, closed over their headings
    # and linked tables. Jev's score scale differs by category, so the group categories cut
    # lower and the front-matter-heavy ones higher; study keeps page 1 because journal names
    # often sit only in header images Jev cannot score; participant and other keep figures
    # because participant flow and attrition often live only in a CONSORT figure. A category
    # where nothing clears its threshold falls back to the safeguarded selection, as does one
    # whose Jev-selected blocks total fewer than lean_minimum_bytes: on papers without a measure
    # Jev clears a heading or two (224 to 639 bytes on Aghaie, Alkasir and Alhawatmeh 2024), the
    # model cannot claim absence from "selected sections", and Presence came back null (2026-10-24).
    packet_policy: str = "lean-packets-v1.1"
    lean_minimum_bytes: int = 1500
    lean_default_threshold: float = .40
    lean_thresholds: MappingProxyType = field(default_factory=lambda: MappingProxyType(
        {"meditation_group": .25, "control_group": .25, "study_characteristics": .50, "other": .50}))
    lean_first_page: tuple = ("study_characteristics",)
    lean_figures: tuple = ("participant_characteristics", "other")
    fallback_threshold: float = .20
    # The Comparator Group 2 dependency gate stays on.
    comparator_gate: bool = True


    def extraction_settings(self):
        """ExtractionSettings carrying exactly these values."""
        return ExtractionSettings(model=self.model, reasoning_effort=self.reasoning,
                                  temperature=self.temperature, timeout_s=self.timeout_s,
                                  max_retries=self.max_retries, max_output_tokens=self.max_output_tokens,
                                  incomplete_retries=self.incomplete_retries)

    def runtime_profile(self, *, workers=None, routing_workers=None):
        """The profile dict the full runtime and batch protocols record."""
        return {"reasoning": self.reasoning, "threshold": self.fallback_threshold,
                "packet_policy": self.packet_policy,
                "max_output_tokens": self.max_output_tokens, "incomplete_retries": self.incomplete_retries,
                "workers": self.workers if workers is None else workers,
                "routing_workers": self.routing_workers if routing_workers is None else routing_workers,
                "comparator_gate": self.comparator_gate}

    def to_dict(self):
        value = {name: getattr(self, name) for name in self.__dataclass_fields__}
        value["lean_thresholds"] = dict(self.lean_thresholds)
        value["lean_first_page"] = list(self.lean_first_page)
        value["lean_figures"] = list(self.lean_figures)
        return {"profile_id": PROFILE_ID, **value}


PRODUCTION = ProductionProfile()


@dataclass(frozen=True)
class BackupProfile:
    model: str
    provider: str
    host: str
    reasoning: str
    eligibility_reasoning: str

    def extraction_settings(self):
        return replace(PRODUCTION.extraction_settings(), model=self.model, host=self.host,
                       reasoning_effort=self.reasoning)

    def eligibility_settings(self):
        return replace(self.extraction_settings(), reasoning_effort=self.eligibility_reasoning,
                       max_output_tokens=ELIGIBILITY_MAX_OUTPUT_TOKENS)


QWEN_BACKUP = BackupProfile(model="alibaba/qwen3.8-flash", provider="gateway", host="alibaba",
                            reasoning="low", eligibility_reasoning="medium")


def component_versions():
    """Every component version a run depends on, in one block.

    Run protocols, batch protocols and routed-extraction summaries record this
    next to ``pipeline_profile`` instead of scattering the
    constants; the full runtime refuses to resume a protocol whose block differs.
    Imports are local so this module stays importable by everything.
    """
    from config import EXPORT_VERSION, PARSE_FORMAT_VERSION
    from pipeline import (batch_pipeline, comparator_gate, condition_vocabulary, content_review,
        context_enrichment, eligibility, eligibility_criteria, excel_export, extraction_models, extraction_source, field_catalog, glyph_repair,
        full_routing_cache, full_schema_models, full_schema_registry, full_schema_requests,
        full_schema_runtime, full_schema_validation, output_contract, programme_routing,
        reviewer_conventions, reviewer_output, reviewer_schema, source_checks, source_layout, study_identity, transport)
    from prompts import explicit_rules, jev_prompts, recording_rules
    return {
        "batch": batch_pipeline.VERSION,
        "code": CODE_VERSION,
        "comparator_evidence": full_schema_models.COMPARATOR_EVIDENCE_VERSION,
        "comparator_gate": comparator_gate.VERSION,
        "comparator_prompt": full_schema_models.COMPARATOR_PROMPT_VERSION,
        "condition_vocabulary": condition_vocabulary.VERSION,
        "content_review": content_review.VERSION,
        "context_enrichment": context_enrichment.VERSION,
        "eligibility": eligibility.VERSION,
        "eligibility_criteria": eligibility_criteria.VERSION,
        "evidence": full_schema_models.EVIDENCE_VERSION,
        "excel_export": excel_export.VERSION,
        "export": EXPORT_VERSION,
        "extraction_definition": field_catalog.EXTRACTION_DEFINITION_VERSION,
        "four_category_evidence": extraction_models.EVIDENCE_VERSION,
        "full_schema_validation": full_schema_validation.VERSION,
        "glyph_repair": glyph_repair.VERSION,
        "output_processing": output_contract.VERSION,
        "packet_policy": PRODUCTION.packet_policy,
        "parse_format": PARSE_FORMAT_VERSION,
        "prompt": full_schema_models.PROMPT_VERSION,
        "recording_rules": recording_rules.VERSION,
        "registry": full_schema_registry.REGISTRY_VERSION,
        "request": full_schema_requests.REQUEST_VERSION,
        "review_policy": field_catalog.REVIEW_POLICY_VERSION,
        "reviewer_conventions": reviewer_conventions.VERSION,
        "reviewer_output": reviewer_output.VERSION,
        "reviewer_schema": reviewer_schema.VERSION,
        "routing": programme_routing.VERSION,
        "routing_cache": full_routing_cache.VERSION,
        "routing_definition": jev_prompts.ROUTING_DEFINITION_VERSION,
        "routing_scores": programme_routing.SCORES_VERSION,
        "rule_presentation": explicit_rules.VERSION,
        "runtime": full_schema_runtime.VERSION,
        "schema": full_schema_models.SCHEMA_VERSION,
        "source_checks": source_checks.VERSION,
        "source_inventory": extraction_source.SOURCE_INVENTORY_VERSION,
        "source_layout": source_layout.LAYOUT_VERSION,
        "study_identity": study_identity.VERSION,
        "transport": transport.VERSION,
    }
PRODUCTION.extraction_settings().validate()
if asdict(PRODUCTION.extraction_settings()) != asdict(ExtractionSettings()):
    raise RuntimeError("config.ExtractionSettings defaults must equal the production profile")
