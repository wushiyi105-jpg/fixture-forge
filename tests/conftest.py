import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="fixture-forge-tests-"))
os.environ["FIXTURE_FORGE_DB"] = str(_TMP / "test.db")
os.environ["FIXTURE_FORGE_SETTINGS"] = str(_TMP / "settings.json")
