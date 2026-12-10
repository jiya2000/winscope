# Windows setup

## Install

Install Python 3.9+ and Git. No Visual Studio, C++ compiler, CMake, vcpkg or separate SQLite installation is required. Python includes SQLite support; psutil is the only third-party dependency.

In PowerShell:

```powershell
git clone https://github.com/jiya2000/winscope.git
cd winscope
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/winscope.py serve
```

Open **http://127.0.0.1:8765**, then start recording. Using the venv interpreter directly avoids needing to change PowerShell execution policy for activation. In an activated environment, `python` is sufficient for the commands below.

Run ordinary monitoring without Administrator. Protected-process errors are normal and visible. Optional WPR profiles may require an elevated terminal; the application does not request elevation.

## Capture and inspect

```powershell
python scripts/winscope.py record --duration 60 --session windows-baseline
python scripts/winscope.py sessions
python scripts/winscope.py report windows-baseline --output artifacts/windows-baseline.json
python scripts/winscope.py export windows-baseline --output artifacts/windows-baseline.csv
python scripts/verify_windows.py data/winscope.db windows-baseline
```

Use `--no-processes` to reduce enumeration work. Intervals are `--interval 1000`, `2000` or `5000`. Session IDs must be unique. The global `--db PATH` option goes before `record`, `report`, or `serve`.

## Repeatable workload checks

Start a 60-second recording, then run one bounded workload at a time in another terminal:

```powershell
python scripts/workload.py cpu --seconds 20 --workers 1
python scripts/workload.py memory --seconds 20 --memory-mib 128
python scripts/workload.py churn --seconds 20
```

Include idle periods before and afterward. Check CPU/memory trends, process exits and collection quality. Task Manager is a sanity reference; counter definitions and sample timing can differ. Verify a 30-minute capture and measure the collector's own CPU/memory. Run the writer experiment and WPR/WPA investigation separately; see the investigation guide.

## Development on macOS/Linux

The same Python commands collect real host telemetry using psutil and label the OS correctly. Use `record --simulate` or `serve --simulate` only for synthetic fixtures. A Mac result does not validate Windows behavior.

## Troubleshooting

- **Missing psutil:** use the same interpreter for `-m pip install -r requirements.txt` and the CLI.
- **Port in use:** `serve --port 8766`.
- **No process list:** inspect sample errors. Global enumeration may be restricted; a marked self-only fallback can still expose collector overhead.
- **Missing private bytes or I/O:** fields may not be supported on this platform/process; missing is not zero.
- **Missing disk data:** counters may be disabled or unavailable; collection continues with status.
- **System CPU above 64 logical processors:** deliberately unavailable for this version's Windows backend.
- **Collector failure:** inspect `data/collector-<session>.log` for dashboard-managed captures.
- **Interrupted session:** Stop/Ctrl+C drains normally. A forced kill may leave headless metadata `recording`; committed observations remain readable.
- **Old database:** schema v1 migrates additively to v2; old sessions keep the legacy implementation label.
