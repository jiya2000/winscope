# Python resume positioning

**WinScope — System Performance Diagnostics Toolkit** | GitHub

Python, psutil, SQLite, JavaScript

Use after reviewing and understanding the corresponding implementation:

- Built a Python telemetry toolkit using psutil to collect CPU, memory, process and disk activity, with explicit handling of unavailable metrics and process lifecycle changes.
- Designed a bounded asynchronous pipeline with transactional SQLite recording, sample-loss accounting and graceful shutdown.
- Developed a local dashboard with process-level monitoring, session comparisons and statistical reports using mean, peak and p95 measurements.

A testing-focused alternative, after the suite passes:

- Validated telemetry calculations, PID reuse, storage rollback, queue backpressure and shutdown through automated unit and integration tests.

Add a Windows-specific claim only after running the application on Windows. The application is Windows-targeted but initial real collection was validated on macOS, with restricted process enumeration disclosed. Do not claim direct Win32/PDH implementation, ETW parsing, native C++ development, power savings or a measured Windows optimization.

Add a numerical optimization bullet only from a reproducible run, naming the measured workload and relevant latency tradeoff. Historical C++ experiment numbers do not apply to Python.

See [interview preparation](interview-guide.md) and explain the code in your own words before listing it as completed work.
