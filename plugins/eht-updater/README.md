# E-Hentai Updater

Stash external plugin for galleries whose folder name is `gid_token`.

## What it does

- Fetches metadata from E-Hentai using the folder name.
- Updates gallery title, date, rating, URL and `organized`.
- Reuses existing `Audience`, `Language`, `Artist`, and `Group` tags when present.
- Auto-creates missing `Audience`, `Gay`, `Straight`, `Artist`, `No Artist`, `Group`, `No Group`, language parent tags, `<Language> Subtitle` tags, and artist/group child tags when needed.
- Formats artist and group child tag names in Title Case while preserving the raw E-Hentai tag (such as `artist:example artist` or `group:example group`) as an alias for deduplication.

## Tasks and hooks

- `Update Unorganized Galleries`: update every gallery that is not organized yet.
- `Force Update All`: overwrite the metadata of every matching gallery.
- `Preview Update`: show the planned changes without writing them.
- `Auto Update After Scan`: runs when a scan creates or updates a gallery, not when you edit one.
  It queues `Update Unorganized Galleries` as a background job, so the scan does not wait for
  E-Hentai. While that job waits to start, later galleries queue nothing more, so a scan ends with
  a single job, which shows up under `Settings -> Tasks`.

## Expected Tag Structure

```mermaid
flowchart TD
    Audience["Audience"]
    Gay["Gay"]
    Straight["Straight"]
    Extra["Extra (optional)"]

    Language["Language"]
    English["English"]
    EnglishSubtitle["English Subtitle"]
    EnglishDialogue["English Dialogue (optional)"]
    Japanese["Japanese"]
    JapaneseSubtitle["Japanese Subtitle"]
    JapaneseDialogue["Japanese Dialogue (optional)"]

    Audience --> Gay
    Audience --> Straight
    Audience --> Extra

    Language --> English
    English --> EnglishSubtitle
    English --> EnglishDialogue
    Language --> Japanese
    Japanese --> JapaneseSubtitle
    Japanese --> JapaneseDialogue

    Artist["Artist (画师)"]
    NoArtist["No Artist (无画师)"]
    ArtistSample["Example Artist (alias: artist:example artist)"]
    Group["Group (社团)"]
    NoGroup["No Group (无社团)"]
    GroupSample["Example Group (alias: group:example group)"]

    Artist --> NoArtist
    Artist --> ArtistSample
    Group --> NoGroup
    Group --> GroupSample
```

- `Audience` is a root tag.
- `Gay` and `Straight` must be direct children of `Audience`.
- Additional audience child tags are allowed, for example `Extra`.
- `Language` is a root tag.
- Each language tag such as `English` or `Japanese` is a direct child of `Language`.
- Each subtitle tag such as `English Subtitle` is a child of its language tag.
- Additional child tags under each language are allowed, for example `English Dialogue` or `Japanese Dialogue`.
- `Artist` and `Group` are root tags (or aliases on existing extended-attribute tags such as `画师` and `社团`), with `No Artist` (`无画师`) and `No Group` (`无社团`) as fallback child tags when E-Hentai has no `artist:` or `group:` tag; specific child tags are formatted in Title Case with the raw `artist:...` / `group:...` tag stored as an alias.

## Requirements

- Stash external plugins enabled.
- Python available on `PATH` as `python3`.
- Gallery folders named like `123456_abcdef1234`.

## Notes

- The plugin no longer hardcodes your library path.
- The plugin no longer depends on fixed tag IDs from one specific Stash database.
- If your tag tree uses different names than `Audience`, `Gay`, `Straight`, `Language`, `Artist`, or `Group`, adjust the constants at the top of `sync_logic.py`.
