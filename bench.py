#!/usr/bin/env python3
"""Reproduce the Valutorio speed claims yourself.

    python3 bench.py                    # any OS: build the fixtures, measure the floors
    python3 bench.py --app Valutorio    # macOS: also time the app opening the 300 MB file

The floors are what any app must pay before it can show anything: reading the 2,000 notes,
a naive regex index of their links and tags, and reading the 300 MB file once. They need no
app and run in CI. The --app run opens the 300 MB file in a running app and waits until a
window whose title contains the file name exists (System Events, Accessibility permission
needed). It reports the median and the worst of the runs.

Python 3.8+ standard library only.
"""

import argparse
import os
import platform
import re
import statistics
import subprocess
import sys
import tempfile
import time

import generate

LINK = re.compile(r"\[\[([^\]|#]+)")
TAG = re.compile(r"(?:^|\s)#([a-z][\w/-]*)")

JXA = r"""
function q(s) { return "'" + s.replace(/'/g, "'\\''") + "'"; }
function run(argv) {
  const appName = argv[0], filePath = argv[1], fileName = argv[2], timeoutMs = Number(argv[3]);
  const se = Application('System Events');
  const me = Application.currentApplication();
  me.includeStandardAdditions = true;
  const t0 = Date.now();
  me.doShellScript('open -a ' + q(appName) + ' ' + q(filePath));
  while (Date.now() - t0 < timeoutMs) {
    try {
      const names = se.processes.byName(appName).windows.name();
      if (names.some(n => n && n.indexOf(fileName) >= 0)) return String(Date.now() - t0);
    } catch (e) {}
    delay(0.005);
  }
  return 'timeout';
}
"""


def timed(fn, runs):
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        fn()
        out.append((time.perf_counter() - t) * 1000)
    return out


def notes(vault):
    return [os.path.join(d, f) for d, _, fs in os.walk(vault) for f in fs if f.endswith(".md")]


def read_all(paths):
    n = 0
    for p in paths:
        with open(p, "rb") as f:
            n += len(f.read())
    return n


def index_all(paths):
    links, tags = {}, {}
    for p in paths:
        with open(p, encoding="utf-8") as f:
            text = f.read()
        for m in LINK.finditer(text):
            links.setdefault(m.group(1).strip(), []).append(p)
        for m in TAG.finditer(text):
            tags.setdefault(m.group(1), []).append(p)
    return len(links), len(tags)


def read_huge(path):
    with open(path, "rb") as f:
        while f.read(1 << 24):
            pass


def fmt(ms):
    return f"{statistics.median(ms):.1f}"


def floors(out, runs):
    vault = os.path.join(out, "vault")
    huge = os.path.join(out, "300mb-stress.md")
    paths = notes(vault)
    read_all(paths)  # warm the page cache once, every app sees a warm cache after its first open
    r_read = timed(lambda: read_all(paths), runs)
    r_index = timed(lambda: index_all(paths), runs)
    nlinks, ntags = index_all(paths)
    r_huge = timed(lambda: read_huge(huge), runs)
    cpu = platform.processor() or platform.machine()
    print(f"BENCH os={platform.system()}-{platform.release()} cpu={cpu} python={platform.python_version()} "
          f"runs={runs} notes={len(paths)} link_targets={nlinks} tags={ntags} "
          f"vault_read_ms={fmt(r_read)} vault_index_ms={fmt(r_index)} "
          f"huge_bytes={os.path.getsize(huge)} huge_read_ms={fmt(r_huge)}")


def app_open(app, path, runs, cold, timeout_ms):
    if platform.system() != "Darwin":
        sys.exit("--app needs macOS")
    name = os.path.basename(path)
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(JXA)
        script = f.name

    def osa(*args):
        return subprocess.run(["osascript", *args], capture_output=True, text=True)

    def quit_app():
        osa("-e", f'tell application "{app}" to quit')
        time.sleep(4)

    if not cold:
        subprocess.run(["open", "-a", app], check=True)
        time.sleep(5)
    results = []
    for i in range(runs):
        if cold:
            quit_app()
        r = osa("-l", "JavaScript", script, app, os.path.abspath(path), name, str(timeout_ms))
        value = r.stdout.strip()
        if not value.isdigit():
            sys.exit(f"run {i + 1}: {value or r.stderr.strip()} (grant Accessibility to your terminal)")
        results.append(float(value))
        print(f"run {i + 1}: {value} ms")
        if not cold:
            # close the document again so the next run opens it for real, not a tab switch
            osa("-e", f'tell application "{app}" to activate', "-e",
                'tell application "System Events" to keystroke "w" using command down')
            time.sleep(2)
    os.unlink(script)
    mode = "cold" if cold else "running"
    print(f"APP app={app} mode={mode} file={name} runs={runs} "
          f"median_ms={fmt(results)} worst_ms={max(results):.1f} all_ms={','.join(f'{x:.0f}' for x in results)}")


def main():
    ap = argparse.ArgumentParser(description="Reproduce the Valutorio speed claims yourself.")
    ap.add_argument("--out", default="out")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--app", help="macOS app to time, for example Valutorio")
    ap.add_argument("--file", help="file the app opens (default: the 300 MB fixture)")
    ap.add_argument("--cold", action="store_true", help="quit the app before every run (adds launch time)")
    ap.add_argument("--timeout-ms", type=int, default=30000)
    args = ap.parse_args()
    sys.argv = [sys.argv[0], "--out", args.out, "--with-huge"]
    generate.main()
    floors(args.out, args.runs)
    if args.app:
        app_open(args.app, args.file or os.path.join(args.out, "300mb-stress.md"),
                 args.runs, args.cold, args.timeout_ms)


if __name__ == "__main__":
    main()
