"""Add private workspaces and scope tenant data.

Revision ID: c91f8e6a2d40
Revises: 8b2c4d6e9f10
"""

from collections.abc import Sequence
from uuid import UUID, uuid4

import sqlalchemy as sa
from cryptography.fernet import Fernet, InvalidToken

from alembic import op
from app.config import get_settings

revision: str = "c91f8e6a2d40"
down_revision: str | Sequence[str] | None = "8b2c4d6e9f10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = (
    "app_settings",
    "brand_profiles",
    "voice_profiles",
    "audience_segments",
    "content_pillars",
    "audit_events",
    "platform_action_records",
    "sources",
    "source_items",
    "content_ideas",
    "content_drafts",
    "posts",
    "scheduled_jobs",
    "platform_publications",
    "publication_metric_snapshots",
    "oauth_connections",
    "metric_imports",
    "post_metrics",
    "aab_experiments",
    "weekly_reports",
)


def _legacy_owner_id() -> str:
    value = get_settings().canta_legacy_owner_user_id.strip()
    if not value:
        raise RuntimeError(
            "Set CANTA_LEGACY_OWNER_USER_ID to the existing owner's Supabase Auth user UUID "
            "before upgrading to private workspaces."
        )
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise RuntimeError("CANTA_LEGACY_OWNER_USER_ID must be a valid UUID.") from exc


def _encrypt_existing_access_tokens() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT id, encrypted_tokens FROM oauth_connections "
            "WHERE encrypted_tokens IS NOT NULL AND encrypted_tokens <> ''"
        )
    ).all()
    if not rows:
        return

    key = get_settings().x_refresh_token_encryption_key
    if not key:
        raise RuntimeError(
            "X_REFRESH_TOKEN_ENCRYPTION_KEY is required to encrypt saved social access tokens "
            "during the workspace migration."
        )
    try:
        cipher = Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("X_REFRESH_TOKEN_ENCRYPTION_KEY must be a valid Fernet key.") from exc

    for row_id, token in rows:
        try:
            cipher.decrypt(token.encode("ascii"))
        except (InvalidToken, UnicodeEncodeError):
            encrypted = cipher.encrypt(token.encode("utf-8")).decode("ascii")
            bind.execute(
                sa.text(
                    "UPDATE oauth_connections SET encrypted_tokens = :token WHERE id = :id"
                ),
                {"token": encrypted, "id": row_id},
            )


def upgrade() -> None:
    owner_user_id = _legacy_owner_id()
    workspace_id = str(uuid4())

    op.create_table(
        "workspaces",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_user_id", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_user_id", name="uq_workspaces_owner_user_id"),
    )
    op.bulk_insert(
        sa.table(
            "workspaces",
            sa.column("id", sa.String(length=36)),
            sa.column("owner_user_id", sa.String(length=128)),
        ),
        [{"id": workspace_id, "owner_user_id": owner_user_id}],
    )

    _encrypt_existing_access_tokens()

    for table_name in TENANT_TABLES:
        op.add_column(
            table_name, sa.Column("workspace_id", sa.String(length=36), nullable=True)
        )
        op.execute(
            sa.text(
                f"UPDATE {table_name} SET workspace_id = :workspace_id "
                "WHERE workspace_id IS NULL"
            ).bindparams(workspace_id=workspace_id)
        )
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.alter_column(
                "workspace_id",
                existing_type=sa.String(length=36),
                nullable=False,
            )
            batch_op.create_foreign_key(
                f"fk_{table_name}_workspace_id_workspaces",
                "workspaces",
                ["workspace_id"],
                ["id"],
            )
            batch_op.create_index(
                f"ix_{table_name}_workspace_id", ["workspace_id"], unique=False
            )

    if op.get_bind().dialect.name == "postgresql":
        for table_name in ("app_settings", "brand_profiles", "voice_profiles"):
            op.execute(
                sa.text(
                    f"SELECT setval(pg_get_serial_sequence('{table_name}', 'id'), "
                    f"COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM {table_name}"
                )
            )

    with op.batch_alter_table("app_settings") as batch_op:
        batch_op.create_unique_constraint("uq_app_settings_workspace", ["workspace_id"])
    with op.batch_alter_table("brand_profiles") as batch_op:
        batch_op.create_unique_constraint("uq_brand_profiles_workspace", ["workspace_id"])
    with op.batch_alter_table("voice_profiles") as batch_op:
        batch_op.create_unique_constraint("uq_voice_profiles_workspace", ["workspace_id"])
    with op.batch_alter_table("oauth_connections") as batch_op:
        batch_op.create_unique_constraint(
            "uq_oauth_workspace_platform", ["workspace_id", "platform"]
        )
    with op.batch_alter_table("source_items") as batch_op:
        batch_op.drop_index("ix_source_items_content_hash")
        batch_op.create_unique_constraint(
            "uq_source_item_workspace_hash", ["workspace_id", "content_hash"]
        )
    with op.batch_alter_table("platform_action_records") as batch_op:
        batch_op.drop_index("ix_platform_action_records_idempotency_key")
        batch_op.create_unique_constraint(
            "uq_action_workspace_idempotency", ["workspace_id", "idempotency_key"]
        )

    op.create_table(
        "oauth_authorization_states",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("encrypted_pkce_verifier", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_oauth_authorization_states_state_hash",
        "oauth_authorization_states",
        ["state_hash"],
        unique=True,
    )
    op.create_index(
        "ix_oauth_authorization_states_workspace_id",
        "oauth_authorization_states",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_oauth_authorization_states_expires_at",
        "oauth_authorization_states",
        ["expires_at"],
        unique=False,
    )

    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE workspaces FORCE ROW LEVEL SECURITY")
        op.execute(
            """
            CREATE POLICY workspace_owner_scope ON workspaces
            USING (
                owner_user_id = (
                    SELECT current_setting('app.current_user_id', true)
                )
                OR (
                    SELECT current_setting('app.is_worker', true)
                ) = 'true'
            )
            WITH CHECK (
                owner_user_id = (
                    SELECT current_setting('app.current_user_id', true)
                )
                OR (
                    SELECT current_setting('app.is_worker', true)
                ) = 'true'
            )
            """
        )
        for table_name in TENANT_TABLES:
            op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
            op.execute(
                f"""
                CREATE POLICY workspace_owner_scope ON {table_name}
                USING (
                    workspace_id = (
                        SELECT NULLIF(
                            current_setting('app.current_workspace_id', true), ''
                        )
                    )
                    OR (
                        SELECT current_setting('app.is_worker', true)
                    ) = 'true'
                )
                WITH CHECK (
                    workspace_id = (
                        SELECT NULLIF(
                            current_setting('app.current_workspace_id', true), ''
                        )
                    )
                    OR (
                        SELECT current_setting('app.is_worker', true)
                    ) = 'true'
                )
                """
            )


def downgrade() -> None:
    raise RuntimeError(
        "The private-workspace migration is intentionally irreversible: downgrading would "
        "merge user data and expose/de-encrypt social credentials. Restore a verified backup "
        "and deploy the previous release instead."
    )
