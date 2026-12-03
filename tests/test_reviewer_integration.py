"""Reviewer JSON is produced by real offline entry points, without hosted calls."""
import json

from config import ExtractionSettings
from pipeline.full_schema_requests import build_full_request
from pipeline.full_schema_registry import REGISTRY
from pipeline.reviewer_schema import describe_answers
from tests.test_portable_runtime import synthetic_source, FictionalClient


def test_study_wire_schema_and_deferred_fields_unchanged():
    from pipeline.extraction_models import RESPONSE_MODELS
    schema = RESPONSE_MODELS['study_characteristics'].model_json_schema()
    assert describe_answers('study_characteristics', schema) == schema
    request = build_full_request('study_characteristics', 'Fictional paper', {}, ExtractionSettings())
    assert request['text']['format']['schema'] == schema
    assert 'Do not browse' in request['input'][0]['content']
    assert 'study_id' not in schema['$defs']['ExtractedStudyCharacteristics']['properties']


def test_request_schemas_do_not_duplicate_system_field_rules():
    for category, spec in REGISTRY.items():
        request = build_full_request(category, 'Fictional source only', {}, ExtractionSettings())
        schema = request['text']['format']['schema']
        assert schema == spec.response_model.model_json_schema()
        system = request['input'][0]['content']
        for field in spec.fields:
            if not field.workflow:
                assert f"`{field.key}`:" in system
        assert request['reasoning'] == {'effort': 'medium'}
        assert request['max_output_tokens'] == 16000


def test_batch_record_delivery_and_excel_preserve_comparator_source_associations(tmp_path, monkeypatch):
    from pipeline import batch_pipeline
    from pipeline.storage import atomic_json
    from openpyxl import load_workbook
    category = 'comparator_condition'
    associations = [{'slot': 1, 'arm_name': 'Skills programme'},
                    {'slot': 2, 'arm_name': 'Discussion programme'}]
    values = {category: {'intervention_type': ['CBT', 'CBT']}}
    availability = {c: {k: c == category and k == 'intervention_type'
                       for k in spec.model_keys} for c, spec in REGISTRY.items()}
    rows = {c: {'audit': []} for c in REGISTRY}
    rows[category]['audit'] = [{'field': 'intervention_type', 'comparator_slots': associations}]
    monkeypatch.setattr(batch_pipeline, '_recover_values', lambda *args:
        (values, availability, rows, {}, '0017'))
    directory = tmp_path / 'batch'
    job = {'id': 'fictional', 'paper': 'Fictional', 'doc_id': 'a' * 64,
           'directory': str(tmp_path / 'runtime'), 'source_pdf': str(tmp_path / 'study_id_0017.pdf'),
           'aliases': [], 'source_identity': {}}
    record = batch_pipeline._record_job(directory, job)
    assert record['evidence'][category][0]['comparator_slots'] == associations
    # The sealed record is read again by the real delivery path.
    atomic_json(directory / 'checkpoints/fictional.started.json', {})
    protocol = {'jobs': [job], 'batch_id': 'fictional-batch',
                'nominal_llm_calls_maximum': 0, 'transport_attempts_maximum': 0,
                'new_jev_calls_maximum': 0}
    atomic_json(directory / 'protocol.json', protocol)
    batch_pipeline._deliver(directory, protocol, export=True)
    bundle = json.loads((directory / 'reviewer_outputs.json').read_text())['papers'][0]['output']
    assert bundle['values'][category]['intervention_type'] == 'CBT; CBT'
    assert bundle['canonical_values'][category]['intervention_type'] == ['CBT', 'CBT']
    assert bundle['comparator_slots']['associations'] == [associations]
    manifest = json.loads((directory / 'extracted_studies.manifest.json').read_text())
    assert manifest['rows'][0]['reviewer_output']['comparator_slots']['associations'] == [associations]
    book = load_workbook(directory / 'extracted_studies.xlsx')
    assert book['Sheet1']['AJ3'].value == 'CBT; CBT'
    book.close()
