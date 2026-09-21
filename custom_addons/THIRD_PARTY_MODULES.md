# Third-party (OCA) modules bundled in `custom_addons/`

These modules are **not written by CareerBook** — they are unmodified pulls
from the Odoo Community Association (OCA), a non-profit that maintains
free/open-source substitutes for several Odoo Enterprise-only apps. They are
vendored here (rather than added as a git submodule) to keep the Railway
Docker build self-contained and offline-friendly.

| Folder | Upstream repo | Branch | License |
|---|---|---|---|
| `helpdesk_mgmt/` | https://github.com/OCA/helpdesk | `17.0` | AGPL-3 |
| `base_territory/` | https://github.com/OCA/field-service | `17.0` | AGPL-3 |
| `fieldservice/` | https://github.com/OCA/field-service | `17.0` | AGPL-3 |
| `fieldservice_stock/` | https://github.com/OCA/field-service | `17.0` | AGPL-3 |
| `fieldservice_sale/` | https://github.com/OCA/field-service | `17.0` | AGPL-3 |
| `fieldservice_account/` | https://github.com/OCA/field-service | `17.0` | AGPL-3 |
| `fieldservice_maintenance/` | https://github.com/OCA/field-service | `17.0` | AGPL-3 |

`careerbook_theme/` is the only module in this folder actually authored for
this project.

## Why these instead of Odoo Enterprise apps

Studio, Helpdesk, Field Service, Marketing Automation and MRP II (advanced
work orders) are Odoo **Enterprise**-only apps and require an Enterprise
subscription/license key — they cannot legally run on a Community codebase
without one. Where OCA ships a free functional substitute (Helpdesk, Field
Service) it has been added here. Where no substitute exists (Studio,
Marketing Automation's visual campaign builder), see the notes in
`deploy/README-RAILWAY.md`.

## Updating

Each folder tracks a specific upstream commit at the time it was vendored.
To pull newer fixes, re-clone the relevant OCA repo's `17.0` branch and copy
the module folder(s) back in, or ask the agent to do it in a future session.
