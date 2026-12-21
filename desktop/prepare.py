"""Making the database ready: the first start, and the first one after an
update. Django is set up by then."""
import hashlib
import io
import json
import logging
import sqlite3
from datetime import datetime

from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from .paths import app_version, data_dir, database

log = logging.getLogger("desktop")
BACKUPS_KEPT = 5
EDITED = "edited"


class NewerData(Exception):
    """The data was made by a newer version of the app."""


def prepare(report=lambda text: None):
    """Bring the database to this version. report: called with what goes on.
    A database that exists is copied first."""
    executor = MigrationExecutor(connection)
    loader = executor.loader
    ours = {app for app, _name in loader.disk_migrations}
    replaced = {old for migration in loader.disk_migrations.values() for old in migration.replaces}
    unknown = {key for key in loader.applied_migrations if key[0] in ours} - set(loader.disk_migrations) - replaced
    if unknown:
        raise NewerData(sorted(unknown)[0])
    fresh = not loader.applied_migrations
    plan = executor.migration_plan(loader.graph.leaf_nodes())
    state, files = _read_state(), rules_files()
    if not plan and state.get("files") == files:
        return
    if not fresh:
        report("Copying your settlements to be safe ...")
        back_up()
    # What the superadmin changed, seen before the update changes the tables.
    kept = set() if fresh else edited_entries(state.get("entries"))
    if plan:
        report("Making the database ready ...")
        call_command("migrate", interactive=False, verbosity=0, stdout=io.StringIO())
    report("Loading the rules ...")
    call_command("load_srd", keep=kept, stdout=io.StringIO())
    entries = fingerprints()
    for table, slug in kept:
        if slug in entries.get(table, {}):
            entries[table][slug] = EDITED
    _write_state({"version": app_version(), "files": files, "entries": entries})
    log.info("Ready: version %s, %s hand-edited rules entries kept", app_version(), len(kept))


# --- The state file ------------------------------------------------------------------------

def _state_path():
    return data_dir() / "rules-loaded.json"


def _read_state():
    try:
        state = json.loads(_state_path().read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_state(state):
    temporary = _state_path().with_suffix(".new")
    temporary.write_text(json.dumps(state), encoding="utf-8")
    temporary.replace(_state_path())


# --- Copies --------------------------------------------------------------------------------

def back_up():
    """A copy of the database in backups/; the oldest ones go."""
    folder = data_dir() / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / f"settlements-{datetime.now():%Y-%m-%d-%H%M%S}.sqlite3"
    source, copy = sqlite3.connect(database()), sqlite3.connect(target)
    try:
        source.backup(copy)  # complete, also what is still in the write-ahead log
    finally:
        copy.close()
        source.close()
    for old in sorted(folder.glob("settlements-*.sqlite3"))[:-BACKUPS_KEPT]:
        old.unlink()
    return target


# --- Rules changed by hand -------------------------------------------------------------------
# load_srd writes over every standard entry. Someone who updates the app does
# not expect that, so entries the superadmin has changed are found and left
# alone: the fingerprint of each entry after loading is kept and compared at
# the next update. It reads the tables as they are, since the models may
# already be newer than them.

def rules_files():
    """The fingerprint of the rules files of this version."""
    from rules.management.commands.load_srd import DATA_DIR

    digest = hashlib.sha256()
    for path in sorted(DATA_DIR.glob("*.json")):
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()


def fingerprints():
    """{table: {slug: fingerprint}} of all rules entries, with their links and
    weight rules."""
    from rules.management.commands.load_srd import RULE_MODELS
    from rules.models import RacialTrait
    from rules.reset import FILES

    result = {}
    with connection.cursor() as cursor:
        tables = set(connection.introspection.table_names(cursor))

        def rows(table):
            if table not in tables:
                return []
            cursor.execute(f"SELECT * FROM {connection.ops.quote_name(table)}")
            names = [column[0] for column in cursor.description]
            return [dict(zip(names, row)) for row in cursor.fetchall()]

        for model in dict.fromkeys([*(model for model, _file in FILES), RacialTrait]):
            table = model._meta.db_table
            entries = {row["id"]: (row, []) for row in rows(table)}
            belongings = [(field.remote_field.through._meta.db_table, field.m2m_column_name())
                          for field in model._meta.many_to_many]
            if model in RULE_MODELS:
                rule_model, link = RULE_MODELS[model]
                belongings.append((rule_model._meta.db_table, rule_model._meta.get_field(link).column))
            for other, column in belongings:
                for row in rows(other):
                    entries[row[column]][1].append(row)
            result[table] = {
                entry["slug"]: hashlib.sha256("\n".join(
                    [_text(entry), *sorted(map(_text, its))]).encode()).hexdigest()[:20]
                for entry, its in entries.values()}
    return result


def _text(row):
    return json.dumps({k: v for k, v in row.items() if k not in ("id", "created_at", "updated_at")},
                      sort_keys=True, default=str)


def forget_edits(**kwargs):
    """After a reset to the standard data nothing counts as changed by hand."""
    _write_state({**_read_state(), "entries": fingerprints()})


def edited_entries(loaded):
    """{(table, slug)} of the entries that are no longer as they were loaded.
    loaded: their fingerprints then; without them everything counts as edited."""
    return {(table, slug) for table, entries in fingerprints().items() for slug, now in entries.items()
            if (loaded or {}).get(table, {}).get(slug) != now}
