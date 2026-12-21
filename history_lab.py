"""Generate labeled Git test data on an isolated branch and plot monthly activity."""

import argparse
import calendar
import csv
import html
import random
import subprocess
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

BRANCH = "sample-timeline"
AUTHOR = "Timeline Demo <timeline@example.invalid>"
PRESETS = ("builds", "requests", "payments")


def git(repo, *args, data=None):
    result = subprocess.run(
        ["git", "-C", str(repo), *args], input=data, capture_output=True,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or "Git command failed")
    return result.stdout.decode("utf-8").strip()


def snapshots(start, end, preset):
    """Yield small, reproducible batches. Partial months never include future days."""
    if not 1971 <= start <= end.year:
        raise ValueError("Start year must be between 1971 and the end year")
    for year in range(start, end.year + 1):
        for month in range(1, 13):
            if (year, month) > (end.year, end.month):
                return
            last = calendar.monthrange(year, month)[1]
            if (year, month) == (end.year, end.month):
                last = end.day
            rng = random.Random(f"{preset}-{year}-{month}")
            days = [date(year, month, day) for day in range(1, last + 1)]
            weekdays = [day for day in days if day.weekday() < 5]
            # Model release cycles, including quiet months and shorter holiday periods.
            count = rng.choice((0, 1, 1, 2, 2, 3, 5, 7, 9))
            if month in (7, 12):
                count //= 2
            if (year, month) in ((start, 1), (end.year, end.month)):
                count = max(1, count)
            pool = weekdays or days
            yield from sorted(rng.sample(pool, min(count, len(pool))))


def sample_files(day, preset):
    """Return paths relative to the demo branch and their CSV contents."""
    rng = random.Random(f"{day}-{preset}")
    base = f"samples/{day.year}/{day}"
    if preset == "payments":
        expected = ["reference,amount"]
        received = ["reference,amount"]
        size = rng.randint(8, 30)
        missing, mismatch = rng.sample(range(1, size + 1), 2)
        for i in range(1, size + 1):
            cents = rng.randint(100, 250000)
            key = f"INV-{day:%Y%m%d}-{i:02}"
            expected.append(f"{key},{cents // 100}.{cents % 100:02}")
            if i != missing:
                paid = cents - rng.randint(1, 99) if i == mismatch else cents
                received.append(f"{key},{paid // 100}.{paid % 100:02}")
        received.append(f"EXTRA-{day},1.00")
        return {f"{base}/{name}.csv": "\n".join(rows) + "\n"
                for name, rows in (("expected", expected), ("received", received))}
    if preset == "requests":
        lines = ["timestamp,method,path,status,duration_ms"]
        for minute in range(rng.randint(15, 60)):
            path = rng.choice(["/orders", "/catalog", "/health", "/search"])
            status = rng.choice([200] * 10 + [404, 503])
            lines.append(f"{day}T09:{minute:02}:00Z,GET,{path},{status},{rng.randint(3, 900)}")
    elif preset == "builds":
        lines = ["date,pipeline,result,duration_s"]
        for name in ("lint", "unit", "integration", "package"):
            result = rng.choice(["pass"] * 8 + ["fail"])
            lines.append(f"{day},{name},{result},{rng.randint(8, 260)}")
    else:
        raise ValueError("Unknown preset")
    return {f"{base}.csv": "\n".join(lines) + "\n"}


def summary(files, preset):
    rows = list(csv.DictReader(next(iter(files.values())).splitlines()))
    if preset == "requests":
        errors = sum(int(row["status"]) >= 500 for row in rows)
        noun = "error" if errors == 1 else "errors"
        return f"Capture {len(rows)} requests with {errors} server {noun}"
    if preset == "payments":
        return f"Reconcile {len(rows)} invoices against a payment batch"
    failures = [row["pipeline"] for row in rows if row["result"] == "fail"]
    if failures:
        return "Record failed checks for " + ", ".join(failures)
    seconds = sum(int(row["duration_s"]) for row in rows)
    return f"Record a passing build with {seconds}s of pipeline time"


def block(text):
    raw = text.encode()
    return f"data {len(raw)}\n".encode() + raw + b"\n"


def generate(repo, start, end, preset):
    if not (Path(repo) / ".git").exists():
        raise ValueError("Select the root of an initialized, non-bare Git repository")
    if end > datetime.now(timezone.utc).date():
        raise ValueError("End date must be today or earlier (UTC)")
    if git(repo, "branch", "--show-current") == BRANCH or git(
        repo, "branch", "--list", BRANCH, "--format=%(refname)"
    ):
        raise ValueError(f"Branch {BRANCH} already exists or is checked out. Use a fresh repository.")
    stream = bytearray()
    count = 0
    for day in snapshots(start, end, preset):
        files = sample_files(day, preset)
        message = summary(files, preset)
        if count == 0:
            files["README.md"] = (
                "# Synthetic timeline\n\n"
                f"This branch holds generated {preset} fixtures for Git and data tests. "
                "All dates, identities and records are simulated. "
                "The project source and actual development history are on main.\n"
            )
        stream.extend(f"commit refs/heads/{BRANCH}\n".encode())
        # Archive batches after the morning data window. UTC keeps replay portable.
        rng = random.Random(f"archive-{preset}-{day}")
        epoch = calendar.timegm(day.timetuple()) + rng.randrange(10 * 3600, 19 * 3600)
        if day == end:
            epoch = calendar.timegm(day.timetuple())
        stream.extend(f"committer {AUTHOR} {epoch} +0000\n".encode())
        stream.extend(block(f"[sample] {message}\n"))
        for path, content in files.items():
            stream.extend(f"M 100644 inline {path}\n".encode())
            stream.extend(block(content))
        stream.extend(b"\n")
        count += 1
    stream.extend(b"done\n")
    git(repo, "fast-import", "--quiet", "--done", data=bytes(stream))
    return count


def activity(repo, ref):
    commit = git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
    dates = git(repo, "log", "--format=%as", commit).splitlines()
    return Counter((int(d[:4]), int(d[5:7])) for d in dates)


def chart(counts, title, simulated):
    """Render a standalone SVG, readable on GitHub and offline."""
    years = range(min(y for y, _ in counts), max(y for y, _ in counts) + 1)
    if len(years) > 150:
        raise ValueError("Date range exceeds 150 years")
    height = 188 + 36 * len(years)
    peak = max(counts.values())
    palette = ["#213143", "#184b50", "#167364", "#27aa81", "#72edb7"]
    label = "SYNTHETIC SAMPLE" if simulated else "GIT HISTORY"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 884 {height}" role="img">',
        f'<title>{label} | {html.escape(title)} | {sum(counts.values())} commits</title>',
        f'<rect width="884" height="{height}" rx="18" fill="#0d1827"/>',
        '<g font-family="Segoe UI, sans-serif" font-size="14" fill="#acbfd0">',
        f'<text x="36" y="38" fill="#72edb7" font-weight="700" letter-spacing="2">{label}</text>',
        f'<text x="36" y="78" font-weight="700" font-size="28" fill="white">{html.escape(title)}</text>',
        f'<text x="842" y="76" text-anchor="end">{sum(counts.values())} commits</text>',
    ]
    for month in range(1, 13):
        x = 115 + (month - 1) * 61
        name = calendar.month_abbr[month]
        parts.append(f'<text x="{x+26}" y="118" text-anchor="middle">{name}</text>')
        for i, year in enumerate(years):
            y = 132 + 36 * i
            n = counts[year, month]
            color = palette[(4 * n + peak - 1) // peak]
            if month == 1:
                parts.append(f'<text x="36" y="{y+19}">{year}</text>')
            parts.append(f'<rect x="{x}" y="{y}" width="53" height="28" rx="5" fill="{color}">'
                         f'<title>{name} {year} · {n} commits</title></rect>')
    parts.append(f'<text x="36" y="{height-22}">By author date · monthly totals</text>')
    parts.append(f'<text x="629" y="{height-22}">0</text>')
    for i, color in enumerate(palette):
        parts.append(f'<rect x="{650+32*i}" y="{height-36}" width="27" height="18" rx="4" fill="{color}"/>')
    parts.append(f'<text x="816" y="{height-22}">{peak}</text></g></svg>')
    return "\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("generate", help="Add the sample-timeline branch to a local repo")
    create.add_argument("repo", type=Path)
    create.add_argument("--start", type=int, default=2015, metavar="YEAR")
    create.add_argument("--end", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    create.add_argument("--preset", choices=PRESETS, default="builds")
    render = actions.add_parser("chart", help="Write a monthly activity SVG")
    render.add_argument("repo", type=Path)
    render.add_argument("--ref", default=BRANCH)
    render.add_argument("--output", type=Path, default=Path("timeline.svg"))
    try:
        args = parser.parse_args()
        if args.action == "generate":
            count = generate(args.repo, args.start, args.end, args.preset)
            print(f"Created {count} synthetic commits on {BRANCH}.")
        else:
            if args.output.suffix.lower() != ".svg":
                raise ValueError("Use an .svg output path")
            counts = activity(args.repo, args.ref)
            demo = BRANCH in args.ref
            title = "Monthly sample activity" if demo else "Monthly repository activity"
            args.output.write_text(chart(counts, title, demo), encoding="utf-8")
            print(f"Saved {args.output}")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
