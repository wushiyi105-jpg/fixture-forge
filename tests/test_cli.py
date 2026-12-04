from typer.testing import CliRunner

from fixture_forge.__main__ import app


def test_demo_and_doctor_cli():
    runner = CliRunner()
    demo = runner.invoke(app, ["demo"])
    assert demo.exit_code == 0, demo.output
    assert "14 行" in demo.output
    assert "包哈希" in demo.output
    doctor = runner.invoke(app, ["doctor"])
    assert doctor.exit_code == 0, doctor.output
    assert "version=0.1.11" in doctor.output
    assert "status=ok" in doctor.output
