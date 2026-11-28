import pytest

from cvbuilder import model as M
from cvbuilder.presets import PRESETS
from cvbuilder.render import (TEMPLATES, pdf_to_png, render_combined_pdf,
                              render_cover_letter_pdf, render_pdf)
from cvbuilder.tips import audit_cv


def test_roundtrip(tmp_path):
    cv = M.sample_cv()
    st = M.Store(tmp_path)
    st.save(cv)
    assert M.cv_to_dict(st.load(cv.id)) == M.cv_to_dict(cv)
    assert st.list()[0][0] == cv.id


def test_legacy_json_without_cover_letter():
    d = M.cv_to_dict(M.sample_cv())
    d.pop("cover_letter", None)
    cv = M.cv_from_dict(d)
    assert isinstance(cv.cover_letter, M.CoverLetter)
    pdf, n = render_pdf(cv)
    assert pdf.startswith(b"%PDF") and n >= 1


@pytest.mark.parametrize("tpl", [t for t, _ in TEMPLATES])
@pytest.mark.parametrize("preset", list(PRESETS))
def test_every_template_and_preset_renders(tpl, preset):
    cv = M.sample_cv()
    for k, v in PRESETS[preset].items():
        setattr(cv.style, k, v)
    cv.style.template = tpl
    pdf, n = render_pdf(cv)
    assert pdf.startswith(b"%PDF") and n >= 1


@pytest.mark.parametrize("tpl", ["single", "banner", "card_header", "sidebar", "timeline"])
def test_cover_letter_and_combined_pdf(tpl):
    cv = M.sample_cv()
    cv.style.template = tpl
    cl_pdf, cl_n = render_cover_letter_pdf(cv)
    assert cl_pdf.startswith(b"%PDF") and cl_n >= 1
    comb_pdf, comb_n = render_combined_pdf(cv)
    assert comb_pdf.startswith(b"%PDF") and comb_n >= 2


def test_croatian_text_and_empty_cv():
    cv = M.blank_cv()
    cv.profile.name = "Šime Đurić Čović"
    pdf, _ = render_pdf(cv)
    assert pdf.startswith(b"%PDF")
    assert pdf_to_png(pdf, 0.5)


def test_fit_one_page():
    cv = M.sample_cv()
    cv.sections[1].items *= 4
    cv.style.fit_pages = 1
    _, n = render_pdf(cv)
    assert n <= 2


def test_multipage_modes_and_section_page_break():
    cv = M.sample_cv()
    cv.style.template = "sidebar"
    cv.sections[2].page_break = True
    for mode in ("full_width", "keep_columns"):
        cv.style.multipage_mode = mode
        pdf, n = render_pdf(cv)
        assert pdf.startswith(b"%PDF") and n >= 2


def test_new_styles_and_edge_cases():
    cv = M.sample_cv()
    cv.style.skill_style = "stars"
    cv.style.contact_style = "pills"
    cv.style.page_border = "double"
    cv.style.header_divider = "dots"
    cv.style.heading_tracking = 1.5
    cv.style.corner_radius = 6.0
    # Malformed markdown & linked bold title & empty skill title
    cv.sections[0].text = "Testing **bold *and italic*** <unclosed & > text"
    cv.sections[1].items[0].url = "https://example.com"
    cv.sections[3].items.append(M.Item(title=""))
    cv.sections[3].items.append(M.Item(title="A" * 120, level=5))
    pdf, n = render_pdf(cv)
    assert pdf.startswith(b"%PDF") and n >= 1


def test_audit_cv():
    sample = M.sample_cv()
    score, checks = audit_cv(sample, page_count=1)
    assert 60 <= score <= 100
    assert checks

    blank = M.blank_cv()
    b_score, b_checks = audit_cv(blank, page_count=1)
    assert b_score < score
    assert any(c.status == "warn" for c in b_checks)
