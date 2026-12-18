"""Add workspace-scoped research observations, memory, and report history.

Revision ID: df4a8c21b6e3
Revises: c91f8e6a2d40
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "df4a8c21b6e3"
down_revision: str | Sequence[str] | None = "c91f8e6a2d40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


TENANT_TABLES = (
    "research_posts",
    "research_post_metric_snapshots",
    "workspace_memories",
    "research_runs",
    "research_feedback",
)


def upgrade() -> None:
    op.add_column(
        "content_ideas",
        sa.Column(
            "citations",
            sa.JSON(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )

    op.create_table(
        "research_posts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("platform_post_id", sa.String(length=120), nullable=False),
        sa.Column("post_url", sa.String(length=500), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column(
            "first_observed_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "last_observed_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "platform",
            "platform_post_id",
            name="uq_research_post_workspace_platform_id",
        ),
    )
    op.create_index(
        "ix_research_posts_workspace_id", "research_posts", ["workspace_id"]
    )
    op.create_index(
        "ix_research_posts_workspace_published",
        "research_posts",
        ["workspace_id", "published_at"],
    )
    op.create_index("ix_research_posts_expires_at", "research_posts", ["expires_at"])

    op.create_table(
        "research_post_metric_snapshots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("research_post_id", sa.Integer(), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column(
            "observed_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["research_post_id"], ["research_posts.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_research_post_metric_snapshots_research_post_id",
        "research_post_metric_snapshots",
        ["research_post_id"],
    )
    op.create_index(
        "ix_research_post_metrics_workspace_observed",
        "research_post_metric_snapshots",
        ["workspace_id", "observed_at"],
    )
    op.create_index(
        "ix_research_post_metric_snapshots_expires_at",
        "research_post_metric_snapshots",
        ["expires_at"],
    )

    op.create_table(
        "workspace_memories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("memory_type", sa.String(length=40), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "memory_type", name="uq_workspace_memory_type"
        ),
    )
    op.create_index(
        "ix_workspace_memories_workspace_id", "workspace_memories", ["workspace_id"]
    )

    op.create_table(
        "research_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("question", sa.String(length=500), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("recommendations", sa.JSON(), nullable=False),
        sa.Column("evidence_catalog", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_research_runs_workspace_id", "research_runs", ["workspace_id"]
    )
    op.create_index(
        "ix_research_runs_workspace_created",
        "research_runs",
        ["workspace_id", "created_at"],
    )
    op.create_index("ix_research_runs_expires_at", "research_runs", ["expires_at"])

    op.create_table(
        "research_feedback",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.String(length=24), nullable=False),
        sa.Column("note", sa.String(length=1000), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["research_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "run_id", name="uq_research_feedback_run"
        ),
    )
    op.create_index(
        "ix_research_feedback_workspace_id", "research_feedback", ["workspace_id"]
    )

    if op.get_bind().dialect.name == "postgresql":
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
        "Research history and feedback contain user data. Export or retain a verified "
        "backup and deploy a forward migration rather than dropping these tables."
    )
