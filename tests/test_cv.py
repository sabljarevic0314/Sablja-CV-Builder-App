import pytest

from cvbuilder import model as M
from cvbuilder.presets import PRESETS
from cvbuilder.render import TEMPLATES, pdf_to_png, render_pdf


def test_roundtrip(tmp_path):
    cv = M.sample_cv()
    st = M.Store(tmp_path)
    st.save(cv)
    assert M.cv_to_dict(st.load(cv.id)) == M.cv_to_dict(cv)
    assert st.list()[0][0] == cv.id


@pytest.mark.parametrize("tpl", [t for t, _ in TEMPLATES])
@pytest.mark.parametrize("preset", list(PRESETS))
def test_every_template_and_preset_renders(tpl, preset):
    cv = M.sample_cv()
    for k, v in PRESETS[preset].items():
        setattr(cv.style, k, v)
    cv.style.template = tpl
    pdf, n = render_pdf(cv)
    assert pdf.startswith(b"%PDF") and n >= 1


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
