# valutorio-bench

The fixtures and the method behind the speed numbers we publish for
[Valutorio](https://valutorio.com), a free Markdown notes app for Mac and iPhone (Swift on a Rust
engine) that opens your Obsidian vault in place. Our claim is "a 300 MB Markdown file opens in
0.4 s". This repo lets you check it on your own Mac instead of trusting us.

## Run it

```sh
git clone https://github.com/crnc3vic/valutorio-bench && cd valutorio-bench
python3 bench.py                    # any OS: fixtures + floors, ~3 s plus disk time
python3 bench.py --app Valutorio    # macOS with Valutorio installed: the 0.4 s claim itself
```

Python 3.8 or newer, standard library only. Needs about 320 MB free disk in `out/`.
Get the app: [Mac App Store](https://apps.apple.com/app/apple-store/id6813081386?pt=128566770&ct=dirty-17&mt=12&platform=mac)
(free; the same app on [iPhone](https://apps.apple.com/app/apple-store/id6813081386?pt=128566770&ct=dirty-17&mt=8)).

## What it builds

`generate.py` writes into `out/`:

| File | What it is |
|---|---|
| `out/vault/` | 2,000 Markdown notes shaped like a real Obsidian vault: 365 daily notes, 60 people, 27 project folders with meeting notes, Areas/Resources/Archive/Inbox, templates, YAML frontmatter with tags and aliases, wikilinks (plain, aliased, to a heading, and some that resolve to nothing), `![[embeds]]` of 40 real PNGs, tasks, callouts, code blocks, tables, and an `.obsidian/` folder. 4,663,405 bytes. |
| `out/300mb-stress.md` | The 300 MB file the 0.4 s claim is about: a header line, then one 111-byte ASCII line repeated. 314,572,905 bytes, md5 `2e6327023a0ad52ebbf5388ab369cff6`. |

Both are deterministic: fixed seed, explicit `\n`, no timestamps. The script refuses to finish
if the vault's tree hash is not `115c30b330a369bacdef1132ea782f2fc26acad917da13acff43a2f532387086`
or the big file's md5 differs, so your files are byte for byte the ones we measured.
`python3 generate.py --out somewhere` gives you just the vault, for opening in any notes app.

## How to read the output

`python3 bench.py` prints one `BENCH` line, the median of 5 runs each:

- `vault_read_ms`: reading all 2,000 notes from a warm cache. The floor for any app that looks at every note.
- `vault_index_ms`: the same plus a naive Python regex pass for every `[[link]]` and `#tag`. A rough floor for building a link and tag index, not what Valutorio's Rust indexer does.
- `huge_read_ms`: reading the 300 MB file once, start to end. An app that reads the whole file before it shows a line cannot beat this.

`python3 bench.py --app Valutorio` (macOS) then opens the 300 MB file in the running app 5 times
and prints an `APP` line with `median_ms`, `worst_ms` and every run. Each run starts the clock,
calls `open -a Valutorio out/300mb-stress.md`, and stops it when a window whose title contains
`300mb-stress.md` exists (System Events). Between runs it closes the file with ⌘W and waits
2 s, so each run is a real open, not a switch to a tab that is still open. Your terminal needs
Accessibility permission (System Settings → Privacy & Security → Accessibility). `--cold` quits
the app before every run instead, which adds the app's launch time. `--app TextEdit` or any
other app works the same way, if you want a comparison on the same file.

The window title shows up once the window exists, not when every pixel is drawn, and the poll
itself adds a few milliseconds. Read the `APP` number as "about this fast", not as a lab figure.

## Our numbers

Valutorio, 300 MB file, measured on our M1 Max (macOS 15) on 2026-09-18 after the large-file
fix: **399.04 ms median, n=5, CV 0.5 %** on `300mb-stress.md` from this repo, and 418.73 ms on a
325,712,659-byte real-prose export with non-ASCII text. That is the 0.4 s. It was read from the
app's internal `file_open` mark in a Debug build (one cold process per run: quit, wait 4 s,
`open -a`, read the mark), which only our development builds have. The App Store build has no
mark, so `--app` uses the window title instead; expect your number a little higher than ours
for that reason, and higher on an older Mac.

Files over 50 MB open read-only through a memory map, which is why the 300 MB open does not
grow with file size the way a full read does. Smaller files open in the editable mode; on the
same Mac an ordinary note opens in 7.6 ms and an 8 MB note in 61 ms.

On the 2,000-note vault, the App Store release build 116 (M1 Max, macOS 15.8, 2026-10-20)
builds its search index cold in 892 ms and its graph snapshot in 13.9 ms.

Floors from `python3 bench.py`, so you can see where your machine sits:

| Machine | vault_read_ms | vault_index_ms | huge_read_ms |
|---|---:|---:|---:|
| Dell OptiPlex, Debian 12, Python 3.11 (2026-12-07) | 36.4 | 195.1 | 44.4 |
| GitHub `ubuntu-latest` runner, Python 3.12 ([run](https://github.com/crnc3vic/valutorio-bench/actions/runs/47823016641), 2026-12-07) | 22.2 | 148.1 | 19.8 |
| GitHub `macos-latest` runner (Apple silicon), Python 3.12 (same run) | 39.7 | 185.7 | 64.6 |

CI runs the same command on every push (Actions tab, `bench` workflow) on Ubuntu and macOS
runners and posts each `BENCH` line as an annotation on the run. It also runs the `--app` harness
against TextEdit on one note, so the timing method itself is tested on a stock Mac. In that run
TextEdit opened `Home.md` in 814, 160 and 149 ms (median 160 ms; the first run is slow).

## Send us your number

Open an issue with your `BENCH` and `APP` lines, your Mac model and macOS version. A slow
number is as welcome as a fast one; it is how we find the next thing to fix.

## License

MIT. The fixtures are generated data; use them to benchmark any notes app.
