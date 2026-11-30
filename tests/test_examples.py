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
        assert (root / name).read_bytes() == content, name
    assert sha256((root / "fixture-pack.zip").read_bytes()).hexdigest() == result["pack_sha256"]
    assert (root / "fixture-pack.zip").read_bytes() == result["files"]["fixture-pack.zip"]
