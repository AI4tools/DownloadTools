# License notes for 3D assets

This is a practical checklist, not legal advice.

## Common licenses

| License | Commercial use | Attribution | Derivatives |
|---|---|---|---|
| CC0 / Public Domain | Yes | Not required | Any |
| CC-BY | Yes | Required | Any, keep attribution |
| CC-BY-SA | Yes | Required | Derivative must use the same license |
| CC-BY-NC | **No** | Required | Any, non-commercial |
| CC-BY-NC-SA | **No** | Required | Same license, non-commercial |
| CC-BY-ND | Yes | Required | No derivatives |
| "Free Standard" / Fab Free / Unity EULA | Per asset | Per asset | Per asset |

## What counts as commercial

Usually commercial: selling a game/app, in-app purchases, ads, subscriptions,
client work, paid exhibitions, paid courses, crowdfunding rewards, merch, or a
portfolio/reel used to sell your services.

Usually non-commercial: personal study, internal prototypes, free demos with no
monetization, non-profit/teaching use (check the institution's rules).

Gray areas: a free demo that promotes a paid product; a company internal demo
that later ships. If the final product makes money, replace NC assets or buy a
commercial license before release.

## Attribution template

```
"<Model name>" by <Author>, licensed under <License>,
source: <Sketchfab/Poly Haven URL>, accessed <date>.
```

For CC-BY, include author, title, source link, license name/link, and note any
changes. Put this in a `CREDITS.md` next to the project (and in an in-app credits
screen if the license requires it).

## Mixed scenes

- If one asset is NC, the whole distributed scene is effectively non-commercial.
- If one asset is SA, the derivative-scene obligation may be triggered; this is
  usually undesirable for games.
- Prefer CC0/CC-BY for anything that may ship commercially.
- Keep a per-asset table: file, model, author, source, license, modifications.

## Sketchfab

- `license.label` in the API gives the license (`CC Attribution`,
  `CC Attribution-NonCommercial`, `Free Standard`, ...).
- "Downloadable" does not mean commercial use is allowed.
- The author may change the license later; record the license at download time
  (screenshot or API JSON).

## Fab / Unity Asset Store

- Free assets often have a per-asset EULA; "free" is not "CC0".
- Unity Standard EULA generally allows use in projects but not redistribution
  of raw assets.
- Paid assets cannot be shared with other people or uploaded to public repos.

## Poly Haven

- CC0. No attribution required, but crediting Poly Haven is good practice.
