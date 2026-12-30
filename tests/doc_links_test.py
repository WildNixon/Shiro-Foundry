#!/usr/bin/env python3
"""Every relative link of the documents leads somewhere: `python tests/doc_links_test.py`.

Reads README.md, CHANGELOG.md, docs/*.md and skills/**/*.md. A link to a file must name a file or folder that is there,
spelled as it is on disk (a wrong capital passes on Windows and macOS and fails on GitHub). A link to an anchor must
name a heading of that page, by the rule GitHub makes anchors with: the heading's text in lower case, every character
that is no letter, digit, `_`, `-` or space dropped, each space a `-`, and `-1`, `-2` on a second and third heading of
the same name. An `id` or `name` in the page's own HTML counts too. Links to other sites are not followed.

The rule and the reader have cases of their own first, so a check that finds nothing is not a check that looks at
nothing. Reads only the repository; writes nothing.
"""
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

REPO = Path(__file__).resolve().parent.parent
FAILS, OK = [], 0

FENCE = re.compile(r"^ {0,3}(?:> ?)*\s*(`{3,}|~{3,})")
CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
LINK = re.compile(r"\]\(\s*(?:<([^<>]*)>|([^\s()]*(?:\([^\s()]*\)[^\s()]*)*))(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
REFERENCE = re.compile(r"^ {0,3}\[[^\]]+\]:\s*<?([^\s>]+)>?")
HTML_LINK = re.compile(r"<(?:a|img)\b[^>]*?\b(?:href|src)=[\"']([^\"']+)[\"']", re.I)
HTML_ID = re.compile(r"<[a-z][^>]*?\b(?:id|name)=[\"']([^\"']+)[\"']", re.I)
ELSEWHERE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.I)


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {got}" if got is not None else ""))


def prose(text):
    """(line number, line) of each line outside a fenced block and an HTML comment."""
    fence, comment = "", False
    for n, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if fence:
            if m and m[1][0] == fence[0] and len(m[1]) >= len(fence) and not line.strip(" >").strip(fence[0]):
                fence = ""
            continue
        if comment:
            comment = "-->" not in line
            continue
        if m:
            fence = m[1]
            continue
        seen = masked(line)  # `<!--` in backticks is text, not a comment
        while "<!--" in seen and not comment:
            start = seen.index("<!--")
            end = seen.find("-->", start)
            comment = end < 0
            line, seen = (s[:start] + ("" if comment else s[end + 3:]) for s in (line, seen))
        yield n, line


def masked(line):
    """The line with its code spans blanked out, each character in its place."""
    return CODE.sub(lambda m: "x" * len(m[0]), line)


def anchor(heading):
    """The anchor GitHub gives a heading, before the number a repeated one gets."""
    parts, at = [], 0
    for m in CODE.finditer(heading):  # what stands in backticks is text as it is; the rest is Markdown
        parts += [plain(heading[at:m.start()]), m[2].strip()]
        at = m.end()
    text = "".join(parts + [plain(heading[at:])]).strip().lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def plain(text):
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"(?<!\w)(_+)(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", text)


def anchors(text):
    out, seen = set(), {}
    for _, line in prose(text):
        out.update(HTML_ID.findall(CODE.sub("", line)))
        m = HEADING.match(line)
        if m:
            base = name = anchor(m[1])
            while name in seen:
                seen[base] += 1
                name = f"{base}-{seen[base]}"
            seen[name] = 0
            out.add(name)
    return out


def links(text):
    """(line number, target) of each link: inline, by reference and in HTML. Code holds none."""
    for n, line in prose(text):
        line = masked(line)
        found = [a or b for a, b in LINK.findall(line)] + REFERENCE.findall(line) + HTML_LINK.findall(line)
        for target in found:
            yield n, target


def spelled(path, top):
    """True when `path` is there, under `top`, with each part spelled as on disk."""
    try:
        parts = path.relative_to(top).parts
    except ValueError:
        return False
    here = top
    for part in parts:
        if not here.is_dir() or part not in {p.name for p in here.iterdir()}:
            return False
        here = here / part
    return True


def dead(pages, top):
    """(links looked at, the dead ones as 'page:line: target: why')."""
    top, n, out, known = top.resolve(), 0, [], {}
    for page in pages:
        page = page.resolve()
        for line, target in links(page.read_text(encoding="utf-8")):
            if ELSEWHERE.match(target):
                continue
            n += 1
            path, _, name = target.partition("#")
            to = page
            if path:
                parts = list(page.parent.parts)
                for part in unquote(path.split("?")[0]).rstrip("/").split("/"):
                    if part == "..":
                        parts.pop()
                    elif part not in ("", "."):
                        parts.append(part)
                to = Path(*parts)
            where = f"{page.relative_to(top).as_posix()}:{line}: {target}"
            if not spelled(to, top):
                out.append(f"{where}: no such file")
            elif name and to.suffix == ".md":
                if to not in known:
                    known[to] = anchors(to.read_text(encoding="utf-8"))
                if unquote(name) not in known[to]:
                    out.append(f"{where}: no such heading")
    return n, out


def own_cases():
    for heading, want in (
            ("Doctor's PROBLEM lines", "doctors-problem-lines"),
            ("A graph edit, `gym_init.py` or `push new` refused during a freeze",
             "a-graph-edit-gym_initpy-or-push-new-refused-during-a-freeze"),
            ("`.foundry/gm.toml`", "foundrygmtoml"),
            ("`[titles.<name>]` and `*`", "titlesname-and-"),
            ("The **whole** _road_: [a link](x.md#y) & more", "the-whole-road-a-link--more"),
            ("0.4.0 (2026-12-30)", "040-2026-12-30"),
            ("Où est-ce ?", "où-est-ce-")):
        check(f"the anchor of {heading!r}", anchor(heading) == want, anchor(heading))
    got = anchors("# One\n## One\n### One ##\n```\n# not a heading\n```\n<a id=\"by-hand\"></a>\n#hashtag\n")
    check("repeated headings are numbered, code is no heading, an id in HTML counts",
          got == {"one", "one-1", "one-2", "by-hand"}, got)
    with tempfile.TemporaryDirectory(prefix="foundry-doc-links-") as tmp:
        top = Path(tmp)
        (top / "docs").mkdir()
        (top / "docs" / "b.md").write_text("# Here\n[up](../a.md#top) [`[x]`](#here)\n", encoding="utf-8")
        a = top / "a.md"
        a.write_text("# Top\n[1](docs/b.md#here) [2](docs/) [3](https://x.invalid/y#z) `[4](no.md)`\n"
                     "```\n[5](no.md)\n```\n[6](docs/b.md#gone) [7](docs/B.md) [8](no.md \"t\") [9](#gone)\n"
                     "[10](../out.md) `<!--` <!-- [x](no.md) -->\n<!-- a\n[y](no.md)\n-->\n[r]: no2.md\n<img src=\"no.png\">\n", encoding="utf-8")
        n, out = dead([a, top / "docs" / "b.md"], top)
        want = ["docs/b.md#gone: no such heading", "docs/B.md: no such file", "no.md: no such file",
                "#gone: no such heading", "../out.md: no such file", "no2.md: no such file", "no.png: no such file"]
        check("the dead links of a scratch page are named, each once, and the live ones are not",
              n == 11 and [x.split(": ", 1)[1] for x in out] == want, (n, out))


def main():
    own_cases()
    pages = [REPO / "README.md", REPO / "CHANGELOG.md", *sorted((REPO / "docs").glob("*.md")),
             *sorted((REPO / "skills").rglob("*.md"))]
    n, out = dead(pages, REPO)
    check(f"the documents were read ({len(pages)} pages, {n} relative links)", len(pages) > 20 and n > 100, (len(pages), n))
    for line in out:
        check(f"dead link: {line}", False)
    check("no relative link of the documents is dead", not out, f"{len(out)} dead")
    print(f"doc links test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
