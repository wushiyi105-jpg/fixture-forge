import io
import zipfile
from hashlib import sha256
from pathlib import Path

from fixture_forge.domain.generate import generate
from fixture_forge.domain.schema import parse_scenarios, parse_schema_text
from fixture_forge.iface.config import PRODUCT


def test_checked_in_example_matches_generator():
    sample = PRODUCT["sample"]
    fields = parse_schema_text(sample["schema_text"])
    scenarios = parse_scenarios(sample["scenario_text"], fields)
    result = generate(
        fields,
        scenarios,
        int(sample["seed"]),
        int(sample["count"]),
        sample["test_goal"],
        sample["schema_name"],
    )
    root = Path(__file__).resolve().parents[1] / "examples" / "order-sample"
    for name, content in result["files"].items():
        checked = (root / name).read_bytes()
        if name == "fixture-pack.zip":
            # Deflate output can differ between zlib builds while the archive
            # contents stay identical.  Keep the checked-in Linux sample and
            # assert member-level reproducibility on every platform.
            with zipfile.ZipFile(io.BytesIO(checked)) as checked_zip, zipfile.ZipFile(
                io.BytesIO(content)
            ) as generated_zip:
                assert checked_zip.namelist() == generated_zip.namelist()
                for member in checked_zip.namelist():
                    assert checked_zip.read(member) == generated_zip.read(member), member
            continue
        assert checked == content, name
    assert sha256((root / "fixture-pack.zip").read_bytes()).hexdigest() == (
        "133f7fcf2e166f4f83eff6899e5be35f02c6aa00de7ef8f0ef617c97c26da458"
    )
