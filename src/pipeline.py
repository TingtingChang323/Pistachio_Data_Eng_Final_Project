"""Run the whole pipeline with one command: source files -> raw -> clean -> serving -> checks.

Stages, in order (each dataset runs extract, ingestion, clean before the next dataset starts):
    setup      create the raw and clean tables (sql/raw_clean/<dataset>.sql); safe to rerun, off by default
    extract    register each source file and write its manifest
    ingestion  load source cells into the raw tables
    clean      validate and publish the clean tables
    serving    rebuild every serving table (src/serving/build.py)
    checks     run sql/quality_checks/acp_checks.sql and sql/quality_checks/serving_checks.sql; any failure fails the run

Every step reruns safely: loads skip rows already present and clean/serving tables are replaced.
The run stops at the first failing step and exits non-zero.

    python -m src.pipeline                                  # everything except setup
    python -m src.pipeline --stages serving checks          # rebuild gold only (works as `team`)
    python -m src.pipeline --datasets acp --acp-months 2026-10 --stages extract ingestion clean
    python -m src.pipeline --setup --upload-s3 --export-csv
    python -m src.pipeline --dry-run                        # print the steps without running them

Writing raw and clean tables needs the `postgres` user; `team` can run serving and checks.
"""

import argparse
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from src.acp.config import REPORT_URLS
from src.common.database import environment, query
from src.common.settings import REPO_ROOT

DATASETS = ("acp", "usda_psd", "fao_trade", "fao_prices")
SOURCE_STAGES = ("extract", "ingestion", "clean")
STAGES = ("setup", *SOURCE_STAGES, "serving", "checks")
DEFAULT_STAGES = STAGES[1:]


@dataclass
class Step:
    name: str
    command: list[str] = field(default_factory=list)
    run: Callable[[], None] | None = None  # in-process step, used instead of command

    def describe(self) -> str:
        return " ".join("python" if part == sys.executable else part for part in self.command)


def module(name: str, *args: str) -> list[str]:
    return [sys.executable, "-m", name, *args]


def psql_file(path: str) -> list[str]:
    return ["psql", "-X", "-w", "-q", "-v", "ON_ERROR_STOP=1", "-f", path]


def source_steps(dataset: str, stages: list[str], args) -> list[Step]:
    """Extract, ingestion, and clean for one dataset (every requested month for ACP)."""
    steps = []
    runs = [["--report-month", month] for month in args.acp_months] if dataset == "acp" else [[]]
    for run_args in runs:
        label = f"{dataset} {run_args[1]}" if run_args else dataset
        for stage in stages:
            extra = list(run_args)
            if stage == "extract" and args.upload_s3:
                extra.append("--upload-s3")
            if stage == "clean" and args.export_csv:
                extra.append("--export-csv")
            steps.append(Step(f"{label}: {stage}", module(f"src.{dataset}.{stage}", *extra)))
    return steps


def check_serving() -> None:
    """Run sql/quality_checks/serving_checks.sql and fail when any check reports failing rows."""
    output = query((REPO_ROOT / "sql" / "quality_checks" / "serving_checks.sql").read_text(encoding="utf-8"))
    rows = [line.split("|") for line in output.splitlines() if line.count("|") >= 3]
    failed = [row for row in rows if row[1] == "FAIL"]
    for name, status, count, examples in rows:
        print(f"  {status:4}  {name}" + (f"  ({count} failing, e.g. {examples})" if status == "FAIL" else ""))
    if failed:
        raise RuntimeError(f"{len(failed)} of {len(rows)} serving checks failed")
    print(f"  all {len(rows)} serving checks passed")


def check_acp() -> None:
    """Run sql/quality_checks/acp_checks.sql and fail when any cross-report check has mismatches."""
    output = query((REPO_ROOT / "sql" / "quality_checks" / "acp_checks.sql").read_text(encoding="utf-8"))
    lines = output.splitlines()
    summary = lines[lines.index("Summary") + 1: lines.index("Mismatches")]
    mismatched = 0
    for line in summary:
        name, compared, bad, skipped, months = line.split("|")
        mismatched += int(bad)
        print(f"  {'pass' if bad == '0' else 'FAIL'}  {name}: {compared} compared, {bad} mismatched, "
              f"{skipped} skipped ({months})")
    if mismatched:
        print("\n".join(lines[lines.index("Mismatches") + 1:]))
        raise RuntimeError(f"{mismatched} ACP cross-report mismatches")


def plan(args) -> list[Step]:
    steps = []
    if "setup" in args.stages:
        steps += [Step(f"{d}: setup", psql_file(f"sql/raw_clean/{d}.sql")) for d in args.datasets]
    source_stages = [stage for stage in SOURCE_STAGES if stage in args.stages]
    for dataset in args.datasets:
        steps += source_steps(dataset, source_stages, args)
    if "serving" in args.stages:
        steps.append(Step("serving: build", module("src.serving.build")))
    if "checks" in args.stages:
        steps.append(Step("checks: acp cross-report", run=check_acp))
        steps.append(Step("checks: serving", run=check_serving))
    return steps


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stages", nargs="+", choices=STAGES, default=list(DEFAULT_STAGES),
                        help="Stages to run, always in pipeline order (default: all but setup)")
    parser.add_argument("--setup", action="store_true", help="Also run the setup stage")
    parser.add_argument("--datasets", nargs="+", choices=DATASETS, default=list(DATASETS),
                        help="Datasets for setup, extract, ingestion, and clean (default: all)")
    parser.add_argument("--acp-months", nargs="+", default=list(REPORT_URLS), metavar="YYYY-MM",
                        help="ACP report months (default: every month in src/acp/config.py)")
    parser.add_argument("--upload-s3", action="store_true", help="Pass --upload-s3 to every extract")
    parser.add_argument("--export-csv", action="store_true", help="Pass --export-csv to every clean")
    parser.add_argument("--dry-run", action="store_true", help="Print the steps and stop")
    args = parser.parse_args()
    if args.setup:
        args.stages = ["setup", *args.stages]
    unknown = sorted(set(args.acp_months) - set(REPORT_URLS))
    if unknown:
        parser.error(f"No URL for ACP month {', '.join(unknown)}; add it to REPORT_URLS in src/acp/config.py")

    steps = plan(args)
    if args.dry_run:
        for number, step in enumerate(steps, 1):
            print(f"{number:3}. {step.name:32} {step.describe() if step.command else '(runs in-process)'}")
        return

    timings = []
    for number, step in enumerate(steps, 1):
        print(f"\n[{number}/{len(steps)}] {step.name}", flush=True)
        started = time.monotonic()
        try:
            if step.run:
                step.run()
            else:
                subprocess.run(step.command, cwd=REPO_ROOT, env=environment(), check=True)
        except (subprocess.CalledProcessError, RuntimeError) as error:
            sys.exit(f"\nPipeline stopped at step {number}/{len(steps)} ({step.name}): {error}")
        timings.append((step.name, time.monotonic() - started))

    print("\nPipeline finished.")
    for name, seconds in timings:
        print(f"  {seconds:7.1f}s  {name}")
    print(f"  {sum(s for _, s in timings):7.1f}s  total")


if __name__ == "__main__":
    main()
