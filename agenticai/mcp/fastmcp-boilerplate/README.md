# fastmcp-boilerplate

Boilerplate to generate FastMCP 4 servers

Powered by [Cookiecutter](https://github.com/cookiecutter/cookiecutter), this boilerplate
provides a production-ready framework to bootstrap your custom MCP server.

With this project you can develop, deploy and execute your MCP servers to collaborate with your favourite LLM system.

## Features

* Works with python 3.13
* Bootstraps a custom MCP server project within seconds
* Provides all needed dependencies
* Provides basic testing functionality including right mockers
* Compatible with github Actions

## Minimum requirements

* A suitable `python` interpreter, preferably 3.13 version
* A `cookiecutter` command available
* A `uv` command available
* A C compiler and python-dev headers
  * Alpine: `apk add gcc python3-dev musl-dev linux-headers`
  * Ubuntu/Debian: `apt-get install gcc python3-dev`
  * MacOS: `xcode-select --install`

## Build and Test
Firstly, it is necessary to create the virtual environment and install
the required packages listed in `pyproject.toml` configuration file.
```shell
uv venv --python 3.13
uv sync
```
We use pre-commit tool to run a minimum quality code checks in the following manner:
```bash
# to run all tasks in pre-commit yaml
pre-commit install
pre-commit run
```
To run the tasks individually:
```bash
# pre-commit run task-name
pre-commit run linter
```

> ⚠️ Reminder: pre-commit only run on the changed files during git hooks

Then, if you want to perform all the quality code checks listed under `.pre-commit-config.yaml` file,
you can execute the following commands:
```bash
uv run ruff check --select I hooks
uv run ruff format --check hooks
uv run ruff check --fix hooks
uv run ty check hooks
```

## Usage

You can call `cookiecutter` command directly using the repo in the following way:

    $ cookiecutter git+ssh://git@github.com/<your-org>/fastmcp-boilerplate

Or, if you prefer, you can clone it locally and then execute cookiecutter command:

    $ git clone git@github.com:<your-org>/fastmcp-boilerplate.git
    $ cookiecutter fastmcp-boilerplate

You'll be prompted for some values. Provide them and a MCP server project will be created for you.

**Warning**: Please change sample data with your own desired information

    $ cookiecutter git+ssh://git@github.com/<your-org>/fastmcp-boilerplate
    You've downloaded $HOME/.cookiecutters/fastmcp-boilerplate before. Is it okay to delete and re-download it? [y/n] (y): y
      [1/10] project_name (Generic Server):
      [2/10] organization (myorg):
      [3/10] project_slug (myorg-mcp-generic-server):
      [4/10] project_description (MCP server to provide a good starting point for developing customised solutions):
      [5/10] project_version (1.0):
      [6/10] author (Platform Team):
      [7/10] owner (group:default/platform-team):
      [8/11] Select license
        1 - Apache Software License 2.0
        2 - MIT
        3 - BSD
        Choose from [1/2/3] (1):
      [9/10] Select use_github_actions
        1 - y
        2 - n
        Choose from [1/2] (1):
      [10/10] Select use_authentication
        1 - n
        2 - y
        Choose from [1/2] (1):

    Starting MCP server repo creation...

    >>> Removing authentication implementation...
    >>> Creating virtual environment...
    >>> Installing required packages...
    >>> Installing required dev packages...
    >>> Cleaning resources...

    Done! Your MCP Server project is ready to go!

## Testing and playing around

If you desire to start extending the functionality of the provided dummy MCP Server,
or perhaps you prefer to test it first, you can execute the following instructions:

    $ cd {{project_slug}}
    $ source .venv/bin/activate
    $ pytest

	========================== test session starts ==========================
	platform darwin -- Python 3.13.11, pytest-9.0.2, pluggy-1.6.0
	cachedir: .pytest_cache
	rootdir: $LOCAL_PATH/myorg-mcp-generic-server
	configfile: pyproject.toml
	testpaths: tests
    plugins: anyio-4.12.1, Faker-40.8.0, asyncio-1.3.0, cov-7.0.0
    asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=...
    collected 10 items

    tests/core/test_tools.py::test_get_users_from_tool PASSED                                         [ 10%]
    tests/core/test_tools.py::test_get_users_from_with_quantity_tool PASSED                           [ 20%]
    tests/core/test_tools.py::test_get_users_older_than_tool PASSED                                   [ 30%]
    tests/core/test_tools.py::test_get_users_with_gender_tool PASSED                                  [ 40%]
    tests/routers/test_health.py::test_readiness_check_endpoint[/readyz-200-{"status":"OK"}] PASSED   [ 50%]
    tests/routers/test_health.py::test_readiness_check_endpoint[/foo-404-Not Found] PASSED            [ 60%]
    tests/test_main.py::test_tools PASSED                                                             [ 70%]
    tests/utils/test_generator.py::test_generator PASSED                                              [ 80%]
    tests/utils/test_generator.py::test_writer PASSED                                                 [ 90%]
    tests/utils/test_generator.py::test_limit_quantity PASSED                                         [100%]

	========================== tests coverage ==========================
	_________ platform darwin, python 3.13.11-final-0 _________

    Name                     Stmts   Miss Branch BrPart  Cover   Missing
    --------------------------------------------------------------------
    app/db.py                   27      0     10      2    95%   33->42, 38->40
    app/routers/metrics.py      29      8      2      0    68%   43-54
    --------------------------------------------------------------------
    TOTAL                      137      8     16      2    92%

    11 files skipped due to complete coverage.
    Coverage HTML written to dir htmlcov
    ========================== 10 passed in 4.35s ==========================


Inside `tests` directory you'll find a bunch of tests:

  1. **test_main.py**: to test the basic functionality of the MCP generic server
  2. **core/test_tools.py**: to test the developed tools
  3. **routers/test_health.py**: to test the readiness check endpoint
  4. **utils**: to test diverse python code

And notice the coverage reached the 95%, please try to keep the coverage around these numbers but, of course,
the higher the better :)


## Git

You can also push your project to a git repository, github for instance:

	$ cd {{project_slug}}
    $ git init
	$ git add .
	$ git commit -m "Custom MCP Server: First commit"
	$ git remote add origin https://github.com/{{your_org}}/my_custom_mcp_server.git
	$ git push -u origin master

In the case you selected to use github actions, you'll notice a first CI task running,
this one will run the build task list (`.github/workflows/qa-code.yaml`)
