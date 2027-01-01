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

test("기능을 풀어 설명하던 글은 화면과 사전에 없다: 카드·패널·교내 사이트 카드에는 이름만 남고, 질문 칸의 안내는 「질문하기」다", () => {
  // 저장소 소유자 요청(2026-12-21): 화면에 깔려 있던 설명 글을 걷어 낸다. 쓰는 법은 사용법 안내가 맡는다.
  for (const gone of [
    // 기능 카드와 패널의 설명
    "이수 내역으로 남은 졸업 조건을 계산해요", "졸업 요건 진단 결과 아래에 부족한 점수를 채울 프로그램이 함께 나와요", "포스터나 안내문 사진을 고르면 글자를 읽어 답을 찾아요",
    "궁금한 점을 적으면 근거 조문과 함께 답해요", "확인한 수강신청 일정을 날짜순으로 보여 줘요", "장소를 고르면 용도와 위치를 볼 수 있어요", "종료일이 지나지 않은 수강신청 일정을 날짜순으로 보여 줘요",
    // 패널 안에 있던 시작 버튼
    "졸업 체크 시작", "졸업 체크와 추천 보기", "사진 선택", "질문 입력하기",
    // 질문 칸의 예전 안내 글, 캠퍼스 안내 끝에 덧붙이던 줄, 입력 줄에 있던 메뉴의 예전 이름들
    "아이오에게 물어보세요", "사진만 보내도 돼요", "공식 페이지에서 다시 확인해 주세요", "빠른 실행", "첨부·바로가기",
  ]) {
    assert.equal(html.includes(gone), false, `index.html: ${gone}`);
    assert.equal(script.includes(gone), false, `chat.js: ${gone}`);
  }
  // 그 글을 담던 요소와 꾸미던 규칙도 없다. 답한 쪽의 이름표(.reply-author)는 읽기 도구만 읽는 글이라 꾸미는 규칙이 없다.
  assert.doesNotMatch(html, /class="(?:card-text|panel-text|quicklink-desc)"/);
  assert.doesNotMatch(styles, /\.(?:card-text|panel-text|quicklink-desc|reply-author)\b/);
  // 질문 칸의 안내 글은 한 낱말이고, 영어·중국어 사전에 한 줄씩 있다.
  assert.match(html, /<textarea id="question"[^>]* placeholder="질문하기"><\/textarea>/);
  assert.ok(script.includes('"질문하기": "Ask a question",') && script.includes('"질문하기": "提问",'));
  // 기능 카드는 아이콘과 이름뿐이다.
  const cards = [...html.matchAll(/<button type="button" class="card"[^>]*>([\s\S]*?)<\/button>/g)].map(match => match[1].replace(/<svg[\s\S]*?<\/svg>/g, "").replace(/<[^>]+>/g, "").trim());
  assert.deepEqual(cards, ["졸업 요건 진단", "비교과 추천", "사진으로 묻기", "규정 질문", "학사 일정", "캠퍼스 안내"]);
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
  // 졸업 요건 진단은 지어낸 이수 내역으로 계산한다. 실제 학적으로 읽지 않게 하는 글은 남긴다.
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
  const mapStyles = read("../../app/chat_web/assets/campus-map.css"), rowStyles = read("../../app/chat_web/assets/composer.css"), studentStyles = read("../../app/chat_web/assets/student.css"), handStyles = read("../../app/chat_web/assets/handwriting.css");
  for (const sheet of [styles.replace(section, ""), mapStyles.replace(/\/\*[\s\S]*?\*\//g, ""), rowStyles, studentStyles, handStyles]) {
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
  // 답 아래의 이름표(「아이오」)는 화면에 보이지 않는 글(.sr-only)이다. 글자 딱지만 남아 보이지 않게 읽기 도구에만 남긴다.
  assert.match(script, /\n  const asked = element\("div", "turn-question"\);\n  asked\.append\(prompt\);\n(?:  \/\/[^\n]*\n)?  turn\.append\(asked, reply, element\("small", "reply-author sr-only", t\("아이오"\)\)\);\n/);
  assert.doesNotMatch(script, /element\("small", "reply-author"/);
  assert.doesNotMatch(styles, /\.reply-author\b/);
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
  // 프로필 버튼은 어느 폭에서나 그림만 보이므로 늘 이름표를 띄운다.
  assert.match(section, /\n  :where\(\.attach-button, \.theme-pill, #campus-motion-toggle, #conversation-toggle, #profile-button\)\[aria-label\]:not\(\[aria-expanded="true"\]\):is\(:hover, :focus-visible\)::after \{ display: block; \}\n/);
  // 머리글 버튼(저장소 소유자 요청, 2026-12-20)은 이름을 감춘 폭에서만 이름표를 띄운다. 이름이 보이는 폭에서는 같은 글이 두 번 보이지 않는다.
  assert.match(section, /\n  @media \(max-width: 1279px\) \{\n    :where\(#reset, #home-button, #lang-button\)\[aria-label\]:not\(\[aria-expanded="true"\]\):is\(:hover, :focus-visible\)::after \{ display: block; \}\n  \}\n/);
  // 구석의 사용법 버튼(2026-12-22부터 머리글 밖)은 멈춤 버튼과 거울처럼 이름표를 버튼 아래, 왼쪽 끝에 맞춰 띄운다. 안내가 열린 동안에는 띄우지 않는다.
  assert.match(section, /\n  #guide-button\[aria-label\]::after \{\n    content: attr\(aria-label\); display: none; position: absolute; top: calc\(100% \+ 8px\); left: 0;/);
  // 좁은 채팅 화면에서는 버튼이 아래 펫 줄에 있어 이름표를 버튼 위에 띄운다.
  assert.match(section, /\n  @media \(max-width: 960px\) \{\n    body\[data-screen="main"\]\[data-view="chat"\] #guide-button\[aria-label\]::after \{ top: auto; bottom: calc\(100% \+ 8px\); \}\n  \}\n/);
  assert.match(section, /\n  #guide-button\[aria-label\]:not\(\[aria-expanded="true"\]\):is\(:hover, :focus-visible\)::after \{ display: block; \}\n/);
  assert.match(section, /\n  @media \(max-width: 680px\) \{\n    :where\(#demo-login, #demo-logout\)\[aria-label\]:is\(:hover, :focus-visible\)::after \{ display: block; \}\n  \}\n/);
  // 머리글 버튼의 이름표는 버튼 아래에 뜬다. 위는 화면 밖이다.
  assert.match(styles, /\n  \.band-button\[aria-label\]::after \{ top: calc\(100% \+ 8px\); right: 0; bottom: auto; left: auto; \}\n  #conversation-toggle\[aria-label\]::after, #home-button\[aria-label\]::after \{ right: auto; left: 0; \}\n/);
  assert.match(section, /background: var\(--navy\);\n    color: var\(--white\);/);
  assert.match(section, /pointer-events: none;/);
  assert.doesNotMatch(section, /transition|animation/);
  // 이름표가 읽을 이름이 버튼에 있다.
  for (const id of ["photo-attach", "theme-button", "campus-motion-toggle", "conversation-toggle", "home-button", "reset", "guide-button", "lang-button", "demo-login", "demo-logout"]) {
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

test("좁은 화면의 첫 화면에서 가운데 놓인 제목은 양쪽을 비워, 머리글 아래 오른쪽 끝의 배경 멈춤 버튼 밑으로 들어가지 않는다", () => {
  // 960px 이하에서는 멈춤 버튼만 머리글 아래, 화면 오른쪽 끝에서 12px 안쪽에 44px 폭으로 선다.
  assert.match(styles, /\n@media \(max-width: 960px\) \{\n  \.campus-caption \{ top: calc\(var\(--chat-header-height\) \+ 12px\); right: 12px; bottom: auto; left: auto; \}\n/);
  const button = Number(/\n#campus-motion-toggle \{[^}]*\bwidth: (\d+)px;/.exec(styles)?.[1]);
  assert.equal(button, 44);
  // 첫 화면에서는 사용법 버튼처럼 문서와 함께 올라간다. 화면에 붙박아 두었을 때는 스크롤한 뒤 공지 지도의 오른쪽 위 말풍선을 덮었다(2026-12-28).
  assert.match(styles, /\n@media \(max-width: 960px\) \{\n  #guide-button \{ position: absolute; left: 12px; \}\n\s*body\[data-screen="main"\]:not\(\[data-view="chat"\]\) \.campus-caption \{ position: absolute; \}\n/);
  // 680px 이하의 묶음: 제목 칸은 화면 양쪽에서 --pet-reserve(12px)만큼 들어오고, 제목은 그 안에서 다시 52px씩 비운다.
  assert.match(styles, /\n\.masthead-inner, \.main-welcome \{ width: min\(1080px, calc\(100% - 2 \* var\(--pet-reserve\)\)\); margin-inline: auto; \}\n/);
  const narrow = /\n@media \(max-width: 680px\) \{\n  :root \{ --pet-reserve: (\d+)px; --chat-header-height: 72px; \}\n([\s\S]*?)\n\}\n/.exec(styles);
  assert.ok(narrow, "680px 이하 묶음");
  const reserve = Number(narrow[1]);
  const pad = Number(/\n  \.main-welcome #main-title \{ padding-inline: (\d+)px; \}\n/.exec(`\n${narrow[2]}\n`)?.[1]);
  assert.equal(pad, 52);
  // 제목 글이 놓이는 칸의 오른쪽 끝(화면 끝에서 12 + 52px)은 버튼의 왼쪽 끝(화면 끝에서 12 + 44px)보다 8px 안쪽이다. 390px에서 제목 끝 글자가 버튼에 가려지던 것을 막는다.
  assert.equal(reserve + pad - (12 + button), 8);
  // 이 여백은 좁은 화면에만 준다. 넓은 화면의 제목 규칙에는 없다.
  assert.equal(styles.split("#main-title { padding-inline:").length - 1, 1);
  assert.match(styles, /\n\.main-welcome #main-title \{ margin: 0 0 12px; \}\n/);
});

test("화면 아래에 떠 있는 멈춤 버튼과 테크모는 바닥 띠의 넘김 버튼과 카드를 덮지 않는다", () => {
  // 961px 이상에서는 화면 아래 왼쪽 끝에 배경 멈춤 버튼(왼쪽 28px, 폭 44px)이, 오른쪽 끝에 테크모(오른쪽 24px에서 --pet-reserve 안쪽까지)가 떠 있다.
  // 바닥 띠의 카드 줄이 띠 폭을 다 쓰면 1280px에서 테크모가 「다음」 버튼을, 멈춤 버튼이 「이전」 버튼을 덮었다(2026-12-21에 재서 찾았다).
  // 961px 이상 묶음은 둘이다. 테크모 자리(--pet-reserve)를 정하는 쪽을 본다.
  const wide = /\n@media \(min-width: 961px\) \{\n  :root \{ --pet-reserve: (\d+)px; \}\n([\s\S]*?)\n\}\n/.exec(styles);
  assert.ok(wide, "961px 이상 묶음");
  const block = `\n${wide[2]}\n`;
  const reserve = Number(wide[1]);
  const dock = /\n  \.pet-dock \{ right: (\d+)px; width: (\d+)px; \}\n/.exec(block);
  assert.equal(reserve, 152);
  // 테크모는 화면 오른쪽 끝에서 --pet-reserve 안에 든다.
  assert.equal(Number(dock[1]) + Number(dock[2]), reserve);
  // 카드 줄은 띠 양쪽에서 --pet-reserve + 8px씩 줄인다. 상한(1072px)과 가운데 정렬은 그대로다.
  assert.match(block, /\n  \.quicklink-carousel \{ width: calc\(100% - 2 \* \(var\(--pet-reserve\) \+ 8px\)\); \}\n/);
  assert.match(styles, /\n\.quicklink-carousel \{ display: flex; align-items: center; gap: 8px; max-width: 1072px; margin: 8px auto 0; \}\n/);
  // 띠의 안쪽 여백(24px)을 더하면 카드 줄은 화면 끝에서 24 + 152 + 8 = 184px 안쪽에서 시작한다.
  // 멈춤 버튼의 오른쪽 끝(28 + 44 = 72px)과 테크모의 왼쪽 끝(152px)보다 안쪽이다.
  const footPad = Number(/\n\.site-footer \{[^}]*\bpadding: 12px (\d+)px 30px;/.exec(styles)?.[1]);
  const captionLeft = Number(/\n\.campus-caption \{ position: fixed; left: (\d+)px; bottom: \d+px;/.exec(styles)?.[1]);
  const button = Number(/\n#campus-motion-toggle \{[^}]*\bwidth: (\d+)px;/.exec(styles)?.[1]);
  assert.deepEqual([footPad, captionLeft, button], [24, 28, 44]);
  assert.ok(footPad + reserve + 8 >= captionLeft + button + 8);
  assert.ok(footPad + reserve + 8 >= reserve + 8);
  // 1464px 이상에서 테크모가 커지면(--pet-reserve 192px) 같은 식이 더 줄인다. 규칙은 한 번만 적는다.
  assert.match(styles, /\n@media \(min-width: 1464px\) \{\n  :root \{ --pet-reserve: 192px; \}\n  \.pet-dock \{ width: 168px; \}\n/);
  assert.equal(styles.split(".quicklink-carousel { width:").length - 1, 1);
  // 사진 이름표는 1600px 이상에서만 보인다. 그보다 좁으면 멈춤 버튼만 남는다. 이름표에 밀린 버튼이 본문과 바닥 띠의 왼쪽 끝을 덮었다.
  assert.match(styles, /\n@media \(max-width: 1599px\) \{\n  \.campus-caption > :not\(#campus-motion-toggle\) \{ display: none; \}\n\}\n/);
  // 이름표가 보이는 1600px에서 본문 옆 여백은 (1600 - 1080) / 2 = 260px다. 이름표(가장 긴 이름 약 150px)와 버튼을 놓아도 본문에 닿지 않는다.
  assert.ok((1600 - 1080) / 2 >= captionLeft + 150 + 12 + button + 8);
});

test("영어 로그인 화면의 글은 한국어와 같은 줄 수에 들어가는 길이다", () => {
  // 실제 브라우저(1911×901, 링크 카드 글 폭 118px)에서 잰 문구다. 더 길어지면 영어 로그인 화면에만 화면 스크롤이 생긴다.
  for (const [korean, english] of [["시연 전용 계정입니다. 실제 학번이나 비밀번호를 입력하지 마세요.", "Demo only. Don't enter a real student ID or password."],
    ["비교과 점수 부족", "Few activities"], ["학습관리시스템(LMS)", "LMS"],
    ["학생상담센터", "Counseling"], ["국제교류·어학교육", "International"]]) {
    assert.ok(script.includes(`"${korean}": "${english}",`), korean);
  }
  // 링크 카드의 설명 글은 뺐다(저장소 소유자 요청 2026-12-21). 카드에는 이름만 남아, 그 글의 영어 문구는 사전에 없다.
  for (const gone of ["공지와 학교 소식", "학기 주요 날짜", "학생 커뮤니티·시간표", "Notices and news", "Key semester dates", "Forum and timetable"]) {
    assert.equal(script.includes(`"${gone}"`), false, gone);
  }
});

test("오래된 브라우저에 없는 두 가지(Object.hasOwn, AbortSignal.timeout)는 chat.js의 맨 앞에서 채우고, 있는 브라우저의 것은 바꾸지 않는다", () => {
  // 채우기 전에는 iOS 15나 몇 해 갱신하지 않은 크롬·파이어폭스가 로그인 화면에서 멈췄다. 두 줄은 다른 어느 코드보다 앞에 있어야 한다.
  const first = script.slice(0, script.indexOf("// 화면 언어(#116)."));
  assert.deepEqual(first.replace(/\r\n/g, "\n").split("\n").filter(line => line && !line.startsWith("//")).map(line => line.split(" ??= ")[0]), ["Object.hasOwn", 'if (typeof AbortSignal === "function") AbortSignal.timeout']);
  const timers = [], old = { AbortController, AbortSignal: class {}, setTimeout: (callback, ms) => { timers.push([callback, ms]); } };
  const [own, inherited, signal] = runInNewContext(`delete Object.hasOwn;\n${first}\n[Object.hasOwn({ a: undefined }, "a"), Object.hasOwn(Object.create({ a: 1 }), "a"), AbortSignal.timeout(50)]`, old);
  assert.deepEqual([own, inherited, signal.aborted, timers.length, timers[0][1]], [true, false, false, 1, 50]);
  timers[0][0]();
  assert.equal(signal.aborted, true);
  // 요청을 끊는 기능이 아예 없는 브라우저에서도 멈추지 않는다.
  runInNewContext(`delete Object.hasOwn;\n${first}`, {});
  const now = { AbortSignal };
  assert.deepEqual([...runInNewContext(`const kept = [Object.hasOwn, AbortSignal.timeout];\n${first}\n[kept[0] === Object.hasOwn, kept[1] === AbortSignal.timeout]`, now)], [true, true]);
  // chat.js보다 먼저 실행되는 스크립트는 읽히는 동안 이 기능을 쓰지 않는다.
  const before = [...html.slice(0, html.indexOf("/chat-assets/chat.js")).matchAll(/<script src="\/chat-assets\/([\w.-]+\.js)"/g)].map(match => match[1]);
  assert.deepEqual(before, ["rich-text.js", "related-notices.js", "student-record.js", "lang-hi.js"]);
  for (const name of before) runInNewContext(`delete Object.hasOwn;\n${read(`../../app/chat_web/assets/${name}`)}`, { document: {}, window: {} });
});
