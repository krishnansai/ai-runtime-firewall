"""Initial frozen schema with append-only audit triggers."""
from alembic import op
import sqlalchemy as sa
revision = '001'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('agents',
        sa.Column('id', sa.String(length=64), primary_key=True, nullable=False, unique=False),
        sa.Column('credential_hash', sa.String(length=64), primary_key=False, nullable=False, unique=True),
        sa.Column('environments', sa.JSON(), primary_key=False, nullable=False, unique=False),
        sa.Column('actions', sa.JSON(), primary_key=False, nullable=False, unique=False),
        sa.Column('resources', sa.JSON(), primary_key=False, nullable=False, unique=False),
        sa.Column('active', sa.Boolean(), primary_key=False, nullable=False, unique=False),
    )
    op.create_table('events',
        sa.Column('id', sa.Integer(), primary_key=True, nullable=False, unique=False),
        sa.Column('correlation_id', sa.String(length=36), primary_key=False, nullable=False, unique=False),
        sa.Column('timestamp', sa.Float(), primary_key=False, nullable=False, unique=False),
        sa.Column('actor', sa.String(length=64), primary_key=False, nullable=False, unique=False),
        sa.Column('kind', sa.String(length=40), primary_key=False, nullable=False, unique=False),
        sa.Column('payload', sa.JSON(), primary_key=False, nullable=False, unique=False),
    )
    op.create_table('policies',
        sa.Column('version', sa.Integer(), primary_key=True, nullable=False, unique=False),
        sa.Column('rules', sa.JSON(), primary_key=False, nullable=False, unique=False),
        sa.Column('created_by', sa.String(length=64), primary_key=False, nullable=False, unique=False),
        sa.Column('created_at', sa.Float(), primary_key=False, nullable=False, unique=False),
    )
    op.create_table('resources',
        sa.Column('id', sa.String(length=180), primary_key=True, nullable=False, unique=False),
        sa.Column('revision', sa.Integer(), primary_key=False, nullable=False, unique=False),
        sa.Column('deleted', sa.Boolean(), primary_key=False, nullable=False, unique=False),
        sa.Column('value', sa.String(length=200), primary_key=False, nullable=False, unique=False),
    )
    op.create_table('state',
        sa.Column('id', sa.Integer(), primary_key=True, nullable=False, unique=False),
        sa.Column('policy_version', sa.Integer(), primary_key=False, nullable=False, unique=False),
        sa.Column('mode', sa.String(length=20), primary_key=False, nullable=False, unique=False),
    )
    op.create_table('users',
        sa.Column('username', sa.String(length=64), primary_key=True, nullable=False, unique=False),
        sa.Column('password_hash', sa.Text(), primary_key=False, nullable=False, unique=False),
        sa.Column('role', sa.String(length=20), primary_key=False, nullable=False, unique=False),
    )
    op.create_table('decisions',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False, unique=False),
        sa.Column('agent_id', sa.String(length=64), sa.ForeignKey('agents.id'), primary_key=False, nullable=False, unique=False),
        sa.Column('fingerprint', sa.String(length=64), primary_key=False, nullable=False, unique=False),
        sa.Column('request', sa.JSON(), primary_key=False, nullable=False, unique=False),
        sa.Column('outcome', sa.String(length=32), primary_key=False, nullable=False, unique=False),
        sa.Column('reason', sa.String(length=128), primary_key=False, nullable=False, unique=False),
        sa.Column('policy_version', sa.Integer(), primary_key=False, nullable=False, unique=False),
        sa.Column('mode', sa.String(length=20), primary_key=False, nullable=False, unique=False),
        sa.Column('executed', sa.Boolean(), primary_key=False, nullable=False, unique=False),
        sa.Column('result', sa.JSON(), primary_key=False, nullable=True, unique=False),
        sa.Column('created_at', sa.Float(), primary_key=False, nullable=False, unique=False),
        sa.Column('latency_ms', sa.Float(), primary_key=False, nullable=False, unique=False),
    )
    op.create_table('sessions',
        sa.Column('digest', sa.String(length=64), primary_key=True, nullable=False, unique=False),
        sa.Column('username', sa.String(length=64), sa.ForeignKey('users.username'), primary_key=False, nullable=False, unique=False),
        sa.Column('expires_at', sa.Float(), primary_key=False, nullable=False, unique=False),
    )
    op.create_table('approvals',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False, unique=False),
        sa.Column('decision_id', sa.String(length=36), sa.ForeignKey('decisions.id'), primary_key=False, nullable=False, unique=True),
        sa.Column('fingerprint', sa.String(length=64), primary_key=False, nullable=False, unique=False),
        sa.Column('policy_version', sa.Integer(), primary_key=False, nullable=False, unique=False),
        sa.Column('status', sa.String(length=20), primary_key=False, nullable=False, unique=False),
        sa.Column('expires_at', sa.Float(), primary_key=False, nullable=False, unique=False),
        sa.Column('reviewer', sa.String(length=64), primary_key=False, nullable=True, unique=False),
    )
    op.create_index('ix_events_correlation_id', 'events', ['correlation_id'])
    dialect = op.get_bind().dialect.name
    if dialect == 'sqlite':
        for operation in ('UPDATE', 'DELETE'):
            op.execute(f"CREATE TRIGGER events_no_{operation.lower()} BEFORE {operation} ON events BEGIN SELECT RAISE(ABORT, 'Audit events are append-only'); END")
    elif dialect == 'postgresql':
        op.execute("""CREATE FUNCTION reject_audit_mutation() RETURNS trigger AS $$ BEGIN RAISE EXCEPTION 'Audit events are append-only'; END; $$ LANGUAGE plpgsql""")
        op.execute('CREATE TRIGGER events_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON events FOR EACH STATEMENT EXECUTE FUNCTION reject_audit_mutation()')

def downgrade():
    raise RuntimeError('Destructive downgrade disabled; restore a reviewed backup instead')
