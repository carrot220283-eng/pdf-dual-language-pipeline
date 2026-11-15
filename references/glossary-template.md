# Glossary template

Copy to `<proj>/GLOSSARY.md` before translation starts, fill it in with the user, and do not change rulings
mid-project. One spelling per term, book-wide.

## 1. Do not translate

| item | example | why |
|---|---|---|
| chapter / section titles | `CHAPTER ONE`, `THE PALM` | they are structural markers, and the heading style must survive |
| proper names | authors, magicians, brands | names are not localized |
| book / magazine / company names | `The Sphinx`, `Genii`, `Abbott's` | searchable identity |
| field labels and numbering | `NOTE.`, `Figure 7`, `EFFECT:`, `PHOTOGRAPH 3` | layout tokens; localization goes through `label_map` instead |
| printed folios | `12`, `xii` | the original pagination is referenced by the review workflow |

## 2. Localize

Countries, cities, ethnic names and well-established place names follow the target-language convention
(`Egypt → 埃及`, `Rome → 罗马`, `London → 伦敦`). When a target-language edition already exists, follow it and
note the source in this file.

## 3. Terms (fill before dispatch)

| source | chosen target | rejected | note |
|---|---|---|---|
|  |  |  |  |
|  |  |  |  |

Rule: the term stays in the source language if the target reader is expected to know it as jargon
(technique names, instrument names), otherwise translate once and use that rendering everywhere.
Whatever you choose, put it here first and grep for drift at the end:

```bash
rg -c "手法|流程" "<proj>/trans"        # or: Select-String -Path trans\*.txt -Pattern "手法|流程"
```

## 4. Numbering and units

- Keep the original numbering (`Step 1`, `1.`, `(a)`) — the target-language text follows the same numbers.
- Convert units only when the source mixes systems; note the conversion in this file.
- Fractions: write `1/2` (ASCII), never `½` — the glyph is missing from most subsets.

## 5. Font-safe characters

Safe: ASCII, CJK punctuation `，。、；：？！“”‘’（）《》——……`, IPA in Latin projects.
Unsafe (will warn as `EXOTIC`): `½ ¼ ¾ ² ³ ¹ • ♠ ♡ ♢ ♣ ♤ ♥ ♦ ♧ ﬁ ﬂ ﬀ ﬃ ﬄ ﬅ ﬆ`.
Replace with ASCII or with the target-language word.
