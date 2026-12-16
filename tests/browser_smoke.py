"""Дополнительная проверка в Chromium. См. инструкцию в README."""

import os
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from bugflow.server import create_server


def scenario(w, base, browser):
    page = browser.new_page(viewport={"width": 1440, "height": 920}, timezone_id="Europe/Moscow")
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(base, wait_until="networkidle")

    def find(s):
        return page.locator(s)

    def click(a):
        find('[data-action="' + a + '"]').first.click()

    def fill(name, value):
        find('[name="' + name + '"]').fill(value)

    def save():
        find("button[type=submit]").last.click()

    expect(find(".card")).to_have_count(12)
    find(".card h3").first.click()
    find(".details").wait_for()
    find("#modal").screenshot(path=w / "bug.png")
    page.keyboard.press("Escape")
    click("create")
    fill("title", "Тест с экрана")
    fill("steps", "Открыть товар. Добавить в корзину дважды.")
    fill("expected", "Две единицы")
    fill("actual", "Одна единица")
    fill("environment", "Chromium")
    find("[name=assignee_id]").select_option("1")
    find("[name=priority]").select_option("critical")
    find("#image").set_input_files(str(w / "bug.png"))
    find(".preview img").wait_for()
    save()
    expect(find(".card")).to_have_count(13)
    page.reload(wait_until="networkidle")
    c = find('.card[data-id="13"]')
    c.drag_to(find(".lane.progress .lane-head"))
    expect(find('.lane.progress [data-id="13"].card')).to_have_count(1)
    c.locator("h3").click()
    expect(find(".shot")).to_have_count(1)
    fill("body", "Проверка комментария")
    find("#commentForm button").click()
    expect(find(".entry p")).to_have_text("Проверка комментария")
    click("edit")
    fill("title", "Проверка ЕЩЁ")
    click("remove-image")
    save()
    expect(find(".details h1")).to_have_text("Проверка ЕЩЁ")
    expect(find(".shot")).to_have_count(0)
    find("#status").select_option("review")
    expect(find(".tabs .active-tab")).to_contain_text("История")
    expect(find(".entry").last).to_contain_text("На проверке")
    page.keyboard.press("Escape")
    c.locator(".star").click()
    expect(c.locator(".star")).to_have_class("ghost star marked")
    find("#search").fill("еЩё")
    expect(find(".card")).to_have_count(1)
    click("filters")
    find("[data-filter=priority]").select_option("critical")
    expect(find(".card")).to_have_count(1)
    find('[data-id="list"]').click()
    expect(find("tbody tr")).to_have_count(1)
    with page.expect_download() as download:
        click("export")
    csv = download.value.path().read_text(encoding="utf-8-sig")
    assert "Проверка ЕЩЁ" in csv and "BUG-012" not in csv
    find("td").first.click()
    find(".details").wait_for()
    click("delete")
    find(".empty").wait_for()
    click("clear")
    expect(find("tbody tr")).to_have_count(12)
    find('[data-id="stats"]').click()
    expect(find(".summary")).to_contain_text("25%")
    click("new-project")
    fill("name", "Тестовый проект")
    save()
    expect(find("header h1")).to_have_text("Тестовый проект")
    find(".nav-project.active .ghost").click()
    fill("name", "Переименованный")
    save()
    expect(find("header h1")).to_have_text("Переименованный")
    find(".nav-project.active .ghost").click()
    click("delete-project")
    expect(find("header h1")).to_have_text("Все баги")
    click("logout")
    click("register")
    fill("name", "Пользователь")
    fill("email", "tester@example.org")
    fill("password", "testtest1")
    find(".login .primary").click()
    expect(find(".account b")).to_have_text("Пользователь")
    click("logout")
    fill("email", "tester@example.org")
    fill("password", "testtest1")
    find(".login .primary").click()
    expect(find(".account b")).to_have_text("Пользователь")
    find('[data-id="board"]').click()
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator(".card h3").first.click()
    find(".details").wait_for()
    assert page.evaluate("document.body.scrollWidth") == 390
    print("UI: OK, errors =", errors)
    assert not errors
    browser.close()


def main():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        w = Path(folder)
        with create_server(w / "browser.sqlite3", port=0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser = pw.chromium.launch(executable_path=os.getenv("BUGFLOW_CHROMIUM"))
                scenario(w, f"http://127.0.0.1:{server.server_port}/", browser)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
