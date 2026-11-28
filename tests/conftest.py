import os
import tempfile
from pathlib import Path

os.environ.setdefault("FIXTURE_FORGE_DB", str(Path(tempfile.mkdtemp()) / "test.db"))
