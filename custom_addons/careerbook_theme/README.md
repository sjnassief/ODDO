# CareerBook Theme — built on Odoo Community

Re-skins the entire Odoo 19 interface to the **Career Book** brand book
(Version 3.2 · 2026). Everything below is traced to a specific page of
`BrandBook.pdf` in the repository root.

---

## Color system — Brand Book p.38

| Role | Token | Hex | Where it is used |
|---|---|---|---|
| Primary | Navy | `#002244` | Navbar, headings, footers, modal headers, table heads |
| Accent | Teal | `#00BFA5` | CTAs, active states, underlines, focus rings, badges |
| Secondary text | Gray | `#757575` | Labels, captions, metadata, placeholders |
| Surface | Off-White | `#FAFAFA` | App background, sheet background |
| Body copy | Dark | `#001530` | Long-form text |

The brand book is explicit that **teal is for action** ("CTAs, highlights,
icons, underlines, active states") and **navy is for structure** ("headings,
logo, hero backgrounds, navigation, footers"). The theme follows that split
literally: `$o-brand-primary` → navy drives chrome, `$o-action` → teal drives
every interactive affordance.

Full 10-step tint/shade ramps are generated for both hues so hover, active and
disabled states stay on-brand instead of falling back to generic grays.

## Typography — Brand Book p.39-40

* **Latin — Eurostile Round.** A licensed foundry face that cannot be
  redistributed in this repo. **Saira** is bundled as the closest libre match
  (square-round technical grotesque with the same engineered character) and is
  listed *after* `"Eurostile Round"` in the stack, so any machine that has the
  licensed font installed uses the real thing automatically.
* **Arabic — KFGQPC Uthman Taha Naskh**, with **Cairo** bundled as the
  brand-approved digital fallback named on p.40.
* Brand tracking is applied: `-0.02em` on display, `-0.01em` on H1.

Both fonts are **self-hosted** (`static/src/fonts/`, subset to the relevant
unicode ranges) — no Google Fonts CDN dependency.

### Arabic / RTL rules (p.40)

`cb_rtl.scss` enforces every rule the brand book states:

* line-height `1.9` (Naskh has deep descenders)
* `letter-spacing: 0 !important` — Arabic tracking is never adjusted
* right-alignment for Arabic body copy, RTL direction
* an 11pt-equivalent floor (p.40: "10pt = minimum, 11pt recommended")
* numeric/monetary fields forced back to LTR so digits read correctly

## Spacing & grid — Brand Book p.54-55

The 8px base scale is exposed as CSS custom properties
(`--cb-space-micro` 4px → `--cb-space-3xl` 96px), and the portal container is
capped at the specified **1200px** desktop max width.

## Brand assets

The logo artwork is **extracted from `BrandBook.pdf` itself** (page 34), not
recreated — including correctly compositing each image's PDF soft mask, which
naive extraction gets wrong and renders as a black box.

| File | Purpose |
|---|---|
| `cb_wordmark.png` | Primary lockup (navy artwork, for light backgrounds) |
| `cb_wordmark_light.png` | Knockout lockup — navy strokes → white, teal strokes preserved |
| `cb_symbol.png` / `cb_symbol_light.png` | C-monogram |
| `cb_favicon.png`, `cb_icon_192.png`, `cb_icon_512.png` | Favicon & app icons (p.37: favicon min 32×32, master 512×512) |

## Attribution

`web.brand_promotion_message` replaces the default promotional logo with the
factual statement **"CareerBook platform — built on Odoo Community"**. The
About, public-footer and sign-in views retain Odoo's copyright and LGPL notice
where applicable and state that CareerBook is independent of Odoo S.A. The
browser title is `CareerBook`.

---

## How it hooks into Odoo

`cb_variables.scss` is injected **before** `web/static/src/scss/primary_variables.scss`:

```python
'web._assets_primary_variables': [
    ('before', 'web/static/src/scss/primary_variables.scss',
     'careerbook_theme/static/src/scss/cb_variables.scss'),
],
```

Every variable in Odoo core is declared with `!default`, so defining them first
makes the brand values win **before Bootstrap is compiled**. That means buttons,
alerts, form controls, badges and every derived component inherit the identity
natively — rather than being patched afterwards with `!important` overrides.

Verified: the compiled bundles contain **zero** occurrences of Odoo's stock
brand colors (`#71639e`, `#714B67`, `#017e84`).

### Known pitfall (fixed): frontend bundle failing on a lean/trimmed addons path

`web/static/src/scss/bootstrap_overridden_frontend.scss` (part of core Odoo,
loaded right after this theme's `cb_bootstrap_overridden.scss` in the
`web.assets_frontend` bundle) reads BARE Bootstrap variables such as
`$gray-200`/`$gray-400`/`$white`/`$black` — not the `$o-gray-*` prefixed ones
this theme defines. In a full Odoo install, `web_editor`'s
`bootstrap_overridden.scss` runs earlier in the same bundle and silently
bridges Odoo's `$o-gray-*` palette onto those bare BS names. On a **lean /
trimmed addons path** (see `deploy/lean-addons.txt`) that doesn't happen to
include `web_editor`, nothing defines that bridge, and the whole
`web.assets_frontend` SCSS bundle fails to compile with
`Error: Undefined variable: "$gray-200"` — producing an empty/near-empty
`web.assets_frontend.min.css` (a few KB instead of hundreds) and an unstyled
frontend/portal/login page, even though the backend looks fine (it uses a
different bundle, `web.assets_backend`, which doesn't have this dependency).

Fixed two ways, belt-and-braces:
1. `cb_bootstrap_overridden.scss` now defines the bare `$white`/`$black`/
   `$gray-100`...`$gray-900` bridge itself (all `!default`, so a fuller
   install with `web_editor` present is unaffected and simply overrides
   them first, as before). This makes the theme self-sufficient regardless
   of which other modules are on the addons path.
2. `deploy/lean-addons.txt` now also keeps `web_editor` (and `portal`) on the
   addons path unconditionally, since several of the CareerBook business
   apps (Point of Sale, Mass Mailing, Website, Help Desk) depend on it
   anyway.

## Files

```
careerbook_theme/
├── hooks.py                     # post-install: company primary/secondary color
├── models/res_company.py        # brand color defaults (email + PDF layouts)
├── views/
│   ├── webclient_templates.xml  # title, favicon, theme-color, attribution
│   └── login_templates.xml      # redesigned auth screen
└── static/src/
    ├── scss/
    │   ├── cb_variables.scss            # ← the brand system (loaded first)
    │   ├── cb_fonts.scss                # self-hosted @font-face
    │   ├── cb_bootstrap_overridden.scss # portal Bootstrap overrides
    │   ├── cb_backend.scss              # backend UI
    │   ├── cb_frontend.scss             # portal + login
    │   └── cb_rtl.scss                  # Arabic / RTL rules
    ├── fonts/                   # Saira (Latin) + Cairo (Arabic), woff2
    └── img/                     # logos extracted from BrandBook.pdf p.34
```

## Install

```bash
odoo-bin -d <db> -i careerbook_theme --addons-path=addons,custom_addons
```

To apply after changes: `-u careerbook_theme`, then restart the server (QWeb
templates are cached in the running process).
