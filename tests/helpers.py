import contextlib
import tempfile
from pathlib import Path


@contextlib.contextmanager
def temp_log_path():
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp) / "audit.jsonl"
