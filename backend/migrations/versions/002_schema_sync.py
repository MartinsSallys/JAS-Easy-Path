"""Sincroniza o esquema 001 com os modelos

Revision ID: 002_schema_sync
Revises: 001_initial
Create Date: 2026-11-29 00:00:00.000000

Dois desvios entre a migração inicial e ``app.models``:

1. ``entregas.rota_id`` foi criada sem a chave estrangeira que o modelo
   declara (``ForeignKey("rotas.id")``). Se falhar por dados órfãos,
   corrija ``entregas.rota_id`` apontando para rotas inexistentes antes
   de repetir.
2. ``UniqueConstraint`` redundantes criadas além dos índices únicos:
   ``entregas_pedido_id_key`` e ``veiculos_placa_key`` são cobertas por
   ``ix_entregas_pedido_id``/``ix_veiculos_placa``, e a constraint
   ``ix_paradas_rota_ordem`` vira índice único de mesmo nome (como no
   modelo). A unicidade continua garantida — nada é afrouxado.

Sem esta sincronia, ``alembic revision --autogenerate`` (ex.: migração
do PR #36) misturaria essas operações espúrias às alterações reais.
"""
from alembic import op

revision = '002_schema_sync'
down_revision = '001_initial'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # batch_alter_table também funciona no SQLite (recria a tabela).
    with op.batch_alter_table('entregas') as batch_op:
        batch_op.create_foreign_key(
            'fk_entregas_rota_id', 'rotas', ['rota_id'], ['id']
        )

    # Constraints UNIQUE redundantes (os índices únicos já cobrem).
    # No SQLite elas foram criadas sem nome inline — só o Postgres as nomeia.
    if op.get_bind().dialect.name == 'postgresql':
        op.drop_constraint('entregas_pedido_id_key', 'entregas', type_='unique')
        op.drop_constraint('veiculos_placa_key', 'veiculos', type_='unique')

    # Constraint -> índice único de mesmo nome, como declara o modelo.
    with op.batch_alter_table('paradas') as batch_op:
        batch_op.drop_constraint('ix_paradas_rota_ordem', type_='unique')
    op.create_index(
        'ix_paradas_rota_ordem', 'paradas', ['rota_id', 'ordem'], unique=True
    )


def downgrade() -> None:
    op.drop_index('ix_paradas_rota_ordem', table_name='paradas')
    with op.batch_alter_table('paradas') as batch_op:
        batch_op.create_unique_constraint(
            'ix_paradas_rota_ordem', ['rota_id', 'ordem']
        )
    if op.get_bind().dialect.name == 'postgresql':
        op.create_unique_constraint(
            'entregas_pedido_id_key', 'entregas', ['pedido_id']
        )
        op.create_unique_constraint('veiculos_placa_key', 'veiculos', ['placa'])
    with op.batch_alter_table('entregas') as batch_op:
        batch_op.drop_constraint('fk_entregas_rota_id', type_='foreignkey')
