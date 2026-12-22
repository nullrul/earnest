"""Start or resume the live cancellation exercise. Run it only with the owner's approval for that repository."""

import argparse
import shutil
import time
from pathlib import Path

from earnest.github_actions import GitHubActions
from earnest.remote import RemoteAttempt, resume_remote, supervise_remote


def main() -> int:
    """Dispatch one throwaway worker, or resume its recorded attempt."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "resume"))
    parser.add_argument(
        "--repo",
        required=True,
        help="the authorized throwaway repository, as owner/name",
    )
    parser.add_argument("--ref", default="main", help="its default branch")
    parser.add_argument(
        "--records",
        type=Path,
        required=True,
        help="an existing folder outside any repository",
    )
    parser.add_argument("--attempt", required=True, help="a new name for each start")
    parser.add_argument(
        "--seconds",
        type=float,
        default=180,
        help="time until the deadline, for start only",
    )
    parser.add_argument(
        "--cancel", action="store_true", help="cancel now, for resume only"
    )
    parser.add_argument("--gh", default=shutil.which("gh"), help="absolute path of gh")
    parser.add_argument(
        "--owner-approved",
        action="store_true",
        required=True,
        help="the owner approved this run",
    )
    args = parser.parse_args()
    controller = GitHubActions(
        args.repo, "throwaway-worker.yml", args.ref, args.gh or ""
    )
    if args.action == "start":
        attempt = RemoteAttempt("live", args.attempt, time.time() + args.seconds)
        done = supervise_remote(attempt, controller, args.records, poll=5)
    else:
        done = resume_remote(
            args.records / "live" / args.attempt, controller, cancel=args.cancel, poll=5
        )
    print(done.status, *done.reasons, done.receipt or "no receipt", sep="\n")
    return 0 if done.status == "Cancelled" else 1


if __name__ == "__main__":
    raise SystemExit(main())
