// 화면 다듬기(저장소 소유자 결정, 2026-12-10). 실제 서비스처럼 보이게 시연 설명 문구를 걷어 내고, 화면 옆의 굵은 스크롤 막대를 없애고,
// 제목 글씨와 줄자·머리글·본문의 왼쪽과 오른쪽 끝을 한 줄에 맞춘다. 서랍·지도·가이드 버튼은 각자의 테스트 파일에서 본다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(path, import.meta.url), "utf8");
const html = read("../../app/chat_web/index.html");
const script = read("../../app/chat_web/assets/chat.js");
const styles = read("../../app/chat_web/assets/chat.css").replace(/\r\n/g, "\n").replace(/\/\*[\s\S]*?\*\//g, "");
const assetScript = read("../../scripts/prepare_brand_assets.py");

test("시연을 설명하는 문구는 화면과 사전에 없고, 실제 비밀번호를 넣지 말라는 안내만 남는다", () => {
  for (const gone of ["시연 계정으로 이수 내역을 확인해 보세요", "시연 계정 · 누르면 채워집니다", "교내 대회 출품작", "가상 학생 데이터로 동작하는 시연입니다",
    "가상 학생 데이터입니다", "국립금오공과대학교 학사 안내"]) {
    assert.equal(html.includes(gone), false, `index.html: ${gone}`);
    assert.equal(script.includes(gone), false, `chat.js: ${gone}`);
  }
  assert.doesNotMatch(html, /class="(?:login-help|site-footer-note|intro-badge)"/);
  assert.doesNotMatch(styles, /\.(?:site-footer-note|intro-badge)\b/);
  // 실제 학번과 비밀번호를 받지 않는 서비스다. 이 안내는 학생을 지키는 글이라 남긴다.
  assert.match(html, /<p class="login-safety"[^>]*>시연 전용 계정입니다\. 실제 학번이나 비밀번호를 입력하지 마세요\.<\/p>/);
  // 로그인 화면의 소개는 한 줄이다.
  assert.match(html, /<p class="intro-description">근거 조문과 함께 답하는 학사 행정 AI<\/p>/);
  assert.equal([...html.matchAll(/class="intro-description"/g)].length, 1);
});

test("제목 글씨는 그림 둘레의 여백만큼 왼쪽으로 당기고, 줄자는 글자 폭과 같다", () => {
  // 글씨 그림은 글자 둘레에 여백을 두고 자른다(prepare_brand_assets.py의 TITLE_MARGIN). chat.js가 같은 값으로 그 비율을 적는다.
  const margin = /^TITLE_MARGIN = (\d+)$/m.exec(assetScript)?.[1];
  assert.ok(margin, "TITLE_MARGIN");
  assert.equal(/^const letteringMargin = (\d+);$/m.exec(script)?.[1], margin);
  assert.match(script, /\(slot\.parentElement \?\? slot\)\.style\?\.setProperty\("--lettering-inset", \(letteringMargin \/ image\.naturalWidth\)\.toFixed\(5\)\)/);
  assert.ok(script.includes("(title|main|brand)-lettering"), "글씨 그림 세 가지(로그인 제목, 메인 제목, 머리글 이름)를 같은 방식으로 다룬다");
  for (const selector of [".title-lettering img", ".brand-lettering img"]) {
    const rule = new RegExp(`\\n${selector.replace(/\./g, "\\.")} \\{([^}]*)\\}`).exec(styles)?.[1] ?? "";
    assert.match(rule, /transform: translateX\(calc\(var\(--lettering-inset, 0\) \* -100%\)\);/, selector);
  }
  // 줄자: 눈금 21개가 스무 칸을 나눈다. 폭은 제목 폭에서 양쪽 여백을 뺀 글자 폭이라 오른쪽 끝이 글씨 밖으로 나가지 않는다.
  const ticks = /<div class="title-ticks" aria-hidden="true">((?:<i><\/i>)+)<\/div>/.exec(html)?.[1] ?? "";
  assert.equal(ticks.length / "<i></i>".length, 21);
  assert.match(styles, /\n\.title-ticks \{ display: flex; align-items: flex-end; justify-content: space-between; width: calc\(var\(--title-width\) \* \(1 - 2 \* var\(--lettering-inset, 0\)\)\); height: 13px;/);
  assert.match(styles, /\n\.title-ticks i:nth-child\(5n \+ 1\) \{ height: 13px; \}/);
  assert.doesNotMatch(styles, /\.title-ticks \{[^}]*background/);
});

test("로그인 화면은 보통 높이의 화면에서 스크롤 없이 한 화면에 들어오도록 세로 여백을 화면 높이에 맞춘다", () => {
  const content = /\n\.login-content \{([^}]*)\}/.exec(styles)?.[1] ?? "";
  assert.match(content, /padding-block: clamp\(12px, 2\.5vh, 48px\) clamp\(16px, 3\.5vh, 66px\);/);
  assert.match(content, /width: min\(1080px, calc\(100% - 2 \* var\(--pet-reserve\)\)\);/);
});

// 스크롤 위치 표시. 가짜 화면으로 setupPageScroll만 떼어 돌린다.
function scrollPage({ fine = true, view = 900, full = 2700, track = 880, scrollY = 0 } = {}) {
  class Node {
    hidden = true; attrs = new Map(); vars = new Map(); listeners = new Map(); classes = new Set(); captured = null;
    style = { setProperty: (name, value) => this.vars.set(name, value) };
    classList = { add: name => this.classes.add(name), contains: name => this.classes.has(name) };
    setAttribute(name, value) { this.attrs.set(name, String(value)); }
    removeAttribute(name) { this.attrs.delete(name); }
    addEventListener(type, callback) { this.listeners.set(type, callback); }
    fire(type, event = {}) { const full = { prevented: false, preventDefault() { this.prevented = true; }, ...event }; this.listeners.get(type)?.(full); return full; }
    setPointerCapture(id) { this.captured = id; }
  }
  const trackNode = new Node(), thumb = new Node(), root = new Node(), body = new Node();
  const state = { view, full, track, scrollY, frames: [], timers: [], observed: [], scrolled: [] };
  Object.defineProperties(root, { scrollHeight: { get: () => state.full } });
  Object.defineProperties(trackNode, { clientHeight: { get: () => state.track } });
  Object.defineProperties(thumb, { offsetHeight: { get: () => Number.parseFloat(thumb.vars.get("--page-scroll-size") ?? "40") } });
  const listeners = new Map();
  const window = {
    get innerHeight() { return state.view; }, get scrollY() { return state.scrollY; },
    matchMedia: query => ({ matches: query === "(hover: hover) and (pointer: fine)" && fine }),
    requestAnimationFrame: callback => { state.frames.push(callback); return state.frames.length; },
    addEventListener: (type, callback) => listeners.set(type, callback),
    scrollTo: options => { state.scrolled.push(options); state.scrollY = options.top; },
  };
  const document = { documentElement: root, body, querySelector: selector => ({ "#page-scroll": trackNode, "#page-scroll-thumb": thumb })[selector] ?? null };
  const start = script.indexOf("function setupPageScroll() {"), end = script.indexOf("\nsetupPageScroll();", start);
  assert.ok(start >= 0 && end > start, "setupPageScroll");
  runInNewContext(`${script.slice(start, end)}\nsetupPageScroll();`, { window, document,
    ResizeObserver: class { constructor(callback) { this.callback = callback; } observe(target) { state.observed.push({ target, callback: this.callback }); } },
    setTimeout: (callback, delay) => { state.timers.push({ callback, delay }); return state.timers.length; }, clearTimeout: () => {} });
  const frame = () => { for (const callback of state.frames.splice(0)) callback(); };
  return { state, track: trackNode, thumb, root, body, listeners, frame };
}

test("스크롤할 것이 있으면 기본 막대를 감추고 얇은 표시 막대를 화면 높이 비율대로 놓는다", () => {
  const page = scrollPage();
  assert.equal(page.root.classes.has("page-scroll-on"), true);
  page.frame();
  assert.equal(page.track.hidden, false);
  // 화면 900 / 문서 2700 → 막대 길이는 자리(880)의 3분의 1. 맨 위에서는 0에 선다.
  assert.deepEqual(Object.fromEntries(page.thumb.vars), { "--page-scroll-size": "293px", "--page-scroll-at": "0.0px" });
  // 절반을 내리면 남은 자리(880 - 293)의 절반에 선다. 스크롤하는 동안에는 짙어진다.
  page.state.scrollY = 900;
  page.listeners.get("scroll")();
  assert.equal(page.track.attrs.get("data-active"), "true");
  page.frame();
  assert.equal(page.thumb.vars.get("--page-scroll-at"), "293.5px");
  page.state.scrollY = 1800;
  page.listeners.get("scroll")();
  page.frame();
  assert.equal(page.thumb.vars.get("--page-scroll-at"), "587.0px");
  // 멈추고 0.9초가 지나면 다시 옅어진다.
  assert.equal(page.state.timers.at(-1).delay, 900);
  page.state.timers.at(-1).callback();
  assert.equal(page.track.attrs.has("data-active"), false);
  // 내용이 늘거나 창 크기가 바뀌면 다시 잰다. 한 장에 한 번만 잰다.
  assert.equal(page.state.observed[0].target, page.body);
  page.state.full = 9000;
  page.state.observed[0].callback();
  page.listeners.get("resize")();
  assert.equal(page.state.frames.length, 1);
  page.frame();
  assert.equal(page.thumb.vars.get("--page-scroll-size"), "88px");
  // 아주 긴 문서에서도 막대는 40px보다 짧아지지 않는다.
  page.state.full = 90000;
  page.listeners.get("resize")();
  page.frame();
  assert.equal(page.thumb.vars.get("--page-scroll-size"), "40px");
});

test("스크롤할 것이 없는 화면에서는 표시 막대를 숨기고, 내용이 늘면 다시 보인다", () => {
  const page = scrollPage({ view: 900, full: 900 });
  page.frame();
  assert.equal(page.track.hidden, true);
  assert.equal(page.thumb.vars.size, 0);
  assert.equal(page.root.classes.has("page-scroll-on"), true, "기본 막대는 계속 감춘다. 생겼다 없어졌다 하며 화면을 밀지 않는다");
  page.state.full = 1800;
  page.state.observed[0].callback();
  page.frame();
  assert.equal(page.track.hidden, false);
  assert.equal(page.thumb.vars.get("--page-scroll-size"), "440px");
});

test("표시 막대를 끌면 끈 거리의 비율만큼 페이지가 움직인다", () => {
  const page = scrollPage();
  page.frame();
  assert.equal(page.thumb.fire("pointermove", { clientY: 500 }).prevented, false);
  assert.deepEqual(page.state.scrolled, [], "누르지 않고 움직이면 아무 일도 없다");
  // 마우스 왼쪽 버튼만 받는다.
  page.thumb.fire("pointerdown", { button: 2, clientY: 100, pointerId: 7 });
  page.thumb.fire("pointermove", { clientY: 200 });
  assert.deepEqual(page.state.scrolled, []);
  const down = page.thumb.fire("pointerdown", { button: 0, clientY: 100, pointerId: 7 });
  assert.equal(down.prevented, true);
  assert.equal(page.thumb.captured, 7);
  // 막대가 갈 수 있는 거리는 880 - 293 = 587, 페이지는 1800. 막대를 58.7px 끌면 페이지는 180px 움직인다.
  page.thumb.fire("pointermove", { clientY: 158.7 });
  assert.equal(page.state.scrolled.length, 1);
  assert.equal(page.state.scrolled[0].behavior, "instant");
  assert.ok(Math.abs(page.state.scrolled[0].top - 180) < 0.01, String(page.state.scrolled[0].top));
  page.thumb.fire("pointerup");
  page.thumb.fire("pointermove", { clientY: 400 });
  assert.equal(page.state.scrolled.length, 1, "놓은 뒤에는 따라오지 않는다");
});

test("손가락으로 쓰는 기기와 표시 막대가 없는 문서에서는 브라우저의 기본 막대를 그대로 둔다", () => {
  const touch = scrollPage({ fine: false });
  touch.frame();
  assert.equal(touch.root.classes.has("page-scroll-on"), false);
  assert.equal(touch.track.hidden, true);
  assert.equal(touch.listeners.size, 0);
  // 문서: 표시 막대는 숨긴 채 시작하고 읽기 도구에는 알리지 않는다(스크롤 자체는 그대로 된다).
  assert.match(html, /<div class="page-scroll" id="page-scroll" aria-hidden="true" hidden><span class="page-scroll-thumb" id="page-scroll-thumb"><\/span><\/div>/);
  // 스타일: 기본 막대는 스크립트가 준비를 마친 문서(page-scroll-on)에서만 감춘다.
  assert.match(styles, /\nhtml\.page-scroll-on \{ scrollbar-width: none; \}\nhtml\.page-scroll-on::-webkit-scrollbar \{ display: none; \}/);
  assert.doesNotMatch(styles, /\n(?:html|body|:root) \{[^}]*(?:scrollbar-width|overflow(?:-y)?: hidden)/, "스크립트가 돌지 않는 문서의 스크롤을 막거나 막대를 감추지 않는다");
  assert.match(styles, /\n\.page-scroll \{ position: fixed; top: calc\(var\(--chat-header-height\) \+ 9px\); right: 3px; bottom: 6px; z-index: 22; width: 8px; pointer-events: none; \}/);
});

test("로그인 뒤 화면에도 시연·가상 표현을 남기지 않는다. 결과를 잘못 읽지 않게 하는 글만 남는다", () => {
  for (const gone of ["시연 계정으로만 들어올 수 있어요", "가상 학생을 복원하지 못했어요", "시연 계정으로 로그인한 뒤", "먼저 가상 학생을 골라 주세요",
    "가상 답변 근거", "가상 규정에서 근거를 찾지 못했어요", "가상 학생 졸업 체크", "only demo accounts", "fictional student", "(fictional)", "fictional regulations",
    "演示账号登录", "虚拟学生", "虚拟规定", "（虚拟）"]) {
    assert.equal(script.includes(gone), false, `chat.js: ${gone}`);
    assert.equal(html.includes(gone), false, `index.html: ${gone}`);
  }
  for (const kept of ["쉿, 다시 한 번 확인해 볼까요?", "로그인 정보를 불러오지 못했어요. 다시 로그인해 주세요.", "이 기능은 로그인한 뒤 쓸 수 있어요", "먼저 로그인해 주세요",
    "답변 근거", "이 질문은 규정에서 근거를 찾지 못했어요."]) {
    // 한국어 문구마다 영어·중국어 사전에 한 줄씩 있다.
    assert.equal(script.split(`"${kept}": "`).length - 1, 2, kept);
  }
  // 졸업 체크는 지어낸 이수 내역으로 계산한다. 실제 학적으로 읽지 않게 하는 글은 남긴다.
  assert.ok(script.includes("가상 이수 내역을 규칙으로 계산한 결과예요. 실제 학적 정보가 아니에요."));
});

test("안쪽 스크롤 막대는 화살표 없는 얇은 막대이고, 표준 속성은 Firefox에만 준다", () => {
  const start = styles.indexOf("@media (hover: hover) and (pointer: fine) {\n  body ::-webkit-scrollbar {");
  const section = styles.slice(start, styles.indexOf(".md-block {", start));
  assert.ok(start > 0 && section.length > 300);
  assert.match(section, /^@media \(hover: hover\) and \(pointer: fine\) \{\n  body ::-webkit-scrollbar \{ width: 10px; height: 10px; \}\n  body ::-webkit-scrollbar-button \{ display: none; \}\n/);
  assert.match(section, /\n  body ::-webkit-scrollbar-thumb \{ border: 3px solid transparent; border-radius: var\(--corner\); background: var\(--line\); background-clip: content-box; \}\n/);
  assert.match(section, /\n@supports \(-moz-appearance: none\) \{\n  body \* \{ scrollbar-width: thin; scrollbar-color: var\(--line\) transparent; \}\n\}\n/);
  // 표준 속성으로 막대 모양을 정한 곳이 따로 있으면 Chromium이 그 요소에서 화살표 막대를 다시 그린다. 막대를 아예 감추는 none만 다른 곳에 있다.
  const mapStyles = read("../../app/chat_web/assets/campus-map.css"), ringStyles = read("../../app/chat_web/assets/quick-actions.css");
  for (const sheet of [styles.replace(section, ""), mapStyles.replace(/\/\*[\s\S]*?\*\//g, ""), ringStyles]) {
    assert.doesNotMatch(sheet, /scrollbar-width\s*:(?!\s*none)|scrollbar-color\s*:/);
  }
  // 막대를 감춘 곳은 더 구체적인 규칙이라 그대로 감춰진다.
  assert.match(styles, /\n\.quicklink-track::-webkit-scrollbar \{ display: none; \}/);
});

test("브라우저 탭 그림은 같은 출처의 SVG 하나다", () => {
  assert.equal(html.split('<link rel="icon" type="image/svg+xml" href="/chat-assets/favicon.svg">').length - 1, 1);
  const icon = read("../../app/chat_web/assets/favicon.svg");
  assert.match(icon, /^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg" viewBox="0 0 64 64">/);
  assert.doesNotMatch(icon, /<script|href|url\(|<image|<foreignObject|<text|style|font/);
});

test("「수정」 버튼은 질문 말풍선 옆에 있고, 답 아래 조작 줄에는 들어가지 않는다", () => {
  const start = script.indexOf("function setupTurnActions("), setup = script.slice(start, script.indexOf("\nasync function ask(", start));
  assert.ok(start > 0 && setup.length > 1000);
  // 질문 말풍선은 차례를 만들 때부터 질문 줄에 들어가고, 버튼 줄은 그 줄 끝에 한 번 붙는다.
  assert.match(script, /\nfunction appendStoredTurn\(turn, question, answer\) \{\n  const asked = element\("div", "turn-question"\);\n  appendStoredMessage\(asked, question\);\n  turn\.append\(asked\);\n/);
  assert.match(script, /\n  const asked = element\("div", "turn-question"\);\n  asked\.append\(prompt\);\n  turn\.append\(asked, reply, element\("small", "reply-author", t\("아이오"\)\)\);\n/);
  assert.match(setup, /const tools = element\("div", "turn-actions turn-question-actions"\);\n  tools\.append\(edit\);/);
  assert.match(setup, /\n  prompt\.append\(tools\);\n/);
  assert.doesNotMatch(setup, /panel\.append\(edit\)/);
  // 버전을 넘길 때 버튼 줄은 떼지 않고 말풍선만 갈아 끼운다. 버튼을 떼었다 붙이면 초점을 잃는다.
  assert.match(setup, /if \(child !== panel && child !== status && child !== prompt\) child\.remove\(\);/);
  assert.match(setup, /\n    prompt\.children\[0\]\.remove\(\);\n    prompt\.insertBefore\(asked\.children\[0\], tools\);\n/);
  assert.match(styles, /\n\.turn-question \{\n  display: flex;\n  flex-direction: row-reverse;\n  align-items: flex-end;\n  justify-content: flex-start;\n  gap: 2px;\n  margin: 0 0 17px;\n\}\n\.turn-question\[hidden\] \{ display: none; \}\n/);
  assert.match(styles, /\n\.turn-question > \.question \{ flex: 0 1 auto; min-width: 0; max-width: min\(calc\(100% - 72px\), 530px\); margin: 0; \}\n\.turn-question > \.turn-question-actions \{ flex: none; max-width: none; margin: -6px 0; \}\n/);
});

test("그림만 있는 버튼은 마우스나 키보드 초점이 가면 이름을 보인다", () => {
  const start = styles.indexOf("  :where(.attach-button, #campus-motion-toggle, .band-button)[aria-label] { position: relative; }");
  assert.ok(start > 0);
  const section = styles.slice(styles.lastIndexOf("@media", start), styles.indexOf("\n}\n", start) + 3);
  assert.match(section, /^@media \(hover: hover\) and \(pointer: fine\) \{\n/);
  // 이름은 화면 낭독기가 읽는 aria-label 그대로다. 평소에는 감춰 두고, 마우스를 올리거나 키보드 초점이 갈 때만 보인다. 메뉴를 펼친 버튼에는 띄우지 않는다.
  assert.match(section, /\n  :where\(\.attach-button, #campus-motion-toggle, \.band-button\)\[aria-label\]::after \{\n    content: attr\(aria-label\);\n    display: none;\n    position: absolute;/);
  assert.match(section, /\n  :where\(\.attach-button, \.theme-pill, #campus-motion-toggle, #conversation-toggle\)\[aria-label\]:not\(\[aria-expanded="true"\]\):is\(:hover, :focus-visible\)::after \{ display: block; \}\n/);
  // 머리글 버튼(저장소 소유자 요청, 2026-12-20)은 이름을 감춘 폭에서만 이름표를 띄운다. 이름이 보이는 폭에서는 같은 글이 두 번 보이지 않는다.
  assert.match(section, /\n  @media \(max-width: 1279px\) \{\n    :where\(#reset, #home-button, #guide-button, #lang-button\)\[aria-label\]:not\(\[aria-expanded="true"\]\):is\(:hover, :focus-visible\)::after \{ display: block; \}\n  \}\n/);
  assert.match(section, /\n  @media \(max-width: 680px\) \{\n    :where\(#demo-login, #demo-logout\)\[aria-label\]:is\(:hover, :focus-visible\)::after \{ display: block; \}\n  \}\n/);
  // 머리글 버튼의 이름표는 버튼 아래에 뜬다. 위는 화면 밖이다.
  assert.match(styles, /\n  \.band-button\[aria-label\]::after \{ top: calc\(100% \+ 8px\); right: 0; bottom: auto; left: auto; \}\n  #conversation-toggle\[aria-label\]::after, #home-button\[aria-label\]::after \{ right: auto; left: 0; \}\n/);
  assert.match(section, /background: var\(--navy\);\n    color: var\(--white\);/);
  assert.match(section, /pointer-events: none;/);
  assert.doesNotMatch(section, /transition|animation/);
  // 이름표가 읽을 이름이 버튼에 있다.
  for (const id of ["photo-attach", "handwriting-button", "theme-button", "campus-motion-toggle", "conversation-toggle", "home-button", "reset", "guide-button", "lang-button", "demo-login", "demo-logout"]) {
    assert.match(html, new RegExp(`<button [^>]*id="${id}"[^>]* aria-label="[^"]+"`), id);
  }
});

test("좁은 화면의 채팅에서 배경 멈춤 버튼은 펫 줄 왼쪽에 있어 질문을 가리지 않는다", () => {
  const narrow = '@media (max-width: 960px) {\n  body[data-screen="main"][data-view="chat"] .campus-caption { top: auto; right: auto; bottom: 70px; left: 12px; }\n}\n' +
    '@media (max-width: 680px) {\n  body[data-screen="main"][data-view="chat"] .campus-caption { bottom: 26px; }\n}\n';
  assert.equal(styles.split(narrow).length - 1, 1);
  // 넓은 화면의 자리(머리글 아래 오른쪽)는 그대로 두고, 그 뒤에 온 규칙으로만 바꾼다.
  const wide = styles.indexOf('body[data-screen="main"][data-view="chat"] .campus-caption { top: calc(var(--chat-header-height) + 12px); right: 12px; bottom: auto; left: auto; }');
  assert.ok(wide > 0 && wide < styles.indexOf(narrow));
});

test("영어 로그인 화면의 글은 한국어와 같은 줄 수에 들어가는 길이다", () => {
  // 실제 브라우저(1911×901, 링크 카드 글 폭 118px)에서 잰 문구다. 더 길어지면 영어 로그인 화면에만 화면 스크롤이 생긴다.
  for (const [korean, english] of [["시연 전용 계정입니다. 실제 학번이나 비밀번호를 입력하지 마세요.", "Demo only. Don't enter a real student ID or password."],
    ["비교과 점수 부족", "Low activity points"], ["공지와 학교 소식", "Notices and news"], ["학습관리시스템(LMS)", "LMS"],
    ["학기 주요 날짜", "Key semester dates"], ["학생상담센터", "Counseling"], ["국제교류·어학교육", "International"],
    ["학생 커뮤니티·시간표", "Forum and timetable"]]) {
    assert.ok(script.includes(`"${korean}": "${english}",`), korean);
  }
});
