# -*- coding: utf-8 -*-
"""Audit trail: one record per backup attempt, successful or not.

A backup system you cannot inspect is a backup system you do not have. Every
run leaves a record with its size, duration and — when it failed — the exact
error, so a silent breakage is visible on the dashboard instead of being
discovered on the day of a restore.
"""

import base64
import logging
import os

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

#: Refuse to stream anything larger than this through the browser. A big dump
#: served this way is loaded into memory as base64 (≈1.33x), which would take
#: the worker down; the admin should pull those off the disk directly.
_MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024


class CbBackupLog(models.Model):
    _name = "cb.backup.log"
    _description = "CareerBook Backup Log"
    _order = "started_at desc, id desc"
    _rec_name = "filename"

    dest_id = fields.Many2one(
        "cb.backup.dest", string="Destination",
        required=True, ondelete="cascade", index=True,
    )
    db_name = fields.Char(string="Database", readonly=True)
    backup_format = fields.Selection(
        selection=[("zip", "ZIP"), ("dump", "pg_dump")], readonly=True,
    )

    state = fields.Selection(
        selection=[("success", "Success"), ("failed", "Failed")],
        readonly=True, index=True,
    )
    filename = fields.Char(readonly=True)
    path = fields.Char(string="Full Path", readonly=True)
    size_bytes = fields.Float(readonly=True)
    size_human = fields.Char(
        string="Size", compute="_compute_size_human",
    )

    started_at = fields.Datetime(readonly=True)
    finished_at = fields.Datetime(readonly=True)
    duration = fields.Float(string="Duration (s)", readonly=True)

    error = fields.Text(readonly=True)
    file_pruned = fields.Boolean(
        string="Rotated Out", readonly=True,
        help="The file was deleted by the retention policy. The record is "
             "kept so the backup history stays complete.",
    )
    file_exists = fields.Boolean(
        compute="_compute_file_exists",
        help="Whether the file is still present on disk right now.",
    )

    download_data = fields.Binary(string="Download", attachment=False)

    # ------------------------------------------------------------------
    @api.depends("size_bytes")
    def _compute_size_human(self):
        for rec in self:
            size = rec.size_bytes or 0
            for unit in ("B", "KB", "MB", "GB", "TB"):
                if size < 1024 or unit == "TB":
                    rec.size_human = f"{size:.1f} {unit}" if unit != "B" \
                        else f"{int(size)} B"
                    break
                size /= 1024.0

    @api.depends("path", "file_pruned")
    def _compute_file_exists(self):
        for rec in self:
            rec.file_exists = bool(
                rec.path and not rec.file_pruned and os.path.isfile(rec.path)
            )

    # ------------------------------------------------------------------
    def action_download(self):
        """Stream the dump to the browser via a transient attachment."""
        self.ensure_one()
        if not self.file_exists:
            raise UserError(_(
                "This backup file is no longer on disk. It was either "
                "rotated out by the retention policy or removed manually."
            ))

        size = os.path.getsize(self.path)
        if size > _MAX_DOWNLOAD_BYTES:
            raise UserError(_(
                "This backup is %(size).1f GB — too large to download through "
                "the browser without exhausting server memory.\n\n"
                "Copy it off the server directly instead:\n%(path)s",
                size=size / (1024.0 ** 3), path=self.path,
            ))

        with open(self.path, "rb") as fh:
            data = base64.b64encode(fh.read())

        self.sudo().write({"download_data": data})
        return {
            "type": "ir.actions.act_url",
            "url": (
                "/web/content/?model=cb.backup.log"
                f"&id={self.id}&field=download_data"
                f"&filename={self.filename}&download=true"
            ),
            "target": "self",
        }

    def action_delete_file(self):
        """Remove the file but keep the history record."""
        for rec in self:
            if rec.path and os.path.isfile(rec.path):
                try:
                    os.remove(rec.path)
                except OSError as exc:
                    raise UserError(
                        _("Could not delete %(path)s:\n%(error)s",
                          path=rec.path, error=exc)
                    ) from exc
            rec.file_pruned = True
        return True

    # ------------------------------------------------------------------
    def unlink(self):
        """Deleting the log also clears the (large) cached download blob."""
        self.write({"download_data": False})
        return super().unlink()
