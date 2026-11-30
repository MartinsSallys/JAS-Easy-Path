"""Une os ramos 002_schema_sync e 002_entrega_status_anterior

Revision ID: 003_merge_002_heads
Revises: 002_entrega_status_anterior, 002_schema_sync
Create Date: 2026-11-29 00:00:00.000000

A branch ``feat/cancelar-entrega-com-falha`` adicionou
``002_entrega_status_anterior`` sobre ``001_initial`` enquanto a ``main``
ganhou ``002_schema_sync`` sobre o mesmo pai — dois heads. Sem esta
revisão, ``alembic upgrade head`` falha com "Multiple head revisions".

A migração é vazia de propósito: ela só une os ramos. As alterações
reais são independentes e aplicáveis em qualquer ordem — a coluna
``entregas.status_anterior`` não interfere nos ajustes de chave
estrangeira/índices de ``002_schema_sync`` (no SQLite o
``batch_alter_table`` reflete a tabela vigente e a recria preservando
colunas já existentes).

Bancos já migrados continuam cobertos: quem está em
``002_entrega_status_anterior`` aplica ``002_schema_sync`` + merge; quem
está em ``002_schema_sync`` aplica ``002_entrega_status_anterior`` +
merge.
"""

revision = '003_merge_002_heads'
down_revision = ('002_entrega_status_anterior', '002_schema_sync')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
