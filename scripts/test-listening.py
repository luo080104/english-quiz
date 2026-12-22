"""Run the listening checks against a built preview using Python Playwright."""
import sys
from playwright.sync_api import expect, sync_playwright


def check(page, base):
    page.set_default_timeout(30000)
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
        assert result[0] > 0 and result[1] and result[2] == "hidden", result
        caption = page.locator(".listening-caption")
        expect(caption).to_be_visible()
        expect(caption.locator('[lang="en"]')).not_to_be_empty()
        expect(caption.locator('[lang="zh-CN"]')).not_to_be_empty()
        if index == 0:
            video.evaluate("v => v.currentTime = 28.99")
            expect(caption).to_contain_text("I've turned stress into the enemy")
            expect(caption).to_contain_text("我基本上把压力当成了敌人")
            video.evaluate("v => v.currentTime = 29.2")
            expect(caption).to_contain_text("但如今我改变了对压力的看法")
            video.evaluate("v => v.currentTime = 0")
        video.evaluate("async v => { v.muted = true; await v.play(); }")
        page.wait_for_function("document.querySelector('video').currentTime > 0.2")
        video.evaluate("v => v.pause()")
        page.get_by_role("button", name="英文", exact=True).click()
        expect(caption.locator('[lang="en"]')).to_be_visible()
        expect(caption.locator('[lang="zh-CN"]')).to_be_hidden()
        page.get_by_role("button", name="关闭字幕").click()
        expect(caption).to_be_hidden()
        assert video.evaluate("v=>[...v.textTracks].every(t=>t.mode==='disabled')")
        page.get_by_role("button", name="双语", exact=True).click()
        page.get_by_label("播放速度").select_option("0.75")
        assert video.evaluate("v => v.playbackRate") == 0.75
        for name, target in [("下一句", 1), ("重听本句", 1), ("上一句", 0)]:
            page.get_by_role("button", name=name, exact=True).click()
            page.wait_for_function(r"""i => {
                const v = document.querySelector('video');
                const text = document.querySelector('.listening-caption').innerText;
                const track = v.textTracks[1];
                return !v.seeking && track.cues[i].text.split('\n').every(line => text.includes(line));
            }""", arg=target)
            video.evaluate("v=>v.pause()")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        print("PASS playback, switching, replay, seeking", index + 1, result, flush=True)
        page.get_by_role("link", name="← 视频列表").click()
    page.get_by_role("link", name="← 首页").click()
    page.locator(".hero").wait_for()
    assert page.evaluate("localStorage.getItem('engquiz.state.v1')") == initial
    assert not errors, errors


def check_without_native_captions(page, base):
    page.add_init_script("Object.defineProperty(window, 'VTTCue', { value: undefined })")
    page.goto(base + "#/listening/stress")
    caption = page.locator(".listening-caption")
    expect(caption).to_contain_text("我是一名健康心理学家")
    video = page.locator("video")
    page.wait_for_function("document.querySelector('video').readyState >= 1")
    video.evaluate("v => v.currentTime = 28.99")
    expect(caption).to_contain_text("我基本上把压力当成了敌人")
    page.get_by_role("button", name="英文", exact=True).click()
    expect(caption).to_have_text("Basically, I've turned stress into the enemy.", use_inner_text=True)
    page.get_by_role("button", name="关闭字幕").click()
    expect(caption).to_be_hidden()
    page.get_by_role("button", name="双语", exact=True).click()
    video.evaluate("async v => { v.muted = true; await v.play(); }")
    expect(caption).to_contain_text("但如今我改变了对压力的看法")
    print("PASS visible bilingual text through the 28.99s pause without native captions")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=sys.argv[2] if len(sys.argv) > 2 else None)
        context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        check(context.new_page(), sys.argv[1])
        check_without_native_captions(context.new_page(), sys.argv[1])
        browser.close()
