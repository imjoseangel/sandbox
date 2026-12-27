"""Conditional File/Directory Removal, to control files and directories presence"""

import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path
from subprocess import CalledProcessError


def remove_authentication_implementation():
    """Remove authentication related files"""
    print(">>> Removing authentication implementation...")
    config_auth = Path("app/config_auth.py")
    main_auth = Path("app/main_auth.py")
    tools_auth = Path("app/core/tools_auth.py")
    test_tools_auth = Path("tests/core/test_tools_auth.py")
    config_auth.unlink(missing_ok=True)
    main_auth.unlink(missing_ok=True)
    tools_auth.unlink(missing_ok=True)
    test_tools_auth.unlink(missing_ok=True)

    shutil.rmtree("app/auth")
    shutil.rmtree("app/middleware")


def authentication_implementation():
    """Setting up authentication files"""
    print(">>> Setting up authentication files...")
    main_file = Path("app/main.py")
    main_file.unlink(missing_ok=True)

    shutil.move(src="app/config_auth.py", dst="app/config.py")
    shutil.move(src="app/main_auth.py", dst="app/main.py")


def remove_github_actions():
    """Remove github actions directory"""
    print(">>> Removing github actions directory...")
    shutil.rmtree(".github")


def mirror_readme_into_docs():
    """Copy README.md into docs/overview.md for TechDocs"""
    print(">>> Mirroring README.md into docs/overview.md...")
    shutil.copy(src="README.md", dst="docs/overview.md")


def sync_environment() -> bool:
    """Create Python 3.13 virtualenv, lock dependencies, and install packages"""
    print(">>> Syncing virtual environment and dependencies...")
    return _run_command("uv sync --python 3.13")


def clean_up() -> bool:
    """Clean resources"""
    print(">>> Cleaning resources...")
    try:
        if (build_dir := Path("build")).exists():
            shutil.rmtree(build_dir.as_posix())
        if egg_list := glob.glob("*.egg-info"):
            shutil.rmtree(egg_list[0])
    except (
        FileNotFoundError,
        PermissionError,
        OSError,
        NotADirectoryError,
    ) as error:
        print(f"\n¡¡¡ Something went wrong...{error} !!!")
        return False
    return True


def _run_command(command: str) -> bool:
    """Helper function to execute shell commands"""
    cmd_pack = command.split()
    cmd_base, *_ = cmd_pack
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    try:
        subprocess.run(cmd_pack, capture_output=True, check=True, env=env)
    except (FileNotFoundError, TimeoutError) as error:
        print(f"\n{cmd_base} command error: {error} !!!")
        return False
    except CalledProcessError as error:
        print(f"\n{cmd_base} command error: {error}\nstderr: {error.stderr}")
        return False
    return True


def main():
    """Main function"""
    print("\nStarting MCP server repo creation...\n")

    if "{{ cookiecutter.use_github_actions }}".lower() == "n":
        remove_github_actions()

    mirror_readme_into_docs()

    if "{{ cookiecutter.use_authentication }}".lower() == "n":
        remove_authentication_implementation()
    else:
        authentication_implementation()

    if not sync_environment() or not clean_up():
        sys.exit(1)

    print("\nDone! Your MCP Server project is ready to go!")


if __name__ == "__main__":
    main()
