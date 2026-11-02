import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

def make_engine(url=None):
    url = url or os.environ.get('DATABASE_URL')
    if not url:
        raise RuntimeError('Set DATABASE_URL; production requires PostgreSQL.')
    if not url.startswith('postgresql') and os.environ.get('APP_ENV') != 'test':
        raise RuntimeError('Only PostgreSQL is supported outside explicit tests.')
    engine = create_engine(url, pool_pre_ping=True, connect_args={'check_same_thread':False} if url.startswith('sqlite') else {})
    if url.startswith('sqlite'):
        @event.listens_for(engine, 'connect')
        def foreign_keys(conn, _): conn.execute('PRAGMA foreign_keys=ON')
    return engine

def factory(engine):
    return sessionmaker(engine, expire_on_commit=False)
