# Build and run on Windows

## Prerequisites

- Windows 10/11 x64, with at most 64 logical processors for the initial system CPU collector.
- Visual Studio 2022 or Build Tools with **Desktop development with C++**, a Windows SDK, and CMake tools.
- Python 3.9+ and Git.
- SQLite3 through vcpkg, or a separately installed SQLite development package that CMake can find.

The ordinary collector does not need Administrator. Optional ETW profiles may require elevation.

## Build (Developer PowerShell)

Clone WinScope, then set up Microsoft's vcpkg if you do not already have it. Choose your own tools directory:

```powershell
git clone https://github.com/jiya2000/winscope.git
cd winscope
git clone https://github.com/microsoft/vcpkg.git C:\dev\vcpkg
& C:\dev\vcpkg\bootstrap-vcpkg.bat
$env:VCPKG_ROOT = 'C:\dev\vcpkg'
python scripts/build.py --test
```

The manifest installs SQLite for the selected target. With an existing vcpkg installation, skip cloning/bootstrap and point `VCPKG_ROOT` to it. CMake and MSVC must be on PATH; use the Visual Studio Developer PowerShell. The Windows CI workflow uses the hosted runner's vcpkg installation.

Equivalent CMake commands:

```powershell
cmake -S . -B build "-DCMAKE_TOOLCHAIN_FILE=$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake" -DVCPKG_TARGET_TRIPLET=x64-windows
cmake --build build --config Release --parallel
ctest --test-dir build -C Release --output-on-failure
```

## Launch

```powershell
python scripts/winscope.py serve
```

Open http://127.0.0.1:8765. Click **Start recording**. The page polls the local database, not the Win32 APIs; it can also inspect previous sessions without a running capture. Stop recording drains queued samples.

For another binary location:

```powershell
python scripts/winscope.py serve --collector .\build\Release\winscope.exe
```

No Python packages, npm packages, web services, or account keys are required. The dashboard server binds only to loopback; do not expose it through a reverse proxy.

## Headless capture

```powershell
.\build\Release\winscope.exe --duration 60 --session baseline
python scripts/winscope.py sessions
python scripts/winscope.py report baseline --output artifacts\baseline.json
python scripts/winscope.py export baseline --output artifacts\baseline.csv
python scripts/verify_windows.py data\winscope.db baseline
```

Default: 1-second sampling, system metrics and all enumerable processes. Use `--no-processes` to reduce collection work. Supported intervals: `--interval 1000`, `2000`, or `5000`. Duration is bounded to 24 hours. The database and collector logs are in `data/` and excluded from Git.

## Validate a device

Start a 60-second capture; in another terminal run one bounded workload at a time:

```powershell
python scripts/workload.py cpu --seconds 20 --workers 1
python scripts/workload.py memory --seconds 20 --memory-mib 128
python scripts/workload.py churn --seconds 20
```

Record idle periods before and after each workload. Validate trends, rather than demanding exact Task Manager agreement: definitions, sampling intervals, and normalization can differ. Test a 30-minute capture and inspect collection-time statistics, sample gaps, database growth, and WinScope's own process metrics. CI smoke tests cannot substitute for these device checks.

## Troubleshooting

- **No SQLite3:** configure with the vcpkg toolchain; avoid switching toolchains in the same CMake build directory.
- **No disk data:** PDH counters may be disabled/unavailable. The report retains their status codes; CPU and memory collection continue.
- **Missing process memory:** protected/exited processes may deny access. No elevation is requested automatically.
- **No system CPU above 64 logical processors:** this version deliberately leaves the metric unavailable because `GetSystemTimes` is processor-group scoped there.
- **Collector failure:** inspect `data/collector-<session>.log`. A dashboard-managed process crash marks its session failed when observed.
- **Port in use:** pass `serve --port 8766`.
- **Interrupted headless process:** graceful Ctrl+C finishes metadata. An ungraceful kill can leave status `recording`; raw committed samples remain queryable. No automatic global recovery runs because another collector could still own that session.
