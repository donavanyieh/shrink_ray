# ShrinkRay

ShrinkRay tackles code bloat by orchestrating multiple AI agents to refactor code in parallel within isolated sandboxes, then integration-tests their combined changes before merging to preserve functionality.

![ShrinkRay dashboard showing three parallel workers, test results, and the activity log](docs/monitor.png)

## Architecture

A Python coordinator runs on your machine. It serves the dashboard on `127.0.0.1`, schedules tasks, and decides which changes pass verification.

| Component | Responsibility |
| --- | --- |
| Local coordinator | Reads the selected Git commit, sets task and concurrency limits, validates edits, and writes patches and reports. |
| OpenRouter | Routes planning, test generation, and refactoring requests to one configured model. |
| Daytona | Runs each cloud task in a private, temporary sandbox. A separate integration sandbox runs the baseline and checks accepted changes together. |
| Dashboard | Shows task progress, code diffs, test results, sandbox cleanup, and downloads. |

The coordinator keeps API keys on the host. It sends source excerpts, selected files, test examples, and test feedback through OpenRouter to the model provider. Daytona receives the project snapshot, proposed edits, and tests. Cloud runs use credits. Only run projects you have permission to share with these services.


## How cloud verification works

1. **Plan** — ShrinkRay reads tracked files at the selected commit. The model ranks eligible files and can recommend how many workers to run.
2. **Establish a baseline** — The integration sandbox runs the existing tests. A failure stops the run before any task starts.
3. **Validate the tests** — For each task, the model writes at least two tests and introduces a deliberate bug. The tests must pass on the original code, and a new assertion must catch the bug. ShrinkRay freezes the validated tests before requesting a refactor.
4. **Verify the edit** — A proposal must reduce production lines and characters without increasing the estimated branch count. ShrinkRay runs the original and frozen tests in a fresh checkout.
5. **Integrate** — ShrinkRay checks each proposal against the changes and tests already accepted. Only changes that pass together enter the exported patch.

The coordinator blocks outbound networking in task and integration sandboxes. If your project requires additional dependencies, select a prepared Linux snapshot with `--daytona-image NAME`.

## Setup

Install Git and Python 3.11 or newer. From the project root in PowerShell, run the following commands.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-daytona.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

On macOS or Linux, create the environment with `python3 -m venv .venv`, activate it with `source .venv/bin/activate`, then install the same requirements. Copy [.env.example](.env.example) to `.env` if the file is missing.

Set these values in the project’s Git-ignored `.env` file.

| Setting | Value |
| --- | --- |
| `OPENROUTER_API_KEY` | Your [OpenRouter API key](https://openrouter.ai/settings/keys). |
| `SHRINKRAY_OPENROUTER_MODEL` | An [OpenRouter model ID](https://openrouter.ai/models) that supports JSON output. Defaults to `openai/gpt-4.1-mini`. |
| `DAYTONA_API_KEY` | Your [Daytona API key](https://app.daytona.io/dashboard/keys) for `https://app.daytona.io/api`. |

To check both connections, run `python -m shrinkray doctor --cloud`. This sends a small model request and creates, tests, and deletes a sandbox. It can use credits and sends no project files.

## Run the dashboard

Use the bundled Posy project to try the cloud workflow.

```sh
python -m shrinkray serve --example posy --cloud --open
```

To analyze your own repository, replace the example with its local path.

```sh
python -m shrinkray serve /path/to/repo --cloud --open
```

The [dashboard](http://127.0.0.1:8765/) starts with **1 task** selected. Choose a task limit and click **Run live**. The planner may select fewer tasks if it finds fewer suitable files.

| Dashboard selection | Maximum task sandboxes | Maximum total including integration |
| --- | ---: | ---: |
| 1 task | 1 | 2 |
| Up to 3 tasks | 3 | 4 |
| Up to 5 tasks | 5 | 6 |

A task can retry in the same sandbox. In automatic mode, up to three workers run at once, so a five-task run can finish in batches. Use `--workers` to set concurrency. The dashboard respects both `--limit` and `--max-sandboxes` when offering task sizes.

For a local run with built-in refactoring rules, omit `--cloud`. Local mode needs no API keys and executes project code on your machine. Use trusted repositories only. Press Ctrl+C to stop the server.

## Review the results

Select a task to inspect its diff, tests, bug check, and log. Review accepted edits for behavior the tests may not cover. The dashboard offers these files under `~/.shrinkray/runs/<run-id>/` by default.

| File | Contents |
| --- | --- |
| `changes.patch` | Accepted production edits and generated tests. |
| `production.patch` | Accepted production edits only. |
| `report.json` | Task outcomes, test evidence, and sandbox activity. |

## Command line

ShrinkRay supports Python with unittest or pytest, JavaScript and TypeScript with Node.js, and Go with `go test`. Use `--runner` to override automatic detection.

```sh
python -m shrinkray check /path/to/repo --daytona
python -m shrinkray run /path/to/repo --cloud --limit 5 --max-sandboxes 5
python -m shrinkray --help
```

The `check` command runs the existing suite without model requests. The `run` command exports results without starting the dashboard. It defaults to three task sandboxes in cloud mode. Use `--ref` to select a commit and `--changed-only` to restrict edits to files changed against its first parent.

## Development

```sh
python -m unittest discover -s tests -v
```

The suite uses simulated cloud services. Some tests require the Daytona SDK, pytest, Node.js, or Go.

## License

ShrinkRay uses the [MIT License](LICENSE). The bundled [DM Sans](examples/posy/static/dm-sans-license.txt) and [DM Serif Display](examples/posy/static/dm-serif-display-license.txt) fonts retain their own licenses.
