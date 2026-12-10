# WinScope

Windows performance diagnostics and optimization toolkit. Native C++ telemetry, SQLite recording, a local dashboard, and reproducible performance experiments.

Under active development. Windows collectors require Windows; simulation on other platforms is explicitly labelled and is never presented as device telemetry.

## Planned deliverables

- Win32/PDH CPU, memory, process and disk collection with explicit missing-data status.
- Bounded asynchronous storage, session quality accounting, and graceful shutdown.
- Local dashboard, session reports and comparisons.
- Synchronous versus batched telemetry writer experiment with correctness verification.
- Windows build/test workflow and WPR/WPA investigation guide.

No performance improvement or Windows validation is claimed until measured on the target machine.
