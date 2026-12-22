import type { RouteCtx } from "../main";
import { el } from "../ui";
import stress from "../captions/stress.vtt?raw";
import sleep from "../captions/sleep.vtt?raw";
import future from "../captions/future.vtt?raw";
import storytelling from "../captions/storytelling.vtt?raw";
import vegetarian from "../captions/vegetarian.vtt?raw";

const lessons = [
  { id: "stress", title: "How to Make Stress Your Friend", speaker: "Kelly McGonigal", duration: "3:06", captions: stress },
  { id: "sleep", title: "One More Reason to Get a Good Night’s Sleep", speaker: "Jeff Iliff", duration: "2:12", captions: sleep },
  { id: "future", title: "The Psychology of Your Future Self", speaker: "Dan Gilbert", duration: "3:59", captions: future },
  { id: "storytelling", title: "The Technology of Storytelling", speaker: "Joe Sabia", duration: "3:19", captions: storytelling },
  { id: "vegetarian", title: "Why I’m a Weekday Vegetarian", speaker: "Graham Hill", duration: "3:42", captions: vegetarian },
];
const media = `${import.meta.env.BASE_URL}listening/`;

function seconds(timestamp: string): number {
  const [h, m, s] = timestamp.split(":").map(Number);
  return h * 3600 + m * 60 + s;
}

// Each local WebVTT cue contains one English line followed by its translation.
function readCaptions(text: string) {
  return text.trim().split(/\r?\n\r?\n/).slice(1).map(block => {
    const [times, english, chinese] = block.split(/\r?\n/);
    const [start, end] = times.split(" --> ").map(seconds);
    return { start, end, english, chinese };
  });
}

function header(detail: boolean) {
  return el("header", { class: "topbar" }, [
    el("a", { class: "back", href: detail ? "#/listening" : "#/" }, [detail ? "← 视频列表" : "← 首页"]),
    el("span", { class: "topbar-title" }, ["听力练习"]),
  ]);
}

export function renderListening({ app, parts }: RouteCtx): void {
  const lesson = lessons.find(item => item.id === parts[1]);
  if (!lesson) {
    app.replaceChildren(header(false), el("div", { class: "page listening-list" }, lessons.map(item =>
      el("a", { class: "listening-item", href: `#/listening/${item.id}` }, [
        el("img", { src: `${media}${item.id}.jpg`, alt: "" }),
        el("div", {}, [
          el("strong", {}, [item.title]),
          el("div", { class: "muted small" }, [`${item.speaker} · ${item.duration}`]),
        ]),
      ])
    )));
    return;
  }

  const video = el("video", {
    controls: true, playsinline: true, preload: "metadata", poster: `${media}${lesson.id}.jpg`,
    src: `${media}${lesson.id}.mp4`, "aria-label": lesson.title,
  });
  const error = el("div", { role: "alert" });
  video.addEventListener("error", () => {
    error.textContent = "视频暂时无法加载，请确认网络连接后重试。";
    error.append(el("button", { class: "nav-btn", onClick: () => video.load() }, ["重新加载"]));
  });
  video.addEventListener("loadedmetadata", () => error.replaceChildren());

  const cues = readCaptions(lesson.captions);
  const englishLine = el("div", { lang: "en" });
  const chineseLine = el("div", { lang: "zh-CN" });
  const caption = el("div", { class: "listening-caption" }, [englishLine, chineseLine]);

  // Keep the previous sentence readable through pauses, even while seeking.
  function currentIndex() {
    const next = cues.findIndex(cue => cue.start > video.currentTime + 0.001);
    return next < 0 ? cues.length - 1 : Math.max(0, next - 1);
  }
  let displayed = -1;
  function updateCaption() {
    const index = currentIndex();
    if (index === displayed) return;
    displayed = index;
    englishLine.textContent = cues[index].english;
    chineseLine.textContent = cues[index].chinese;
  }
  for (const event of ["timeupdate", "seeking", "seeked", "loadedmetadata", "pause"]) {
    video.addEventListener(event, updateCaption);
  }
  updateCaption();

  // Native fullscreen hides the page. Inline playback works without text-track support.
  const tracks: TextTrack[] = [];
  if (typeof video.addTextTrack === "function" && typeof VTTCue === "function") {
    try {
      const english = video.addTextTrack("subtitles", "English", "en");
      const bilingual = video.addTextTrack("subtitles", "中英双语", "zh");
      tracks.push(bilingual, english);
      cues.forEach((cue, index) => {
        const end = cues[index + 1]?.start ?? cue.end;
        english.addCue(new VTTCue(cue.start, end, cue.english));
        bilingual.addCue(new VTTCue(cue.start, end, cue.english + "\n" + cue.chinese));
      });
      bilingual.addEventListener("cuechange", updateCaption);
    } catch {
      // Some mobile players expose the API but reject script-created cues.
      tracks.length = 0;
    }
  }
  const modes = ["双语", "英文", "关闭字幕"];
  let mode = 0;
  let fullscreen = false;
  const modeButtons = modes.map((name, index) => el("button", {
    class: "nav-btn", onClick: () => setMode(index),
  }, [name]));
  function syncTracks() {
    tracks.forEach((track, i) => {
      if (fullscreen && mode === i) track.mode = "showing";
      else track.mode = !fullscreen && mode !== 2 && i === 0 ? "hidden" : "disabled";
    });
  }
  function setMode(index: number) {
    mode = index;
    caption.hidden = mode === 2;
    chineseLine.hidden = mode !== 0;
    modeButtons.forEach((button, i) => button.setAttribute("aria-pressed", String(i === mode)));
    syncTracks();
  }
  function setFullscreen(active: boolean) {
    fullscreen = active;
    syncTracks();
  }
  video.addEventListener("fullscreenchange", () => setFullscreen(document.fullscreenElement === video));
  video.addEventListener("webkitbeginfullscreen", () => setFullscreen(true));
  video.addEventListener("webkitendfullscreen", () => setFullscreen(false));
  setMode(0);

  function seek(offset: number) {
    const index = Math.max(0, Math.min(cues.length - 1, currentIndex() + offset));
    video.currentTime = cues[index].start;
    updateCaption();
    void video.play().catch(() => { /* Native play remains available if autoplay is blocked. */ });
  }
  const speed = el("select", { class: "nav-btn", "aria-label": "播放速度" },
    [0.75, 1, 1.25, 1.5].map(rate => el("option", { value: String(rate), selected: rate === 1 }, [`${rate}×`])));
  speed.onchange = () => { video.playbackRate = Number(speed.value); };
  video.onratechange = () => { speed.value = String(video.playbackRate); };
  app.replaceChildren(header(true), el("div", { class: "page listening-player" }, [
    el("h1", {}, [lesson.title]),
    el("p", { class: "muted small" }, [`${lesson.speaker} · ${lesson.duration}`]),
    video, caption, error,
    el("div", { class: "listen-controls" }, [...modeButtons, speed]),
    el("div", { class: "listen-controls" }, [
      el("button", { class: "nav-btn", onClick: () => seek(-1) }, ["上一句"]),
      el("button", { class: "nav-btn", onClick: () => seek(0) }, ["重听本句"]),
      el("button", { class: "nav-btn", onClick: () => seek(1) }, ["下一句"]),
    ]),
  ]));
}
