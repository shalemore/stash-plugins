# pyright: reportAny=false, reportUnusedCallResult=false
from __future__ import annotations

import importlib.util
import sys
from types import ModuleType, SimpleNamespace
from typing import Protocol
from unittest.mock import patch

from stash_plugin import StashClient

from catalog import PLUGINS_DIR

PLUGIN = PLUGINS_DIR / "eht-updater"


class _TagProto(Protocol):
    id: str
    name: str
    aliases: list[str]
    children: list[_TagProto]


class _TaxonomyProto(Protocol):
    client: StashClient
    audience_root: _TagProto
    language_root: _TagProto
    languages: list[object]
    prefixed_roots: dict[str, _TagProto]
    prefixed_empty_tags: dict[str, _TagProto]

    def resolve_prefixed_tag_ids(
        self, spec: object, tags: list[str], logs: list[str]
    ) -> list[str]: ...


def load_sync_logic() -> ModuleType:
    previous_stash_api = sys.modules.pop("stash_api", None)
    previous_ehentai_api = sys.modules.pop("ehentai_api", None)
    sys.path.insert(0, str(PLUGIN))
    try:
        spec = importlib.util.spec_from_file_location(
            "eht_updater_sync_logic", PLUGIN / "sync_logic.py"
        )
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(PLUGIN))
        sys.modules.pop("stash_api", None)
        sys.modules.pop("ehentai_api", None)
        if previous_stash_api is not None:
            sys.modules["stash_api"] = previous_stash_api
        if previous_ehentai_api is not None:
            sys.modules["ehentai_api"] = previous_ehentai_api


sync_logic = load_sync_logic()
ARTIST_SPEC, GROUP_SPEC = sync_logic.PREFIXED_TAG_SPECS


def make_taxonomy(*, dry_run: bool = False) -> _TaxonomyProto:
    Tag = sync_logic.Tag
    no_artist = Tag("1207", "无画师", ["No Artist"])
    no_group = Tag("1208", "无社团", ["No Group"])
    taxonomy: _TaxonomyProto = sync_logic.Taxonomy(
        client=StashClient("http://127.0.0.1:9999/graphql", None, None),
        dry_run=dry_run,
        audience_root=Tag("649", "受众", ["Audience"]),
        language_root=Tag("64", "语言", ["Language"]),
        languages=[],
        prefixed_roots={
            "artist": Tag("1067", "画师", ["Artist"], [no_artist]),
            "group": Tag("1068", "社团", ["Group"], [no_group]),
        },
        prefixed_empty_tags={
            "artist": no_artist,
            "group": no_group,
        },
    )
    return taxonomy


def test_parse_prefixed_tags_deduplicates_and_formats_title_case() -> None:
    tags = [
        "artist:example artist",
        "Artist:Example Artist",
        "artist:example-artist",
        "artist:example  artist",
        "artist:  ",
        "group:example group",
        "male:muscle",
    ]
    assert sync_logic.parse_prefixed_tags(tags, "artist") == [
        ("artist:example artist", "Example Artist")
    ]
    assert sync_logic.parse_prefixed_tags(tags, "group") == [
        ("group:example group", "Example Group")
    ]


def test_resolve_prefixed_tag_ids_creates_title_case_with_raw_alias() -> None:
    taxonomy = make_taxonomy(dry_run=False)
    logs: list[str] = []

    with (
        patch.object(sync_logic, "search_tags", return_value=[]),
        patch.object(
            sync_logic,
            "create_tag",
            return_value={
                "id": "2001",
                "name": "Example Artist",
                "aliases": ["artist:example artist"],
            },
        ) as mock_create,
    ):
        ids = taxonomy.resolve_prefixed_tag_ids(ARTIST_SPEC, ["artist:example artist"], logs)

    assert ids == ["2001"]
    mock_create.assert_called_once_with(
        taxonomy.client, "Example Artist", ["1067"], aliases=["artist:example artist"]
    )


def test_resolve_prefixed_tag_ids_reuses_global_tag_matched_by_alias() -> None:
    taxonomy = make_taxonomy(dry_run=False)
    logs: list[str] = []
    global_tag = {
        "id": "3001",
        "name": "示例画师",
        "aliases": ["artist:example artist"],
        "children": [],
    }

    with (
        patch.object(sync_logic, "search_tags", return_value=[global_tag]) as mock_search,
        patch.object(sync_logic, "create_tag") as mock_create,
    ):
        first = taxonomy.resolve_prefixed_tag_ids(ARTIST_SPEC, ["artist:example artist"], logs)
        second = taxonomy.resolve_prefixed_tag_ids(ARTIST_SPEC, ["artist:example artist"], logs)

    assert first == ["3001"]
    assert second == ["3001"]
    mock_create.assert_not_called()
    assert mock_search.call_count == 1
    assert len(taxonomy.prefixed_roots["artist"].children) == 1


def test_resolve_prefixed_tag_ids_falls_back_to_empty_tag_when_absent() -> None:
    taxonomy = make_taxonomy(dry_run=False)
    logs: list[str] = []

    with (
        patch.object(sync_logic, "search_tags") as mock_search,
        patch.object(sync_logic, "create_tag") as mock_create,
    ):
        artist_ids = taxonomy.resolve_prefixed_tag_ids(ARTIST_SPEC, ["male:muscle"], logs)
        group_ids = taxonomy.resolve_prefixed_tag_ids(GROUP_SPEC, ["male:muscle"], logs)

    assert artist_ids == ["1207"]
    assert group_ids == ["1208"]
    mock_search.assert_not_called()
    mock_create.assert_not_called()


def test_resolve_prefixed_tag_ids_prefers_local_child_without_search() -> None:
    taxonomy = make_taxonomy(dry_run=False)
    taxonomy.prefixed_roots["artist"].children.append(
        sync_logic.Tag("2001", "Example Artist", ["artist:example artist"])
    )
    logs: list[str] = []

    with (
        patch.object(sync_logic, "search_tags") as mock_search,
        patch.object(sync_logic, "create_tag") as mock_create,
    ):
        ids = taxonomy.resolve_prefixed_tag_ids(ARTIST_SPEC, ["artist:example artist"], logs)

    assert ids == ["2001"]
    mock_search.assert_not_called()
    mock_create.assert_not_called()


def test_sync_gallery_metadata_replaces_old_artist_group_and_keeps_unrelated_tags() -> None:
    taxonomy = make_taxonomy(dry_run=False)
    Tag = sync_logic.Tag
    taxonomy.audience_root.children.extend([Tag("650", "Gay", []), Tag("652", "Straight", [])])
    taxonomy.language_root.children.append(
        Tag("781", "Chinese", [], [Tag("929", "Chinese Subtitle", [])])
    )
    taxonomy.languages.append(sync_logic.Language.from_tag(taxonomy.language_root.children[0]))
    taxonomy.prefixed_roots["artist"].children.extend(
        [
            Tag("2001", "Old Artist", ["artist:old artist"]),
            Tag("2002", "Example Artist", ["artist:example artist"]),
        ]
    )
    taxonomy.prefixed_roots["group"].children.append(
        Tag("2101", "Example Group", ["group:example group"])
    )

    gallery = {
        "id": "2682",
        "organized": False,
        "folder": {"path": "/data/manga/1017154_da745213f4"},
        "tags": [
            {"id": "652"},  # old Straight -> replaced with Gay (650)
            {"id": "2001"},  # old Artist -> removed
            {"id": "9999"},  # unrelated tag -> preserved
        ],
    }
    meta = SimpleNamespace(
        title="Sample Title",
        date="2017-01-12",
        rating100=100,
        tags=[
            "language:chinese",
            "male:males only",
            "artist:example artist",
            "group:example group",
        ],
    )
    with (
        patch.object(sync_logic, "fetch_ehentai", return_value=(meta, [])),
        patch.object(
            sync_logic,
            "update_gallery",
            return_value={"id": "2682", "title": "Sample Title", "organized": True},
        ) as mock_update,
    ):
        result = sync_logic.sync_gallery_metadata(
            taxonomy, sync_logic.Target(gallery, 1017154, "da745213f4")
        )

    assert result["payload"]["tag_ids"] == ["2002", "2101", "650", "929", "9999"]
    mock_update.assert_called_once()


def test_resolve_prefixed_tag_ids_dry_run_skips_creation_and_caches_misses() -> None:
    taxonomy = make_taxonomy(dry_run=True)
    logs: list[str] = []

    with (
        patch.object(sync_logic, "search_tags", return_value=[]) as mock_search,
        patch.object(sync_logic, "create_tag") as mock_create,
    ):
        first = taxonomy.resolve_prefixed_tag_ids(GROUP_SPEC, ["group:example group"], logs)
        second = taxonomy.resolve_prefixed_tag_ids(GROUP_SPEC, ["group:example group"], logs)

    assert first == []
    assert second == []
    mock_create.assert_not_called()
    assert mock_search.call_count == 2
    assert any(
        "Would create Group tag: Example Group (alias=group:example group)" in m for m in logs
    )
