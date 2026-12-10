#!/usr/bin/env python3
"""Windows-specific entry point for real-capture verification."""
import platform
from verify_capture import main
if __name__=='__main__':
    if platform.system()!='Windows':
        raise SystemExit('Windows validation must run on Windows; use verify_capture.py for this host.')
    main()
