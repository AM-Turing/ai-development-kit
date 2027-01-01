#!/usr/bin/env python3
"""Build an owner change or review page from a short JSON spec, and check it at 390 px.

  owner_page.py SPEC.json OUT_DIR            write OUT_DIR/index.html and OUT_DIR/shots/*
  owner_page.py --check OUT_DIR CHECK_DIR    render at 390 px, cut each picture into parts (<= 200 KB, <= 1400 px tall),
                                             write and print CHECK_DIR/LOOK.txt (needs Pillow: pip install pillow)
  owner_page.py --files OUT_DIR              print the JSON files list for the artifact tool

Spec (see examples/change-page.json): title, search, header[], ask, changes[{tag,text,section}],
sections[{id,heading,note,words[{label,before,removed,added,after}],
figures[{caption,alt,phone,desktop,outlines[{change,left,top,width,height}]}]}],
bands[{heading,alt,paragraphs[],items[],questions[{id,paragraphs[]}]}], footer.
Every string is escaped; only <strong>, <em> and <code> (no attributes) pass through.
Picture paths are relative to the spec file. Outlines are in percent of the picture.
A section's figures captioned "Before ..." and "After ..." must not hold the same bytes (phone against phone,
desktop against desktop); the spec is refused and names the change and both files.
A bad spec exits 2 with one line naming the field.
"""
from __future__ import annotations

import glob
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

CSS = """:root{color-scheme:light dark;--bg:light-dark(#ffffff,#070f26);--ink:light-dark(#0b1f4b,#e8ecf6);--band:#0b1f4b;--soft:light-dark(#5a6684,#9aa6c4);--line:light-dark(#d9deea,#22305a);--acc:#e0115f;
--ins:light-dark(#ffd9e7,#5a0f2e);--del:light-dark(#e6e8ee,#1c2747);--bd:light-dark(#c9d0e0,#2b3a68)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-x:clip}
.band{padding-block:clamp(28px,4vw,56px);padding-inline:max(5vw,16px)}
.wrapc{max-width:1240px;margin:0 auto}
header{background:var(--band);color:#fff}
h1,h2,h3{line-height:1.15;margin:0 0 .5em}
h1{font-size:clamp(30px,4.5vw,44px)}h2{font-size:26px}h3{font-size:19px}
header p{max-width:72ch;margin:.4em 0;color:#dfe6f7}header strong{color:#fff}header ins{background:#ffd9e7;color:#0b1f4b}header del{background:#e6e8ee;color:#5a6684}
.ask{display:inline-block;margin-top:14px;padding:10px 14px;background:#fff;color:var(--band);border-left:6px solid var(--acc);font-weight:600}
ol.chg{padding-left:1.8em;max-width:90ch}ol.chg li{margin:.8em 0}
.tag{display:inline-block;font-size:13px;font-weight:600;padding:0 8px;border-radius:4px;background:var(--del);color:var(--ink)}
a{color:var(--acc)}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.92em;overflow-wrap:anywhere}
.key{display:flex;flex-wrap:wrap;gap:8px 20px;font-size:14px;color:var(--soft);margin:.5em 0 1.2em}
.key .sw{display:inline-block;width:14px;height:14px;outline:3px solid #e00;vertical-align:-2px;margin-right:6px}
ins{background:var(--ins);color:inherit;text-decoration:underline 2px var(--acc);text-underline-offset:3px}
del{background:var(--del);color:var(--soft);text-decoration:line-through}
article{margin:0 0 40px}.note{color:var(--soft);margin:0 0 12px;max-width:90ch}
.narrow{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),390px));gap:16px;margin-bottom:16px}
figure{margin:0}figcaption{font-size:14px;font-weight:600;margin-bottom:6px}
.img{position:relative;border:1px solid var(--bd);line-height:0}.img img{width:100%;height:auto}
.box{position:absolute;outline:3px solid #e00;box-sizing:border-box}
.num{position:absolute;transform:translate(-50%,-120%);background:#e00;color:#fff;font:700 13px/1 system-ui,sans-serif;padding:3px 6px;border-radius:10px}
.desk{display:block;font-size:14px;margin-top:6px}
.words{border-left:4px solid var(--acc);padding:6px 12px;margin:.6em 0;max-width:90ch;overflow-wrap:anywhere;background:light-dark(#f4f6fa,#0b1633)}
.words b{display:block;font-size:14px;color:var(--soft);font-weight:600}
.alt{background:light-dark(#f4f6fa,#0b1633)}
.alt .words{background:var(--bg)}
ul.plain{max-width:90ch;padding-left:1.3em}ul.plain li{margin:.4em 0}
.q{border:1px solid var(--bd);padding:12px 16px;margin:0 0 16px;max-width:90ch}
.q p{margin:.3em 0}
footer{color:var(--soft);font-size:14px}footer p{max-width:90ch}
"""

ALLOWED = ("strong", "em", "code")


class SpecError(Exception):
    pass


def esc(text: str) -> str:
    out = html.escape(text, quote=True)
    for tag in ALLOWED:
        out = out.replace(f"&lt;{tag}&gt;", f"<{tag}>").replace(f"&lt;/{tag}&gt;", f"</{tag}>")
    return out


def bad(field: str, why: str) -> SpecError:
    return SpecError(f"{field}: {why}")


def text_of(obj: dict, key: str, path: str, required: bool = True) -> str:
    val = obj.get(key)
    if val is None or (isinstance(val, str) and not val.strip()):
        if required:
            raise bad(f"{path}{key}", "this text is missing or empty")
        return ""
    if not isinstance(val, str):
        raise bad(f"{path}{key}", "this must be text")
    return val


def list_of(obj: dict, key: str, path: str, required: bool = False) -> list:
    val = obj.get(key, [])
    if not isinstance(val, list) or (required and not val):
        raise bad(f"{path}{key}", "this must be a list" + (" with at least one entry" if required else ""))
    return val


def number(val: object, field: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not 0 <= val <= 100:
        raise bad(field, "must be a number from 0 to 100 (percent)")
    return float(val)


def pct(v: float) -> str:
    return f"{v:g}%"


def check_before_after(sections: list, base: Path) -> None:
    """A figure whose caption starts with Before and one that starts with After, in one section (one change),
    must not hold the same bytes, phone against phone and desktop against desktop. Each After is compared only
    with the Before of its own pair: a new Before after an After starts a new pair."""
    for si, sec in enumerate(sections):
        figs = list_of(sec, "figures", f"sections[{si}].")
        for kind in ("phone", "desktop"):
            seen: dict[str, tuple[str, str]] = {}  # "before" or "after" -> (picture name, field path)
            for fi, fig in enumerate(figs):
                word = fig["caption"].strip().lower().split(" ")[0].strip(":,.-")
                name = fig.get(kind)
                if word not in ("before", "after") or not name:
                    continue
                if word == "before" and "before" in seen and "after" in seen:
                    seen = {}  # a new Before after an After starts a new pair
                other = "after" if word == "before" else "before"
                if other in seen and (base / seen[other][0]).read_bytes() == (base / name).read_bytes():
                    first, second = (seen[other][0], name) if word == "after" else (name, seen[other][0])
                    raise bad(f"sections[{si}].figures[{fi}].{kind}",
                              f"the Before picture {first} and the After picture {second} of change \"{sec['heading']}\" "
                              f"have the same bytes, so the page shows no change. "
                              f"Fix: take the After picture again from the changed build, then build the page again")
                seen[word] = (name, f"sections[{si}].figures[{fi}].{kind}")


def validate(spec: dict, base: Path) -> None:
    for key in ("title", "search", "ask"):
        text_of(spec, key, "")
    for i, p in enumerate(list_of(spec, "header", "")):
        if not isinstance(p, str):
            raise bad(f"header[{i}]", "this must be text")
    sections = list_of(spec, "sections", "", required=True)
    ids = set()
    for si, sec in enumerate(sections):
        sp = f"sections[{si}]."
        sid = text_of(sec, "id", sp)
        if sid in ids:
            raise bad(f"{sp}id", f"duplicate section id {sid}")
        ids.add(sid)
        text_of(sec, "heading", sp)
        text_of(sec, "note", sp, required=False)
        for wi, w in enumerate(list_of(sec, "words", sp)):
            text_of(w, "label", f"{sp}words[{wi}].")
            for k in ("before", "removed", "added", "after"):
                text_of(w, k, f"{sp}words[{wi}].", required=False)
    changes = list_of(spec, "changes", "", required=True)
    for ci, ch in enumerate(changes):
        cp = f"changes[{ci}]."
        text_of(ch, "tag", cp)
        text_of(ch, "text", cp)
        target = ch.get("section")
        if not target:
            raise bad(f"{cp}section", "every change needs a section id to link to")
        if target not in ids:
            raise bad(f"{cp}section", f"no section has the id {target}")
    for si, sec in enumerate(sections):
        for fi, fig in enumerate(list_of(sec, "figures", f"sections[{si}].")):
            fp = f"sections[{si}].figures[{fi}]."
            text_of(fig, "caption", fp)
            for k in ("phone", "desktop"):
                name = text_of(fig, k, fp, required=(k == "phone"))
                if name and not (base / name).is_file():
                    raise bad(f"{fp}{k}", f"picture not found: {name}")
            for oi, o in enumerate(list_of(fig, "outlines", fp)):
                op = f"{fp}outlines[{oi}]."
                n = o.get("change")
                if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= len(changes):
                    raise bad(f"{op}change", f"must be a change number from 1 to {len(changes)}")
                vals = {k: number(o.get(k), f"{op}{k}") for k in ("left", "top", "width", "height")}
                if vals["left"] + vals["width"] > 100:
                    raise bad(f"{op}width", "left plus width goes past 100 percent")
                if vals["top"] + vals["height"] > 100:
                    raise bad(f"{op}height", "top plus height goes past 100 percent")
    check_before_after(sections, base)
    for bi, band in enumerate(list_of(spec, "bands", "")):
        bp = f"bands[{bi}]."
        text_of(band, "heading", bp)
        for k in ("paragraphs", "items"):
            for ti, t in enumerate(list_of(band, k, bp)):
                if not isinstance(t, str):
                    raise bad(f"{bp}{k}[{ti}]", "this must be text")
        for qi, q in enumerate(list_of(band, "questions", bp)):
            for ti, t in enumerate(list_of(q, "paragraphs", f"{bp}questions[{qi}].", required=True)):
                if not isinstance(t, str):
                    raise bad(f"{bp}questions[{qi}].paragraphs[{ti}]", "this must be text")
    text_of(spec, "footer", "", required=False)


def figure_html(fig: dict) -> str:
    cap = esc(fig["caption"])
    alt = html.escape(fig.get("alt") or fig["caption"], quote=True)
    boxes = ""
    for o in fig.get("outlines", []):
        boxes += (f'<span class="box" style="left:{pct(o["left"])};top:{pct(o["top"])};'
                  f'width:{pct(o["width"])};height:{pct(o["height"])}"></span>'
                  f'<span class="num" style="left:{pct(o["left"] + 3.5)};top:{pct(o["top"])}">{o["change"]}</span>')
    desk = ""
    if fig.get("desktop"):
        desk = f'<a class="desk" href="shots/{html.escape(Path(fig["desktop"]).name, quote=True)}">Desktop picture</a>'
    return (f'<figure><figcaption>{cap}</figcaption><div class="img"><img src="shots/'
            f'{html.escape(Path(fig["phone"]).name, quote=True)}" alt="{alt}">{boxes}</div>{desk}</figure>')


def words_html(w: dict) -> str:
    parts = []
    if w.get("before"):
        parts.append(esc(w["before"]))
    if w.get("removed"):
        parts.append(f"<del>{esc(w['removed'])}</del>")
    if w.get("added"):
        parts.append(f"<ins>{esc(w['added'])}</ins>")
    if w.get("after"):
        parts.append(esc(w["after"]))
    return f'<div class="words"><b>{esc(w["label"])}</b>{" ".join(parts)}</div>'


def section_html(sec: dict) -> str:
    out = [f'<article id="{html.escape(sec["id"], quote=True)}"><h3>{esc(sec["heading"])}</h3>']
    if sec.get("note"):
        out.append(f'<p class="note">{esc(sec["note"])}</p>')
    out += [words_html(w) for w in sec.get("words", [])]
    figs = sec.get("figures", [])
    if figs:
        out.append('<div class="narrow">' + "".join(figure_html(f) for f in figs) + "</div>")
    out.append("</article>")
    return "\n".join(out)


def band_html(band: dict) -> str:
    out = [f'<div class="band{" alt" if band.get("alt") else ""}"><div class="wrapc"><h2>{esc(band["heading"])}</h2>']
    out += [f"<p>{esc(p)}</p>" for p in band.get("paragraphs", [])]
    if band.get("items"):
        out.append('<ul class="plain">' + "".join(f"<li>{esc(i)}</li>" for i in band["items"]) + "</ul>")
    for q in band.get("questions", []):
        qid = f' id="{html.escape(q["id"], quote=True)}"' if q.get("id") else ""
        out.append(f'<div class="q"{qid}>' + "".join(f"<p>{esc(p)}</p>" for p in q["paragraphs"]) + "</div>")
    out.append("</div></div>")
    return "\n".join(out)


def render(spec: dict) -> str:
    title = esc(spec["title"])
    head = "\n".join(f"<p>{esc(p)}</p>" for p in spec.get("header", []))
    lis = "\n".join(
        f'<li><span class="tag">{esc(c["tag"])}</span> {esc(c["text"])} '
        f'<a href="#{html.escape(c["section"], quote=True)}">See it</a></li>'
        for c in spec["changes"]
    )
    secs = "\n\n".join(section_html(s) for s in spec["sections"])
    bands = "\n".join(band_html(b) for b in spec.get("bands", []))
    foot = f'<footer class="band"><div class="wrapc"><p>{esc(spec["footer"])}</p></div></footer>' if spec.get("footer") else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(spec["title"], quote=False)}</title>
<meta name="claude:search" content="{html.escape(spec["search"], quote=True)}">
<style>
{CSS}</style></head><body>

<header class="band"><div class="wrapc">
<h1>{title}</h1>
{head}
<div class="ask">{html.escape(spec["ask"].strip(), quote=True)}</div>
</div></header>

<div class="band"><div class="wrapc">
<h2>What changes</h2>
<ol class="chg">
{lis}
</ol>
</div></div>

<div class="band alt"><div class="wrapc">
<div class="key"><span><span class="sw"></span>marks the change; the number is the change number</span></div>
{secs}
</div></div>

{bands}
{foot}
</body></html>
"""


def pictures(spec: dict) -> list[str]:
    names = []
    for sec in spec["sections"]:
        for fig in sec.get("figures", []):
            names += [n for n in (fig["phone"], fig.get("desktop")) if n]
    return names


def build(spec_path: Path, out: Path) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    base = spec_path.resolve().parent
    validate(spec, base)
    seen: dict[str, Path] = {}
    for name in pictures(spec):
        src = (base / name).resolve()
        if seen.setdefault(Path(name).name, src) != src:
            raise bad("pictures", f"two different pictures are both named {Path(name).name}; rename one")
    (out / "shots").mkdir(parents=True, exist_ok=True)
    for short, src in seen.items():
        shutil.copyfile(src, out / "shots" / short)
    (out / "index.html").write_text(render(spec), encoding="utf-8")
    print(f"wrote {out / 'index.html'} and {len(seen)} pictures")


def files(out: Path) -> None:
    out = out.resolve()
    if not (out / "index.html").is_file():
        raise SpecError(f"{out}: no index.html here; build the page first")
    rows = [{"as": "index.html", "path": str(out / "index.html")}]
    for pic in sorted((out / "shots").glob("*")):
        rows.append({"as": f"shots/{pic.name}", "path": str(pic)})
    print(json.dumps(rows, indent=2))


def headless_shell() -> str:
    env = os.environ.get("HEADLESS_SHELL")
    if env:
        return env
    found = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-*/chrome-linux/headless_shell")))
    if not found:
        raise SpecError("no headless shell found; run `python3 -m playwright install chromium-headless-shell` or set HEADLESS_SHELL to its path")
    return found[-1]


def run_shell(shell: str, flags: list[str], page: Path) -> subprocess.CompletedProcess:
    cmd = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=4G", "timeout", "90", shell,
           "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
           *flags, page.resolve().as_uri()]
    return subprocess.run(cmd, capture_output=True, text=True)


MEASURE = "<script>addEventListener('load',()=>{document.title='H'+document.documentElement.scrollHeight})</script>"


def measure(shell: str, page: Path) -> int:
    res = run_shell(shell, ["--window-size=390,844", "--dump-dom"], page)
    found = re.search(r"<title>H(\d+)</title>", res.stdout)
    return int(found.group(1)) if found else 2200


def shoot(shell: str, page: Path, png: Path, height: int) -> None:
    res = run_shell(shell, [f"--window-size=390,{height}", f"--screenshot={png}"], page)
    if not png.is_file():
        raise SpecError(f"{png}: the render made no picture ({res.stderr.strip()[-200:]})")


MAX_PART_BYTES = 200 * 1024
MAX_PART_ROWS = 1400


def load_pil():
    try:
        from PIL import Image
    except ImportError:
        raise SpecError("the check cuts pictures with Pillow, which this python does not have; "
                        "run `python3 -m pip install pillow`, then run the check again") from None
    return Image


def encode(im) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def cut_rows(im, top: int, bottom: int) -> list[bytes]:
    """PNG bytes for rows top..bottom, split at whole rows until each part fits both limits."""
    data = encode(im.crop((0, top, im.width, bottom)))
    if bottom - top <= MAX_PART_ROWS and len(data) <= MAX_PART_BYTES:
        return [data]
    if bottom - top <= 1:
        raise SpecError(f"one row of the picture is over {MAX_PART_BYTES // 1024} KB and cannot be cut smaller")
    mid = top + min(MAX_PART_ROWS, (bottom - top + 1) // 2)
    return cut_rows(im, top, mid) + cut_rows(im, mid, bottom)


def cut_picture(png: Path, check_dir: Path, name: str) -> list[Path]:
    """Cut one full-size picture into NAME-1.png, NAME-2.png, ... in CHECK_DIR, then delete the full-size one."""
    Image = load_pil()
    with Image.open(png) as im:
        im.load()
        parts = cut_rows(im, 0, im.height)
    paths = []
    for n, data in enumerate(parts, 1):
        path = check_dir / f"{name}-{n}.png"
        path.write_bytes(data)
        paths.append(path)
    png.unlink()
    return paths


def write_look(check_dir: Path, paths: list[Path]) -> list[str]:
    lines = [str(p) for p in paths] + [f"{len(paths)} parts"]
    (check_dir / "LOOK.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def check(out: Path, check_dir: Path) -> None:
    load_pil()
    out = out.resolve()
    page = (out / "index.html").read_text(encoding="utf-8")
    shell = headless_shell()
    check_dir.mkdir(parents=True, exist_ok=True)
    base = f'<base href="{out.as_uri()}/">'
    ids = list(dict.fromkeys(re.findall(r'<article id="([^"]+)"', page)))
    parts: list[Path] = []
    jobs = [("top", None)] + [(f"section-{i}", i) for i in ids]
    for name, sid in jobs:
        extra = ""
        if sid:
            extra = (f"<style>header,footer,.band:not(:has(#{sid})){{display:none}}"
                     f"article:not(#{sid}){{display:none}}.band:has(#{sid}){{padding-block:12px}}</style>")
        copy = check_dir / f"{name}.html"
        copy.write_text(page.replace("<head>", "<head>" + base, 1).replace("</head>", extra + MEASURE + "</head>", 1), encoding="utf-8")
        png = check_dir / f"{name}.png"
        shoot(shell, copy, png, 844 if sid is None else max(300, measure(shell, copy)))
        parts += cut_picture(png, check_dir, name)
    for line in write_look(check_dir, parts):
        print(line)


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 3 and argv[0] == "--check":
            check(Path(argv[1]), Path(argv[2]))
        elif len(argv) == 2 and argv[0] == "--files":
            files(Path(argv[1]))
        elif len(argv) == 2 and not argv[0].startswith("--"):
            build(Path(argv[0]), Path(argv[1]))
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except SpecError as err:
        print(f"owner_page: {err}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as err:
        print(f"owner_page: {err}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
