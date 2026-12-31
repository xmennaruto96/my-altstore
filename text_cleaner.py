"""Turns GitHub Markdown into plain text, because AltStore-style apps show text as it is.

release_notes()   what changed in one version, from the text of a GitHub release
app_description() what the app is, from the repository's About line and README
"""
from html import unescape
import re


MAX_NOTES = 3000
MAX_DESCRIPTION = 1500
MAX_FEATURES = 10
MAX_INPUT = 100_000

_COMMENT = re.compile(r"<!--.{0,5000}?-->", re.S)
_HTML_HEADING = re.compile(r"<h([1-6])\b[^>]*>(.{0,500}?)</h\1\s*>", re.S | re.I)
_HTML_BREAK = re.compile(
    r"<br\s*/?>|</?(?:p|div|center|table|tr|ul|ol|details|summary|picture|blockquote|section)\b[^>]*>", re.I
)
_HTML_ITEM = re.compile(r"<li\b[^>]*>", re.I)
_HTML_TAG = re.compile(
    r"</?(?:a|abbr|b|big|code|del|em|font|h[1-6]|i|img|ins|kbd|li|mark|pre|q|s|samp|small|source|span"
    r"|strike|strong|sub|sup|tbody|td|tfoot|th|thead|tt|u|var|video|audio|iframe|hr)\b[^>]*>",
    re.I,
)
_TARGET = r"\((?:[^()]|\([^()]*\))*\)"
_IMAGE = re.compile(r"!\[[^\]]*\](?:" + _TARGET + r"|\[[^\]]*\])")
_LINK = re.compile(r"\[([^\[\]]*)\](?:" + _TARGET + r"|\[[^\]]*\])")
_LINK_DEFINITION = re.compile(r"^\s{0,3}\[[^\]]+\]:\s+\S+.*$", re.M)
_AUTOLINK = re.compile(r"<(https?://[^>\s]+)>")

_FENCE = re.compile(r"^\s*(```|~~~)")
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_RULE = re.compile(r"^\s{0,3}([-*_=])(?:\s*\1){2,}\s*$")
_BULLET = re.compile(r"^(\s*)[-*+•]\s+(?:\[[ xX]\]\s+)?(.*)$")
_NUMBERED = re.compile(r"^(\s*)(\d+)[.)]\s+(.*)$")
_TABLE_LINE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")
_ALERT = re.compile(r"^\s*>\s*\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$", re.I)

# Parts of release notes which don't say what changed. The whole title has to match.
_NOT_A_CHANGE = re.compile(
    r"(?:how to |before you )?install(?:ation|ing)?(?: guide| instructions| steps| notes| and migration)?"
    r"|(?:system )?requirements|assets|files"
    r"|(?:how to )?downloads?(?: links?| (?:and|&) (?:integrity|checksums?|install(?:ation)?))?"
    r"|(?:sha-?256 )?(?:checksums?|hash(?:es)?)|sha-?256|integrity|verification"
    r"|(?:new )?contributors|credits|thanks(?: to.*)?|thank you|acknowledge?ments"
    r"|build info(?:rmation)?|sponsors?|donat(?:e|ions?)|support (?:me|us|the project|this project|development)|links|documentation",
    re.I,
)
# ... but these do, also when they are placed under one of the parts above
_CHANGES = re.compile(r"(?:what'?s |what is )?(?:changed|new)|changes|change ?log|release notes|highlights|(?:bug ?)?fix(?:es|ed)", re.I)
_NOISE_LINE = re.compile(
    r"^(?:•\s*)?(?:full change ?log\b.*|sha-?(?:1|256|512)\b.*|md5\b.*|built at\b.*|commit sha\b.*|https?://\S+|[0-9a-f]{32,})$", re.I
)
_CREDIT = re.compile(r"\s+by @[\w\[\]-]+(?: in (?:https?://\S+|#\d+))?\s*$")
_COMMIT = re.compile(r"^(\s*• )(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}:?\s+")
_FULL_HASH = re.compile(r"\b([0-9a-f]{7})[0-9a-f]{33}\b")
_ABOUT = re.compile(
    r"about(?: .*)?|overview|intro(?:duction)?|description|summary|what is (?!new|changed).*|what'?s (?!new|changed).*"
    r"|what (?:it|this) (?:is|does)",
    re.I,
)
_FEATURES = re.compile(r"(?:key |main |core |app |current )?(?:features|highlights)(?: list| overview)?", re.I)


def _inline(text: str) -> str:
    """Bold, italics, code and escapes within one line."""
    kept: list[str] = []

    def keep(match: re.Match) -> str:                        # `code` stays as written, without the backticks
        kept.append(match[2].strip())
        return f"\x00{len(kept) - 1}\x00"

    text = re.sub(r"(`+)(.+?)\1", keep, text)
    text = re.sub(r"\\([\\`*_{}\[\]()#+.!|>~-])", lambda m: (kept.append(m[1]), f"\x00{len(kept) - 1}\x00")[1], text)
    text = re.sub(r"(\*\*\*|\*\*|~~)(?=\S)(.+?)(?<=\S)\1", r"\2", text)
    text = re.sub(r"(?<!\w)(___|__)(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", text)
    text = re.sub(r"(?<![\w*])\*(?=[^\s*])([^*]+?)(?<=\S)\*(?![\w*])", r"\1", text)
    text = re.sub(r"(?<!\w)_(?=[^\s_])([^_]+?)(?<=\S)_(?!\w)", r"\1", text)
    text = re.sub(r"(?:^|(?<=\s)):[a-z][a-z0-9_+-]*:(?=\s|$)", "", text)  # :sparkles:
    text = unescape(text)
    text = re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m[1])], text)
    return re.sub(r"[ \t\u00a0]+", " ", _FULL_HASH.sub(r"\1", text)).strip()


def _without_html(text: str) -> str:
    text = _COMMENT.sub("", text[:MAX_INPUT].replace("\r\n", "\n").replace("\r", "\n"))
    text = _AUTOLINK.sub(r"\1", text)
    text = _HTML_HEADING.sub(lambda m: f"\n\n{'#' * int(m[1])} {' '.join(m[2].split())}\n\n", text)
    text = _HTML_ITEM.sub("\n- ", _HTML_BREAK.sub("\n", text))
    text = _HTML_TAG.sub("", text)
    text = _LINK_DEFINITION.sub("", _IMAGE.sub("", text))
    for _ in range(2):                                       # twice: a link around an image leaves an empty one
        text = _LINK.sub(r"\1", text)
    return text


def _title(text: str) -> str:
    """A heading without the emoji or number in front, to recognise it by."""
    return re.sub(r"^[\W\d_]+|[\s:!?.…]+$", "", _inline(text).replace("’", "'"))


def _split_alerts(text: str) -> tuple[str, str]:
    """Takes the `> [!IMPORTANT]` boxes out. Returns the text without them, and what was in them."""
    body: list[str] = []
    alerts: list[str] = []
    inside = False
    for line in text.split("\n"):
        if _ALERT.match(line):
            inside = True
            alerts.append("")
        elif inside and line.lstrip().startswith(">"):
            alerts.append(re.sub(r"^\s*>\s?", "", line))
        else:
            inside = False
            body.append(line)
    return "\n".join(body), "\n".join(alerts)


def _sections(text: str) -> list[tuple[int, str, list[str]]]:
    """(level, title, lines) for every heading. What comes before the first one has level 0."""
    sections: list[tuple[int, str, list[str]]] = [(0, "", [])]
    fenced = False
    for line in text.split("\n"):
        if _FENCE.match(line):
            fenced = not fenced
        heading = None if fenced else _HEADING.match(line)
        if heading:
            sections.append((len(heading[1]), heading[2], []))
        else:
            sections[-1][2].append(line)
    return sections


def _plain(lines: list[str], join: bool = False) -> list[str]:
    """Markdown lines -> plain ones. With join, a paragraph that is broken over several lines becomes one line."""
    out: list[str] = []
    fenced = False
    for index, raw in enumerate(lines):
        if _FENCE.match(raw):
            fenced = not fenced
            continue
        if fenced:
            out.append(raw.rstrip())
            continue
        line = re.sub(r"^\s*(?:>\s?)+", "", raw)
        if _RULE.match(line) or not line.strip():
            out.append("")
            continue
        if "|" in line:
            if _TABLE_LINE.match(line):
                continue
            if index + 1 < len(lines) and _TABLE_LINE.match(lines[index + 1]) and "|" in lines[index + 1]:
                continue                                     # the names of the columns
            if line.strip().startswith("|"):
                cells = [_inline(cell) for cell in line.strip().strip("|").split("|")]
                out.append("• " + " – ".join(cell for cell in cells if cell))
                continue
        bullet, numbered = _BULLET.match(line), _NUMBERED.match(line)
        if bullet or numbered:
            indent = "  " if len((bullet or numbered)[1].expandtabs(4)) >= 2 else ""
            mark, text = ("•", bullet[2]) if bullet else (f"{numbered[2]}.", numbered[3])
            text = _inline(text)
            out.append(f"{indent}{mark} {text}" if text else "")
            continue
        text = _inline(line)
        if join and text and out and out[-1]:
            out[-1] = f"{out[-1]} {text}"
        else:
            out.append(text)
    return out


def _tidy(lines: list[str]) -> str:
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line.rstrip() for line in lines)).strip()


def _shorten(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind("\n"), cut.rfind(". ") + 1)
    if end < limit // 2:
        end = cut.rfind(" ")
    return cut[: end if end > 0 else limit].rstrip() + "\n…"


def release_notes(body: str, limit: int = MAX_NOTES) -> str:
    """What changed. Install steps, checksums and contributors are left out; notices go to the end."""
    text, alerts = _split_alerts(_without_html(body))

    lines: list[str] = []
    skipped_level = 0
    for level, title, content in _sections(text):
        if skipped_level and level > skipped_level and not _CHANGES.fullmatch(_title(title)):
            continue
        skipped_level = 0
        if level and _NOT_A_CHANGE.fullmatch(_title(title)):
            skipped_level = level
            continue
        plain = [_COMMIT.sub(r"\1", _CREDIT.sub("", line)) for line in _plain(content)]
        plain = [line for line in plain if not _NOISE_LINE.match(line.strip())]
        while plain and not plain[0]:
            plain.pop(0)
        heading = _inline(title)
        heading = "" if _NOISE_LINE.match(heading) else heading
        lines += ["", *([heading] if heading else []), *plain]
    notes = _tidy(lines)
    notice = _tidy(_plain(alerts.split("\n")))
    if notice:
        notes = f"{notes}\n\nNotice\n{notice}" if notes else notice
    return _shorten(notes, limit)


def _paragraphs(content: list[str]) -> list[str]:
    """The sentences of a section: no lists, tables, badges or one-word lines."""
    content = [line for line in content if not line.lstrip().startswith(">")]
    blocks = _tidy(_plain(content, join=True)).split("\n\n")
    found = []
    for block in blocks:
        lines = [line for line in block.split("\n") if not re.match(r"\s*(?:•|\d+\.) ", line)]
        text = " ".join(lines).strip()
        if len(text) >= 40 and " " in text and not re.search(r" \| |(?: [•·] .*){2}", text) and not _NOISE_LINE.match(text):
            found.append(text)
    return found


def app_description(about: str, readme: str, limit: int = MAX_DESCRIPTION) -> str:
    """The About line, the README's introduction and its list of features."""
    text, _ = _split_alerts(_without_html(readme))
    sections = _sections(text)
    intro: list[str] = []
    for level, title, content in sections:
        if level and _ABOUT.fullmatch(_title(title)):
            intro = _paragraphs(content)[:3]
            if intro:
                break
    if not intro:                                            # no "About": the first text at the top
        for level, title, content in sections[:3]:
            if level > 1 and (_NOT_A_CHANGE.fullmatch(_title(title)) or _FEATURES.fullmatch(_title(title))):
                break
            intro = _paragraphs(content)[:3]
            if intro:
                break

    about = _inline(_without_html(about or ""))
    parts = [about] if about and not any(about.rstrip(".").lower() in part.lower() for part in intro) else []
    parts += intro

    for level, title, content in sections:
        if level and _FEATURES.fullmatch(_title(title)):
            items = [line for line in _tidy(_plain(content, join=True)).split("\n") if line.startswith("• ")]
            if items:
                parts.append("\n".join(["Features", *items[:MAX_FEATURES]]))
                break
    return _shorten("\n\n".join(parts), limit)
