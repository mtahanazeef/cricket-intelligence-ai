"""initial schema

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TZ = sa.DateTime(timezone=True)


def upgrade():
    op.create_table("matches",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("source_id", sa.String(64), nullable=False),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("team1", sa.String(80), nullable=False), sa.Column("team2", sa.String(80), nullable=False),
        sa.Column("winner", sa.String(80)), sa.Column("result", sa.String(16), nullable=False),
        sa.Column("toss_winner", sa.String(80)), sa.Column("toss_decision", sa.String(8)),
        sa.Column("bat_first", sa.String(80)), sa.Column("venue", sa.String(200)), sa.Column("event", sa.String(200)),
        sa.Column("overs", sa.Integer), sa.Column("inn1_total", sa.Integer), sa.Column("inn2_total", sa.Integer),
        sa.Column("reduced_overs", sa.Boolean, nullable=False, server_default=sa.false()))
    op.create_index("ix_matches_source_id", "matches", ["source_id"], unique=True)
    for c in ("date", "team1", "team2"):
        op.create_index(f"ix_matches_{c}", "matches", [c])

    op.create_table("player_stats",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("source_id", sa.String(64), nullable=False), sa.Column("date", sa.Date, nullable=False),
        sa.Column("player", sa.String(120), nullable=False), sa.Column("team", sa.String(80), nullable=False),
        sa.Column("opponent", sa.String(80), nullable=False), sa.Column("kind", sa.String(4), nullable=False),
        sa.Column("innings", sa.Integer, nullable=False),
        sa.Column("runs", sa.Integer, nullable=False, server_default="0"),
        sa.Column("balls", sa.Integer, nullable=False, server_default="0"),
        sa.Column("outs", sa.Integer, nullable=False, server_default="0"),
        sa.Column("wickets", sa.Integer, nullable=False, server_default="0"),
        sa.Column("runs_conceded", sa.Integer, nullable=False, server_default="0"),
        sa.UniqueConstraint("source_id", "player", "kind", "innings", name="uq_player_stat"))
    for c in ("source_id", "date", "player"):
        op.create_index(f"ix_player_stats_{c}", "player_stats", [c])

    op.create_table("model_versions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False), sa.Column("version", sa.String(40), nullable=False),
        sa.Column("algorithm", sa.String(40), nullable=False), sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", TZ, nullable=False), sa.Column("activated_at", TZ),
        sa.Column("report", sa.JSON, nullable=False), sa.Column("artifact", sa.LargeBinary),
        sa.Column("size_bytes", sa.Integer, nullable=False, server_default="0"),
        sa.UniqueConstraint("kind", "version", name="uq_model_kind_version"))
    op.create_index("ix_model_versions_kind", "model_versions", ["kind"])
    op.create_index("ix_model_versions_status", "model_versions", ["status"])

    op.create_table("predictions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", TZ, nullable=False), sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("model_version_id", sa.Integer, sa.ForeignKey("model_versions.id"), nullable=False),
        sa.Column("team_a", sa.String(80), nullable=False), sa.Column("team_b", sa.String(80), nullable=False),
        sa.Column("match_date", sa.Date), sa.Column("venue", sa.String(200)),
        sa.Column("inputs", sa.JSON, nullable=False), sa.Column("features", sa.JSON, nullable=False),
        sa.Column("prob_a", sa.Float, nullable=False), sa.Column("explanation", sa.JSON))
    for c in ("created_at", "model_version_id", "team_a", "team_b"):
        op.create_index(f"ix_predictions_{c}", "predictions", [c])

    op.create_table("prediction_outcomes",
        sa.Column("prediction_id", sa.String(36), sa.ForeignKey("predictions.id"), primary_key=True),
        sa.Column("winner", sa.String(80), nullable=False), sa.Column("source_id", sa.String(64), nullable=False),
        sa.Column("resolved_at", TZ, nullable=False), sa.Column("correct", sa.Boolean, nullable=False),
        sa.Column("brier", sa.Float, nullable=False), sa.Column("log_loss", sa.Float, nullable=False))

    op.create_table("sync_logs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job", sa.String(40), nullable=False), sa.Column("status", sa.String(16), nullable=False),
        sa.Column("started_at", TZ, nullable=False), sa.Column("finished_at", TZ),
        sa.Column("detail", sa.JSON, nullable=False), sa.Column("error", sa.Text))
    for c in ("job", "status", "started_at"):
        op.create_index(f"ix_sync_logs_{c}", "sync_logs", [c])

    op.create_table("live_matches",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("provider_id", sa.String(80), nullable=False), sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("name", sa.String(300), nullable=False), sa.Column("match_type", sa.String(16)),
        sa.Column("status", sa.Text), sa.Column("venue", sa.String(300)),
        sa.Column("team1", sa.String(80)), sa.Column("team2", sa.String(80)),
        sa.Column("score", sa.JSON, nullable=False),
        sa.Column("started", sa.Boolean, nullable=False), sa.Column("ended", sa.Boolean, nullable=False),
        sa.Column("match_date", TZ), sa.Column("fetched_at", TZ, nullable=False), sa.Column("prediction", sa.JSON))
    op.create_index("ix_live_matches_provider_id", "live_matches", ["provider_id"], unique=True)
    op.create_index("ix_live_matches_fetched_at", "live_matches", ["fetched_at"])

    # Immutability of historical predictions (PostgreSQL only).
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
        CREATE OR REPLACE FUNCTION predictions_immutable() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION 'predictions are append-only'; END; $$ LANGUAGE plpgsql;""")
        op.execute("""CREATE TRIGGER trg_predictions_immutable BEFORE UPDATE OR DELETE ON predictions
                      FOR EACH ROW EXECUTE FUNCTION predictions_immutable();""")


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_predictions_immutable ON predictions")
        op.execute("DROP FUNCTION IF EXISTS predictions_immutable()")
    for t in ("live_matches", "sync_logs", "prediction_outcomes", "predictions", "model_versions",
              "player_stats", "matches"):
        op.drop_table(t)
