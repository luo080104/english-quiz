"""Run after npm run build && npm run preview, with Python Playwright + Chromium.
python scripts/test-double-tap.py http://localhost:4173/
Set BROWSER_CHANNEL=msedge to use installed Edge. Each test uses fresh storage.
"""
import os
import sys
import unittest
from playwright.sync_api import sync_playwright, expect

BASE = sys.argv.pop(1).rstrip("/") + "/" if len(sys.argv) > 1 else "http://localhost:4173/"
KEY = "engquiz.state.v1"


class DoubleTap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.p = self.browser.new_page(is_mobile=True, has_touch=True, viewport={"width": 390, "height": 800})
        self.addCleanup(self.p.close)
        self.p.set_default_timeout(10000)
        self.options = self.p.locator(".option")

    def state(self):
        return self.p.evaluate("key => JSON.parse(localStorage.getItem(key))", KEY)

    def question(self, n):
        expect(self.p.locator(".q-no")).to_contain_text(f"第 {n} /", timeout=2500)

    def test_practice(self):
        self.p.goto(BASE + "#/practice/1")
        self.options.first.wait_for()
        qid = self.state()["practice"]["lastQuestionId"]
        wrong = self.p.locator('.option[data-key="B"]')
        self.p.locator('.option[data-key="A"]').tap()
        wrong.tap()
        self.question(1)
        expect(self.p.locator(".result")).to_be_hidden()
        self.p.wait_for_timeout(550)
        wrong.tap()
        expect(self.p.locator(".result")).to_be_hidden()
        self.question(1)
        wrong.tap()
        self.question(2)
        before = self.state()
        self.assertIn(qid, before["wrongbook"])
        self.assertEqual(before["practice"]["records"][qid]["attempts"], 1)
        self.p.get_by_text("← 上一题", exact=True).tap()
        self.question(1)
        wrong.tap()
        wrong.tap()
        self.question(2)
        self.assertEqual(self.state()["practice"]["records"][qid], before["practice"]["records"][qid])

    def test_independent_papers(self):
        p = self.p
        p.on("dialog", lambda d: d.accept())
        # A fixed Math.random must not force the same exam every time.
        p.add_init_script("Math.random = () => 0.25")
        papers = []
        for _ in range(3):
            p.goto(BASE + "#/exam")
            p.get_by_role("button", name="开始").first.tap()
            self.question(1)
            ids = self.state()["exams"][-1]["questionIds"]
            self.assertEqual(len(ids), 60)
            self.assertEqual(len(set(ids)), len(ids))
            self.assertNotIn(ids, papers)
            papers.append(ids)
            self.options.first.tap()
            p.reload()
            self.question(1)
            saved = self.state()["exams"][-1]
            self.assertEqual(saved["questionIds"], ids)
            self.assertIn(ids[0], saved["answers"])
            p.get_by_text("交卷", exact=True).tap()
            expect(p.locator(".score-num")).to_be_visible()
            self.assertNotIn("undefined", p.locator("body").inner_text())
        self.assertEqual([e["questionIds"] for e in self.state()["exams"]], papers)

    def test_exam(self, path="#/exam"):
        self.p.goto(BASE + path)
        self.p.get_by_role("button", name="开始").first.tap()
        self.options.first.tap()
        self.options.nth(1).tap()
        self.question(1)
        key = self.options.nth(1).get_attribute("data-key")
        self.p.wait_for_timeout(550)
        self.options.nth(1).tap()
        self.question(1)
        self.options.nth(1).tap()
        self.question(2)
        self.p.reload()
        self.options.first.wait_for()
        self.question(2)
        exam = self.state()["exams"][0]
        self.assertEqual(exam["answers"], {exam["questionIds"][0]: [key]})
        self.assertEqual(self.p.locator(".option.correct,.option.wrong,.option.selected").count(), 0)
        self.p.get_by_text("答题卡", exact=True).first.tap()
        expect(self.p.locator(".cell.answered")).to_have_count(1)
        self.p.locator(".cell").last.tap()
        self.options.first.tap()
        self.options.first.tap()
        self.question(exam["total"])
        saved = self.state()["exams"][0]
        self.assertIsNone(saved["submittedAt"])
        self.assertEqual(len(saved["answers"]), 2)

if __name__ == "__main__":
    unittest.main()
