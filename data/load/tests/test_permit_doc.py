from xml.etree import ElementTree as ET

import pytest

from permit_doc import doc_xml_to_text, html_to_lines


def make_doc(*articles: str, section_title: str = "") -> str:
    """원본과 같은 모양의 문서 XML을 만든다. articles는 ARTICLE 요소 문자열."""
    return (
        '<DOC title="사용상의주의사항" type="NB">'
        f'<SECTION title="{section_title}">{"".join(articles)}</SECTION></DOC>'
    )


def article(title: str, *paragraphs: tuple[str, str]) -> str:
    body = "".join(
        f'<PARAGRAPH tagName="{tag}" textIndent="" marginLeft=""><![CDATA[{html}]]></PARAGRAPH>'
        for tag, html in paragraphs
    )
    return f'<ARTICLE title="{title}">{body}</ARTICLE>'


def test_article_title_and_paragraphs() -> None:
    xml = make_doc(
        article("1. 경고", ("p", "매일 세잔 이상 정기적으로 술을 마시는 사람")),
        article("2. 다음 환자에는 투여하지 말 것", ("p", "1) 임부"), ("p", "2) 수유부")),
    )
    assert doc_xml_to_text(xml) == (
        "1. 경고\n매일 세잔 이상 정기적으로 술을 마시는 사람"
        "\n\n"
        "2. 다음 환자에는 투여하지 말 것\n1) 임부\n2) 수유부"
    )


def test_article_without_title() -> None:
    # 효능효과 문서는 ARTICLE 제목이 빈 경우가 많다
    xml = make_doc(article("", ("p", "두통, 치통, 생리통")))
    assert doc_xml_to_text(xml) == "두통, 치통, 생리통"


def test_section_title_kept() -> None:
    xml = make_doc(article("", ("p", "성인 1회 1정")), section_title="경구제")
    assert doc_xml_to_text(xml) == "경구제\n\n성인 1회 1정"


def test_entities_and_inline_tags() -> None:
    # &nbsp;는 공백으로, &lt;는 글자 <로, <sup>은 태그만 지우고 글자는 남긴다
    lines = html_to_lines("체표면적&nbsp;1.5 m<sup>2</sup> &lt; 30 mL/분")
    assert lines == ["체표면적 1.5 m2 < 30 mL/분"]


def test_table_rows_and_cells() -> None:
    table = (
        "<tbody><tr><td><p>크레아티닌 청소율(mL/분)</p></td><td><p>용량</p></td></tr>"
        "<tr><td><p>30 이상</p><p>15～30</p></td>"
        "<td><p>정상용량</p><p>정상용량의 1/2</p></td></tr></tbody>"
    )
    assert html_to_lines(table) == [
        "크레아티닌 청소율(mL/분) | 용량",
        "30 이상 / 15～30 | 정상용량 / 정상용량의 1/2",   # 본문의 "1/2"는 그대로
    ]


def test_image_dropped() -> None:
    assert html_to_lines('<p>구조식 <img src="a.png"/></p>') == ["구조식"]


def test_br_paragraph_is_empty() -> None:
    xml = make_doc(article("", ("p", "첫 줄"), ("br", ""), ("p", "둘째 줄")))
    assert doc_xml_to_text(xml) == "첫 줄\n둘째 줄"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_empty_doc(value: str | None) -> None:
    assert doc_xml_to_text(value) is None


def test_doc_with_only_empty_paragraphs() -> None:
    assert doc_xml_to_text(make_doc(article("", ("p", "&nbsp;")))) is None


def test_broken_xml_raises() -> None:
    with pytest.raises(ET.ParseError):
        doc_xml_to_text("<DOC><SECTION>")


def test_double_escaped_tags_removed() -> None:
    # 원본 CDATA에 &lt;sub&gt;처럼 두 번 이스케이프된 태그는 글자로 남지 않게 지운다
    assert html_to_lines("비타민 B&lt;sub&gt;12&lt;/sub&gt; 결핍&lt;br /&gt;빈혈") == ["비타민 B12 결핍 빈혈"]


def test_angle_bracket_text_kept() -> None:
    # 본문에 쓰인 꺾쇠 글자는 태그가 아니므로 남긴다
    assert html_to_lines("&lt;QTc- 연장 의약품&gt;") == ["<QTc- 연장 의약품>"]
    assert html_to_lines("&lt;b형 간염 환자&gt;") == ["<b형 간염 환자>"]
