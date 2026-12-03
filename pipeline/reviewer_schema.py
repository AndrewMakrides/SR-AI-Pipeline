"""Wire schemas carry structure only; field rules live in the system prompt.

``reviewer-json-descriptions-v1`` copied every definition and missingness text
into the JSON schema, duplicating the system prompt's field rules (about 54,000
extra schema characters per paper, never cached). v2 sends the canonical
schema unchanged. The function remains so frozen protocols name one seam.
"""
from copy import deepcopy

VERSION = "reviewer-json-descriptions-v2"


def describe_answers(category, schema):
    return deepcopy(schema)
