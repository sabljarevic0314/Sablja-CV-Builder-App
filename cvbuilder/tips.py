"""Live CV Audit (ATS & Impact Analyzer) + curated Tips & Tricks knowledge base."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .model import CV

ACTION_VERBS = {
    "achieved", "architected", "automated", "built", "championed", "collaborated", "consolidated",
    "created", "cut", "delivered", "designed", "developed", "directed", "drove", "engineered",
    "established", "expanded", "founded", "grew", "implemented", "improved", "increased",
    "initiated", "launched", "led", "managed", "mentored", "migrated", "modernized", "negotiated",
    "optimized", "orchestrated", "owned", "pioneered", "reduced", "redesigned", "refactored",
    "resolved", "scaled", "shipped", "simplified", "spearheaded", "streamlined", "transformed",
    "upgraded",
}

WEAK_PHRASES = (
    "responsible for", "duties included", "helped with", "worked on", "tasked with", "assisted with",
)

METRIC_RE = re.compile(r"(\d+\s*%|\$\s*\d+|€\s*\d+|£\s*\d+|\b\d+[kKmMbB]\+?\b|\b\d+\+\b|\b\d+\s*(?:ms|s|x|users|engineers|clients|customers|teams|projects|hours|days|months|years)\b)", re.I)


@dataclass
class AuditItem:
    status: str       # "pass" | "warn" | "tip"
    title: str
    detail: str
    fix_id: str = ""  # optional 1-click fix key handled by the UI
    fix_label: str = ""


def _contrast_ratio(hex_a: str, hex_b: str) -> float:
    def lum(h: str) -> float:
        h = (h or "#000000").lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        try:
            r, g, b = int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255
        except Exception:
            return 0.0
        def f(v):
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
    la, lb = sorted((lum(hex_a), lum(hex_b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def audit_cv(cv: CV, page_count: int = 1) -> tuple[int, list[AuditItem]]:
    """Analyze the user's CV and return (score 0..100, list of AuditItems)."""
    checks: list[AuditItem] = []
    score = 0
    max_score = 0

    def add(points: int, weight: int, item: AuditItem):
        nonlocal score, max_score
        score += points
        max_score += weight
        checks.append(item)

    p, s = cv.profile, cv.style

    # 1. Contact details
    missing = [lbl for lbl, val in (("name", p.name), ("email", p.email), ("phone", p.phone), ("location", p.location))
               if not (val or "").strip()]
    if not missing:
        add(15, 15, AuditItem("pass", "Contact info complete", "Name, email, phone, and location are all filled in."))
    else:
        add(max(0, 15 - 4 * len(missing)), 15, AuditItem(
            "warn", f"Missing contact info: {', '.join(missing)}",
            "Recruiters need clear contact details right at the top of your CV."))

    # 2. Online presence / links
    has_links = any((l.url or l.label).strip() for l in p.links)
    if has_links:
        add(10, 10, AuditItem("pass", "Portfolio / profile link added", "Clickable links in PDF make it effortless to inspect your work."))
    else:
        add(3, 10, AuditItem("tip", "Add a LinkedIn, GitHub, or portfolio link",
                             "Adding at least one relevant URL boosts credibility and recruiter response rate."))

    # 3. Headline
    if p.headline.strip():
        add(8, 8, AuditItem("pass", "Target role headline set", "A clear headline immediately frames who you are in 3 seconds."))
    else:
        add(0, 8, AuditItem("tip", "Add a short headline under your name",
                            "Example: 'Senior Software Engineer' or 'Product Designer · Design Systems'."))

    # 4. Summary length
    summaries = [sec for sec in cv.sections if sec.visible and sec.type == "summary" and sec.text.strip()]
    if summaries:
        words = len(summaries[0].text.split())
        if 25 <= words <= 85:
            add(12, 12, AuditItem("pass", f"Crisp profile summary ({words} words)", "Right in the sweet spot of 2–4 concise sentences."))
        elif words < 25:
            add(7, 12, AuditItem("tip", f"Summary is very short ({words} words)", "Aim for 30–75 words highlighting your niche, years of experience, and top win."))
        else:
            add(7, 12, AuditItem("warn", f"Summary is a bit long ({words} words)", "Trim to 3–4 punchy lines so busy hiring managers actually read it."))
    else:
        add(4, 12, AuditItem("tip", "Consider adding a short Profile summary", "2–3 sentences at the top help tailor your CV to a specific role."))

    # 5. Experience & quantified bullets
    exp_secs = [sec for sec in cv.sections if sec.visible and sec.type == "experience"]
    exp_items = [it for sec in exp_secs for it in sec.items if it.visible and (it.title or it.subtitle)]
    bullets = [b.strip() for it in exp_items for b in it.bullets if b.strip()]
    if not exp_items:
        add(0, 20, AuditItem("warn", "No visible work experience entries", "Add your roles, internships, or key projects to show your track record."))
    else:
        quant = sum(1 for b in bullets if METRIC_RE.search(b))
        weak = [b for b in bullets if any(w in b.lower() for w in WEAK_PHRASES)]
        strong_starts = sum(1 for b in bullets if b.split()[0].lower().rstrip(",.:;") in ACTION_VERBS)
        if bullets and quant >= max(2, len(bullets) // 3):
            add(20, 20, AuditItem("pass", f"Strong quantified impact ({quant}/{len(bullets)} bullets have numbers)",
                                  "Metrics (%, $, time saved, scale) stand out immediately to recruiters."))
        elif bullets:
            add(12, 20, AuditItem("tip", f"Add more numbers to your bullets ({quant}/{len(bullets)} quantified)",
                                  "Use the XYZ formula: 'Accomplished X as measured by Y, by doing Z.'"))
        else:
            add(8, 20, AuditItem("warn", "Use bullet points in Experience", "Short 1–2 line bullets are far easier to scan than dense paragraphs."))

        if weak:
            add(4, 10, AuditItem("warn", f"Replace passive phrases ({len(weak)} found)",
                                 "Swap 'Responsible for / Worked on' for strong action verbs like 'Led', 'Built', 'Reduced'."))
        elif bullets and strong_starts >= max(1, len(bullets) // 2):
            add(10, 10, AuditItem("pass", "Bullets start with strong action verbs", "Active phrasing signals ownership and results."))
        else:
            add(7, 10, AuditItem("tip", "Start bullets with strong action verbs", "Open each bullet with a verb like Built, Designed, Scaled, Automated, or Led."))

    # 6. Skills section
    skill_items = [it for sec in cv.sections if sec.visible and sec.type == "skills" for it in sec.items if it.visible and it.title.strip()]
    if 4 <= len(skill_items) <= 20:
        add(10, 10, AuditItem("pass", f"Focused skills list ({len(skill_items)} skills)", "Great for ATS keyword matching without clutter."))
    elif len(skill_items) > 20:
        add(6, 10, AuditItem("tip", f"Many skills listed ({len(skill_items)})", "Keep the top 10–15 most relevant skills for the target role."))
    else:
        add(3, 10, AuditItem("tip", "Add a Skills section with key tools & technologies", "ATS scanners look for concrete skill keywords from the job description."))

    # 7. Readability & contrast
    cr = _contrast_ratio(s.text_color, s.page_bg or "#FFFFFF")
    if cr >= 4.5 and 8.5 <= s.font_size <= 11.5:
        add(10, 10, AuditItem("pass", "High readability & print contrast", f"Font size {s.font_size:.1f} pt with {cr:.1f}:1 contrast."))
    elif cr < 4.5:
        add(3, 10, AuditItem("warn", f"Low text contrast ({cr:.1f}:1)",
                             "Text may look washed out on screen or when printed in black & white.",
                             fix_id="fix_contrast", fix_label="Fix contrast"))
    else:
        add(6, 10, AuditItem("tip", f"Font size is {s.font_size:.1f} pt",
                             "9.0–10.5 pt is the most comfortable range for both screen reading and print.",
                             fix_id="fix_font_size", fix_label="Set to 9.5 pt"))

    # 8. Page count & multipage guidance
    if page_count == 1:
        add(5, 5, AuditItem("pass", "Fits cleanly on 1 page", "Ideal for most roles and fast 6-second recruiter scans."))
    elif page_count == 2:
        add(5, 5, AuditItem("pass", "2-page multi-page CV",
                            "Great for 7+ years of experience or technical/academic roles. You can also squeeze to 1 page if desired.",
                            fix_id="fit_1", fix_label="Fit to 1 page"))
    else:
        add(3, 5, AuditItem("tip", f"CV spans {page_count} pages",
                            "Unless applying for academic/executive roles, consider tightening to 1–2 pages.",
                            fix_id="fit_2", fix_label="Fit to 2 pages"))

    # 9. Cover letter bonus tip (doesn't penalize score)
    if not (cv.cover_letter.body or "").strip():
        checks.append(AuditItem("tip", "Matching Cover Letter available",
                                "Open the Cover Letter tab to draft a matching letter or combine it with your CV.",
                                fix_id="open_cover", fix_label="Open Cover Letter"))

    pct = round(100 * score / max_score) if max_score else 100
    return pct, checks


TIPS_GUIDE: list[tuple[str, str, list[str]]] = [
    (
        "ATS-Friendly PDFs (Beat the Bots)",
        "How applicant tracking systems read your resume.",
        [
            "Sablja CV Builder exports real selectable vector text (ReportLab), NOT flat images — ATS parsers can read every word cleanly.",
            "Mirror 5–8 exact keywords from the job description in your Skills and Experience bullets.",
            "Use standard section titles (Experience, Education, Skills) — avoid overly cryptic headings.",
            "Keep your contact info in the main text (already handled automatically) and avoid spelling out URLs as giant raw strings.",
        ],
    ),
    (
        "Write High-Impact Bullets (XYZ Formula)",
        "Turn job duties into proof of results.",
        [
            "Formula: Accomplished [X] as measured by [Y], by doing [Z].",
            "Weak: 'Responsible for backend API performance.'",
            "Strong: 'Cut API p95 latency by 80% (900 ms → 180 ms) by introducing Redis caching and query indexing.'",
            "Aim for 3–5 bullets on your most recent role, and 2–3 on older roles. Bold key numbers with **bold** for instant scannability.",
        ],
    ),
    (
        "One-Page vs Multi-Page CVs",
        "Choosing the right length for your career stage.",
        [
            "1 Page: Best for students, career changers, and professionals with under ~7 years of experience.",
            "2 Pages: Completely normal for senior engineers, managers, consultants, and EU/DACH applications.",
            "Avoid a '1.1 page' spillover (3 lonely lines on page 2) — use Style → Page & extras → Fit to 1 page, or trim older roles.",
            "For multi-page CVs, you can enable 'Start on new page' on any section in Content, and choose whether Page 2+ expands to full width.",
        ],
    ),
    (
        "Photo vs Photo-less CVs by Region",
        "Norms vary widely by country.",
        [
            "US, UK, Canada, Ireland, Australia: Photo-less is strongly preferred (anti-bias policies).",
            "Germany, Austria, Switzerland (DACH), Croatia, much of continental Europe: A clean headshot is common, though optional in tech.",
            "Use the 'With photo / Photo-less' toggle in Content, or click New CV → Photo-less copy to maintain both versions effortlessly.",
        ],
    ),
    (
        "Cover Letter Formula (4 Short Paragraphs)",
        "Keep it to half a page — concise beats generic.",
        [
            "1. Hook: Name the exact role and one genuine reason you care about this company or product.",
            "2. Proof: Share 1–2 concrete achievements from your CV that directly solve their pain points.",
            "3. Fit: Connect your working style, domain knowledge, or values to their team.",
            "4. Close: Thank them briefly and invite a conversation. Export standalone or combined with your CV!",
        ],
    ),
    (
        "Power Verbs Bank",
        "Strong openers to replace 'Worked on' or 'Responsible for'.",
        [
            "Leadership: Led, Directed, Mentored, Spearheaded, Championed, Coordinated, Owned",
            "Building: Architected, Built, Designed, Developed, Engineered, Launched, Shipped, Created",
            "Impact: Accelerated, Cut, Doubled, Grew, Improved, Increased, Optimized, Reduced, Saved, Scaled",
            "Problem-Solving: Automated, Consolidated, Debugged, Migrated, Refactored, Resolved, Streamlined",
        ],
    ),
    (
        "App Shortcuts & Formatting Tricks",
        "Get more out of Sablja CV Builder.",
        [
            "Use **bold** and *italic* anywhere in summaries, descriptions, bullets, and cover letters.",
            "Keyboard shortcuts: Ctrl+Z (Undo), Ctrl+Y / Ctrl+Shift+Z (Redo), Ctrl+S (Save), Ctrl+E (Export PDF).",
            "Back up or share your CV data with Export/Import JSON — your data stays 100% offline on your PC.",
            "Try the Layout and Preset visual galleries in Style — every thumbnail previews YOUR actual CV!",
        ],
    ),
]
