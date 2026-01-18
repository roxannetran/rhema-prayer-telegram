"""init

Revision ID: 0001_init
Revises: 
Create Date: 2026-01-17

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0001_init"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), primary_key=True, nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="user"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("telegram_user_id", name="users_telegram_user_id_uq"),
    )
    # functional index for case-insensitive email lookups
    op.execute("CREATE INDEX users_email_lower_idx ON users (lower(email))")

    op.create_table(
        "bookings",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), primary_key=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("room_name", sa.Text(), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="booked"),
        sa.Column("o365_event_id", sa.Text(), nullable=True),
        sa.Column("o365_sync_status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("o365_sync_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="bookings_user_id_fkey"),
    )
    op.create_index("bookings_user_time_idx", "bookings", ["user_id", "start_at", "end_at"], unique=False)
    op.create_index("bookings_room_idx", "bookings", ["room_name"], unique=False)
    op.create_index("bookings_status_idx", "bookings", ["status"], unique=False)

    op.create_table(
        "prayer_sessions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), primary_key=True, nullable=False),
        sa.Column("booking_id", sa.BigInteger(), nullable=False),
        sa.Column("clock_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("clock_out_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], name="sessions_booking_id_fkey"),
        sa.UniqueConstraint("booking_id", name="sessions_booking_id_uq"),
    )
    op.create_index("sessions_booking_idx", "prayer_sessions", ["booking_id"], unique=False)


def downgrade() -> None:
    op.drop_index("sessions_booking_idx", table_name="prayer_sessions")
    op.drop_table("prayer_sessions")
    op.drop_index("bookings_status_idx", table_name="bookings")
    op.drop_index("bookings_room_idx", table_name="bookings")
    op.drop_index("bookings_user_time_idx", table_name="bookings")
    op.drop_table("bookings")
    op.drop_index("users_email_lower_idx", table_name="users")
    op.drop_table("users")
