import sqlite3
from pathlib import Path

import click
from flask import current_app, g
from flask.cli import with_appcontext

from .services import demo, users
from .services.seed import seed_knowledge_base

SCHEMA = Path(__file__).with_name("schema.sql")
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Children first, so foreign keys never block a reset.
DROP_ORDER = (
    "prescription_item_drugs",
    "prescription_items",
    "ocr_lines",
    "prescriptions",
    "patient_allergies",
    "patients",
    "interactions",
    "allergy_map",
    "brand_ingredients",
    "brands",
    "drugs",
    "users",
)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(reset=False):
    conn = get_db()
    if reset:
        for table in DROP_ORDER:
            conn.execute(f"DROP TABLE IF EXISTS {table}")
        conn.commit()
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    conn.commit()


@click.command("init-db")
@click.option("--reset", is_flag=True, help="Drop every table first. This deletes all data.")
@with_appcontext
def init_db_command(reset):
    """Create the database tables."""
    init_db(reset=reset)
    click.echo("Database ready." if not reset else "Database reset.")


@click.command("seed-drugs")
@with_appcontext
def seed_drugs_command():
    """Load drugs, brands, allergy rules and demo interactions from data/*.csv."""
    conn = get_db()
    counts = seed_knowledge_base(conn, DATA_DIR)
    conn.commit()
    click.echo("Loaded: " + ", ".join(f"{n} {name}" for name, n in counts.items()))


@click.command("create-user")
@click.option("--username", prompt=True)
@click.option("--full-name", prompt=True)
@click.option("--role", type=click.Choice(["doctor", "pharmacist"]), prompt=True)
@click.password_option()
@with_appcontext
def create_user_command(username, full_name, role, password):
    """Add a doctor or pharmacist account."""
    try:
        users.create_user(get_db(), username, full_name, role, password)
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc
    click.echo(f"Created {role} account '{username}'.")


@click.command("setup")
@with_appcontext
def setup_command():
    """First-time setup: tables, drug data, demo accounts and demo patients."""
    init_db()
    conn = get_db()
    counts = seed_knowledge_base(conn, DATA_DIR)
    conn.commit()
    click.echo("Drug data: " + ", ".join(f"{n} {name}" for name, n in counts.items()))
    ids = users.ensure_demo_users(conn)
    added = demo.ensure_demo_patients(conn, ids["doctor"])
    click.echo(f"Demo patients added: {added}")
    click.echo("")
    click.echo("Demo logins (change or remove before any real use):")
    for username, _name, role, password in users.DEMO_USERS:
        click.echo(f"  {role:<11} {username} / {password}")
    click.echo("")
    click.echo("Start the app with:  python run.py")


@click.command("make-samples")
@click.option("--folder", default="samples", show_default=True)
def make_samples_command(folder):
    """Draw synthetic prescription images to try the upload with."""
    from .services import sample_rx

    for path in sample_rx.make_samples(folder):
        click.echo(f"Wrote {path}")


def init_app(app):
    app.teardown_appcontext(close_db)
    for command in (init_db_command, seed_drugs_command, create_user_command, setup_command, make_samples_command):
        app.cli.add_command(command)
