"""CV data model: profile + ordered sections of generic items + a Style bag. Everything is plain
dataclasses that round-trip through JSON (one file per CV in the data dir)."""

from __future__ import annotations

import copy
import json
import os
import sys
import re
import uuid
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

# ---- section kinds --------------------------------------------------------------------------------
# kind decides how a section is edited and drawn:
#   text   - one free paragraph (summary)
#   entry  - title / organisation / place / dates / description / bullets (jobs, education, projects ...)
#   skill  - name + optional level 0-5 (skills, languages)
#   list   - one short line per item (interests, certificates, awards ...)
KINDS = {
    "summary": "text", "experience": "entry", "education": "entry", "projects": "entry",
    "volunteering": "entry", "publications": "entry", "skills": "skill", "languages": "skill",
    "certifications": "list", "awards": "list", "interests": "list", "references": "entry",
    "custom": "entry", "custom_text": "text", "custom_list": "list",
}
SECTION_TYPES = [  # (type, label shown when adding a section)
    ("summary", "Summary / Profile"), ("experience", "Work experience"), ("education", "Education"),
    ("skills", "Skills"), ("projects", "Projects"), ("languages", "Languages"),
    ("certifications", "Certifications"), ("awards", "Awards"), ("volunteering", "Volunteering"),
    ("publications", "Publications"), ("interests", "Interests"), ("references", "References"),
    ("custom", "Custom (entries)"), ("custom_text", "Custom (paragraph)"), ("custom_list", "Custom (list)"),
]

# Default section titles per CV language.
LANGUAGES = {
    "en": "English", "hr": "Hrvatski", "de": "Deutsch", "fr": "Français",
    "es": "Español", "it": "Italiano", "pt": "Português",
}
TITLES = {
    "en": {"summary": "Profile", "experience": "Experience", "education": "Education", "skills": "Skills",
           "projects": "Projects", "languages": "Languages", "certifications": "Certifications",
           "awards": "Awards", "volunteering": "Volunteering", "publications": "Publications",
           "interests": "Interests", "references": "References", "contact": "Contact", "custom": "Custom",
           "custom_text": "About", "custom_list": "More", "present": "Present"},
    "hr": {"summary": "Profil", "experience": "Radno iskustvo", "education": "Obrazovanje", "skills": "Vještine",
           "projects": "Projekti", "languages": "Jezici", "certifications": "Certifikati", "awards": "Nagrade",
           "volunteering": "Volontiranje", "publications": "Publikacije", "interests": "Interesi",
           "references": "Preporuke", "contact": "Kontakt", "custom": "Ostalo", "custom_text": "O meni",
           "custom_list": "Ostalo", "present": "danas"},
    "de": {"summary": "Profil", "experience": "Berufserfahrung", "education": "Ausbildung", "skills": "Kenntnisse",
           "projects": "Projekte", "languages": "Sprachen", "certifications": "Zertifikate",
           "awards": "Auszeichnungen", "volunteering": "Ehrenamt", "publications": "Veröffentlichungen",
           "interests": "Interessen", "references": "Referenzen", "contact": "Kontakt", "custom": "Sonstiges",
           "custom_text": "Über mich", "custom_list": "Sonstiges", "present": "heute"},
    "fr": {"summary": "Profil", "experience": "Expérience", "education": "Formation", "skills": "Compétences",
           "projects": "Projets", "languages": "Langues", "certifications": "Certifications",
           "awards": "Distinctions", "volunteering": "Bénévolat", "publications": "Publications",
           "interests": "Centres d'intérêt", "references": "Références", "contact": "Contact",
           "custom": "Divers", "custom_text": "À propos", "custom_list": "Divers", "present": "présent"},
    "es": {"summary": "Perfil", "experience": "Experiencia", "education": "Educación", "skills": "Habilidades",
           "projects": "Proyectos", "languages": "Idiomas", "certifications": "Certificaciones",
           "awards": "Premios", "volunteering": "Voluntariado", "publications": "Publicaciones",
           "interests": "Intereses", "references": "Referencias", "contact": "Contacto", "custom": "Otros",
           "custom_text": "Sobre mí", "custom_list": "Otros", "present": "actualidad"},
    "it": {"summary": "Profilo", "experience": "Esperienza", "education": "Istruzione", "skills": "Competenze",
           "projects": "Progetti", "languages": "Lingue", "certifications": "Certificazioni",
           "awards": "Premi", "volunteering": "Volontariato", "publications": "Pubblicazioni",
           "interests": "Interessi", "references": "Referenze", "contact": "Contatti", "custom": "Altro",
           "custom_text": "Chi sono", "custom_list": "Altro", "present": "presente"},
    "pt": {"summary": "Perfil", "experience": "Experiência", "education": "Educação", "skills": "Competências",
           "projects": "Projetos", "languages": "Idiomas", "certifications": "Certificações",
           "awards": "Prêmios", "volunteering": "Voluntariado", "publications": "Publicações",
           "interests": "Interesses", "references": "Referências", "contact": "Contato", "custom": "Outros",
           "custom_text": "Sobre mim", "custom_list": "Outros", "present": "atual"},
}


def uid() -> str:
    return uuid.uuid4().hex[:8]


@dataclass
class Item:
    id: str = field(default_factory=uid)
    title: str = ""        # job title / degree / skill name / list line
    subtitle: str = ""     # company / school
    location: str = ""
    start: str = ""
    end: str = ""          # empty + start set -> "Present" (when `current`)
    current: bool = False
    text: str = ""         # description paragraph
    bullets: list[str] = field(default_factory=list)
    url: str = ""
    level: int = 0         # 0-5 (skills / languages); 0 = not shown
    visible: bool = True


@dataclass
class Section:
    id: str = field(default_factory=uid)
    type: str = "custom"
    title: str = ""        # empty -> default title for the CV language
    visible: bool = True
    column: str = "main"   # "main" | "side" (side only matters in two-column templates)
    skill_style: str = ""  # "" = use the global skill style; tags|pills_outlined|bars|dots|stars|text|comma
    cols: int = 1          # 1-3 columns for list items / plain skill lists
    page_break: bool = False  # start this section on a new page (multi-page CVs)
    text: str = ""         # paragraph for kind "text"
    items: list[Item] = field(default_factory=list)

    @property
    def kind(self) -> str:
        return KINDS.get(self.type, "entry")


@dataclass
class Link:
    label: str = ""
    url: str = ""


@dataclass
class Profile:
    name: str = ""
    headline: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    links: list[Link] = field(default_factory=list)
    photo: str = ""        # path to an image file


@dataclass
class CoverLetter:
    enabled: bool = False
    recipient_name: str = ""
    recipient_title: str = ""
    company: str = ""
    company_address: str = ""
    date: str = ""         # empty -> auto today's date when rendering
    subject: str = ""
    salutation: str = "Dear Hiring Manager,"
    body: str = ""
    closing: str = "Sincerely,"
    signature: str = ""    # empty -> profile.name
    include_with_cv: bool = False  # prepend cover letter before CV in combined export


COVER_LETTER_TEMPLATES: dict[str, dict[str, str]] = {
    "standard": {
        "label": "Standard Professional",
        "subject": "Application for [Role Title]",
        "salutation": "Dear Hiring Manager,",
        "body": (
            "I am writing to express my strong interest in the **[Role Title]** position at **[Company]**. "
            "With over [X] years of experience in [your field], I have built a track record of delivering "
            "reliable, high-impact results.\n\n"
            "In my most recent role at [Current/Past Company], I [key achievement with a concrete metric, "
            "e.g. reduced latency by 60% / led a team of 5]. Beyond technical execution, I thrive in "
            "collaborative environments where clear communication and ownership matter.\n\n"
            "I admire [Company]'s focus on [specific product, mission, or recent milestone], and I would "
            "love the opportunity to bring my background in [top 2-3 skills] to your team.\n\n"
            "Thank you for your time and consideration. I look forward to the chance to discuss how I "
            "can contribute to [Company]."
        ),
        "closing": "Sincerely,",
    },
    "concise": {
        "label": "Short & Punchy (Tech / Startup)",
        "subject": "[Role Title] — [Your Name]",
        "salutation": "Hi [Hiring Manager / Team],",
        "body": (
            "I saw that **[Company]** is hiring a **[Role Title]** and immediately wanted to reach out — "
            "I have been following [product/project] and love how you approach [specific detail].\n\n"
            "A quick snapshot of what I bring:\n"
            "• **Impact:** [Biggest measurable win from your CV].\n"
            "• **Craft:** Hands-on experience with [Core Skill 1], [Core Skill 2], and [Core Skill 3].\n"
            "• **Ownership:** Comfortable taking ambiguous ideas from prototype to production.\n\n"
            "I would love to chat for 15 minutes about what your team is building next. Thanks for reading!"
        ),
        "closing": "Best regards,",
    },
    "career_change": {
        "label": "Career Transition",
        "subject": "Application for [Target Role]",
        "salutation": "Dear Hiring Team,",
        "body": (
            "I am excited to apply for the **[Target Role]** opening at **[Company]**. While my earlier "
            "career focused on [Previous Field], that background gave me strong foundations in "
            "[transferable skill 1] and [transferable skill 2] that directly translate to this role.\n\n"
            "Over the past [timeframe], I have invested deeply in [Target Field] — completing [project, "
            "certification, or portfolio work] and building hands-on experience with [key tools].\n\n"
            "I am drawn to [Company] because of [reason], and I bring both fresh perspective and proven "
            "professionalism. I would welcome the chance to talk through my work and how I can help your team."
        ),
        "closing": "Warm regards,",
    },
    "entry_level": {
        "label": "Graduate / Internship",
        "subject": "Application for [Junior Role / Internship]",
        "salutation": "Dear Hiring Manager,",
        "body": (
            "As a [recent graduate / final-year student] in **[Field of Study]** at [University], "
            "I am thrilled to apply for the **[Role Title]** position at **[Company]**.\n\n"
            "Through my coursework and personal projects — including **[Project Name]**, where I "
            "[what you built and the outcome] — I have developed practical skills in [Skill 1], "
            "[Skill 2], and [Skill 3]. I learn quickly, enjoy collaborating, and care deeply about "
            "doing clean, thoughtful work.\n\n"
            "Thank you for considering my application. I would be excited to contribute to [Company] "
            "and grow alongside your team."
        ),
        "closing": "Kind regards,",
    },
}


@dataclass
class Style:
    # layout
    template: str = "single"        # single | banner | banner_split | split | sidebar | sidebar_name | card_header | minimal_split | timeline | boxed
    page: str = "A4"                # A4 | Letter
    fit_pages: int = 0              # 0 = off (natural multi-page); 1/2/3 = shrink spacing + fonts until it fits
    multipage_mode: str = "full_width"  # full_width | keep_columns (page 2+ behaviour in two-column layouts)
    side_position: str = "left"     # left | right (two-column templates)
    margin: float = 16.0            # mm (outer margin)
    sidebar_width: float = 32.0     # % of the page width (two-column templates)
    column_gap: float = 7.0         # mm
    # colours
    accent: str = "#1F6F8B"
    text_color: str = "#222222"
    muted_color: str = "#666666"
    sidebar_bg: str = "#F1F4F6"
    header_bg: str = ""             # banner / card_header template; empty -> accent
    page_bg: str = "#FFFFFF"
    # typography
    font: str = "Arial"
    heading_font: str = ""          # empty -> same as body
    font_size: float = 9.5
    line_spacing: float = 1.28
    section_gap: float = 13.0       # pt before a section
    item_gap: float = 6.0           # pt between entries
    paragraph_gap: float = 2.0      # pt extra space between paragraphs / bullets
    name_size: float = 28.0
    name_align: str = "left"        # left | center | right
    name_caps: bool = False
    headline_size: float = 12.0
    headline_caps: bool = False
    name_color: str = "text"        # text | accent
    text_align: str = "left"        # left | justify (paragraphs)
    accent_bar: str = "none"        # none | top | bottom | left | right (thin stripe on the page edge)
    page_border: str = "none"       # none | thin | double | accent
    header_divider: str = "none"    # none | line | thick | double | dots
    corner_radius: float = 4.0      # pt (0-10) for tags, cards, boxes
    # section headings
    heading_style: str = "underline"  # underline | bar | plain | filled | boxed | dotted | sideline | overline
    heading_caps: bool = True
    heading_size: float = 10.5
    heading_tracking: float = 0.0   # pt extra letter spacing on section headings
    heading_color: str = ""         # empty -> accent
    # entries
    date_position: str = "right"    # right | inline | below | left
    date_style: str = "muted"       # muted | italic | accent | bold
    entry_divider: bool = False     # thin line between entries
    bullet: str = "•"               # • – › ▪ ▸ ✓ none
    title_bold: bool = True
    org_style: str = "italic"       # italic | bold | plain | accent
    show_location: bool = True
    # skills / languages
    skill_style: str = "tags"       # tags | pills_outlined | bars | dots | stars | text | comma
    # contact + photo
    contact_style: str = "icons"    # icons | text | pills
    show_photo: bool = True
    photo_shape: str = "circle"     # circle | rounded | square
    photo_size: float = 32.0        # mm
    photo_position: str = "auto"    # auto | left | right | top (header templates)
    photo_ring: bool = False        # coloured ring around the photo
    photo_zoom: float = 1.0         # 1 = whole square, higher = tighter crop
    photo_x: float = 0.5            # crop focus 0-1 (left -> right)
    photo_y: float = 0.35           # crop focus 0-1 (top -> bottom)
    # cover letter
    show_photo_in_cover: bool = False
    cover_font_size: float = 10.5
    # misc
    link_style: str = "accent"      # accent | underline | plain
    footer: str = "none"            # none | page | name | both
    language: str = "en"            # default section titles + "Present"
    dark_sidebar_text: str = "auto"  # auto | light | dark


@dataclass
class CV:
    id: str = field(default_factory=uid)
    name: str = "Untitled CV"       # the document's name in the app (not the person)
    profile: Profile = field(default_factory=Profile)
    sections: list[Section] = field(default_factory=list)
    style: Style = field(default_factory=Style)
    cover_letter: CoverLetter = field(default_factory=CoverLetter)

    def section_title(self, s: Section) -> str:
        t = TITLES.get(self.style.language, TITLES["en"])
        return s.title.strip() or t.get(s.type, s.type.title())

    def present_word(self) -> str:
        return TITLES.get(self.style.language, TITLES["en"])["present"]


# ---- (de)serialisation -----------------------------------------------------------------------------
def _build(cls, data: dict):
    """Build a dataclass from a dict, ignoring unknown keys (forward/backward compatible files)."""
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in (data or {}).items() if k in names})


def cv_to_dict(cv: CV) -> dict:
    return asdict(cv)


def cv_from_dict(d: dict) -> CV:
    cv = _build(CV, {k: v for k, v in d.items() if k not in ("profile", "sections", "style", "cover_letter")})
    p = dict(d.get("profile") or {})
    p["links"] = [_build(Link, x) for x in p.get("links") or []]
    cv.profile = _build(Profile, p)
    cv.style = _build(Style, d.get("style") or {})
    cv.cover_letter = _build(CoverLetter, d.get("cover_letter") or {})
    cv.sections = []
    for sd in d.get("sections") or []:
        sd = dict(sd)
        items = [_build(Item, i) for i in sd.pop("items", []) or []]
        sec = _build(Section, sd)
        sec.items = items
        cv.sections.append(sec)
    return cv


def clone_cv(cv: CV, name: str | None = None) -> CV:
    d = copy.deepcopy(cv_to_dict(cv))
    c = cv_from_dict(d)
    c.id = uid()
    c.name = name or f"{cv.name} (copy)"
    for s in c.sections:
        s.id = uid()
        for i in s.items:
            i.id = uid()
    return c


# ---- storage ----------------------------------------------------------------------------------------
def data_dir() -> Path:
    env = os.environ.get("SABLJA_DATA_DIR")
    if env:
        p = Path(env)
    elif getattr(sys, "frozen", False):  # installed build: keep CVs in the user profile, not the program folder
        p = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Sablja CV Builder"
    else:
        p = Path(__file__).resolve().parent.parent / "data"
    (p / "cvs").mkdir(parents=True, exist_ok=True)
    return p


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip() or "cv"


class Store:
    """One JSON file per CV: data/cvs/<id>.json, plus data/state.json for the last-open CV."""

    def __init__(self, root: Path | None = None):
        self.root = root or data_dir()
        (self.root / "cvs").mkdir(parents=True, exist_ok=True)

    def path(self, cv_id: str) -> Path:
        return self.root / "cvs" / f"{_safe(cv_id)}.json"

    def save(self, cv: CV) -> None:
        tmp = self.path(cv.id).with_suffix(".tmp")
        tmp.write_text(json.dumps(cv_to_dict(cv), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path(cv.id))

    def load(self, cv_id: str) -> CV:
        return cv_from_dict(json.loads(self.path(cv_id).read_text(encoding="utf-8")))

    def delete(self, cv_id: str) -> None:
        self.path(cv_id).unlink(missing_ok=True)

    def list(self) -> list[tuple[str, str, float]]:
        """(id, name, mtime) newest first."""
        out = []
        for f in (self.root / "cvs").glob("*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                out.append((d.get("id") or f.stem, d.get("name") or f.stem, f.stat().st_mtime))
            except Exception:
                continue
        return sorted(out, key=lambda t: -t[2])

    def get_state(self) -> dict:
        try:
            return json.loads((self.root / "state.json").read_text(encoding="utf-8"))
        except Exception:
            return {}

    def set_state(self, **kw) -> None:
        s = self.get_state()
        s.update(kw)
        (self.root / "state.json").write_text(json.dumps(s), encoding="utf-8")


def export_json(cv: CV, path: Path) -> None:
    Path(path).write_text(json.dumps(cv_to_dict(cv), indent=2, ensure_ascii=False), encoding="utf-8")


def import_json(path: Path) -> CV:
    cv = cv_from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
    cv.id = uid()
    return cv


# ---- sample content ---------------------------------------------------------------------------------
def sample_cv() -> CV:
    cv = CV(name="My CV")
    cv.profile = Profile(
        name="Alex Morgan", headline="Senior Software Engineer", email="alex.morgan@example.com",
        phone="+1 555 0100", location="Berlin, Germany",
        links=[Link("github.com/alexmorgan", "https://github.com/alexmorgan"),
               Link("linkedin.com/in/alexmorgan", "https://linkedin.com/in/alexmorgan")])
    cv.sections = [
        Section(type="summary", text="Engineer with 8+ years building reliable web platforms and developer "
                "tooling. I like turning vague problems into small, well-tested systems and mentoring "
                "teammates along the way."),
        Section(type="experience", items=[
            Item(title="Senior Software Engineer", subtitle="Northwind Labs", location="Berlin", start="2021",
                 current=True, bullets=["Led a team of 5 migrating a monolith to services, cutting deploy time by 70%.",
                                        "Designed the internal metrics platform used by 40+ engineers.",
                                        "Mentored 4 junior engineers; two were promoted within a year."]),
            Item(title="Software Engineer", subtitle="Contoso", location="Munich", start="2017", end="2021",
                 bullets=["Built customer-facing dashboards in React and TypeScript.",
                          "Reduced API p95 latency from 900 ms to 180 ms."]),
            Item(title="Junior Developer", subtitle="Fabrikam", location="Zagreb", start="2015", end="2017",
                 text="Maintained internal tools and automated reporting for the finance team."),
        ]),
        Section(type="education", column="main", items=[
            Item(title="MSc Computer Science", subtitle="University of Zagreb", start="2013", end="2015"),
            Item(title="BSc Computer Science", subtitle="University of Zagreb", start="2010", end="2013"),
        ]),
        Section(type="skills", column="side", items=[
            Item(title="Python", level=5), Item(title="TypeScript", level=4), Item(title="PostgreSQL", level=4),
            Item(title="Docker / Kubernetes", level=3), Item(title="System design", level=4)]),
        Section(type="languages", column="side", items=[
            Item(title="English", level=5), Item(title="German", level=4), Item(title="Croatian", level=5)]),
        Section(type="projects", items=[
            Item(title="Open-source CLI toolkit", subtitle="github.com/alexmorgan/toolkit", start="2022",
                 text="A small CLI for scaffolding services; 1.2k GitHub stars.")]),
        Section(type="interests", column="side", items=[Item(title="Cycling"), Item(title="Chess"),
                                                         Item(title="Photography")]),
    ]
    cv.cover_letter = CoverLetter(
        enabled=True,
        recipient_name="Hiring Team",
        company="Acme Engineering",
        company_address="Berlin, Germany",
        subject="Application for Senior Software Engineer",
        salutation="Dear Hiring Team,",
        body=(
            "I am excited to apply for the **Senior Software Engineer** role at **Acme Engineering**. "
            "With over 8 years of experience building reliable web platforms and developer tooling, "
            "I enjoy turning complex, ambiguous problems into clean, maintainable systems.\n\n"
            "At Northwind Labs, I led a team of 5 engineers migrating a legacy monolith to modular services, "
            "cutting deployment time by **70%**, and designed an internal metrics platform used daily by "
            "40+ engineers. Previously at Contoso, I reduced API p95 latency from 900 ms to 180 ms.\n\n"
            "I would welcome the opportunity to bring this mix of architectural ownership and hands-on "
            "mentorship to Acme Engineering. Thank you for your time and consideration."
        ),
        closing="Sincerely,",
    )
    return cv


def blank_cv(name: str = "New CV") -> CV:
    cv = CV(name=name)
    cv.sections = [Section(type="summary"), Section(type="experience"), Section(type="education"),
                   Section(type="skills", column="side"), Section(type="languages", column="side")]
    return cv
