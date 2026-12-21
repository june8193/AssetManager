"""OAuth 2.1 테이블 추가 마이그레이션.

Revision ID: f2f42145d023
Revises: 67e8d85c0289
Create Date: 2026-12-21 22:48:49.232339

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f2f42145d023'
down_revision: Union[str, Sequence[str], None] = '67e8d85c0289'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """스키마를 업그레이드합니다."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table('oauth_clients'):
        op.create_table(
            'oauth_clients',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('client_id', sa.String(length=128), nullable=False),
            sa.Column('client_secret_hash', sa.String(length=64), nullable=True),
            sa.Column('client_name', sa.String(length=255), nullable=False),
            sa.Column('redirect_uris_json', sa.Text(), nullable=False),
            sa.Column('is_dynamic', sa.Boolean(), nullable=False),
            sa.Column('token_endpoint_auth_method', sa.String(length=64), nullable=False),
            sa.Column('created_by_email', sa.String(length=255), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('last_used_at', sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_oauth_clients')),
        )
        with op.batch_alter_table('oauth_clients', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_oauth_clients_client_id'), ['client_id'], unique=True)
            batch_op.create_index(batch_op.f('ix_oauth_clients_created_at'), ['created_at'], unique=False)
            batch_op.create_index(batch_op.f('ix_oauth_clients_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_oauth_clients_is_dynamic'), ['is_dynamic'], unique=False)

    if not inspector.has_table('oauth_authorization_codes'):
        op.create_table(
            'oauth_authorization_codes',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('code_hash', sa.String(length=64), nullable=False),
            sa.Column('client_id', sa.String(length=128), nullable=False),
            sa.Column('user_email', sa.String(length=255), nullable=False),
            sa.Column('redirect_uri', sa.String(length=2048), nullable=False),
            sa.Column('code_challenge', sa.String(length=128), nullable=False),
            sa.Column('code_challenge_method', sa.String(length=16), nullable=False),
            sa.Column('resource', sa.String(length=1024), nullable=True),
            sa.Column('scope', sa.String(length=512), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('expires_at', sa.DateTime(), nullable=False),
            sa.Column('used_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(
                ['client_id'],
                ['oauth_clients.client_id'],
                name=op.f('fk_oauth_authorization_codes_client_id_oauth_clients'),
                ondelete='CASCADE',
            ),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_oauth_authorization_codes')),
        )
        with op.batch_alter_table('oauth_authorization_codes', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_oauth_authorization_codes_client_id'), ['client_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_oauth_authorization_codes_code_hash'), ['code_hash'], unique=True)
            batch_op.create_index(batch_op.f('ix_oauth_authorization_codes_expires_at'), ['expires_at'], unique=False)
            batch_op.create_index(batch_op.f('ix_oauth_authorization_codes_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_oauth_authorization_codes_user_email'), ['user_email'], unique=False)

    if not inspector.has_table('oauth_connections'):
        op.create_table(
            'oauth_connections',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('client_id', sa.String(length=128), nullable=False),
            sa.Column('user_email', sa.String(length=255), nullable=False),
            sa.Column('scope', sa.String(length=512), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('last_used_at', sa.DateTime(), nullable=True),
            sa.Column('revoked_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(
                ['client_id'],
                ['oauth_clients.client_id'],
                name=op.f('fk_oauth_connections_client_id_oauth_clients'),
                ondelete='CASCADE',
            ),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_oauth_connections')),
        )
        with op.batch_alter_table('oauth_connections', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_oauth_connections_client_id'), ['client_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_oauth_connections_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_oauth_connections_user_email'), ['user_email'], unique=False)

    if not inspector.has_table('oauth_tokens'):
        op.create_table(
            'oauth_tokens',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('connection_id', sa.Integer(), nullable=False),
            sa.Column('token_type', sa.String(length=16), nullable=False),
            sa.Column('token_hash', sa.String(length=64), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('expires_at', sa.DateTime(), nullable=False),
            sa.Column('revoked_at', sa.DateTime(), nullable=True),
            sa.Column('rotated_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(
                ['connection_id'],
                ['oauth_connections.id'],
                name=op.f('fk_oauth_tokens_connection_id_oauth_connections'),
                ondelete='CASCADE',
            ),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_oauth_tokens')),
        )
        with op.batch_alter_table('oauth_tokens', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_oauth_tokens_connection_id'), ['connection_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_oauth_tokens_expires_at'), ['expires_at'], unique=False)
            batch_op.create_index(batch_op.f('ix_oauth_tokens_id'), ['id'], unique=False)
            batch_op.create_index(batch_op.f('ix_oauth_tokens_token_hash'), ['token_hash'], unique=True)


def downgrade() -> None:
    """스키마를 다운그레이드합니다."""
    with op.batch_alter_table('oauth_tokens', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_oauth_tokens_token_hash'))
        batch_op.drop_index(batch_op.f('ix_oauth_tokens_id'))
        batch_op.drop_index(batch_op.f('ix_oauth_tokens_expires_at'))
        batch_op.drop_index(batch_op.f('ix_oauth_tokens_connection_id'))

    op.drop_table('oauth_tokens')
    with op.batch_alter_table('oauth_connections', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_oauth_connections_user_email'))
        batch_op.drop_index(batch_op.f('ix_oauth_connections_id'))
        batch_op.drop_index(batch_op.f('ix_oauth_connections_client_id'))

    op.drop_table('oauth_connections')
    with op.batch_alter_table('oauth_authorization_codes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_oauth_authorization_codes_user_email'))
        batch_op.drop_index(batch_op.f('ix_oauth_authorization_codes_id'))
        batch_op.drop_index(batch_op.f('ix_oauth_authorization_codes_expires_at'))
        batch_op.drop_index(batch_op.f('ix_oauth_authorization_codes_code_hash'))
        batch_op.drop_index(batch_op.f('ix_oauth_authorization_codes_client_id'))

    op.drop_table('oauth_authorization_codes')
    with op.batch_alter_table('oauth_clients', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_oauth_clients_is_dynamic'))
        batch_op.drop_index(batch_op.f('ix_oauth_clients_id'))
        batch_op.drop_index(batch_op.f('ix_oauth_clients_created_at'))
        batch_op.drop_index(batch_op.f('ix_oauth_clients_client_id'))

    op.drop_table('oauth_clients')
