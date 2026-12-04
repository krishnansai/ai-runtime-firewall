import os
from contextlib import contextmanager
from sqlalchemy import create_engine, text, select, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

class Base(DeclarativeBase):
    pass

def make_engine(url):
    engine = create_engine(url, connect_args={'check_same_thread': False, 'timeout': 30} if url.startswith('sqlite') else {}, pool_pre_ping=True)
    if url.startswith('sqlite'):
        @event.listens_for(engine, 'connect')
        def enable_foreign_keys(connection, record):
            connection.execute('PRAGMA foreign_keys=ON')
    return engine

engine = make_engine(os.getenv('DATABASE_URL', 'sqlite:///./firewall.db'))
Session = sessionmaker(engine, expire_on_commit=False)

@contextmanager
def transaction(factory=Session):
    from .models import State
    with factory() as db:
        # One serialization point for policy publication, approval and mock execution.
        # SQLite ignores FOR UPDATE, so acquire its write reservation explicitly.
        if db.bind.dialect.name == 'sqlite':
            db.execute(text('BEGIN IMMEDIATE'))
        else:
            db.execute(select(State).where(State.id == 1).with_for_update())
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
