"""Run the listening checks against a built preview using Python Playwright."""
import sys
from playwright.sync_api import expect, sync_playwright


def check(page, base):
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(base + "#/")
    page.locator(".big-btn.listening").click()
    items = page.locator(".listening-item")
    expect(items).to_have_count(5)
    page.locator(".listening-item img").evaluate_all("imgs => Promise.all(imgs.map(img => img.decode()))")
    initial = page.evaluate("localStorage.getItem('engquiz.state.v1')")
    for index in range(5):
        items.nth(index).click()
        video = page.locator("video")
        page.wait_for_function("document.querySelector('video')?.readyState >= 1")
        result = video.evaluate(r"""v => {
          const [en, both] = v.textTracks;
          const cues = [...both.cues];
          en.mode = 'hidden';
          const valid = cues.every((cue, i) =>
            cue.startTime >= 0 && cue.startTime < cue.endTime &&
            cue.endTime <= v.duration + 0.05 && (!i || cue.startTime >= cues[i-1].endTime) &&
            cue.text.split('\n').length === 2 && en.cues[i].text === cue.text.split('\n')[0]);
          en.mode = 'disabled';
          return [cues.length, valid, both.mode, v.duration];
        }""")
        assert result[0] > 0 and result[1] and result[2] == "showing", result
        video.evaluate("async v => { v.muted = true; await v.play(); }")
        page.wait_for_function("document.querySelector('video').currentTime > 0.2")
        video.evaluate("v => v.pause()")
        page.get_by_role("button", name="英文", exact=True).click()
        assert video.evaluate("v=>v.textTracks[0].mode") == "showing"
        page.get_by_role("button", name="关闭字幕").click()
        assert video.evaluate("v=>[...v.textTracks].every(t=>t.mode==='disabled')")
        page.get_by_role("button", name="双语", exact=True).click()
        page.get_by_label("播放速度").select_option("0.75")
        assert video.evaluate("v => v.playbackRate") == 0.75
        for name, target in [("下一句", 1), ("重听本句", 1), ("上一句", 0)]:
            page.get_by_role("button", name=name, exact=True).click()
            page.wait_for_function("""i => {
                const v = document.querySelector('video');
                return !v.seeking && v.textTracks[1].activeCues[0] === v.textTracks[1].cues[i];
            }""", arg=target)
            video.evaluate("v=>v.pause()")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        print("PASS playback, switching, replay, seeking", index + 1, result, flush=True)
        page.get_by_role("link", name="← 视频列表").click()
    page.get_by_role("link", name="← 首页").click()
    page.locator(".hero").wait_for()
    assert page.evaluate("localStorage.getItem('engquiz.state.v1')") == initial
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=sys.argv[2] if len(sys.argv) > 2 else None)
        context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        check(context.new_page(), sys.argv[1])
        browser.close()
