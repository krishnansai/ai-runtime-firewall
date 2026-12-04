"""Disposable browser-test server. Never touches the interactive demo database."""
import contextlib
import json
import os
from pathlib import Path
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'backend'))
with tempfile.TemporaryDirectory(prefix='firewall-e2e-') as directory:
    os.environ['DATABASE_URL'] = 'sqlite:///' + directory + '/test.db'
    from alembic import command
    from alembic.config import Config
    command.upgrade(Config(str(root / 'backend/alembic.ini')), 'head')
    from app.seed import seed
    from app.main import app
    import uvicorn
    local = root / '.local'
    local.mkdir(exist_ok=True, mode=0o700)
    path = local / 'e2e-credentials.json'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as stream, contextlib.redirect_stdout(stream):
        seed()
    uvicorn.run(app, host='127.0.0.1', port=8011, access_log=False)
