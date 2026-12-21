# Git History Lab

Generate reproducible Git histories for testing repository analytics, then plot monthly activity as a standalone SVG. Runs offline with Python 3.10+ and Git 2.30+. No packages, account or API keys required.

![Synthetic timeline from January 2015 to December 2026](timeline.svg)

**The chart shows generated test data.** The [sample-timeline branch](https://github.com/gulamhanafi02-lab/git-history-lab/tree/sample-timeline) contains synthetic build reports beginning in January 2015. The [main branch](https://github.com/gulamhanafi02-lab/git-history-lab/commits/main) records the development of the tool.

## Try it in a disposable repository

Run these commands from the project directory.

```sh
git init -b main demo
python history_lab.py generate demo --preset builds --start 2015 --end 2026-12-21
python history_lab.py chart demo --output demo.svg
git -C demo log sample-timeline --oneline -5
```

Open `demo.svg` in a browser. Each cell represents one month. Hover over it to see the exact count. The color scale runs from zero to the busiest month.

## Work with a real repository

```sh
python history_lab.py chart . --ref HEAD --output development.svg
```

The chart command reads the commits reachable from the selected revision, including merges, and groups them by author date. In a shallow clone it sees only locally available commits. It writes the SVG to the specified path, replacing an existing SVG there.

## Sample datasets

| Preset | Files per snapshot | What you can test |
| --- | --- | --- |
| `builds` | One CSV of CI runs | Pipeline results and build duration |
| `requests` | One CSV of HTTP requests | Error rates and tail latency |
| `payments` | Two CSVs of expected and received amounts | Missing payments, unexpected references and amount mismatches |

For example, inspect the first build snapshot from this clone without switching branches.

```sh
git show origin/sample-timeline:samples/2015/2015-01-16.csv
```

### How generation works

- Each month gets one to four dated batches. The preset and calendar month seed a local random generator. The default range starts in 2015 and ends on the current UTC date.
- Git fast-import writes an independent `sample-timeline` branch. The current branch, index and working files stay in place. Generation stops if that local branch already exists.
- Each sample commit starts with `[sample]` and uses `Timeline Demo <timeline@example.invalid>`. Nothing is pushed. The fixtures are intended for testing and do not represent a person's contribution history.

## Run the tests

```sh
python -m unittest discover -v
```

Tests create temporary Git repositories and verify branch isolation, repeatability, date boundaries, CSV output and SVG rendering.
