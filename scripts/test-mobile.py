"""Test a built site in an isolated browser. Requires Python Playwright and Chromium.

python scripts/test-mobile.py URL [--channel msedge] [--old-backup TEST_FIXTURE]
"""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def mobile_checks(page, context, base):
    def route(path):
        page.goto(base + "#/" + path, wait_until="domcontentloaded")

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def state():
        return page.evaluate("JSON.parse(localStorage.getItem('engquiz.state.v1'))")

    def upload(data):
        page.locator("input[type=file]").set_input_files({
            "name": "backup.json", "mimeType": "application/json", "buffer": json.dumps(data).encode(),
        })

    # Both deployed apps share an origin. Updating English must preserve chemistry's cache.
    page.goto(base + "manifest.webmanifest")
    page.evaluate("async () => { await caches.open('chemquiz-offline-test'); }")
    route("")
    page.wait_for_function("!!navigator.serviceWorker.controller", timeout=90000)
    assert page.evaluate("caches.has('chemquiz-offline-test')")
    context.set_offline(True)
    page.reload()
    page.locator(".hero").wait_for()
    bank = page.evaluate("async () => (await (await fetch('./questions/english-bank.json')).json()).questions")
    assert len(bank) == 300 and all(q["answer"] for q in bank)
    by_id = {q["id"]: q for q in bank}

    route("exam")
    expect(page.locator(".banner")).to_contain_text("300 抽 60")
    button("开始模拟（60 题）").click()
    page.locator(".exam-qbox").wait_for()
    ids = state()["exams"][0]["questionIds"]
    assert len(set(ids)) == len(ids) == 60 and set(ids) <= by_id.keys()
    for key in by_id[ids[0]]["answer"]:
        page.locator(f'.option[data-key="{key}"]').click()
    button("答题卡").click()
    expect(page.locator(".overlay-panel .muted")).to_contain_text("已答 1 / 60，未答 59")
    expect(page.locator(".cell.answered")).to_have_count(1)
    page.locator(".cell").nth(9).click()
    draft = state()["exams"][0]
    page.reload()
    expect(page.locator(".q-no")).to_have_text("第 10 / 60 题")
    assert state()["exams"][0] == draft
    page.once("dialog", lambda dialog: dialog.accept())
    button("交卷").click()
    expect(page.locator(".score-num")).to_have_text("1 / 60")
    print("PASS offline reload, independent caches, 300 choose 60, answer card, resume and scoring")

    q = bank[0]
    route("practice/1")
    page.locator(f'.option[data-key="{q["answer"][0]}"]').dblclick()
    expect(page.locator(".result-title")).to_contain_text("答对")
    button("重做本题").click()
    page.wait_for_timeout(1100)  # Old auto-advance fired after 900 ms.
    expect(page.locator(".nav-pos")).to_have_text("1 / 300")
    wrong = next(o["key"] for o in q["options"] if o["key"] not in q["answer"])
    page.locator(f'.option[data-key="{wrong}"]').click()
    button("提交答案").click()
    button("标记不懂").click()
    for path, archive in [("wrongbook", "移出错题（已掌握）"), ("flagged", "取消标记")]:
        route(path)
        button(archive).click()
        expect(button(archive)).to_have_count(0)
        button("还是不会").click()
        expect(button(archive)).to_be_visible()
    route("cram")
    expect(page.locator(".card").filter(has_text="错题(未订正)").locator(".card-value")).to_have_text("1")
    record = state()["practice"]["records"][q["id"]]
    assert [record[k] for k in ["attempts", "correctCount", "wrongCount"]] == [2, 1, 1]
    print("PASS English double-tap, immediate redo, archive, restore, unresolved mistakes and totals")

    route("data")
    page.locator("textarea").fill("第二套：2,2")
    button("加入错题本").click()
    expect(page.locator(".inline-msg")).to_contain_text("已加入 1 道错题")
    button("加入错题本").click()
    expect(page.locator(".inline-msg")).to_contain_text("已加入 0 道错题")
    assert "E2-002" in state()["wrongbook"] and "E2-002" not in state()["practice"]["records"]
    with page.expect_download() as download:
        button("导出学习记录（JSON）").click()
    exported = json.loads(Path(download.value.path()).read_bytes())
    original = exported["state"]
    upload({"app": "chem-quiz", "state": {"bankId": "chem-500", "practice": {}}})
    expect(page.locator(".inline-msg.bad")).to_be_visible()
    assert state() == original
    with page.expect_navigation(wait_until="domcontentloaded"):
        upload(original)
    button("导入备份文件").wait_for()
    assert state() == original
    print("PASS paper wrong-list import, rejection of chemistry backup, raw English backup round trip")


def check_upgrade(browser, base, fixture):
    original = json.loads(fixture.read_bytes())["state"]
    parts = urlsplit(base)
    origin = f"{parts.scheme}://{parts.netloc}"
    storage = {"cookies": [], "origins": [{"origin": origin, "localStorage": [{
        "name": "engquiz.state.v1", "value": json.dumps(original),
    }]}]}
    with browser.new_context(storage_state=storage) as context:
        page = context.new_page()
        page.goto(base + "#/exam")
        saved = next(exam for exam in original["exams"] if exam["id"] == original["activeExamId"])
        expect(page.locator(".q-no")).to_have_text(f"第 {saved['cursor'] + 1} / {saved['total']} 题")
        page.reload()
        page.locator(".exam-qbox").wait_for()
        assert page.evaluate("JSON.parse(localStorage.getItem('engquiz.state.v1'))") == original
        print("PASS previous release's saved practice, mistakes, flags and unfinished exam after refresh")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--channel")
    parser.add_argument("--old-backup", type=Path)
    args = parser.parse_args()
    base = args.url.rstrip("/") + "/"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=args.channel)
        with browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True) as context:
            mobile_checks(context.new_page(), context, base)
        if args.old_backup:
            check_upgrade(browser, base, args.old_backup)
        browser.close()
