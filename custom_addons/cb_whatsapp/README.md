# CareerBook — WhatsApp & Click-to-Call

Adds a **WhatsApp** button and a **Call** button to every record that has a
phone number, and logs each touchpoint in the record's chatter.

## Modules

| Module | Covers | Installs |
|---|---|---|
| `cb_whatsapp` | Contacts, the engine, templates, log, settings | manually |
| `cb_whatsapp_sales` | CRM leads, Sales orders, Customer invoices | automatically, with CRM/Sales/Accounting |
| `cb_whatsapp_helpdesk` | Helpdesk tickets | automatically, with Helpdesk |

The bridges are separate so that a deployment without CRM or Accounting is
not forced to install them.

---

## What happens when you click WhatsApp

1. A dialog opens, pre-filled with the customer's number and a message built
   from a template that knows the record — the opportunity name, the order
   number, the amount still due.
2. The template is chosen by the **customer's** language, so an Egyptian
   client gets Arabic even when the salesperson works in English.
3. You review or edit the text and click **Open WhatsApp**.
4. WhatsApp opens in a new tab with the message typed and ready to send.
5. The message is written to the record's chatter as an internal note and to
   the **WhatsApp & Call Log** for reporting.

The **Call** button hands a `tel:` link to your operating system, which opens
your softphone or rings your mobile. It logs the attempt the same way.

---

## An important limitation, stated plainly

**WhatsApp conversations cannot be displayed inside Odoo using deep links.**

Meta serves WhatsApp Web with the header `X-Frame-Options: DENY`, which
instructs every browser to refuse to render it inside another page. This is
not an Odoo restriction and no module can work around it — any product
claiming to embed WhatsApp Web in an iframe is either using the paid Cloud
API or showing you a broken frame.

There are exactly two supported approaches:

| | Deep links (what this module does) | Meta Cloud API |
|---|---|---|
| Setup | none | verified Meta Business account, a dedicated number, templates approved by Meta |
| Cost | free | Meta charges per conversation |
| Where you type | the WhatsApp tab | inside Odoo |
| Incoming replies | in WhatsApp | in Odoo |
| Works today | yes | requires the approval process |

`cb_whatsapp` ships the Cloud API scaffolding (**Settings → WhatsApp → Cloud
API Account**) so the upgrade path exists, but it is deliberately inert: the
send method raises a clear error rather than pretending to work. Nothing
needs to be configured for the deep-link buttons to function.

---

## Number handling

WhatsApp identifies people by their full international number. A number
stored as `01001234567` with no country code is ambiguous, so the module
**hides the WhatsApp button rather than guessing** — guessing would mean
messaging a stranger who happens to own that number elsewhere.

Numbers are resolved in this order:

1. `mobile` on the record (WhatsApp only works on mobiles)
2. `phone` on the record
3. `mobile`, then `phone`, on the linked customer

The country used to interpret a local number comes from the record, then the
customer, then the company.

## Templates

**Settings → WhatsApp → Message Templates.**

Templates are plain text with `{{ placeholder }}` markers — not QWeb. This is
deliberate: QWeb templates execute Python expressions, and message templates
are edited by sales staff, so a plain substitution is the safer tool. An
unrecognised placeholder is left visible in the text rather than silently
blanked, so a typo is obvious.

Available placeholders: `customer_name`, `record_name`, `user_name`,
`company_name`, `opportunity`, `expected_revenue`, `order_name`, `amount`,
`amount_due`, `due_date`, `ticket_name`, `ticket_number`.

Arabic and English starter templates are included. They are marked
`noupdate`, so upgrading the module will never overwrite wording you have
edited.

## Settings

**Settings → General Settings → CareerBook WhatsApp & Calls**

- Log WhatsApp messages in the chatter (on by default)
- Log calls in the chatter (on by default)
- Open WhatsApp in a new tab or the same tab

## Using the field widget elsewhere

Any `char` field holding a phone number can get the buttons:

```xml
<field name="mobile" widget="cb_phone"/>
```

In list views the buttons appear on row hover, so a rep can work down a call
list without opening each record.

## Permissions

Templates and the API credentials are restricted to the **WhatsApp
Administrator** group. The access token can send messages billed to the
company, so it is not readable by everyone who can open Settings. All
internal users can send messages and read templates.
