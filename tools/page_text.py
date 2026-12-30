"""
tools/page_text.py
──────────────────
Readable text of an untrusted HTML page, in bounded time and memory.

A page is chosen by the model or a user and may be built to be expensive, and pure
CPU work cannot be interrupted by a timer. So no document tree is built: the page is
tokenised in small pieces, every step is linear, the time budget and the cancel flag
are checked between pieces, and parsing stops once enough text has been collected.

Markup that a human visitor would not see is left out. Only inline hiding is
detected: text hidden by a stylesheet, matching colours or scripts survives, so
page text must still be treated as untrusted.
"""

from __future__ import annotations

import codecs
import re
import time
from html.parser import HTMLParser

from config.runtime import check

PARSE_SECONDS = 5.0
_CHUNK = 16 * 1024

_DROP_TAGS = frozenset(["script", "style", "nav", "footer", "header", "aside",
                        "noscript", "template", "iframe", "svg"])
_VOID_TAGS = frozenset(["area", "base", "br", "col", "embed", "hr", "img", "input", "keygen",
                        "link", "meta", "param", "source", "track", "wbr"])
_UNITS = ("px", "pt", "rem", "em", "%")
# Characters that change how a style attribute is split, and those that end a CSS string.
_STYLE_MARK = re.compile(r"/\*|[\"';()\\]")
_STRING_END = {q: re.compile(r"[\\\n" + q + "]") for q in "\"'"}
# Only these are decoded as declared. Some other codecs Python knows (punycode) take
# quadratic time on a large page.
_CHARSETS = frozenset(codecs.lookup(name).name for name in (
    "utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "utf-32", "ascii",
    *(f"iso-8859-{n}" for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 16)),
    *(f"cp{n}" for n in (437, 850, 866, 874, 932, 949, 950, 1250, 1251, 1252, 1253,
                         1254, 1255, 1256, 1257, 1258)),
    "koi8-r", "koi8-u", "mac-roman", "mac-cyrillic", "tis-620",
    "gb2312", "gbk", "gb18030", "big5", "big5hkscs",
    "shift_jis", "euc_jp", "iso2022_jp", "euc_kr",
))


def _names(text: str) -> frozenset:
    return frozenset(text.split())


# HTML lets many end tags be left out. (start tags, elements they close, elements the
# search does not look past). Without this, a hidden <p> or <li> with no end tag would
# take its visible siblings with it.
_SCOPE = _names("html table td th caption template button object marquee svg math")
_HEADINGS = _names("h1 h2 h3 h4 h5 h6")
_IMPLIED_ENDS = (
    (_names("address article aside blockquote details dialog div dl dd dt fieldset figcaption "
            "figure footer form header hr li main menu nav ol p pre section summary table ul")
     | _HEADINGS, _names("p"), _SCOPE),
    (_names("li"), _names("li"), _names("ul ol menu table template")),
    (_names("dt dd"), _names("dt dd"), _names("dl table template")),
    (_names("tr"), _names("tr"), _names("table template")),
    (_names("td th"), _names("td th"), _names("tr table template")),
    # The whole section first, then a row that had no section around it.
    (_names("thead tbody tfoot"), _names("thead tbody tfoot"), _names("table template")),
    (_names("thead tbody tfoot"), _names("tr"), _names("table template")),
    (_names("option optgroup"), _names("option"), _names("select datalist optgroup template")),
    (_names("optgroup"), _names("optgroup"), _names("select template")),
)
# Zero-width, bidirectional-override and Unicode "tag" characters. ZWJ/ZWNJ are kept:
# several scripts and emoji need them.
_INVISIBLE = re.compile("[\u200b\u2060\ufeff\u202a-\u202e\u2066-\u2069\U000e0000-\U000e007f]")
_META_CHARSET = re.compile(rb"charset=[\"']?([A-Za-z0-9_\-]{1,40})", re.IGNORECASE)


def strip_invisible(text: str) -> str:
    return _INVISIBLE.sub("", text)


def decode(content: bytes, charset: str | None) -> str:
    """Header charset, byte order mark, <meta charset>, then UTF-8 or Windows-1252."""
    if content.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        charset = "utf-16"
    elif content.startswith(codecs.BOM_UTF8):
        charset = "utf-8-sig"
    elif not charset:
        meta = _META_CHARSET.search(content[:4096])
        charset = meta.group(1).decode("ascii") if meta else None
    if charset:
        try:
            if codecs.lookup(charset).name in _CHARSETS:
                return content.decode(charset, errors="replace")
        except (LookupError, ValueError):
            pass  # unknown or unusable codec name: guess instead
    try:
        # Incremental, so a character cut in half by the size cap is not an error.
        return codecs.getincrementaldecoder("utf-8")().decode(content, final=False)
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


def _declarations(style: str) -> list[str]:
    """Split a style attribute the way a browser does, in one pass.

    Comments are removed and quoted strings emptied; a ";" or "/*" inside a string or
    parentheses is just text.
    """
    declarations: list[str] = []
    parts: list[str] = []
    depth = position = 0
    while match := _STYLE_MARK.search(style, position):
        parts.append(style[position:match.start()])
        mark, position = match.group(), match.end()
        if mark == "/*" and not depth:
            end = style.find("*/", position)
            position = len(style) if end < 0 else end + 2
        elif mark in ("'", '"'):
            while end := _STRING_END[mark].search(style, position):
                position = end.end()
                if end.group() != "\\":
                    break
                position += 1  # the escaped character
            else:
                position = len(style)
        elif mark == ";" and not depth:
            declarations.append("".join(parts))
            parts.clear()
        elif mark == "\\":
            parts.append(style[match.start():position + 1])
            position += 1
        else:
            depth = max(0, depth + (mark == "(") - (mark == ")"))
            parts.append(mark)
    parts.append(style[position:])
    declarations.append("".join(parts))
    return declarations


def _is_zero(value: str) -> bool:
    for unit in _UNITS:
        if value.endswith(unit):
            value = value[:-len(unit)].rstrip()
            break
    return "0" in value and not value.strip("0.") and value.count(".") <= 1


def style_hides(style: str) -> bool:
    """True when an inline style hides its element from a human reader."""
    for declaration in _declarations(style):
        name, separator, value = declaration.partition(":")
        if not separator:
            continue
        name = name.strip().lower()
        value = value.partition("!")[0].strip().lower()
        if name == "display" and value.startswith("none"):
            return True
        if name == "visibility" and value.startswith(("hidden", "collapse")):
            return True
        if name in ("opacity", "font-size") and _is_zero(value):
            return True
        if name in ("left", "top", "text-indent") and value[:1] == "-" \
                and len(value) >= 5 and value[1:5].isdigit():
            return True
    return False


def _attributes(attrs) -> dict:
    """As a browser reads them: the first of two attributes with one name wins."""
    values: dict = {}
    for name, value in attrs:
        values.setdefault(name, value or "")
    return values


def _marked_hidden(values: dict) -> bool:
    return ("hidden" in values
            or values.get("aria-hidden", "").strip().lower() == "true"
            or style_hides(values.get("style", "")))


class _Extractor(HTMLParser):
    """Keeps only a stack of open tags, so memory and time stay linear in the input."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self.length = 0
        self._data: list[str] = []
        self._stack: list[tuple[str, bool]] = []
        # Stack positions of each open tag name, so no lookup has to walk the stack.
        self._open: dict[str, list[int]] = {}
        self._hidden = 0

    def flush(self) -> None:
        if self._data:
            line = strip_invisible("".join(self._data)).strip()
            self._data.clear()
            if line:
                self.lines.append(line)
                self.length += len(line) + 1

    def _innermost(self, names) -> int:
        """Stack position of the innermost open element with one of the names, or -1."""
        return max((self._open[n][-1] for n in names if self._open.get(n)), default=-1)

    def _close_from(self, position: int) -> None:
        while len(self._stack) > position:
            name, hidden = self._stack.pop()
            self._open[name].pop()
            self._hidden -= hidden

    def _close_implied(self, tag: str) -> None:
        if tag in _HEADINGS and self._stack and self._stack[-1][0] in _HEADINGS:
            self._close_from(len(self._stack) - 1)
        for starts, closes, boundaries in _IMPLIED_ENDS:
            if tag in starts:
                position = self._innermost(closes)
                if position > self._innermost(boundaries):
                    self._close_from(position)

    # Newer Python versions hold input back in _pending while a construct is unfinished.

    def finish(self) -> None:
        """Parse held-back input and deliver trailing text."""
        try:
            if getattr(self, "_pending", None):
                self.rawdata += "".join(self._pending)
                self._pending.clear()
                self._pending_len = 0
                self.goahead(0)
            # close() is slow on older Pythons when a large construct is unfinished.
            if len(self.rawdata) <= _CHUNK or "<" not in self.rawdata:
                self.close()
        except ValueError:
            pass

    def handle_starttag(self, tag, attrs):
        self.flush()
        self._close_implied(tag)
        if tag in _VOID_TAGS:
            return
        hidden = False
        if tag not in ("html", "body"):  # some sites hide these until a script runs
            hidden = tag in _DROP_TAGS or _marked_hidden(_attributes(attrs))
        self._open.setdefault(tag, []).append(len(self._stack))
        self._stack.append((tag, hidden))
        self._hidden += hidden

    def handle_startendtag(self, tag, attrs):
        self.flush()
        # Browsers ignore the slash in <div hidden/>: the element stays open. In SVG and
        # MathML it does close. Unmarked elements are left closed, as XHTML means them.
        foreign = tag in ("svg", "math") or self._innermost(("svg", "math")) >= 0
        if tag not in _VOID_TAGS and not foreign and _marked_hidden(_attributes(attrs)):
            self.handle_starttag(tag, attrs)
        else:
            self._close_implied(tag)

    def handle_endtag(self, tag):
        self.flush()
        position = self._innermost((tag,))
        if position >= 0:
            self._close_from(position)  # also closes anything left open inside it

    def handle_data(self, data):
        if not self._hidden:
            self._data.append(data)

    def handle_comment(self, data):
        self.flush()

    def unknown_decl(self, data):
        if data.startswith("CDATA["):  # feed descriptions live in these
            self.handle_data(data[6:])


def html_text(markup: str, enough: int, seconds: float = PARSE_SECONDS) -> str:
    """Visible text, one line per text node, until `enough` characters or `seconds`.

    Raises config.errors.RunError when the run is cancelled or out of time.
    """
    parser = _Extractor()
    deadline = time.monotonic() + seconds
    complete = True
    for start in range(0, len(markup), _CHUNK):
        check()
        try:
            parser.feed(markup[start:start + _CHUNK])
        except ValueError:  # e.g. a numeric character reference thousands of digits long
            complete = False
            break
        if parser.length >= enough or time.monotonic() > deadline:
            complete = False
            break
    if complete:
        parser.finish()
    parser.flush()
    return "\n".join(parser.lines)
