#!/usr/bin/env python3
from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

PROFILE_URL = "https://www.linkedin.com/in/v1cferr/"
STATE_FILE = "linkedin_state.json"
OUTPUT_DIR = Path("output")
OUTPUT_FILE = OUTPUT_DIR / "linkedin_profile_complete.md"


def clean_text(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def slow_scroll(page: Page, max_rounds: int = 35) -> None:
    last_height = -1
    stable_rounds = 0

    for _ in range(max_rounds):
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


def click_expand_buttons(page: Page) -> None:
    possible_texts = [
        "See more",
        "Show more",
        "Show all experiences",
        "Show all education",
        "Show all skills",
        "Show all certifications",
        "Show all projects",
        "Show all recommendations",
        "Mostrar mais",
        "Ver mais",
        "Exibir mais",
        "Mostrar todas as experiencias",
        "Mostrar toda a formacao academica",
        "Mostrar todas as competencias",
        "Mostrar todas as certificacoes",
        "Mostrar todos os projetos",
    ]

    for text in possible_texts:
        try:
            locator = page.get_by_text(text, exact=False)
            count = min(locator.count(), 20)
            for index in range(count):
                try:
                    element = locator.nth(index)
                    if element.is_visible():
                        element.click(timeout=1200)
                        page.wait_for_timeout(350)
                except Exception:
                    continue
        except Exception:
            continue


def try_extract_header(page: Page) -> dict[str, str]:
    data = {
        "name": "",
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
    if len(lines) > 1:
        data["headline"] = lines[1]
    if len(lines) > 2:
        data["location"] = lines[2]

    return data


def dedupe(sections: list[dict[str, str]]) -> list[dict[str, str]]:
    seen = set()
    unique_sections = []

    for section in sections:
        key = re.sub(r"\s+", " ", section["content"].lower())
        if key in seen:
            continue

        seen.add(key)
        unique_sections.append(section)

    return unique_sections


def extract_sections(page: Page) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []

    try:
        sections = page.locator("main section")
        for index in range(sections.count()):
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
                        heading = clean_text(
                            heading_locator.first.inner_text(timeout=1000)
                        )
                except Exception:
                    heading = ""

                results.append({"heading": heading, "content": text})
            except Exception:
                continue
    except Exception:
        return []

    return dedupe(results)


def classify(heading: str, content: str) -> str:
    base = f"{heading}\n{content}".lower()
    rules = [
        ("About", ["about", "sobre"]),
        ("Experience", ["experience", "experiencia"]),
        ("Education", ["education", "formacao"]),
        ("Skills", ["skills", "competencias"]),
        ("Certifications", ["certifications", "licenses"]),
        ("Projects", ["projects", "projetos"]),
        ("Languages", ["languages", "idiomas"]),
    ]

    for label, keys in rules:
        if any(key in base for key in keys):
            return label

    return "Other"


def build_markdown(profile: dict[str, str], sections: list[dict[str, str]]) -> str:
    grouped: dict[str, list[dict[str, str]]] = {}
    for section in sections:
        label = classify(section["heading"], section["content"])
        grouped.setdefault(label, []).append(section)

    lines = [
        f"# {profile['name'] or 'LinkedIn Profile'}",
        "",
        f"Source: {PROFILE_URL}",
        "",
    ]

    if profile["headline"]:
        lines.extend(["## Headline", "", profile["headline"], ""])

    if profile["location"]:
        lines.extend(["## Location", "", profile["location"], ""])

    order = [
        "About",
        "Experience",
        "Education",
        "Skills",
        "Certifications",
        "Projects",
        "Languages",
        "Other",
    ]

    for section_name in order:
        items = grouped.get(section_name)
        if not items:
            continue

        lines.extend([f"## {section_name}", ""])
        for item in items:
            if item["heading"]:
                lines.extend([f"### {item['heading']}", ""])

            lines.extend(["```text", item["content"], "```", ""])

    if profile["top_block"]:
        lines.extend(
            ["## Raw Snapshot", "", "```text", profile["top_block"], "```", ""]
        )

    return "\n".join(lines).strip() + "\n"


def ensure_state_file_exists() -> None:
    if not Path(STATE_FILE).exists():
        raise FileNotFoundError(
            f"Sessao nao encontrada em {STATE_FILE}. Rode 'uv run linkedin-login' primeiro."
        )


def export_profile() -> Path:
    ensure_state_file_exists()
    OUTPUT_DIR.mkdir(exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(storage_state=STATE_FILE)
        page = context.new_page()

        page.goto(PROFILE_URL, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        slow_scroll(page)
        click_expand_buttons(page)
        slow_scroll(page)

        profile = try_extract_header(page)
        sections = extract_sections(page)
        markdown = build_markdown(profile, sections)
        OUTPUT_FILE.write_text(markdown, encoding="utf-8")

        browser.close()

    return OUTPUT_FILE


def main() -> None:
    output_path = export_profile()
    print(f"Gerado: {output_path}")


if __name__ == "__main__":
    main()
