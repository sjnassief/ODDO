# CareerBook legal and open-source notices

> **Operational compliance notice, not legal advice.** Review this file with
> qualified counsel before changing licensing, distribution, deployment or
> marketing practices.

## Product identity and non-affiliation

CareerBook is an independent product built on **Odoo Community Edition**.
Odoo Community is licensed under GNU LGPL-3.0; the upstream notices are kept
in the repository's [`LICENSE`](LICENSE) and [`COPYRIGHT`](COPYRIGHT) files.

**Odoo is a registered trademark of Odoo S.A. CareerBook is not affiliated
with, endorsed by, or sponsored by Odoo S.A.**

Use the word **Odoo** only descriptively, for example: “CareerBook Platform —
built on Odoo Community.” Do not use it in a CareerBook product name, domain,
logo, trade name, or claim of partnership unless Odoo S.A. gives written
permission. Do not use Odoo Partner logos unless the applicable partner terms
expressly grant that right.

## Copyright and LGPL attribution

The application shows the following information in the Settings → About panel:

- CareerBook copyright only for CareerBook modifications;
- Odoo Community attribution;
- `Copyright © 2004 Odoo S.A.`; and
- a link to the GNU LGPL licence.

The public landing page, sign-in page, portal attribution and CareerBook
dashboard use factual Odoo Community wording and a non-affiliation notice.
Do not remove or obscure those notices.

## AGPL-3 production policy

The production image includes the following AGPL modules because Help Desk
and Field Service are part of the deployed application:

- `helpdesk_mgmt`
- `base_territory`
- `fieldservice`
- `fieldservice_stock`
- `fieldservice_sale`
- `fieldservice_account`
- `fieldservice_maintenance`

They are AGPL-3. `cb_whatsapp_helpdesk` is also AGPL-3 because it extends
OCA's AGPL `helpdesk_mgmt` models and views, and is included when its
`cb_whatsapp` and Help Desk dependencies are installed.

The image and lean addons path deliberately keep these modules available so a
database that already has them installed does not lose its models or menus.
The source, licence notices and a prominent corresponding-source link must be
kept available to every network user of the deployed service.

## Procedure for the deployed AGPL modules

Before each network-facing release containing these modules:

1. Obtain legal approval that the planned integration and any CareerBook
   extension are correctly licensed under AGPL-3.
2. Create a public, read-only source release for the **exact deployed commit**
   (use an immutable Git tag or commit URL, not a moving `main` branch).
3. Include every file needed to generate, install, run and modify that release:
   the Odoo source used, all installed custom/OCA modules, `Dockerfile`,
   dependency manifests, deployment scripts and configuration templates.
4. Remove secrets, credentials, customer data and private deployment values
   from the public release; supply documented environment-variable templates
   instead.
5. Add a prominent, no-charge **Source code** link to the landing footer,
   sign-in page and authenticated About/dashboard views. Every network user of
   the AGPL-covered deployment must be able to use that link.
6. Keep the public source release available for as long as that version is
   offered, and update the link for every deployment.

A link to a private GitHub repository does not satisfy this procedure for
users who cannot access it.

## Modified-distribution notice

CareerBook's modified-distribution notice is at the top of [`README.md`](README.md).
When conveying a modified source or object-code distribution, retain upstream
copyright, licence and warranty notices and mark CareerBook modifications with
a relevant date.

## Third-party components

The bundled OCA provenance, upstream repositories and licences are listed in
[`custom_addons/THIRD_PARTY_MODULES.md`](custom_addons/THIRD_PARTY_MODULES.md).
