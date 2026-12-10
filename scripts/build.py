#!/usr/bin/env python3
"""Build with CMake, or the system C++ compiler on Unix when CMake is absent."""
import argparse
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('--test', action='store_true')
p.add_argument('--sanitize', action='store_true')
a = p.parse_args()
build = ROOT / 'build'
build.mkdir(exist_ok=True)
if shutil.which('cmake') and not a.sanitize:
    configure = ['cmake', '-S', str(ROOT), '-B', str(build), '-DCMAKE_BUILD_TYPE=Release']
    if sys.platform == 'win32' and os.environ.get('VCPKG_ROOT', os.environ.get('VCPKG_INSTALLATION_ROOT')):
        vcpkg_root = os.environ.get('VCPKG_ROOT', os.environ.get('VCPKG_INSTALLATION_ROOT'))
        configure += ['-DCMAKE_TOOLCHAIN_FILE='+str(pathlib.Path(vcpkg_root)/'scripts/buildsystems/vcpkg.cmake'), '-DVCPKG_TARGET_TRIPLET=x64-windows']
    subprocess.run(configure, check=True)
    subprocess.run(['cmake', '--build', str(build), '--config', 'Release', '--parallel'], check=True)
    if a.test:
        subprocess.run(['ctest', '--test-dir', str(build), '-C', 'Release', '--output-on-failure'], check=True)
elif sys.platform != 'win32':
    compiler = shutil.which('clang++') or shutil.which('g++')
    if not compiler:
        raise SystemExit('Install a C++17 compiler and SQLite development headers.')
    flags = ['-std=c++17', '-Wall', '-Wextra', '-Wpedantic', '-Werror', '-pthread', '-Iinclude']
    flags += ['-O1', '-g', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'] if a.sanitize else ['-O2']
    for name, sources in {
        'winscope': ['src/main.cpp', 'src/storage.cpp', 'src/collector_synthetic.cpp'],
        'telemetry_bench': ['src/benchmark.cpp'],
        'core_tests': ['tests/core_tests.cpp', 'src/storage.cpp', 'src/collector_synthetic.cpp'],
    }.items():
        subprocess.run([compiler] + flags + sources + ['-lsqlite3', '-o', str(build/name)], cwd=ROOT, check=True)
    if a.test:
        subprocess.run([str(build/'core_tests')], cwd=ROOT, check=True)
else:
    raise SystemExit('Use CMake with Visual Studio and SQLite3. See docs/setup-windows.md.')
