"""Add usuarios, codigos_acesso e sessoes (login por código de e-mail)

Revision ID: 004_auth_sessoes
Revises: 003_merge_002_heads
Create Date: 2026-11-30 00:00:00.000000

"""
import sqlalchemy as sa
from alembic import op

revision = '004_auth_sessoes'
down_revision = '003_merge_002_heads'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'usuarios',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('ultimo_login_em', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_usuarios_email', 'usuarios', ['email'], unique=True)

    op.create_table(
        'codigos_acesso',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.Column('codigo_hash', sa.String(length=64), nullable=False),
        sa.Column('expira_em', sa.DateTime(), nullable=False),
        sa.Column('tentativas', sa.Integer(), nullable=False),
        sa.Column('consumido_em', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_codigos_acesso_email', 'codigos_acesso', ['email'])

    op.create_table(
        'sessoes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('criada_em', sa.DateTime(), nullable=False),
        sa.Column('expira_em', sa.DateTime(), nullable=False),
        sa.Column('encerrada_em', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_sessoes_token_hash', 'sessoes', ['token_hash'], unique=True)
    op.create_index('ix_sessoes_usuario_id', 'sessoes', ['usuario_id'])


def downgrade() -> None:
    op.drop_table('sessoes')
    op.drop_table('codigos_acesso')
    op.drop_table('usuarios')
