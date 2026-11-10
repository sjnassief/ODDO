# User Creation Limit

Gives named staff the three things they need — the employee list, expenses they
can actually finish, and the ability to add a user — **without** giving them
`Settings`, which in Odoo is administrator in all but name.

## What it grants

One group, **Create Users (limited)** (`cb_user_limits.group_user_creator`).
Ticking it on a user gives them:

| Area | What they get |
| --- | --- |
| Employees | `hr.group_hr_user` — open the employee list, add and edit an employee |
| Expenses | `hr_expense.group_hr_expense_manager` — create, edit, submit, approve and **post** an expense |
| Users | a **Users** menu and the create button, up to the company's limit |

The people it was written for are put in the group by the install hook if their
accounts exist: logins or names containing `mariam`, `efraim` (or `ephraim`).
The upgrade log says which accounts it found, or the exact next step when it
found none. Adding somebody else is a tick in **Settings → Users → Access
Rights**.

### Why the group alone was not enough (17.0.2.1.0)

The group above grants the expense *access rights*, but the screen still opened
broken for an administrator:

```
Access Error
Sorry, Mariam (id=6) doesn't have 'read' access to: - User (res.users)
```

Two different causes, both in `cb_dev_guard` rather than here:

1. **The menu.** *Expenses → Expense Reports* is declared for
   `account.group_account_user` and `hr_expense.group_hr_expense_team_approver`.
   An administrator holds neither, so the section was empty. Fixed by the
   **Expenses for Administrators** group in `cb_dev_guard`, which implies the
   three standard groups the section needs; it is granted to `mariam`, `efraim`
   / `ephraim` at every server start, and to *every* Settings administrator
   when the parameter `cb_dev_guard.expenses_every_admin` is `1`.
2. **The user behind the row.** The record rule that hides the technical
   administrator (`me@shadyjad.com`) was enforcing on **read**, so any list that
   draws the user of a row — the activity on an expense report, the avatar of a
   salesperson — failed with the message above, on a screen where that account
   is not even shown. The rule now only enforces on write/unlink, and the
   account is kept out of the users list with the flag the *Users* action sets.

## The limit

**Settings → Companies → *your company* → Users** holds two numbers:

* **User creation limit** — 6 by default. Counted over the whole database, so
  Mariam and Efraim share it: it is a limit on the project, not on the person.
  `0` switches the limit off.
* **Active internal users** — read-only, so the administrator can see where the
  database stands without counting the list by hand.

What counts: **active internal users**, portal and public users excluded. A
shop can hold thousands of portal accounts; they cannot open the back end, and
counting them would block the seventh colleague for no reason. Odoo's own
template users (`default`, `portaltemplate`, `public`) are excluded too.

When the limit is reached the create button still works and the save is refused
with a message that says what to do:

> You cannot create this user: the limit is 6 active users and there are
> already 6.
> Please report to the administration so they can raise the limit or create the
> user for you.

Administrators are never limited — `Settings` and `Access Rights` holders go
past it, otherwise the seventh user could never be created at all.

## What it does not grant

Measured, not assumed — every item below is a test.

| Attempt | Result |
| --- | --- |
| Raise the limit from the company form | refused, `AccessError` |
| Give oneself `Settings` or `Access Rights` | refused, `AccessError` |
| Create a user that carries `Settings` | refused, `AccessError` |
| Reset an administrator's password | refused, `AccessError` |
| Archive an account | refused, `AccessError` |
| Create a journal entry by hand | refused, `AccessError` |
| Edit one's own name, language, timezone | **allowed** |

## Why the expense manager could not post, and what was done about it

`hr_expense.group_hr_expense_manager` is Odoo's "Administrator" for expenses,
and it is still not enough to finish the flow. Posting an expense sheet creates
an `account.move`, and Odoo allows that only to `account.group_account_invoice`
("Billing"):

```
You are not allowed to create 'Journal Entry' (account.move) records.
This operation is allowed for the following groups: Invoicing/Billing
```

The only other fix is to give the manager Billing — read, write, create and
delete on **every** journal entry and invoice in the company. That is a far
bigger grant than "post my own expense", so `models/hr_expense_sheet.py`
elevates the one registered action instead: `action_sheet_move_create()`, the
method behind Odoo's own **Post** button, for somebody who already holds the
expense manager group. Everything else still needs Billing.

## Why there is a `write` guard at all

Giving `write` on `res.users` so the create button can save also gives the
obvious way around the limit, and the first version of this module had that
hole: the person holding the group could write `groups_id` on **their own**
record and hand themselves `Settings`. Odoo's access rights say nothing about
*which* groups may be granted — it relies on only administrators having write
on users at all. Measured: before the guard, promoting oneself returned
success.

So three fields are refused, on every record including one's own:
`groups_id` (escalation), `active` (archiving an administrator is a deletion
nobody sees), and `password` on somebody else (taking an account over).

## Installing

```bash
git pull
# restart Odoo, then
# Apps → search "User Creation Limit" → Install
```

It depends on `hr` and `hr_expense`, so install those first if they are not
already. After installing:

1. **Settings → Companies → your company → Users** — check the limit.
2. **Settings → Users** — confirm Mariam and Efraim carry **Create Users
   (limited)**. If the hook found no account, tick the box by hand.
3. Log in as one of them and check the three areas: Employees, Expenses, and
   *Users* under the Settings icon.

On a database that runs `cb_dev_guard`, note that it refuses user creation to
everybody except its technical administrator. This module does not fight that
policy: a `Settings` holder on such a database is refused by `cb_dev_guard`
before this module's limit is ever reached, and the two refusals are tested to
be distinguishable.

## Notes for whoever edits this next

* The limit is a field on `res.company`, not an `ir.config_parameter`: a second
  company can then have its own limit, and the value is visible where an
  administrator looks for it.
* The count runs with `sudo()`. Without it the `user rule` hides portal users
  from an ordinary internal user, and two people would be told two different
  numbers.
* `res.partner` gets **create but not write** in this module's CSV. Odoo needs
  to write the partner it just linked to a login, which is why creation runs as
  superuser — after the two checks, never before.
* Do not add `base.group_erp_manager` to the group's implications "to make the
  create button work". That is the whole thing the module exists to avoid, and
  `test_the_group_does_not_imply_administrator` fails if it comes back.
