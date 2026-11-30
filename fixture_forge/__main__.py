"""CLI：python -m fixture_forge web / demo / seed / doctor。"""
from __future__ import annotations

import json

import typer
import uvicorn

from fixture_forge.adapters.db import DB_PATH, Base, engine, init_db, workspace
from fixture_forge.app.bootstrap import ensure_seed
from fixture_forge.app.service import execute
from fixture_forge.iface.config import PRODUCT

app = typer.Typer(help="Fixture Forge：固定种子可复现的验收样本")


@app.command()
def web(host: str = "127.0.0.1", port: int = 8000) -> None:
    """启动 Web 工作台。"""
    init_db()
    ensure_seed(workspace)
    uvicorn.run("fixture_forge.iface.web:app", host=host, port=port, reload=False)


@app.command()
def demo(json_out: bool = typer.Option(False, "--json", help="输出完整 JSON")) -> None:
    """用内置样例跑一次生成，不写数据库。"""
    data = execute(PRODUCT["sample"])
    result = data["result"]
    if json_out:
        typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
        return
    typer.echo(result["summary"])
    typer.echo(f"包哈希：{result['pack_sha256']}")
    for section in result["sections"]:
        typer.echo(f"\n## {section['heading']}")
        if section.get("type") == "table":
            typer.echo(" | ".join(section["columns"]))
            for row in section["rows"]:
                typer.echo(" | ".join(str(value) for value in row))
        elif section.get("type") == "list":
            for item in section["items"]:
                typer.echo(f"- {item}")


@app.command()
def seed(reset: bool = typer.Option(False, "--reset", help="清空本机数据库后重建样例")) -> None:
    """写入内置样例；已有模板时默认不覆盖。"""
    if reset:
        Base.metadata.drop_all(engine)
    init_db()
    created = ensure_seed(workspace)
    if created is None:
        typer.echo("已有模板，未覆盖")
    else:
        typer.echo(f"已创建样例：{created['schema']['name']} · revision {created['schema']['revision']}")


@app.command()
def doctor() -> None:
    """检查数据库、版本和模板/运行数量。"""
    init_db()
    schemas = workspace.list_schemas(limit=1000)
    runs = workspace.list_runs(limit=1000)
    typer.echo(
        f"version={PRODUCT['version']} status=ok schemas={len(schemas)} "
        f"runs={len(runs)} db={DB_PATH}"
    )


if __name__ == "__main__":
    app()
