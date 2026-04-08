#!/usr/bin/env python3
from playwright.sync_api import sync_playwright

STATE_FILE = "linkedin_state.json"


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()

        page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")
        print("Faça login manualmente no LinkedIn.")
        input("Depois do login completo, pressione ENTER aqui... ")

        context.storage_state(path=STATE_FILE)
        browser.close()

    print(f"Sessao salva em {STATE_FILE}")


if __name__ == "__main__":
    main()
