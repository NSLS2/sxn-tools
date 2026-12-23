from pathlib import Path

ACCEPTANCE = Path(__file__).parent / "acceptance"
CAPABILITIES = ("hardware", "motion", "beam")


def pytest_addoption(parser):
    group = parser.getgroup("SXN acceptance")
    group.addoption(
        "--acceptance", action="store_true", help="Enable workstation acceptance checks"
    )
    for name in CAPABILITIES:
        group.addoption(
            f"--{name}",
            action="store_true",
            help=f"Permit acceptance checks requiring {name}",
        )


def pytest_collection_modifyitems(config, items):
    disabled = {name for name in CAPABILITIES if not config.getoption(name)}
    acceptance = config.getoption("acceptance")
    selected, omitted = [], []
    for item in items:
        if item.path.is_relative_to(ACCEPTANCE) and (
            not acceptance or any(mark.name in disabled for mark in item.iter_markers())
        ):
            omitted.append(item)
        else:
            selected.append(item)
    if omitted:
        config.hook.pytest_deselected(items=omitted)
        items[:] = selected
