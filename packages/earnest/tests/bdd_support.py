"""Write explicitly chosen BDD links and optional pytest-bdd bindings in disposable projects."""

from pathlib import Path
from textwrap import indent

from tests.sarif import write


def pair(root: Path, scenario_id: str, title: str, *, imports: str = "", assertion: str | None = None) -> None:
    """Give the scenario a direct tag on line 3 and bind its step only when supplied an assertion."""
    stem = scenario_id.replace("-", "_")
    step = f"{scenario_id} holds"
    write(
        root,
        f"tests/{stem}.feature",
        f"Feature: {title}\n\n  @{scenario_id}\n  Scenario: {title}\n    Then {step}\n",
    )
    if assertion is not None:
        write(
            root,
            f"tests/test_{stem}.py",
            f"from pytest_bdd import scenario, then\n{imports}\n\n"
            f'@scenario("{stem}.feature", {title!r})\ndef test_{stem}():\n    pass\n\n\n'
            f"@then({step!r})\ndef assert_{stem}():\n{indent(assertion, '    ')}\n",
        )
