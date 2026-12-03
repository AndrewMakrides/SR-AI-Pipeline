"""Source-only request construction for the additive fifteen-category runtime.

No reference comparator, Golden workbook, prior result or review ledger is read.
"""
from pipeline.extraction_images import attach_images
from pipeline.full_schema_registry import REGISTRY

REQUEST_VERSION = "full-schema-request-v2.1"


def build_full_request(category, markdown, source, settings, *, images=(), omitted_images=()):
    """Return a serializable Responses request; no network or source mutation."""
    if category not in REGISTRY:
        raise ValueError("Unknown full-schema category: " + str(category))
    settings.validate()
    spec = REGISTRY[category]
    system, user = spec.system_prompt(), spec.user_prompt(markdown, source)
    schema = spec.response_model.model_json_schema()
    from pipeline.reviewer_schema import describe_answers
    schema = describe_answers(category, schema)
    request = {
        "model": settings.model,
        "store": False,
        "max_output_tokens": settings.max_output_tokens,
        "input": [
            {"role": "system", "content": system},
            {"role": "user", "content": attach_images(user, images, omitted=omitted_images)},
        ],
        "text": {"format": {
            "type": "json_schema", "name": category, "strict": True,
            "schema": schema,
        }},
    }
    if settings.reasoning_effort is not None:
        request["reasoning"] = {"effort": settings.reasoning_effort}
    if settings.temperature is not None:
        request["temperature"] = settings.temperature
    if settings.host:
        # The gateway's provider pin travels in the body under a key the OpenAI client forwards verbatim.
        request["extra_body"] = {"providerOptions": {"gateway": {"only": [settings.host]}}}
    return request


# Familiar entry point for callers already using the subset builder signature.
build_request = build_full_request
