"""the app may read everything and add decisions, reviews and quarantine rows, nothing else"""

from alembic import op

revision = "0003"
down_revision = "0002"

ROLE = "secondlook_app"


def upgrade() -> None:
    op.execute(
        f"do $$ begin if not exists (select from pg_roles where rolname = '{ROLE}') "
        f"then create role {ROLE} nologin; end if; end $$"
    )
    op.execute(f"grant usage on schema public to {ROLE}")
    op.execute(f"grant select on all tables in schema public to {ROLE}")
    op.execute(f"grant insert on decision, review, quarantine to {ROLE}")
    op.execute(f"grant usage on sequence decision_id_seq, review_id_seq, quarantine_id_seq to {ROLE}")


def downgrade() -> None:
    op.execute(f"revoke all on all sequences in schema public from {ROLE}")
    op.execute(f"revoke all on all tables in schema public from {ROLE}")
    op.execute(f"revoke usage on schema public from {ROLE}")
