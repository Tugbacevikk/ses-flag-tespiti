"""Alembic ortamı (flagapi/gocler.py çağırır; alembic.ini gerekmez). Bağlantı config.attributes["connection"]."""
from alembic import context

from flagapi.db import Taban

baglanti = context.config.attributes["connection"]
context.configure(connection=baglanti, target_metadata=Taban.metadata,
                  render_as_batch=baglanti.dialect.name == "sqlite",  # SQLite'ta ALTER kısıtlı: tabloyu yeniden kurar
                  compare_type=True)
with context.begin_transaction():
    context.run_migrations()
