# pyright: reportAny=false, reportUnusedCallResult=false
from __future__ import annotations

import importlib.util
import sys
from types import ModuleType

from stash_plugin import HookContext

from catalog import PLUGINS_DIR

PLUGIN = PLUGINS_DIR / "extended-attributes"


def load_attributes() -> ModuleType:
    previous_stash_api = sys.modules.pop("stash_api", None)
    sys.path.insert(0, str(PLUGIN))
    try:
        spec = importlib.util.spec_from_file_location(
            "extended_attributes_attributes", PLUGIN / "attributes.py"
        )
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(PLUGIN))
        sys.modules.pop("stash_api", None)
        if previous_stash_api is not None:
            sys.modules["stash_api"] = previous_stash_api


attributes = load_attributes()


def make_hook(input_fields: list[str], hook_input: dict[str, object] | None) -> HookContext:
    return HookContext(
        id="1",
        input=hook_input,
        input_fields=input_fields,
    )


def test_resolve_preferred_tag_ids_missing_key_in_input_returns_none() -> None:
    assert attributes.resolve_preferred_tag_ids(make_hook(["tag_ids"], None)) is None
    assert attributes.resolve_preferred_tag_ids(make_hook(["tag_ids"], {"id": "1"})) is None


def test_resolve_preferred_tag_ids_single_and_bulk() -> None:
    assert attributes.resolve_preferred_tag_ids(make_hook(["tag_ids"], {"tag_ids": [1, "2"]})) == [
        "1",
        "2",
    ]
    assert attributes.resolve_preferred_tag_ids(
        make_hook(["tag_ids"], {"tag_ids": {"ids": ["3"], "mode": "ADD"}})
    ) == ["3"]
    assert (
        attributes.resolve_preferred_tag_ids(
            make_hook(["tag_ids"], {"tag_ids": {"ids": ["3"], "mode": "REMOVE"}})
        )
        is None
    )
