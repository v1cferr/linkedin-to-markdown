#!/usr/bin/env python3
from __future__ import annotations

import json
import logging
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Locator, Page, sync_playwright

PROFILE_URL = "https://www.linkedin.com/in/v1cferr/"
STATE_FILE = "linkedin_state.json"

OUTPUT_DIR = Path("output")
PAGES_DIR = OUTPUT_DIR / "pages"
SCREENSHOTS_DIR = OUTPUT_DIR / "screenshots"

OUTPUT_FILE = OUTPUT_DIR / "linkedin_profile_complete.md"
HTML_FILE = OUTPUT_DIR / "linkedin_profile_complete.html"
MAIN_HTML_FILE = OUTPUT_DIR / "linkedin_profile_main.html"
REPORT_FILE = OUTPUT_DIR / "linkedin_export_report.json"
LOG_FILE = OUTPUT_DIR / "linkedin_export.log"

SECTION_SPECS = [
    {
        "key": "about",
        "title": "About",
        "source": "home",
        "aliases": ["sobre", "about"],
    },
    {
        "key": "featured",
        "title": "Featured",
        "source": "home",
        "aliases": ["em destaque", "featured"],
    },
    {
        "key": "experience",
        "title": "Experience",
        "path": "details/experience/",
        "aliases": ["experiencia", "experience"],
    },
    {
        "key": "education",
        "title": "Education",
        "path": "details/education/",
        "aliases": ["formacao academica", "education"],
    },
    {
        "key": "certifications",
        "title": "Certifications",
        "path": "details/certifications/",
        "aliases": [
            "licencas e certificados",
            "certifications",
            "licenses & certifications",
        ],
    },
    {
        "key": "skills",
        "title": "Skills",
        "path": "details/skills/",
        "aliases": ["competencias", "skills"],
    },
    {
        "key": "projects",
        "title": "Projects",
        "path": "details/projects/",
        "aliases": ["projetos", "projects"],
    },
    {
        "key": "languages",
        "title": "Languages",
        "path": "details/languages/",
        "aliases": ["idiomas", "languages"],
    },
    {
        "key": "volunteering",
        "title": "Volunteering",
        "path": "details/volunteering-experiences/",
        "aliases": ["experiencias de voluntariado", "volunteering"],
    },
    {
        "key": "honors",
        "title": "Honors & Awards",
        "path": "details/honors/",
        "aliases": ["honors & awards", "honras e premios"],
    },
    {
        "key": "courses",
        "title": "Courses",
        "path": "details/courses/",
        "aliases": ["courses", "cursos"],
    },
    {
        "key": "publications",
        "title": "Publications",
        "path": "details/publications/",
        "aliases": ["publications", "publicacoes"],
    },
    {
        "key": "organizations",
        "title": "Organizations",
        "path": "details/organizations/",
        "aliases": ["organizations", "organizacoes"],
    },
    {
        "key": "recommendations",
        "title": "Recommendations",
        "path": "details/recommendations/",
        "aliases": ["recommendations", "recomendacoes"],
    },
    {
        "key": "activity",
        "title": "Activity",
        "source": "home",
        "aliases": ["atividades", "activity"],
    },
]

SECTION_ORDER = [spec["title"] for spec in SECTION_SPECS] + ["Other"]


def configure_logger() -> logging.Logger:
    logger = logging.getLogger("linkedin_export")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    logger.propagate = False
    return logger


def ensure_output_dirs() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    PAGES_DIR.mkdir(exist_ok=True)
    SCREENSHOTS_DIR.mkdir(exist_ok=True)


def clean_text(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_text(text: str) -> str:
    normalized = clean_text(text).casefold()
    replacements = {
        "á": "a",
        "à": "a",
        "â": "a",
        "ã": "a",
        "é": "e",
        "ê": "e",
        "í": "i",
        "ó": "o",
        "ô": "o",
        "õ": "o",
        "ú": "u",
        "ç": "c",
    }
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    return normalized


def slugify(text: str) -> str:
    slug = normalize_text(text)
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    return slug.strip("-") or "section"


def detail_url(path: str) -> str:
    return f"{PROFILE_URL.rstrip('/')}/{path.lstrip('/')}"


def is_pronouns_line(text: str) -> bool:
    normalized = normalize_text(text)
    pronouns = {
        "he/him",
        "she/her",
        "they/them",
        "he/they",
        "she/they",
        "ele/dele",
        "ela/dela",
        "elu/delu",
    }
    return normalized in pronouns


def is_noise_line(text: str) -> bool:
    normalized = normalize_text(text)
    blocked_phrases = [
        "dados de contato",
        "mais de ",
        "conexoes",
        "disponivel para",
        "adicionar secao",
        "aprimorar perfil",
        "editar perfil",
    ]
    return any(phrase in normalized for phrase in blocked_phrases)


def is_location_line(text: str) -> bool:
    normalized = normalize_text(text)
    return "," in text and "brasil" in normalized


def is_irrelevant_section(heading: str, content: str) -> bool:
    base = normalize_text(f"{heading}\n{content}")
    blocked_markers = [
        "idioma do perfil",
        "perfil publico e url",
        "sugestoes para voce",
        "analise",
        "exibido apenas a voce",
        "quem seus visitantes tambem viram",
        "pessoas que talvez voce conheca",
        "voce talvez goste",
        "selecionar idioma",
        "linkedin corporation",
        "acessibilidade",
        "central de ajuda",
        "preferencias de anuncios",
    ]
    return any(marker in base for marker in blocked_markers)


def should_skip_navigation(label: str, href: str, section_heading: str) -> str | None:
    normalized_label = normalize_text(label)
    normalized_heading = normalize_text(section_heading)

    if href:
        path = urlparse(href).path.casefold()
        if "recent-activity/all" in path:
            return "activity_all_page"

    blocked_activity_labels = {
        "exibir tudo",
        "show all",
        "show all posts",
        "ver toda a atividade",
        "see all activity",
    }
    if (
        normalized_heading in {"atividades", "activity"}
        and normalized_label in blocked_activity_labels
    ):
        return "activity_section_expand_all"

    return None


def get_element_href(element: Locator) -> str:
    try:
        href = element.evaluate("node => node.getAttribute('href') || ''")
    except Exception:
        href = ""
    return clean_text(str(href))


def get_element_section_heading(element: Locator) -> str:
    try:
        heading = element.evaluate(
            """
            node => {
                const section = node.closest('section');
                if (!section) {
                    return '';
                }
                const heading = section.querySelector('h1, h2, h3');
                return heading ? heading.textContent || '' : '';
            }
            """
        )
    except Exception:
        heading = ""
    return clean_text(str(heading))


def slow_scroll(page: Page, max_rounds: int = 35) -> dict[str, int]:
    last_height = -1
    stable_rounds = 0
    rounds = 0

    for _ in range(max_rounds):
        rounds += 1
        current_height = page.evaluate("document.body.scrollHeight")
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(900)

        if current_height == last_height:
            stable_rounds += 1
        else:
            stable_rounds = 0

        last_height = current_height

        if stable_rounds >= 3:
            break

    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(800)
    return {
        "rounds": rounds,
        "stable_rounds": stable_rounds,
        "final_height": last_height,
    }


def click_expand_buttons(page: Page) -> dict[str, object]:
    possible_texts = [
        "See more",
        "Show more",
        "Show all experiences",
        "Show all education",
        "Show all skills",
        "Show all certifications",
        "Show all projects",
        "Show all recommendations",
        "Show all languages",
        "Show all volunteering experiences",
        "Mostrar mais",
        "Ver mais",
        "Exibir mais",
        "Mostrar todas as experiências",
        "Mostrar toda a formação acadêmica",
        "Mostrar todas as competências",
        "Mostrar todas as certificações",
        "Mostrar todos os projetos",
        "Mostrar todos os idiomas",
        "Mostrar todas as experiências de voluntariado",
    ]
    normalized_targets = {normalize_text(text) for text in possible_texts}

    clicked_by_label: dict[str, int] = {}
    skipped_by_reason: dict[str, int] = {}
    total_clicks = 0
    inspected = 0
    click_errors = 0

    try:
        candidates = page.locator("button, a")
        count = min(candidates.count(), 600)
    except Exception:
        candidates = None
        count = 0

    for index in range(count):
        try:
            if candidates is None:
                break

            element = candidates.nth(index)
            if not element.is_visible():
                continue

            label = clean_text(element.inner_text(timeout=500))
            if not label:
                continue

            inspected += 1
            if normalize_text(label) not in normalized_targets:
                continue

            href = get_element_href(element)
            section_heading = get_element_section_heading(element)
            skip_reason = should_skip_navigation(label, href, section_heading)
            if skip_reason:
                skipped_by_reason[skip_reason] = (
                    skipped_by_reason.get(skip_reason, 0) + 1
                )
                continue

            element.click(timeout=1200)
            page.wait_for_timeout(500)
            total_clicks += 1
            clicked_by_label[label] = clicked_by_label.get(label, 0) + 1
        except Exception:
            click_errors += 1

    return {
        "total_clicks": total_clicks,
        "clicked_by_label": clicked_by_label,
        "skipped_by_reason": skipped_by_reason,
        "inspected_candidates": inspected,
        "click_errors": click_errors,
    }


def try_extract_header(page: Page) -> dict[str, str]:
    data = {
        "name": "",
        "pronouns": "",
        "headline": "",
        "location": "",
        "top_block": "",
    }

    try:
        main_content = page.locator("main")
        if main_content.count() > 0:
            text = main_content.first.inner_text(timeout=3000)
            data["top_block"] = clean_text(text)
    except Exception:
        return data

    lines = [line.strip() for line in data["top_block"].split("\n") if line.strip()]
    if lines:
        data["name"] = lines[0]

    remaining = lines[1:]
    if remaining and is_pronouns_line(remaining[0]):
        data["pronouns"] = remaining[0]
        remaining = remaining[1:]

    for line in remaining:
        if is_noise_line(line):
            continue
        if not data["headline"] and not is_location_line(line):
            data["headline"] = line
            continue
        if not data["location"] and is_location_line(line):
            data["location"] = line
            break

    return data


def dedupe_sections(sections: list[dict[str, str]]) -> list[dict[str, str]]:
    seen = set()
    unique_sections = []

    for section in sections:
        key = (
            section.get("section_name", ""),
            re.sub(r"\s+", " ", section.get("content", "").lower()),
        )
        if key in seen:
            continue
        seen.add(key)
        unique_sections.append(section)

    return unique_sections


def extract_visible_sections(page: Page) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []

    try:
        sections = page.locator("main section")
        count = sections.count()
    except Exception:
        return []

    for index in range(count):
        try:
            section = sections.nth(index)
            if not section.is_visible():
                continue

            text = clean_text(section.inner_text(timeout=2500))
            if len(text) < 30:
                continue

            heading = ""
            try:
                heading_locator = section.locator("h1, h2, h3")
                if heading_locator.count() > 0:
                    heading = clean_text(heading_locator.first.inner_text(timeout=1000))
            except Exception:
                heading = ""

            if is_irrelevant_section(heading, text):
                continue

            results.append({"heading": heading, "content": text})
        except Exception:
            continue

    return results


def extract_home_sections(page: Page) -> list[dict[str, str]]:
    alias_to_title = {}
    for spec in SECTION_SPECS:
        if spec.get("source") != "home":
            continue
        for alias in spec["aliases"]:
            alias_to_title[normalize_text(alias)] = spec["title"]

    collected = []
    for section in extract_visible_sections(page):
        normalized_heading = normalize_text(section["heading"])
        section_title = alias_to_title.get(normalized_heading)
        if not section_title:
            continue

        collected.append(
            {
                "section_name": section_title,
                "heading": section["heading"] or section_title,
                "content": section["content"],
                "source_url": page.url,
                "source_type": "home",
                "section_key": slugify(section_title),
            }
        )

    return dedupe_sections(collected)


def trim_detail_lines(lines: list[str], profile: dict[str, str]) -> list[str]:
    footer_markers = {
        "acessibilidade",
        "idioma do perfil",
        "perfil publico e url",
        "quem seus visitantes tambem viram",
        "pessoas que talvez voce conheca",
        "voce talvez goste",
        "sobre",
        "linkedin corporation © 2026",
        "central de ajuda",
        "selecionar idioma",
    }
    profile_lines = {
        normalize_text(profile.get("name", "")),
        normalize_text(profile.get("pronouns", "")),
        normalize_text(profile.get("headline", "")),
        normalize_text(profile.get("location", "")),
    }

    cleaned = []
    for line in lines:
        normalized = normalize_text(line)
        if not normalized:
            continue
        if normalized in footer_markers:
            break
        if normalized in profile_lines:
            continue
        if is_noise_line(line):
            continue
        cleaned.append(line)

    return cleaned


def extract_detail_candidates(page: Page) -> list[dict[str, str]]:
    candidates = []
    for section in extract_visible_sections(page):
        candidates.append(
            {
                "heading": section["heading"],
                "content": section["content"],
            }
        )
    return candidates


def is_meaningful_detail_content(spec: dict[str, object], lines: list[str]) -> bool:
    aliases = {normalize_text(alias) for alias in spec["aliases"]}
    meaningful_lines = [line for line in lines if normalize_text(line) not in aliases]
    joined = "\n".join(meaningful_lines).strip()
    minimum_length = 20 if spec["key"] in {"skills", "languages"} else 40
    return len(joined) >= minimum_length


def choose_best_detail_candidate(
    spec: dict[str, object], candidates: list[dict[str, str]]
) -> dict[str, str] | None:
    aliases = {normalize_text(alias) for alias in spec["aliases"]}
    scored: list[tuple[int, int, dict[str, str]]] = []

    for candidate in candidates:
        heading = normalize_text(candidate["heading"])
        content = normalize_text(candidate["content"])
        score = 0
        if heading in aliases:
            score += 10
        if any(alias in content for alias in aliases):
            score += 5
        scored.append((score, len(candidate["content"]), candidate))

    scored.sort(reverse=True, key=lambda item: (item[0], item[1]))
    if not scored or scored[0][0] == 0:
        return None
    return scored[0][2]


def extract_detail_section(
    page: Page, spec: dict[str, object], profile: dict[str, str]
) -> dict[str, str] | None:
    candidate = choose_best_detail_candidate(spec, extract_detail_candidates(page))

    if candidate is None:
        try:
            main_locator = page.locator("main")
            if main_locator.count() == 0:
                return None
            text = clean_text(main_locator.first.inner_text(timeout=5000))
        except Exception:
            return None

        lines = [line.strip() for line in text.split("\n") if line.strip()]
        lines = trim_detail_lines(lines, profile)
        if not lines or not is_meaningful_detail_content(spec, lines):
            return None
        heading = str(spec["title"])
        content = "\n".join(lines).strip()
    else:
        lines = [
            line.strip() for line in candidate["content"].split("\n") if line.strip()
        ]
        lines = trim_detail_lines(lines, profile)
        if not lines or not is_meaningful_detail_content(spec, lines):
            return None
        heading = candidate["heading"] or str(spec["title"])
        content = "\n".join(lines).strip()

    return {
        "section_name": str(spec["title"]),
        "heading": heading,
        "content": content,
        "source_url": page.url,
        "source_type": "detail",
        "section_key": str(spec["key"]),
    }


def capture_page_artifacts(
    page: Page, slug: str, logger: logging.Logger
) -> dict[str, str]:
    html_path = PAGES_DIR / f"{slug}.html"
    screenshot_path = SCREENSHOTS_DIR / f"{slug}.png"

    html_path.write_text(page.content(), encoding="utf-8")
    page.screenshot(path=str(screenshot_path), full_page=True)
    logger.info(
        "Artefatos salvos para %s: html=%s screenshot=%s",
        slug,
        html_path,
        screenshot_path,
    )

    return {
        "html": str(html_path),
        "screenshot": str(screenshot_path),
    }


def save_main_page_snapshots(page: Page) -> None:
    HTML_FILE.write_text(page.content(), encoding="utf-8")
    main_html = ""
    main_content = page.locator("main")
    if main_content.count() > 0:
        main_html = main_content.first.evaluate("node => node.outerHTML")
    MAIN_HTML_FILE.write_text(main_html, encoding="utf-8")


def visit_page(
    page: Page, url: str, logger: logging.Logger, label: str
) -> dict[str, object]:
    logger.info("Abrindo %s -> %s", label, url)
    page.goto(url, wait_until="domcontentloaded")
    try:
        page.wait_for_load_state("networkidle", timeout=10000)
        network_state = "networkidle"
    except Exception:
        network_state = "timeout"
    page.wait_for_timeout(2000)

    scroll_report = slow_scroll(page)
    expand_report = click_expand_buttons(page)
    page.wait_for_timeout(800)

    logger.info(
        "%s carregada com estado=%s scroll=%s expand=%s",
        label,
        network_state,
        scroll_report,
        expand_report,
    )
    return {
        "network_state": network_state,
        "scroll": scroll_report,
        "expand": expand_report,
    }


def build_markdown(
    profile: dict[str, str], sections: list[dict[str, str]], report: dict[str, object]
) -> str:
    grouped: dict[str, list[dict[str, str]]] = {}
    for section in sections:
        grouped.setdefault(section["section_name"], []).append(section)

    lines = [
        f"# {profile['name'] or 'LinkedIn Profile'}",
        "",
        f"Source: {PROFILE_URL}",
        "",
    ]

    if profile.get("headline"):
        lines.extend(["## Headline", "", profile["headline"], ""])
    if profile.get("pronouns"):
        lines.extend(["## Pronouns", "", profile["pronouns"], ""])
    if profile.get("location"):
        lines.extend(["## Location", "", profile["location"], ""])

    lines.extend(["## Extraction Summary", ""])
    detected_sections = report.get("detected_sections", [])
    if isinstance(detected_sections, list):
        for section_name in detected_sections:
            lines.append(f"- {section_name}")
        lines.append("")

    for section_name in SECTION_ORDER:
        items = grouped.get(section_name)
        if not items:
            continue

        lines.extend([f"## {section_name}", ""])
        for item in items:
            if item.get("heading") and item["heading"] != section_name:
                lines.extend([f"### {item['heading']}", ""])

            lines.extend([f"Source Page: {item['source_url']}", ""])
            lines.extend(["```text", item["content"], "```", ""])

    if profile.get("top_block"):
        lines.extend(
            ["## Raw Snapshot", "", "```text", profile["top_block"], "```", ""]
        )

    return "\n".join(lines).strip() + "\n"


def build_warnings(
    profile: dict[str, str],
    sections: list[dict[str, str]],
    page_reports: list[dict[str, object]],
) -> list[str]:
    warnings: list[str] = []
    detected_titles = {section["section_name"] for section in sections}

    if not profile.get("headline"):
        warnings.append("Headline nao foi identificada com confianca.")
    if not profile.get("location"):
        warnings.append("Location nao foi identificada com confianca.")

    required_sections = ["Experience", "Education", "Skills"]
    for title in required_sections:
        if title not in detected_titles:
            warnings.append(f"Nenhuma secao de {title} foi detectada.")

    for page_report in page_reports:
        if page_report.get("source_type") != "detail":
            continue
        if not page_report.get("detected"):
            warnings.append(
                f"A pagina {page_report.get('title')} nao retornou conteudo utilizavel em {page_report.get('url')}"
            )

    return warnings


def build_report(
    profile: dict[str, str],
    sections: list[dict[str, str]],
    page_reports: list[dict[str, object]],
) -> dict[str, object]:
    section_counter = Counter(section["section_name"] for section in sections)
    detected_sections = [
        section_name
        for section_name in SECTION_ORDER
        if section_counter.get(section_name)
    ]
    warnings = build_warnings(profile, sections, page_reports)

    return {
        "profile_url": PROFILE_URL,
        "profile_name": profile.get("name", ""),
        "pronouns": profile.get("pronouns", ""),
        "headline": profile.get("headline", ""),
        "location": profile.get("location", ""),
        "total_sections": len(sections),
        "section_counts": dict(section_counter),
        "detected_sections": detected_sections,
        "warnings": warnings,
        "pages": page_reports,
    }


def save_report(report: dict[str, object], logger: logging.Logger) -> None:
    REPORT_FILE.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    logger.info("Relatorio salvo em %s", REPORT_FILE)


def log_report_summary(report: dict[str, object], logger: logging.Logger) -> None:
    logger.info("Perfil detectado: %s", report.get("profile_name") or "desconhecido")
    logger.info("Total de secoes extraidas: %s", report.get("total_sections"))

    section_counts = report.get("section_counts", {})
    if isinstance(section_counts, dict):
        for label, count in section_counts.items():
            logger.info("Secao %-18s -> %s item(ns)", label, count)

    warnings = report.get("warnings", [])
    if isinstance(warnings, list):
        for warning in warnings:
            logger.warning("Validacao: %s", warning)


def ensure_state_file_exists() -> None:
    if not Path(STATE_FILE).exists():
        raise FileNotFoundError(
            f"Sessao nao encontrada em {STATE_FILE}. Rode 'uv run linkedin-login' primeiro."
        )


def export_profile() -> Path:
    ensure_state_file_exists()
    ensure_output_dirs()
    logger = configure_logger()
    logger.info("Iniciando exportacao do perfil %s", PROFILE_URL)
    logger.info("Usando estado salvo em %s", STATE_FILE)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            storage_state=STATE_FILE, viewport={"width": 1440, "height": 2200}
        )
        page = context.new_page()

        page_reports: list[dict[str, object]] = []

        home_visit = visit_page(page, PROFILE_URL, logger, "pagina principal")
        home_artifacts = capture_page_artifacts(page, "00-profile-home", logger)
        save_main_page_snapshots(page)

        profile = try_extract_header(page)
        logger.info(
            "Cabecalho extraido: nome=%r pronouns=%r headline=%r location=%r",
            profile.get("name", ""),
            profile.get("pronouns", ""),
            profile.get("headline", ""),
            profile.get("location", ""),
        )

        sections = extract_home_sections(page)
        page_reports.append(
            {
                "key": "home",
                "title": "Profile Home",
                "url": PROFILE_URL,
                "detected": True,
                "source_type": "home",
                "artifacts": home_artifacts,
                **home_visit,
            }
        )

        detail_specs = [spec for spec in SECTION_SPECS if spec.get("path")]
        for index, spec in enumerate(detail_specs, start=1):
            url = detail_url(str(spec["path"]))
            slug = f"{index:02d}-{spec['key']}"
            visit_report = visit_page(page, url, logger, str(spec["title"]))
            artifacts = capture_page_artifacts(page, slug, logger)

            section = extract_detail_section(page, spec, profile)
            detected = section is not None
            if section:
                section["artifacts"] = json.dumps(artifacts, ensure_ascii=False)
                sections.append(section)
                logger.info("Secao detectada em %s", spec["title"])
            else:
                logger.info(
                    "Nenhum conteudo utilizavel encontrado em %s", spec["title"]
                )

            page_reports.append(
                {
                    "key": spec["key"],
                    "title": spec["title"],
                    "url": url,
                    "detected": detected,
                    "source_type": "detail",
                    "artifacts": artifacts,
                    **visit_report,
                }
            )

        sections = dedupe_sections(sections)
        report = build_report(profile, sections, page_reports)
        report["artifacts"] = {
            "markdown": str(OUTPUT_FILE),
            "log": str(LOG_FILE),
            "report": str(REPORT_FILE),
            "full_html": str(HTML_FILE),
            "main_html": str(MAIN_HTML_FILE),
            "pages_dir": str(PAGES_DIR),
            "screenshots_dir": str(SCREENSHOTS_DIR),
        }

        markdown = build_markdown(profile, sections, report)
        OUTPUT_FILE.write_text(markdown, encoding="utf-8")
        logger.info("Markdown salvo em %s", OUTPUT_FILE)

        save_report(report, logger)
        log_report_summary(report, logger)

        browser.close()
        logger.info("Browser encerrado")

    return OUTPUT_FILE


def main() -> None:
    output_path = export_profile()
    print(f"Gerado: {output_path}")


if __name__ == "__main__":
    main()
