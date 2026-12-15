"""Initial revision

Revision ID: da239ff69bcd
Revises: 
Create Date: 2026-12-15 21:22:10.140919

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import dialect as postgresql_dialect

# revision identifiers, used by Alembic.
revision: str = 'da239ff69bcd'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    """Upgrade schema."""
    # Добавляем cover_image_url обратно
    op.add_column(
        'articles',
        sa.Column('cover_image_url', sa.String(length=500), nullable=True)
    )
    
    # Удаляем cover_media_id и связанные с ним ограничения
    op.drop_constraint(
        'fk_articles_cover_media_id_media_items',
        'articles',
        type_='foreignkey'
    )
    op.drop_column('articles', 'cover_media_id')
    
    # Проверяем существование и создаем unique constraint
    bind = op.get_bind()
    if not bind.dialect.has_table(bind, 'media_items'):
        op.create_unique_constraint(
            'uq_media_url',
            'media_items',
            ['url']
        )
    
    # Восстанавливаем foreign key для media_items
    op.create_foreign_key(
        'fk_media_items_article_id_articles',
        'media_items',
        'articles',
        ['article_id'],
        ['id'],
        ondelete='CASCADE'
    )

def downgrade() -> None:
    """Downgrade schema."""
    # Удаляем cover_image_url
    op.drop_column('articles', 'cover_image_url')
    
    # Добавляем cover_media_id обратно
    op.add_column(
        'articles',
        sa.Column('cover_media_id', sa.Integer, nullable=True)
    )
    
    # Создаем foreign key для cover_media_id
    op.create_foreign_key(
        'fk_articles_cover_media_id_media_items',
        'articles',
        'media_items',
        ['cover_media_id'],
        ['id'],
        ondelete='SET NULL'
    )
    
    # Удаляем unique constraint
    op.drop_constraint(
        'uq_media_url',
        'media_items',
        type_='unique'
    )
    
    # Удаляем foreign key для media_items
    op.drop_constraint(
        'fk_media_items_article_id_articles',
        'media_items',
        type_='foreignkey'
    )
