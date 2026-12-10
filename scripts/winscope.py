#!/usr/bin/env python3
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'python'))
from winscope.__main__ import main
if __name__ == '__main__':
    main()
