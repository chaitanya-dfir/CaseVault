import csv
import hashlib
import io
import json
import tempfile
import zipfile

from django.utils import timezone

from evidence.services import sha256_of_fieldfile

TOOL = {"name": "casevault-export", "version": "1"}


class IntegrityError(Exception):
    def __init__(self, item):
        super().__init__(f"Integrity check failed for {item}")
        self.item = item


def _iso(dt):
    return dt.astimezone(timezone.UTC).isoformat() if dt else None


def build_case_bundle(case, user):
    """Build a zip with evidence files, custody CSV and a manifest. Aborts if any hash mismatches.

    Paths inside the zip are server-generated (evidence id), never user-supplied names.
    """
    items = list(case.evidence_items.select_related("added_by", "parent").order_by("id"))
    tmp = tempfile.SpooledTemporaryFile(max_size=64 * 1024 * 1024)
    manifest_items, custody_rows = [], []
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for it in items:
            try:
                computed = sha256_of_fieldfile(it.file)
            except OSError:
                raise IntegrityError(it.evidence_number)
            if computed != it.sha256:
                raise IntegrityError(it.evidence_number)
            arc = f"evidence/{it.pk}.bin"
            it.file.open("rb")
            try:
                with z.open(arc, "w", force_zip64=True) as dst:
                    for chunk in iter(lambda: it.file.read(1024 * 1024), b""):
                        dst.write(chunk)
            finally:
                it.file.close()
            manifest_items.append({
                "evidence_id": it.pk, "evidence_number": it.evidence_number, "name": it.name,
                "kind": it.kind, "type": it.evidence_type,
                "source_evidence_id": it.parent_id, "tool_name": it.tool_name,
                "tool_version": it.tool_version, "original_filename": it.original_filename,
                "size_bytes": it.size_bytes, "sha256": it.sha256, "path": arc,
                "source_description": it.source_description,
                "acquired_at_utc": _iso(it.acquired_at), "acquired_utc_offset": it.acquired_utc_offset,
                "added_by": it.added_by.get_username(), "added_at_utc": _iso(it.added_at),
                "verifications": [
                    {"verified_at_utc": _iso(v.verified_at), "actor": v.actor.get_username(),
                     "matched": v.matched} for v in it.verifications.select_related("actor")],
            })
            for e in it.custody_events.select_related("actor"):
                custody_rows.append([it.pk, it.evidence_number, e.pk, e.event_type, _iso(e.event_time),
                                     _iso(e.recorded_at), e.actor.get_username(), e.custodian,
                                     e.location, e.reason, e.corrects_id or ""])
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["evidence_id", "evidence_number", "event_id", "event_type", "event_time_utc",
                    "recorded_at_utc", "actor", "custodian", "location", "reason", "corrects_event_id"])
        for row in custody_rows:  # neutralise spreadsheet formula injection
            w.writerow([("'" + c) if isinstance(c, str) and c[:1] in "=+-@\t\r" and c else c for c in row])
        custody_csv = buf.getvalue().encode()
        z.writestr("custody.csv", custody_csv)
        manifest = {
            "format": "casevault-export/1", "generated_at_utc": _iso(timezone.now()),
            "generated_by": user.get_username(), "tool": TOOL,
            "case": {"id": case.pk, "case_number": case.case_number, "title": case.title,
                     "status": case.status, "priority": case.priority},
            "custody_csv_sha256": hashlib.sha256(custody_csv).hexdigest(),
            "evidence": manifest_items,
            "report_versions": [{
                "version": r.version, "title": r.title, "limitations": r.limitations,
                "created_by": r.created_by.get_username(), "created_at_utc": _iso(r.created_at),
                "snapshot": r.snapshot,
                "review_decisions": [{"decision": d.decision, "reviewer": d.reviewer.get_username(),
                                      "comment": d.comment, "decided_at_utc": _iso(d.decided_at)}
                                     for d in r.decisions.select_related("reviewer")],
            } for r in case.report_versions.select_related("created_by").order_by("version")],
        }
        z.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True))
    tmp.seek(0)
    return tmp, manifest


def verify_bundle(fileobj):
    """Independent check of a bundle: returns list of problems (empty == verified)."""
    problems = []
    with zipfile.ZipFile(fileobj) as z:
        m = json.loads(z.read("manifest.json"))
        if hashlib.sha256(z.read("custody.csv")).hexdigest() != m["custody_csv_sha256"]:
            problems.append("custody.csv hash mismatch")
        for e in m["evidence"]:
            if hashlib.sha256(z.read(e["path"])).hexdigest() != e["sha256"]:
                problems.append(f"{e['evidence_number']} hash mismatch")
    return problems
