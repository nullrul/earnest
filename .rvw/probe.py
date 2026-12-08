"""Run StrykerJS on a copy of the ts-evidence fixture exactly as impact._stryker_run does; print each mutant's status."""

import json
import multiprocessing
import shutil
import sys
import time
from pathlib import Path

from earnest import impact

HERE = Path(__file__).resolve().parent
FIXTURE = HERE.parent / "packages" / "earnest" / "tests" / "fixtures" / "ts-evidence"
INSTALLED = "node" + "_modules"


def burn(stop: float) -> None:
    while time.time() < stop:
        pass


def main(burners: int, tag: str) -> None:
    work = HERE / f"probe-{tag}"
    if work.exists():
        shutil.rmtree(work)  # created by this script only
    copy = work / "tree"
    shutil.copytree(
        FIXTURE,
        copy,
        ignore=shutil.ignore_patterns(INSTALLED, "reports", ".stryker-tmp"),
    )
    (copy / INSTALLED).symlink_to(
        (FIXTURE / INSTALLED).resolve(), target_is_directory=True
    )
    config = work / "stryker.config.json"
    config.write_text(
        json.dumps({**impact._STRYKER_CONFIG, "mutate": ["src/cart.ts"]}),
        encoding="utf-8",
    )
    stop = time.time() + 400
    procs = [multiprocessing.Process(target=burn, args=(stop,)) for _ in range(burners)]
    for proc in procs:
        proc.start()
    started = time.time()
    try:
        code = impact._run(
            [*impact._stryker(FIXTURE)[1], "run", str(config)],
            copy,
            impact._environment(),
        )
    finally:
        for proc in procs:
            proc.terminate()
    print(f"burners={burners} exit={code} seconds={round(time.time() - started)}")
    report = json.loads(
        (copy / "reports" / "mutation" / "mutation.json").read_text(encoding="utf-8")
    )
    for path, entry in report["files"].items():
        for m in sorted(
            entry["mutants"],
            key=lambda m: (m["location"]["start"]["line"], m["mutatorName"]),
        ):
            print(
                path,
                m["location"]["start"]["line"],
                m["mutatorName"],
                m["status"],
                (m.get("statusReason") or "")[:160].replace("\n", " "),
                m.get("killedBy"),
                m.get("coveredBy"),
            )


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2])
