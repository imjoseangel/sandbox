import pathlib
from pathlib import Path

from cookiecutter.main import cookiecutter

TEMPLATE_DIRECTORY = pathlib.Path(__file__).parent.parent.as_posix()


def test_default_generation(tmp_path: Path):
    result = cookiecutter(
        template=TEMPLATE_DIRECTORY,
        output_dir=tmp_path.as_posix(),
        no_input=True,
        extra_context={"project_name": "generic"},
    )

    project = Path(result)
    assert project.is_dir()
    assert project.name == "myorg-mcp-generic"
    assert project.joinpath("AGENTS.md").exists()
    assert project.joinpath("fastmcp.json").exists()
    assert project.joinpath("uv.lock").exists()
    assert project.joinpath(".github/workflows").exists()
    assert not project.joinpath("app/auth").exists()
    assert not project.joinpath("app/middleware").exists()
    assert not project.joinpath("tests/core/test_tools_auth.py").exists()


def test_generation_with_auth(tmp_path: Path):
    result = cookiecutter(
        template=TEMPLATE_DIRECTORY,
        output_dir=tmp_path.as_posix(),
        no_input=True,
        extra_context={
            "project_name": "secure",
            "use_authentication": "y",
            "use_github_actions": "n",
        },
    )

    project = Path(result)
    assert project.is_dir()
    assert project.name == "myorg-mcp-secure"
    assert not project.joinpath(".github").exists()
    assert project.joinpath("app/auth/__init__.py").exists()
    assert project.joinpath("app/middleware/auth.py").exists()
    assert project.joinpath("app/config.py").exists()
    assert project.joinpath("tests/core/test_tools_auth.py").exists()
