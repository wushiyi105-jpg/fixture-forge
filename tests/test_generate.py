import hashlib
import io
import json
import zipfile

import pytest

from fixture_forge.app.service import decode_export, execute
from fixture_forge.domain.errors import DomainError
from fixture_forge.domain.generate import generate
from fixture_forge.domain.schema import parse_scenarios, parse_schema_text
from fixture_forge.iface.config import PRODUCT


def _result():
    return execute(PRODUCT["sample"])["result"]


def test_sample_counts_and_expected_errors():
    result = _result()
    assert result["counts"] == {"normal": 8, "boundary": 2, "invalid": 4, "total": 14}
    assert result["stats"] == result["counts"]
    assert result["rows"][0]["row_id"] == "N-01"
    assert all(not row["actual_codes"] for row in result["rows"] if row["case_type"] in {"normal", "boundary"})
    invalid = [row for row in result["rows"] if row["case_type"] == "invalid"]
    assert {row["expected_code"] for row in invalid} == {"unique", "date", "max", "required"}
    assert all(row["actual_codes"] == [row["expected_code"]] for row in invalid)
    assert all(row["row_status"] == "expected_error" for row in invalid)


def test_same_seed_and_input_are_byte_identical():
    a = execute(PRODUCT["sample"])["result"]
    b = execute(PRODUCT["sample"])["result"]
    assert a["pack_sha256"] == b["pack_sha256"]
    assert a["encoded_files"]["fixture.csv"] == b["encoded_files"]["fixture.csv"]
    assert a["encoded_files"]["manifest.json"] == b["encoded_files"]["manifest.json"]


def test_pack_contains_reviewable_files_and_hashes():
    result = _result()
    raw = decode_export({"result": result}, "fixture-pack.zip")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = sorted(archive.namelist())
        assert names == sorted([
            "fixture.csv",
            "fixture.json",
            "expectations.csv",
            "manifest.json",
            "SHA256SUMS.txt",
        ])
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["seed"] == 20261201
        assert manifest["normal_rows"] == 8
        assert manifest["boundary_rows"] == 2
        assert manifest["invalid_rows"] == 4
        assert "fixture-pack.zip" not in manifest["files"]
        for name, meta in manifest["files"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == meta["sha256"]
        sums = archive.read("SHA256SUMS.txt").decode("utf-8")
        assert "fixture.csv" in sums
        assert "expectations.csv" in sums


def test_expected_error_mismatch_refuses_to_pretend_pass():
    fields = parse_schema_text(PRODUCT["sample"]["schema_text"])
    scenarios = parse_scenarios("customer|required_empty|必填客户为空|max", fields)
    with pytest.raises(DomainError, match="期望只有"):
        generate(fields, scenarios, 20261201, 2)


def test_download_name_missing_explains():
    with pytest.raises(DomainError, match="没有导出文件"):
        decode_export({"result": _result()}, "missing.csv")


def test_expectations_are_line_addressable():
    result = _result()
    text = decode_export({"result": result}, "expectations.csv").decode("utf-8")
    assert "row_no,row_id,case_type" in text
    assert "B-02" in text
    assert "unique" in text
    assert ",expected_error" in text
