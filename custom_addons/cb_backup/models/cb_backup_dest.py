# -*- coding: utf-8 -*-
"""Backup destinations — where, how often, and how long to keep.

Design decisions worth knowing
------------------------------
*Why not reuse /web/database/manager?* That screen needs the master
password, cannot be scheduled, and offers no retention. This model gives the
same dump through an auditable, schedulable, self-pruning object.

*Why is the dump streamed to a file rather than held in memory?*
``odoo.service.db.dump_db`` can write straight into a file object. A
production database plus filestore is routinely several GB; buffering that
in RAM would OOM the small instances this project deploys onto.

*Why is restore not here?* Overwriting a live database is a one-way,
high-blast-radius action. It stays a deliberate human step through Odoo's
database manager, and the log record tells the admin exactly which file to
feed it.
"""

import logging
import os
import shutil
import tempfile
from datetime import datetime, timedelta

import odoo
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.service import db as db_service

_logger = logging.getLogger(__name__)


class CbBackupDest(models.Model):
    _name = "cb.backup.dest"
    _description = "CareerBook Backup Destination"
    _order = "sequence, id"

    name = fields.Char(required=True, default="Local Backups")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    # ------------------------------------------------------------------
    # Where
    # ------------------------------------------------------------------
    folder = fields.Char(
        string="Backup Folder",
        required=True,
        default=lambda self: self._default_folder(),
        help="Absolute path the dumps are written to. On a container host "
             "this MUST be inside the mounted persistent disk (e.g. "
             "/var/lib/odoo/backups), otherwise the files are lost on the "
             "next deploy.",
    )
    db_name = fields.Char(
        string="Database",
        required=True,
        default=lambda self: self.env.cr.dbname,
        help="Database to dump. Defaults to the one you are logged into.",
    )
    backup_format = fields.Selection(
        selection=[
            ("zip", "ZIP — database + filestore (fully restorable)"),
            ("dump", "pg_dump custom — database only (smaller)"),
        ],
        default="zip",
        required=True,
        help="ZIP includes the filestore, so attachments and images survive "
             "a restore. Choose it unless disk space is critical.",
    )

    # ------------------------------------------------------------------
    # When
    # ------------------------------------------------------------------
    interval_unit = fields.Selection(
        selection=[
            ("hours", "Hour(s)"),
            ("days", "Day(s)"),
            ("weeks", "Week(s)"),
            ("months", "Month(s)"),
        ],
        string="Run Every",
        default="days",
        required=True,
    )
    interval_number = fields.Integer(default=1, required=True)
    last_run = fields.Datetime(readonly=True, copy=False)
    next_run = fields.Datetime(
        compute="_compute_next_run", store=True, readonly=True,
        help="Computed from the last successful run and the interval.",
    )

    # ------------------------------------------------------------------
    # How long
    # ------------------------------------------------------------------
    keep_count = fields.Integer(
        string="Keep Last N",
        default=7,
        help="Maximum number of backup files to keep here. 0 = unlimited.",
    )
    keep_days = fields.Integer(
        string="Keep For (days)",
        default=30,
        help="Delete backups older than this many days. 0 = never expire.",
    )

    # ------------------------------------------------------------------
    # Alerting
    # ------------------------------------------------------------------
    notify_on_failure = fields.Boolean(default=True)
    notify_emails = fields.Char(
        string="Alert Recipients",
        help="Comma-separated addresses notified when a backup fails.",
    )

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------
    log_ids = fields.One2many("cb.backup.log", "dest_id", string="History")
    log_count = fields.Integer(compute="_compute_stats")
    last_status = fields.Selection(
        selection=[("success", "Success"), ("failed", "Failed")],
        compute="_compute_last_status",
        # store=True is REQUIRED for the "Last Run Failed" search filter:
        # a non-stored computed field has no column in the database, so it
        # is not searchable and any domain on it fails view validation at
        # install time.
        store=True,
    )
    total_size = fields.Float(
        string="Disk Used (MB)", compute="_compute_stats",
    )

    # ==================================================================
    # Defaults / computes
    # ==================================================================
    @api.model
    def _default_folder(self):
        """Prefer the Odoo data dir — it is the one path guaranteed to be
        on the persistent volume in every deployment target this repo uses."""
        data_dir = odoo.tools.config.get("data_dir") or "/var/lib/odoo"
        return os.path.join(data_dir, "backups")

    @api.depends("last_run", "interval_number", "interval_unit")
    def _compute_next_run(self):
        for rec in self:
            base = rec.last_run or fields.Datetime.now()
            rec.next_run = rec._add_interval(base)

    def _add_interval(self, moment):
        self.ensure_one()
        number = max(self.interval_number or 1, 1)
        if self.interval_unit == "hours":
            return moment + timedelta(hours=number)
        if self.interval_unit == "weeks":
            return moment + timedelta(weeks=number)
        if self.interval_unit == "months":
            return moment + timedelta(days=30 * number)
        return moment + timedelta(days=number)

    @api.depends("log_ids", "log_ids.state", "log_ids.size_bytes")
    def _compute_stats(self):
        for rec in self:
            logs = rec.log_ids
            rec.log_count = len(logs)
            rec.total_size = round(
                sum(
                    logs.filtered(lambda l: l.state == "success").mapped("size_bytes")
                )
                / (1024.0 * 1024.0),
                2,
            )

    # separate compute for the STORED field: Odoo warns (and behaviour gets
    # murky) when one compute method mixes stored and non-stored fields.
    @api.depends("log_ids", "log_ids.state")
    def _compute_last_status(self):
        for rec in self:
            rec.last_status = rec.log_ids[:1].state if rec.log_ids else False

    # ==================================================================
    # Validation
    # ==================================================================
    @api.constrains("interval_number")
    def _check_interval(self):
        for rec in self:
            if rec.interval_number < 1:
                raise ValidationError(_("The interval must be at least 1."))

    @api.constrains("folder")
    def _check_folder(self):
        """Fail at configuration time, not at 2am when the cron runs."""
        for rec in self:
            if not rec.folder or not os.path.isabs(rec.folder):
                raise ValidationError(
                    _("The backup folder must be an absolute path.")
                )
            try:
                os.makedirs(rec.folder, exist_ok=True)
            except OSError as exc:
                raise ValidationError(
                    _("Cannot create the backup folder “%(folder)s”:\n%(error)s",
                      folder=rec.folder, error=exc)
                ) from exc
            if not os.access(rec.folder, os.W_OK):
                raise ValidationError(
                    _("The backup folder “%s” is not writable by Odoo.",
                      rec.folder)
                )

    # ==================================================================
    # The actual backup
    # ==================================================================
    def action_backup_now(self):
        """Manual trigger from the form/list button."""
        for rec in self:
            rec._run_backup()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Backup"),
                "message": _("Backup finished. See the History tab for the result."),
                "type": "success",
                "sticky": False,
            },
        }

    def _filename(self):
        self.ensure_one()
        stamp = datetime.utcnow().strftime("%Y-%m-%d_%H-%M-%S")
        ext = "zip" if self.backup_format == "zip" else "dump"
        return f"{self.db_name}_{stamp}.{ext}"

    def _run_backup(self):
        """Dump to a temp file, then move into place.

        The two-step write matters: a crash mid-dump would otherwise leave a
        truncated file sitting in the backup folder looking like a real
        backup, and rotation could then delete the last good one in its
        favour. The move is atomic on the same filesystem, so the folder only
        ever contains complete dumps.
        """
        self.ensure_one()
        started = fields.Datetime.now()
        log_vals = {
            "dest_id": self.id,
            "db_name": self.db_name,
            "backup_format": self.backup_format,
            "started_at": started,
        }

        tmp_path = None
        try:
            os.makedirs(self.folder, exist_ok=True)
            final_name = self._filename()
            final_path = os.path.join(self.folder, final_name)

            fd, tmp_path = tempfile.mkstemp(
                dir=self.folder, prefix=".cb_backup_", suffix=".part"
            )
            with os.fdopen(fd, "wb") as stream:
                db_service.dump_db(self.db_name, stream, self.backup_format)

            shutil.move(tmp_path, final_path)
            tmp_path = None
            size = os.path.getsize(final_path)

            finished = fields.Datetime.now()
            log_vals.update({
                "state": "success",
                "filename": final_name,
                "path": final_path,
                "size_bytes": size,
                "finished_at": finished,
                "duration": (finished - started).total_seconds(),
            })
            self.sudo().write({"last_run": finished})
            _logger.info(
                "CareerBook backup OK: %s (%.1f MB)", final_path,
                size / (1024.0 * 1024.0),
            )

        except Exception as exc:  # noqa: BLE001 — any failure must be logged
            finished = fields.Datetime.now()
            log_vals.update({
                "state": "failed",
                "error": str(exc),
                "finished_at": finished,
                "duration": (finished - started).total_seconds(),
            })
            _logger.exception("CareerBook backup FAILED for %s", self.name)
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

        log = self.env["cb.backup.log"].sudo().create(log_vals)

        if log.state == "success":
            self._rotate()
        elif self.notify_on_failure:
            self._notify_failure(log)

        return log

    # ==================================================================
    # Retention
    # ==================================================================
    def _rotate(self):
        """Prune old backups by count and by age.

        Only files this module created (matching the destination's own
        database name and extension) are ever considered, so pointing two
        destinations at one folder — or sharing it with unrelated files —
        cannot cause collateral deletion.
        """
        self.ensure_one()
        if not os.path.isdir(self.folder):
            return

        ext = "zip" if self.backup_format == "zip" else "dump"
        prefix = f"{self.db_name}_"
        entries = []
        for name in os.listdir(self.folder):
            if not name.startswith(prefix) or not name.endswith(f".{ext}"):
                continue
            path = os.path.join(self.folder, name)
            if not os.path.isfile(path):
                continue
            entries.append((os.path.getmtime(path), path))

        entries.sort(reverse=True)  # newest first
        doomed = set()

        if self.keep_count and self.keep_count > 0:
            for _mtime, path in entries[self.keep_count:]:
                doomed.add(path)

        if self.keep_days and self.keep_days > 0:
            cutoff = (datetime.utcnow() - timedelta(days=self.keep_days)).timestamp()
            for mtime, path in entries:
                if mtime < cutoff:
                    doomed.add(path)

        # Never prune everything — a misconfiguration (keep_count=0 plus a
        # tiny keep_days) must not leave the business with zero backups.
        if entries and len(doomed) >= len(entries):
            newest = entries[0][1]
            doomed.discard(newest)

        for path in doomed:
            try:
                os.remove(path)
                _logger.info("CareerBook backup rotated out: %s", path)
            except OSError as exc:
                _logger.warning("Could not delete old backup %s: %s", path, exc)

        if doomed:
            stale = self.env["cb.backup.log"].sudo().search([
                ("dest_id", "=", self.id),
                ("path", "in", list(doomed)),
            ])
            stale.write({"file_pruned": True})

    # ==================================================================
    # Alerting
    # ==================================================================
    def _notify_failure(self, log):
        self.ensure_one()
        recipients = (self.notify_emails or "").strip()
        if not recipients:
            return
        template = self.env.ref(
            "cb_backup.mail_template_backup_failed", raise_if_not_found=False
        )
        if not template:
            return
        try:
            template.sudo().with_context(
                cb_recipients=recipients
            ).send_mail(log.id, force_send=False, email_values={
                "email_to": recipients,
            })
        except Exception:  # noqa: BLE001 — alerting must never mask the failure
            _logger.exception("Could not send the backup-failure alert")

    # ==================================================================
    # Cron
    # ==================================================================
    @api.model
    def _cron_run_backups(self):
        """Run every active destination whose next_run is in the past.

        The cron itself fires hourly; each destination decides whether it is
        actually due. That way one job serves hourly, daily, weekly and
        monthly cadences with no extra scheduling objects.
        """
        now = fields.Datetime.now()
        due = self.search([]).filtered(
            lambda d: not d.last_run or (d.next_run and d.next_run <= now)
        )
        for dest in due:
            try:
                dest._run_backup()
                # Commit per destination so one slow/failing target cannot
                # roll back the successful work of the others.
                self.env.cr.commit()
            except Exception:  # noqa: BLE001
                _logger.exception(
                    "CareerBook backup cron crashed on %s", dest.name
                )
                self.env.cr.rollback()

    # ==================================================================
    # Navigation
    # ==================================================================
    def action_view_logs(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Backup History"),
            "res_model": "cb.backup.log",
            "view_mode": "tree,form",
            "domain": [("dest_id", "=", self.id)],
            "context": {"default_dest_id": self.id},
        }
