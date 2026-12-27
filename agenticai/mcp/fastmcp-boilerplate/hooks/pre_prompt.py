"""Pre-Prompt Sanity Check, to ensure required prerequisites"""

import subprocess
import sys
from subprocess import CalledProcessError


def check_package(name: str) -> bool:
    """Check if a required package is present"""
    if name not in sys.modules and not _run_command(f"{name} --version"):
        print(f"The following package are required: {name}")
        print("You can install it as follows:")
        print(f"$ pipx install {name}")
        print("After successfully installed, please rerun cookiecutter")
        return False
    return True


def _run_command(command: str) -> bool:
    """Helper function to execute shell commands"""
    cmd_pack = command.split()
    cmd_base, *_ = cmd_pack
    try:
        subprocess.run(cmd_pack, capture_output=True, check=True)
    except (FileNotFoundError, TimeoutError) as error:
        print(f"\n¡¡¡ {cmd_base} command error: {error} !!!")
        return False
    except CalledProcessError as error:
        print(f"\n¡¡¡ {cmd_base} command error: {error.stderr} !!!")
        return False
    return True


if __name__ == "__main__":
    if not check_package("uv"):
        sys.exit(1)
