"""Experiment routing tests are offline; injected clients never reach Gateway."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

from config import PROJECT_ROOT
from pipeline import classification as old
from pipeline import programme_routing as routing
from pipeline.extraction import load_source
from pipeline.extraction_images import load_images
from pipeline.storage import atomic_json, digest, file_hash

PRICING = {"version": "offline", "currency": "USD", "models": {
    old.JEV_MODEL: {"input": "0.042", "output": "0"}}}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("No live calls in routing tests")
    monkeypatch.setattr(old.JevClient, "evaluate", forbidden)
    monkeypatch.setattr("socket.create_connection", forbidden)


def fixture_source(tmp_path, *, large=0, carriage_return=False):
    report = tmp_path / "report"
    report.mkdir()
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"test pdf identity")
    text, items = "Export preamble.\n\n", []
    title = "# Noticing\t\r \u00a0Feel Good Moments" if carriage_return else "# Paper"
    for i, (page, body) in enumerate(((1, title), (2, "## Methods"),
            (2, "Recruitment and eligibility."), (3, "## Results"),
            (3, "A"), (3, "B"), (3, "C"), (3, "D"), (3, "E"),
            (4, "## References"), (4, "Cited source." + "x" * large))):
        sid = f"#/texts/{i}"
        anchor = old._anchor(str(page) + sid)
        text += f'<a id="{anchor}"></a>\n\n{body}\n\n'
        items.append({"source_id": sid, "page": page})
    (report / "document.md").write_bytes(text.encode("utf-8"))
    identity = {"doc_id": file_hash(pdf), "parse_id": "fixture"}
    manifest = {"identity": identity, "identity_hash": digest(identity),
        "artifacts": {"document.md": file_hash(report / "document.md")},
        "coverage": {"items": items, "fragments": []}}
    atomic_json(report / "document.manifest.json", manifest)
    source = {**identity, "report_dir": str(report), "source_pdf": str(pdf),
        "manifest_sha256": file_hash(report / "document.manifest.json"),
        "markdown_sha256": file_hash(report / "document.md"), "export_identity": digest(identity)}
    return text, source, []


@pytest.fixture
def prepared(tmp_path):
    return routing.prepare_routing(*fixture_source(tmp_path))


def raw_response(prepared, probability=.19):
    return {"model": old.JEV_MODEL, "answers": {u["id"]: {"type": "boolean", "probability": probability}
        for u in prepared["units"]}, "usage": {"inputTokens": 1000, "outputTokens": 10},
        "providerMetadata": {"gateway": {"cost": "0.000042"}}}


class Client:
    def __init__(self, raw, text=None):
        self.raw, self.calls = raw, []
        self.last_response_text = text
    def evaluate(self, request, *, timeout):
        self.calls.append((deepcopy(request), timeout))
        if isinstance(self.raw, Exception):
            raise self.raw
        return deepcopy(self.raw)


def test_cold_gateway_credentials_are_persisted_and_fatal(prepared, tmp_path, monkeypatch):
    from pipeline.full_routed_extraction import _routing_fatal
    monkeypatch.delenv("AI_GATEWAY_API_KEY", raising=False)
    record = routing.acquire_scores(prepared, tmp_path / "cold", live=True)
    saved = json.loads((tmp_path / "cold/scores.json").read_text())
    assert saved == record
    assert record["failure"] == {"type": "CredentialError"}
    assert record["attempts"] == []
    assert _routing_fatal(saved) == "authentication_or_configuration_error"


@pytest.mark.parametrize("code,expected", [
    ("insufficient_quota", "quota_exhausted"),
    ("credit_balance_exhausted", "quota_exhausted"),
    ("billing_hard_limit_reached", "quota_exhausted"), (None, None), ("unknown", None)])
def test_gateway_quota_evidence_survives_restart(prepared, tmp_path, code, expected):
    from pipeline.full_routed_extraction import _routing_fatal
    error = RuntimeError("provider text must not be persisted")
    error.code, error.status_code = code, 429
    routing.acquire_scores(prepared, tmp_path / "quota", client=Client(error))
    record = json.loads((tmp_path / "quota/scores.json").read_text())
    assert record["fatal_stop_reason"] == _routing_fatal(record) == expected
    assert record["attempts"][0]["provider_code"] == (code if expected else None)
    assert record["attempts"][0]["http_status"] == 429
    assert "provider text" not in json.dumps(record)


def test_gateway_local_error_and_normal_model_are_not_fatal(prepared, tmp_path):
    from pipeline.full_routed_extraction import _routing_fatal
    record = routing.acquire_scores(prepared, tmp_path / "local", client=Client(ValueError("local")))
    assert _routing_fatal(record) is None
    good = routing.acquire_scores(prepared, tmp_path / "good", client=Client(raw_response(prepared)))
    assert _routing_fatal(good) is None
    good["attempts"][0]["returned_model"] = "wrong-model"
    assert _routing_fatal(good) == "model_configuration_conflict"


@pytest.mark.parametrize("damage", ["missing", "malformed", "mismatched"])
def test_full_cache_verification_raises_typed_integrity(prepared, tmp_path, damage):
    from pipeline.full_routing_cache import acquire_cached_scores, verify_entry
    from pipeline.runtime_policy import FrozenIntegrityError
    _, cache = acquire_cached_scores(prepared, tmp_path / "scores", cache_dir=tmp_path / "cache",
                                    client=Client(raw_response(prepared)))
    entry = Path(cache["entry"])
    manifest = entry / "response.json"
    if damage == "missing":
        manifest.unlink()
    else:
        manifest.write_text("{" if damage == "malformed" else "{}")
    with pytest.raises(FrozenIntegrityError):
        verify_entry(prepared, entry)
    with pytest.raises(FrozenIntegrityError):
        routing.acquire_scores(prepared, tmp_path / "import", import_directory=entry)


def score(prepared, tmp_path, *, raw=None, name="scores"):
    return routing.acquire_scores(prepared, tmp_path / name,
        client=Client(raw if raw is not None else raw_response(prepared)), pricing=PRICING)


def test_preparation_lossless_threshold_independent_and_no_reference(prepared):
    assert "threshold" not in prepared
    assert "providerOptions" not in prepared["request"]
    assert ''.join(u['text'] for u in prepared['units']) == Path(prepared['source']['report_dir'], 'document.md').read_text()
    assert set(prepared['request']['questions']) == {u['id'] for u in prepared['units']}
    assert all(u['id'] in prepared['request']['questions'][u['id']]['instructions'] for u in prepared['units'])
    assert not any(term in json.dumps(prepared['request']).lower() for term in ('golden', 'previous output', 'review notes'))
    routing.verify_prepared(prepared)






def test_one_call_scores_reused_at_all_thresholds_without_charges(prepared, tmp_path):
    client = Client(raw_response(prepared))
    record = routing.acquire_scores(prepared, tmp_path/'scores', client=client, pricing=PRICING)
    assert record['status'] == 'completed' and len(client.calls) == 1
    assert client.calls[0] == (prepared['request'],120)
    assert record['cost']['estimated_cost_usd'] == pytest.approx(.000042)
    for threshold in [.2,.3,.4,.5,.6,.7,.8]:
        selected = routing.select_packet(prepared, record, threshold)
        assert selected['attempts'] == [] and selected['current_classification_cost_usd'] == 0
    assert len(client.calls) == 1
    with pytest.raises(FileExistsError):
        routing.acquire_scores(prepared, tmp_path/'scores', client=client)
    assert len(client.calls) == 1


@pytest.mark.parametrize('threshold', [.19999,.800001,.9,1,True,None,'0.2',float('nan')])
def test_threshold_outside_approved_range_rejected(prepared, threshold):
    with pytest.raises(ValueError, match='between .20 and .80'):
        routing.select_packet(prepared, {}, threshold)


def test_boundary_and_single_neighbor_closure(prepared, tmp_path):
    raw = raw_response(prepared, 0)
    target = next(u for u in prepared['units'] if u['text'].endswith('C\n\n'))
    raw['answers'][target['id']]['probability'] = .8
    record = score(prepared,tmp_path,raw=raw)
    result = routing.select_packet(prepared,record,.8)
    selected = [u['text'] for u in prepared['units'] if u['id'] in result['packet']['selected_ids']]
    assert target['id'] in result['packet']['jev_selected_ids']
    assert any(s.endswith('B\n\n') for s in selected) and any(s.endswith('D\n\n') for s in selected)
    assert not any(s.endswith('A\n\n') or s.endswith('E\n\n') for s in selected)
    assert 'Omitted source blocks' in result['packet']['markdown']
    raw['answers'][target['id']]['probability'] = .799999
    lower = score(prepared,tmp_path,raw=raw,name='lower')
    assert target['id'] not in routing.select_packet(prepared,lower,.8)['packet']['selected_ids']


def test_long_context_selected_before_call_and_hard_limit(tmp_path):
    prepared = routing.prepare_routing(*fixture_source(tmp_path,large=34000))
    assert prepared['request']['providerOptions'] == {'typesafe': {'longContext':True}}
    assert prepared['preflight']['context_mode'] == 'long'
    original = deepcopy(prepared['request'])
    huge = deepcopy(original)
    huge['state']['blocks'][0]['text'] = 'x'*262000
    with pytest.raises(ValueError,match='context bound'):
        routing.request_preflight(huge)
    assert prepared['request'] == original


@pytest.mark.parametrize('kind',['missing','unexpected','invalid','wrong_type','wrong_model'])
def test_invalid_scores_fail_with_one_recorded_charge(prepared,tmp_path,kind):
    raw = raw_response(prepared)
    first = next(iter(raw['answers']))
    if kind=='missing': raw['answers'].pop(first)
    if kind=='unexpected': raw['answers']['extra']={'type':'boolean','probability':.5}
    if kind=='invalid': raw['answers'][first]['probability']=1.1
    if kind=='wrong_type': raw['answers'][first]['type']='score'
    if kind=='wrong_model': raw['model']='other'
    client = Client(raw)
    record = routing.acquire_scores(prepared,tmp_path/'scores',client=client,pricing=PRICING)
    assert record['status']=='failed' and len(client.calls)==len(record['attempts'])==1
    assert (tmp_path/'scores'/'response.json').exists()
    if kind!='wrong_model': assert record['cost']['estimated_cost_usd']==pytest.approx(.000042)
    with pytest.raises(ValueError,match='incomplete'):
        routing.select_packet(prepared,record,.2)


def test_duplicate_raw_scores_and_timeout_never_retry(prepared,tmp_path):
    for name,client in [('duplicate',Client(raw_response(prepared),' {"answers":{},"answers":{}}')),
                         ('timeout',Client(TimeoutError('Timed out')))]:
        record=routing.acquire_scores(prepared,tmp_path/name,client=client,pricing=PRICING)
        assert record['status']=='failed' and len(client.calls)==len(record['attempts'])==1
        assert record['cost']['unpriced_attempts']==1


def test_offline_has_no_call_or_packet(prepared,tmp_path):
    record=routing.acquire_scores(prepared,tmp_path/'scores')
    assert record['status']=='prepared' and record['scores'] is None
    assert record['attempts']==[] and record['current_classification_cost_usd']==0


def test_frozen_source_and_score_tampering_block_without_fallback(prepared,tmp_path):
    record=score(prepared,tmp_path)
    record['scores'][next(iter(record['scores']))]=.6
    with pytest.raises(ValueError,match='frozen Jev'):
        routing.select_packet(prepared,record,.2)
    Path(prepared['source']['report_dir'],'document.md').write_text('Tampered')
    client=Client(raw_response(prepared))
    with pytest.raises(ValueError):
        routing.acquire_scores(prepared,tmp_path/'bad',live=True,client=client)
    assert client.calls==[] and not (tmp_path/'bad').exists()


def test_new_category_explicit_versioned_profile_and_unchanged_existing_profiles(prepared,tmp_path):
    source=prepared['source']; md=Path(source['report_dir'],'document.md').read_text()
    profile={'definition':'Reported disease outcome scores and timing.','prompt_version':'fixture-v1',
        'routing_version':'fixture-routing-v1','policy_version':'fixture-selection-v1',
        'safeguard_policy':'tables_methods_results'}
    new=routing.prepare_routing(md,source,[],category='outcomes',profile=profile)
    record=score(new,tmp_path)
    assert routing.select_packet(new,record,.8)['status']=='completed'
    with pytest.raises(ValueError,match='explicit'):
        routing.prepare_routing(md,source,[],category='outcomes',definition='Only text')
    with pytest.raises(ValueError,match='cannot be replaced'):
        routing.prepare_routing(md,source,[],definition='Replace Study meaning')


def test_saved_acquisition_cost_and_attempt_tampering_rejected(prepared,tmp_path):
    score(prepared,tmp_path)
    attempt=json.loads((tmp_path/'scores/attempt.json').read_text())
    attempt['usage']['inputTokens']=123456
    atomic_json(tmp_path/'scores/attempt.json',attempt)
    with pytest.raises(ValueError,match='attempt differs'):
        routing.load_scores(prepared,tmp_path/'scores')


def test_fragment_page_and_bundle_content_must_be_verified(tmp_path):
    text, source, images=fixture_source(tmp_path)
    report=Path(source['report_dir'])
    fid='tables-0'; bid='bundle-fixture'; anchor=old._anchor(fid)
    text+=f'<a id="{anchor}"></a>\n\n<table><tr><td>Example</td></tr></table>\n'
    (report/'document.md').write_text(text)
    manifest=json.loads((report/'document.manifest.json').read_text())
    fragment={'fragment_id':fid,'pages':[3],'primary':{'representation':'original','html':'Example'}}
    bundle={'doc_id':source['doc_id'],'parse_id':source['parse_id'],'bundle_id':bid,'fragments':[fragment]}
    review={'doc_id':source['doc_id'],'parse_id':source['parse_id'],'evidence_bundles':[bundle]}
    manifest['identity']['bundle_hash']=digest([bundle])
    manifest['identity_hash']=source['export_identity']=digest(manifest['identity'])
    manifest['coverage']['fragments']=[fid]
    manifest['coverage']['items'].append({'fragment_id':fid,'page':3,'source_id':'#/tables/0','bundle_id':bid})
    manifest['artifacts']['document.md']=source['markdown_sha256']=file_hash(report/'document.md')
    atomic_json(report/'document.manifest.json',manifest)
    source['manifest_sha256']=file_hash(report/'document.manifest.json')
    atomic_json(report/'review_data.json',review)
    prepared=routing.prepare_routing(text,source,images)
    assert next(u for u in prepared['units'] if anchor in u['anchors'])['pages']==[3]
    review['evidence_bundles'][0]['fragments'][0]['pages']=[9]
    atomic_json(report/'review_data.json',review)
    with pytest.raises(ValueError,match='bundle content'):
        routing.prepare_routing(text,source,images)
    (report/'review_data.json').unlink()
    with pytest.raises(ValueError,match='Missing'):
        routing.prepare_routing(text,source,images)


def test_lean_packet_selects_scored_blocks_with_headings_and_records_policy(prepared, tmp_path):
    target = prepared["units"][-1]
    raw = raw_response(prepared, .1)
    raw["answers"][target["id"]]["probability"] = .9
    record = score(prepared, tmp_path, raw=raw)
    policy = {**routing.lean_policy(prepared["category"]), "first_page": False, "minimum_bytes": 0}
    result = routing.select_lean_packet(prepared, record, policy)
    packet = result["packet"]
    assert result["status"] == "completed" and packet["routing_method"] == "jev_only"
    assert packet["jev_selected_ids"] == [target["id"]]
    assert set(packet["selected_ids"]) == {target["id"], *[h for h in target["heading_ids"] if h != target["id"]]}
    assert result["packet_policy"] == policy and result["threshold"] == .5  # study_characteristics cuts at .50
    assert sum(d["disposition"] == "retain" for d in result["decisions"]) == len(packet["selected_ids"])


def test_lean_packet_falls_back_when_only_a_heading_clears_the_threshold(prepared, tmp_path):
    # Aghaie, Alkasir and Alhawatmeh 2024: Jev cleared one or two headings (224 to 639 bytes) for a
    # qualitative category the paper lacks, and the model could not call absence from that scope.
    target = prepared["units"][-1]
    raw = raw_response(prepared, .1)
    raw["answers"][target["id"]]["probability"] = .9
    record = score(prepared, tmp_path, raw=raw)
    policy = {**routing.lean_policy(prepared["category"]), "first_page": False, "minimum_bytes": target["bytes"] + 1}
    result = routing.select_lean_packet(prepared, record, policy)
    assert result["packet_policy"]["mode"] == "fallback_safeguards"
    assert result["packet"] == routing.select_packet(prepared, record, .2)["packet"]
    assert routing.lean_policy("phenomenological_assessment")["minimum_bytes"] == 1500


def test_lean_packet_falls_back_to_safeguards_when_nothing_clears_the_threshold(prepared, tmp_path):
    record = score(prepared, tmp_path, raw=raw_response(prepared, .1))
    policy = {**routing.lean_policy(prepared["category"]), "first_page": False}
    result = routing.select_lean_packet(prepared, record, policy)
    assert result["packet_policy"]["mode"] == "fallback_safeguards"
    assert result["packet"]["routing_method"] == "jev" and result["threshold"] == routing.FALLBACK_THRESHOLD
    assert result["packet"] == routing.select_packet(prepared, record, .2)["packet"]


def test_lean_packet_first_page_pin_keeps_front_matter_without_jev_support(prepared, tmp_path):
    record = score(prepared, tmp_path, raw=raw_response(prepared, .1))
    result = routing.select_lean_packet(prepared, record)  # study_characteristics pins page 1
    first = prepared["units"][0]["id"]
    assert result["packet_policy"]["mode"] == "jev_only" and result["packet"]["jev_selected_ids"] == []
    assert first in result["packet"]["selected_ids"]
    assert "first_page" in next(d for d in result["decisions"] if d["id"] == first)["reasons"]


def test_lean_policy_thresholds_follow_the_evaluated_scale():
    assert routing.lean_policy("meditation_group")["threshold"] == .25
    assert routing.lean_policy("control_group")["threshold"] == .25
    assert routing.lean_policy("other")["threshold"] == .5
    assert routing.lean_policy("psychological_measures") == {
        "version": "lean-packets-v1.1", "mode": "jev_only", "threshold": .4, "first_page": False, "figures": False,
        "fallback_threshold": .2, "minimum_bytes": 1500}
    assert routing.lean_policy("other")["figures"] and routing.lean_policy("participant_characteristics")["figures"]


def test_a_lone_carriage_return_in_the_paper_text_is_not_a_changed_source(tmp_path):
    # The 2026-11-04 50-paper batch stopped at an intervention handout whose PDF text carries 1,593 lone
    # carriage returns: re-reading document.md as text turned them into newlines, so the check saw a change.
    prepared = routing.prepare_routing(*fixture_source(tmp_path, carriage_return=True))
    routing.verify_prepared(prepared)
