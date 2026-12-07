#!/usr/bin/env python3
"""Generate the Valutorio benchmark fixtures.

    python3 generate.py [--out out] [--with-huge]

out/vault/          2,000 Markdown notes shaped like a real Obsidian vault: daily notes,
                    projects, people, frontmatter, tags, wikilinks (plain, aliased, to a
                    heading, unresolved), embeds, tasks, callouts, code blocks, tables,
                    attachments and an .obsidian/ folder.
out/300mb-stress.md the 300 MB file behind the "opens in 0.4 s" claim (--with-huge only).
                    Byte-identical to the fixture we measure the app against:
                    314,572,905 bytes, md5 2e6327023a0ad52ebbf5388ab369cff6.

Everything is deterministic (fixed seed, explicit '\\n', no timestamps), so the same command
gives the same bytes on macOS, Linux and Windows. The tree hash printed at the end is
checked in CI against EXPECTED_VAULT_SHA256.

Python 3.8+ standard library only.
"""

import argparse
import hashlib
import json
import os
import random
import shutil
import struct
import sys
import zlib
from datetime import date, timedelta

SEED = 2000
NOTES = 2000
EXPECTED_VAULT_SHA256 = "115c30b330a369bacdef1132ea782f2fc26acad917da13acff43a2f532387086"
HUGE_BYTES = 314_572_905
HUGE_MD5 = "2e6327023a0ad52ebbf5388ab369cff6"

WORDS = (
    "vault note link sync folder draft idea meeting project review plan budget sketch "
    "outline source quote reading paper chapter garden harvest kitchen recipe travel "
    "train river city market weekly monthly goal habit sleep focus inbox archive "
    "server backup script engine parser index search graph backlink tag template "
    "client invoice contract design prototype release bug fix feature roadmap "
    "lecture exam thesis method result figure table appendix reference summary"
).split()
TOPICS = (
    "Rust Swift Markdown Zettelkasten Gardening Cooking Running Photography Finance "
    "Taxes Housing Travel Reading Writing Teaching Research Music Cycling Climbing "
    "Homelab Networking Security Design Typography Philosophy History Languages"
).split()
FIRST = "Anna Ben Clara David Elena Felix Greta Hugo Ivana Jonas Katja Luka Mia Nina Oskar Petra".split()
LAST = "Berger Horvat Klein Novak Fischer Weber Babic Schulz Maric Wolf Kovac Brandt".split()
CALLOUTS = ["note", "tip", "warning", "question", "quote"]
LANGS = ["python", "rust", "swift", "bash", "json"]


def sentence(rng, lo=6, hi=18):
    words = [rng.choice(WORDS) for _ in range(rng.randint(lo, hi))]
    return " ".join(words).capitalize() + "."


def paragraph(rng):
    return " ".join(sentence(rng) for _ in range(rng.randint(2, 6)))


def png(rng, size=16):
    """A tiny valid PNG, one random color, so embeds point at real files."""
    r, g, b = rng.randrange(256), rng.randrange(256), rng.randrange(256)
    row = b"\x00" + bytes([r, g, b]) * size
    raw = row * size

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def plan_notes(rng):
    """Return a list of (relative path without .md, kind) for exactly NOTES notes."""
    notes = [("Templates/Daily", "template"), ("Templates/Meeting", "template"),
             ("Templates/Project", "template"), ("Home", "hub")]
    day = date(2025, 1, 1)
    for _ in range(365):
        notes.append((f"Daily/{day:%Y}/{day:%m}/{day:%Y-%m-%d}", "daily"))
        day += timedelta(days=1)
    people = set()
    while len(people) < 60:
        people.add(f"{rng.choice(FIRST)} {rng.choice(LAST)}")
    notes += [(f"People/{p}", "person") for p in sorted(people)]
    projects = [f"{t} {rng.choice(WORDS).capitalize()}" for t in TOPICS]
    for p in projects:
        notes.append((f"Projects/{p}/{p}", "project"))
    used = {n[0] for n in notes}
    areas = ["Areas", "Resources", "Archive", "Inbox"] + [f"Projects/{p}" for p in projects]
    while len(notes) < NOTES:
        folder = rng.choice(areas)
        if folder.startswith("Projects/"):
            kind = "meeting" if rng.random() < 0.4 else "note"
        else:
            kind = "note"
        title = " ".join(w.capitalize() for w in rng.sample(WORDS, rng.randint(2, 4)))
        if kind == "meeting":
            title = f"Meeting {title}"
        path = f"{folder}/{title}"
        if path in used:
            continue
        used.add(path)
        notes.append((path, kind))
    return notes, projects


def body(rng, path, kind, titles, people, images):
    title = path.rsplit("/", 1)[-1]
    out = []
    tags = sorted({rng.choice(TOPICS).lower() for _ in range(rng.randint(1, 3))})
    out.append("---")
    out.append(f"created: 2025-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}")
    out.append("tags: [" + ", ".join(tags) + "]")
    if rng.random() < 0.2:
        out.append(f"aliases: [{title.lower()}]")
    out.append("---")
    out.append("")
    out.append(f"# {title}")
    out.append("")
    if kind == "template":
        out += ["## Notes", "", "{{date}} {{time}}", "", "## Tasks", "", "- [ ] "]
        return "\n".join(out) + "\n"
    if kind == "hub":
        out.append("Start here. Projects:")
        out.append("")
        out += [f"- [[{t}]]" for t in titles if t.startswith("Projects/")][:40]
        return "\n".join(out) + "\n"
    sections = rng.randint(2, 6)
    for _ in range(sections):
        out.append(f"## {sentence(rng, 2, 4)[:-1]}")
        out.append("")
        text = paragraph(rng)
        # wikilinks: plain, aliased, to a heading, and some that resolve to nothing
        for _ in range(rng.randint(1, 4)):
            target = rng.choice(titles).rsplit("/", 1)[-1]
            r = rng.random()
            if r < 0.55:
                link = f"[[{target}]]"
            elif r < 0.8:
                link = f"[[{target}|{rng.choice(WORDS)}]]"
            elif r < 0.95:
                link = f"[[{target}#Notes]]"
            else:
                link = f"[[{rng.choice(WORDS).capitalize()} {rng.choice(WORDS)} unresolved]]"
            text += f" See {link}."
        if rng.random() < 0.3:
            text += f" With [[{rng.choice(people)}]]."
        if rng.random() < 0.4:
            text += f" #{rng.choice(TOPICS).lower()}"
        out.append(text)
        out.append("")
        r = rng.random()
        if r < 0.15:
            lang = rng.choice(LANGS)
            out += [f"```{lang}", f"// {sentence(rng)}", f"value = {rng.randint(0, 9999)}", "```", ""]
        elif r < 0.25:
            out += ["| item | amount | done |", "|---|---:|:---:|"]
            out += [f"| {rng.choice(WORDS)} | {rng.randint(1, 500)} | {rng.choice(['x', ' '])} |"
                    for _ in range(rng.randint(2, 6))]
            out.append("")
        elif r < 0.35:
            out += [f"> [!{rng.choice(CALLOUTS)}]", f"> {sentence(rng)}", ""]
        elif r < 0.42:
            out += [f"![[{rng.choice(images)}]]", ""]
        elif r < 0.6 or kind in ("daily", "meeting"):
            out += [f"- [{rng.choice(['x', ' '])}] {sentence(rng, 3, 8)}" for _ in range(rng.randint(2, 5))]
            out.append("")
    return "\n".join(out) + "\n"


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def tree_hash(root):
    """sha256 over every file's relative path and sha256, in sorted order."""
    h = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            with open(full, "rb") as f:
                h.update(rel.encode() + b"\0" + hashlib.sha256(f.read()).digest())
    return h.hexdigest()


def make_vault(out):
    rng = random.Random(SEED)
    vault = os.path.join(out, "vault")
    if os.path.exists(vault):
        shutil.rmtree(vault)
    notes, _ = plan_notes(rng)
    titles = [p for p, _ in notes]
    people = [p.rsplit("/", 1)[-1] for p, k in notes if k == "person"]
    images = [f"image-{i:03d}.png" for i in range(40)]
    for img in images:
        write(os.path.join(vault, "Attachments", img), png(rng))
    for path, kind in notes:
        write(os.path.join(vault, *path.split("/")) + ".md", body(rng, path, kind, titles, people, images))
    obsidian = {
        "app.json": {"attachmentFolderPath": "Attachments", "newLinkFormat": "shortest",
                     "useMarkdownLinks": False},
        "daily-notes.json": {"folder": "Daily/2025", "format": "YYYY-MM-DD",
                             "template": "Templates/Daily"},
        "core-plugins.json": ["file-explorer", "global-search", "graph", "backlink",
                              "daily-notes", "templates", "tag-pane"],
    }
    for name, data in obsidian.items():
        write(os.path.join(vault, ".obsidian", name), json.dumps(data, indent=2, sort_keys=True) + "\n")
    count = sum(1 for _, _, fs in os.walk(vault) for f in fs if f.endswith(".md"))
    assert count == NOTES, count
    return vault


def make_huge(out):
    """The canonical 300 MB stress file: one header, then one 111-byte ASCII line repeated."""
    path = os.path.join(out, "300mb-stress.md")
    line = ("0123456789 " * 10 + "\n").encode()
    with open(path, "wb") as f:
        f.write(b"# 300MB stress\n")
        written = 15
        block = line * 10000
        while written + len(block) < 300 * 1024 * 1024:
            f.write(block)
            written += len(block)
        while written < 300 * 1024 * 1024:
            f.write(line)
            written += len(line)
    md5 = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            md5.update(chunk)
    size = os.path.getsize(path)
    if size != HUGE_BYTES or md5.hexdigest() != HUGE_MD5:
        sys.exit(f"300mb-stress.md mismatch: {size} bytes, md5 {md5.hexdigest()}")
    return path, size, md5.hexdigest()


def main():
    ap = argparse.ArgumentParser(description="Generate the Valutorio benchmark fixtures.")
    ap.add_argument("--out", default="out")
    ap.add_argument("--with-huge", action="store_true", help="also write the 300 MB file")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    vault = make_vault(args.out)
    nbytes = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(vault) for f in fs)
    digest = tree_hash(vault)
    print(f"vault: {vault} notes={NOTES} bytes={nbytes} tree_sha256={digest}")
    if digest != EXPECTED_VAULT_SHA256:
        sys.exit(f"vault tree hash differs from EXPECTED_VAULT_SHA256 {EXPECTED_VAULT_SHA256}")
    if args.with_huge:
        path, size, md5 = make_huge(args.out)
        print(f"huge: {path} bytes={size} md5={md5}")


if __name__ == "__main__":
    main()
