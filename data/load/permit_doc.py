"""허가정보 문서 XML(EE_DOC_DATA·UD_DOC_DATA·NB_DOC_DATA) → 검색·표시용 글.

원본 구조: DOC > SECTION(title) > ARTICLE(title) > PARAGRAPH(tagName=p|table|br)
PARAGRAPH 안은 CDATA로 감싼 HTML 조각이다 (<sup>, <sub>, 표, &nbsp; 등).

결과 글의 모양:
- 제목(SECTION·ARTICLE)과 문단은 한 줄씩
- ARTICLE 사이는 빈 줄 하나 → 나중에 문서 조각을 나눌 때 경계로 쓴다
- 표는 행마다 한 줄, 칸은 " | "로, 한 칸 안의 여러 문단은 " / "로 잇는다
- 그림(<img>)은 읽을 수 없어 뺀다
"""
import re
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

CELL_TAGS = {"td", "th"}
BLOCK_TAGS = {"p", "br", "div", "li", "caption"}
IN_CELL_SEP = " / "
CELL_BREAK = "\x1f"   # 칸 안 문단 경계 표시. 본문의 "1/2" 같은 글자와 섞이지 않게 제어 문자를 쓴다
SPACES = re.compile(r"[ \t\r\f\v\u00a0\u3000]+")   # nbsp(U+00A0)·전각 공백(U+3000) 포함
# 원본에 &lt;sup&gt;처럼 두 번 이스케이프되어 글자로 남은 HTML 태그. 이름이 확실한 태그만 지운다
# (본문의 "<QTc- 연장 의약품>" 같은 꺾쇠 글자는 남겨야 하므로 모든 <...>를 지우지 않는다)
ESCAPED_TAG = re.compile(r"</?(sup|sub|br|strong|b|i|u|em|span|font|p)\b[^<>]{0,100}>", re.IGNORECASE)


def _drop_escaped_tag(match: re.Match) -> str:
    # B<sub>12</sub> → B12 처럼 글자 안 태그는 붙이고, <br>·<p>는 띄운다
    return " " if match.group(1).lower() in ("br", "p") else ""


def _clean_line(text: str) -> str:
    return SPACES.sub(" ", ESCAPED_TAG.sub(_drop_escaped_tag, text)).strip()


class _HtmlToLines(HTMLParser):
    """PARAGRAPH 안의 HTML 조각을 줄 목록으로 바꾼다. &nbsp; 같은 문자 참조는 HTMLParser가 풀어 준다."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self._line: list[str] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def _flush_line(self) -> None:
        line = _clean_line("".join(self._line))
        if line:
            self.lines.append(line)
        self._line = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "tr":
            self._flush_line()
            self._row = []
        elif tag in CELL_TAGS:
            self._cell = []
        elif tag in BLOCK_TAGS:
            if self._cell is not None:
                self._cell.append(CELL_BREAK)
            else:
                self._flush_line()

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        # <br/>처럼 닫는 태그가 없는 태그
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag in CELL_TAGS and self._cell is not None:
            # 칸 앞뒤에 붙은 " / "와 빈 문단을 걷어 낸다
            parts = [_clean_line(p) for p in "".join(self._cell).split(CELL_BREAK)]
            cell = IN_CELL_SEP.join(p for p in parts if p)
            if self._row is not None:
                self._row.append(cell)
            else:
                self._line.append(cell)
            self._cell = None
        elif tag == "tr" and self._row is not None:
            cells = [c for c in self._row if c]
            if cells:
                self.lines.append(" | ".join(cells))
            self._row = None
        elif tag in BLOCK_TAGS and self._cell is None:
            self._flush_line()

    def handle_data(self, data: str) -> None:
        (self._cell if self._cell is not None else self._line).append(data)

    def close(self) -> None:
        super().close()
        self._flush_line()


def html_to_lines(fragment: str) -> list[str]:
    parser = _HtmlToLines()
    parser.feed(fragment)
    parser.close()
    return parser.lines


def doc_xml_to_text(xml: str | None) -> str | None:
    """문서 XML 하나를 글로 바꾼다. 비었거나 XML이 깨졌으면 None.

    XML이 깨진 경우는 부르는 쪽에서 건수를 센다 (ET.ParseError를 그대로 올림).
    """
    if not xml or not xml.strip():
        return None
    root = ET.fromstring(xml)

    blocks: list[list[str]] = []   # ARTICLE 하나 = 블록 하나
    for section in root.iter("SECTION"):
        section_title = _clean_line(section.get("title") or "")
        if section_title:
            blocks.append([section_title])
        for article in section.iter("ARTICLE"):
            lines: list[str] = []
            article_title = _clean_line(article.get("title") or "")
            if article_title:
                lines.append(article_title)
            for paragraph in article.iter("PARAGRAPH"):
                lines.extend(html_to_lines(paragraph.text or ""))
            if lines:
                blocks.append(lines)

    text = "\n\n".join("\n".join(lines) for lines in blocks)
    return text or None
