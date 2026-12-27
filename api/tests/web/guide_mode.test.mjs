// 가이드 모드(사용법 안내). 가이드 버튼을 누르면 화면 전체가 어두워지고 설명하는 요소 자리만 밝게 남는다.
// 설명 카드가 그 곁에 뜨고 「다음」으로 한 곳씩 넘어간다(저장소 소유자 결정, 2026-12-08).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("../../app/chat_web/assets/chat.js", import.meta.url), "utf8");
const html = readFileSync(new URL("../../app/chat_web/index.html", import.meta.url), "utf8");
const styles = readFileSync(new URL("../../app/chat_web/assets/chat.css", import.meta.url), "utf8").replace(/\r\n/g, "\n");

const box = (left, top, width, height) => ({ left, top, width, height, right: left + width, bottom: top + height });
// 넓은 첫 화면(1280×800)에서 보이는 요소의 자리. 머리글의 대화 목록 버튼(#conversation-toggle)은 좁은 채팅 화면에만 있다.
// + 메뉴의 + 버튼(.quick-toggle)은 다른 스크립트(quick-actions.js)가 만들므로 기본 화면에서는 뺐다. + 버튼이 있는 화면은 따로 본다.
// 지난 대화 서랍의 손잡이(#conversation-edge)는 넓은 화면의 첫 화면과 채팅 화면 모두에 있다. 단계 번호를 세는 기본 화면에서는
// + 버튼처럼 뺐고, 손잡이가 있는 화면은 「지금 화면에 보이지 않는 요소의 단계는 건너뛴다」에서 따로 본다.
// 구석의 사용법 버튼(#guide-button, 2026-12-22부터 머리글 밖)을 가리키는 마지막 단계도 같은 까닭으로 기본 화면에서 뺐다.
// 버튼 자리가 있는 화면은 「사용법 버튼이 보이면 마지막 단계가 그 버튼을 가리킨다」에서 따로 본다.
// 공지 지도(.campus-map-body), 채팅 화면의 홈 버튼(#home-button), 테크모(#pet)의 단계도 기본 화면에서 빼고 「공지 지도를 보는 법과」에서 따로 본다.
const homeBoxes = {
  ".composer-row": box(300, 200, 700, 62), "#photo-attach": box(352, 209, 44, 44),
  "#ai-mode-button": box(820, 209, 110, 44), "#feature-cards": box(100, 330, 1000, 200),
  // 화면 설정 묶음(언어·테마)은 2026-12-20부터 머리글 버튼 묶음 안에 있다(저장소 소유자 요청).
  "#main-display-settings": box(1050, 18, 100, 44), ".masthead-actions": box(1040, 16, 200, 48), "#main-site-footer": box(0, 600, 1280, 200),
};
// 손글씨 단계는 2026-12-22에 펜 버튼·필기 패드와 함께 없앴다. 펜 글씨 안내는 질문 입력 단계의 마지막 문장이다.
const homeTitles = ["질문 입력", "사진으로 묻기", "답변 모드", "기능 바로가기", "화면 설정", "새 대화·로그인", "교내 주요 사이트"];
const edgeBox = box(0, 344, 14, 112);

function page({ boxes = homeBoxes, width = 1280, height = 800, card = [360, 200], withButton = true, withTour = true, withObserver = true } = {}) {
  let document;
  class Node {
    attrs = new Map(); listeners = new Map(); vars = new Map(); hidden = false; inert = false; textContent = ""; rect = null; brought = 0;
    offsetWidth = 0; offsetHeight = 0; parentElement = null;
    style = { setProperty: (name, value) => { this.vars.set(name, value); } };
    setAttribute(name, value) { this.attrs.set(name, String(value)); }
    getAttribute(name) { return this.attrs.get(name) ?? null; }
    addEventListener(name, callback) { this.listeners.set(name, callback); }
    click() { this.listeners.get("click")?.({ target: this }); }
    focus() { document.activeElement = this; }
    getClientRects() { return this.rect ? [this.rect] : []; }
    getBoundingClientRect() { return this.rect ?? box(0, 0, 0, 0); }
    scrollIntoView(options) { this.brought += 1; this.broughtWith = options; }
  }
  const nodes = new Map();
  const make = selector => { const node = new Node(); nodes.set(selector, node); return node; };
  const button = make("#guide-button"), tour = make("#guide-tour");
  button.rect = boxes["#guide-button"] ?? null;
  tour.hidden = true;
  for (const name of ["spot", "card", "step", "title", "text", "skip", "prev", "next"]) make(`#guide-${name}`);
  [nodes.get("#guide-card").offsetWidth, nodes.get("#guide-card").offsetHeight] = card;
  for (const selector of [...Object.keys(homeBoxes), "#conversation-edge", "#conversation-toggle", ".quick-toggle", ".campus-map-body", "#home-button", "#pet"]) make(selector).rect = boxes[selector] ?? null;
  // 안내 층의 형제는 머리글·본문·바닥이다. 이미 inert인 형제(닫힌 판)는 안내가 건드리지 않아야 한다.
  const siblings = [new Node(), new Node(), new Node()];
  siblings[2].inert = true;
  tour.parentElement = { children: [...siblings, tour] };
  const listeners = { window: new Map(), document: new Map() };
  const hub = name => ({
    addEventListener: (type, callback, capture) => listeners[name].set(type, { callback, capture }),
    removeEventListener: (type, callback) => { if (listeners[name].get(type)?.callback === callback) listeners[name].delete(type); },
  });
  const scrolled = [], observers = [];
  document = { ...hub("document"), activeElement: null, body: new Node(),
    querySelector: selector => (selector === "#guide-button" && !withButton) || (selector === "#guide-tour" && !withTour) ? null : nodes.get(selector) ?? null };
  const window = { ...hub("window"), innerWidth: width, innerHeight: height, scrollBy: (x, y) => scrolled.push([x, y]) };
  const context = { document, window };
  if (withObserver) context.MutationObserver = class { constructor(callback) { this.callback = callback; } observe(target, options) { observers.push({ callback: this.callback, target, options }); } };
  const language = script.slice(0, script.indexOf("// 교내 주요 사이트 퀵링크"));
  const start = script.indexOf("// 가이드 모드(사용법 안내).");
  assert.ok(start >= 0, "가이드 모드 구현 시작 표식");
  const end = script.indexOf("// 가이드 모드 끝.", start);
  assert.ok(end > start, "가이드 모드 구현 끝 표식");
  runInNewContext(`${language}\n${script.slice(start, end)}\nsetupGuide();
    globalThis.changeLanguage = value => { uiLang = value; for (const listener of langListeners) listener(); };
    globalThis.guideSteps = guideSteps; globalThis.uiText = uiText;`, context);
  const get = selector => nodes.get(selector);
  const key = (name, extra = {}) => { const event = { key: name, prevented: false, preventDefault() { this.prevented = true; }, stopPropagation() {}, ...extra }; listeners.document.get("keydown")?.callback(event); return event; };
  return { get, button, tour, siblings, listeners, scrolled, observers, document, key, language: context.changeLanguage, steps: context.guideSteps, texts: context.uiText,
    step: () => get("#guide-step").textContent, title: () => get("#guide-title").textContent, text: () => get("#guide-text").textContent,
    vars: () => Object.fromEntries(tour.vars), next: () => get("#guide-next").click(), prev: () => get("#guide-prev").click(), skip: () => get("#guide-skip").click() };
}
const walk = app => { const seen = []; app.button.click(); while (!app.tour.hidden) { seen.push(app.title()); app.next(); } return seen; };

test("사용법 버튼은 머리글 밖, 메인 화면 머리글 바로 뒤에 있는 구석 버튼이고 사용법 안내를 연다", () => {
  // 저장소 소유자 결정(2026-12-10): 사용법 버튼은 머리글에 둔다. 화면 설정 묶음에는 언어와 테마만 있다.
  // 저장소 소유자 요청(2026-12-20): 화면 설정 묶음(언어·테마)도 입력 줄 아래에서 머리글로 옮겼다.
  // 저장소 소유자 요청(2026-12-22): 사용법은 머리글에 두지 않고 배경 멈춤 버튼처럼 화면 구석(왼쪽 위)에 둔다. 머리글 순서는 새 대화, 언어, 테마, 계정이다.
  const group = html.match(/<div id="main-display-settings"[^>]*>([\s\S]*?)<\/div>/)?.[1] ?? "";
  assert.deepEqual([...group.matchAll(/<button\b[^>]*\bid="([^"]+)"/g)].map(match => match[1]), ["lang-button", "theme-button"]);
  const actions = html.match(/<div class="masthead-actions">([\s\S]*?)<\/div>\s*<\/div>\s*<\/header>/)?.[1];
  assert.ok(actions, "머리글 버튼 줄");
  assert.deepEqual([...actions.matchAll(/<button\b[^>]*\bid="([^"]+)"/g)].map(match => match[1]),
    ["reset", "lang-button", "theme-button", "demo-login", "demo-logout"]);
  assert.match(actions, /<\/button>\s*(?:<!--[\s\S]*?-->\s*)?<div id="main-display-settings" role="group" aria-label="화면 설정">/);
  assert.doesNotMatch(html.match(/<form\b[^>]*id="composer"[\s\S]*?<\/form>/)?.[0] ?? "main-display-settings", /main-display-settings"|lang-button|theme-button/);
  // 버튼은 메인 화면 머리글이 끝난 바로 뒤, 제목 앞이다. 초점 순서가 머리글 버튼들 다음이다.
  const main = html.match(/<div id="main-screen" hidden>([\s\S]*?)<footer class="site-footer" id="main-site-footer">/)?.[1] ?? "";
  assert.match(main, /<\/header>\s*(?:<!--[\s\S]*?-->\s*)?<button\b[^>]*id="guide-button"[\s\S]*?<\/button>\s*(?:<!--[\s\S]*?-->\s*)?<section class="main-welcome"/);
  const button = html.match(/<button\b[^>]*id="guide-button"[\s\S]*?<\/button>/)?.[0];
  assert.ok(button);
  assert.match(button, /class="corner-guide"/);
  assert.match(button, /aria-haspopup="dialog"/);
  assert.match(button, /aria-expanded="false"/);
  assert.match(button, /aria-controls="guide-tour"/);
  assert.match(button, /aria-label="사용법 안내"/);
  // 켜고 끄는 버튼이 아니다. 직접 그린 학사모 그림 하나만 보이고, 이름은 aria-label과 마우스를 올리면 뜨는 이름표로 읽는다.
  assert.doesNotMatch(button, /aria-pressed/);
  assert.match(button, /^<button\b[^>]*>\s*<svg class="band-icon"[^>]*aria-hidden="true"[^>]*>(?:(?!<svg\b)[\s\S])*<\/svg><\/button>$/);
  assert.doesNotMatch(html, /guide-pill/);
  // 로그인 화면에는 가이드 버튼이 없다. 안내가 가리키는 요소가 메인 화면에만 있어서다.
  assert.equal([...html.matchAll(/id="[^"]*guide-button"/g)].length, 1);
});

test("사용법 안내는 숨긴 채 시작하고 밝게 남길 자리와 대화 상자 카드로 이뤄진다", () => {
  // 바닥은 메인 화면의 마지막 자식이어야 하므로 안내 층은 그 바로 앞에 둔다.
  const tour = html.match(/<div class="guide-tour" id="guide-tour" hidden>([\s\S]*?)<\/div>\s*<footer class="site-footer" id="main-site-footer">/)?.[1];
  assert.ok(tour, "안내 층은 메인 화면 바닥 바로 앞에 있다");
  assert.match(tour, /^\s*<div class="guide-spot" id="guide-spot"><\/div>\s*<section class="guide-card" id="guide-card" role="dialog" aria-modal="true" aria-labelledby="guide-title" aria-describedby="guide-text">/);
  // 단계 번호·제목·설명은 한 알림 구역이다. 단계를 넘기면 읽기 도구가 바뀐 글을 읽는다.
  assert.match(tour, /<div class="guide-copy" aria-live="polite">\s*<p class="guide-step" id="guide-step"><\/p>\s*<h2 class="guide-title" id="guide-title"><\/h2>\s*<p class="guide-text" id="guide-text"><\/p>\s*<\/div>/);
  assert.deepEqual([...tour.matchAll(/<button type="button" class="guide-(\w+)" id="guide-\1">([^<]+)<\/button>/g)].map(match => [match[1], match[2]]),
    [["skip", "그만 보기"], ["prev", "이전"], ["next", "다음"]]);
});

test("사진·개인정보 안내문은 화면에 늘 숨어 있고 클립 버튼과 파일 입력의 설명으로는 계속 이어져 있다", () => {
  assert.equal([...html.matchAll(/\bdata-guide\b/g)].length, 0);
  assert.match(html, /<p class="composer-hint" id="photo-hint" hidden>/);
  // 숨은 요소도 aria-describedby로는 읽힌다. 화면 낭독기 사용자는 가이드 모드를 열지 않아도 사진·개인정보 안내를 듣는다.
  assert.match(html, /id="photo-attach" aria-label="사진 첨부" aria-describedby="photo-hint"/);
  assert.match(html, /id="photo-file" accept="image\/jpeg,image\/png" aria-describedby="photo-hint" hidden>/);
  // 같은 글이 사진 단계의 설명이다.
  const hint = html.match(/id="photo-hint" hidden>([^<]+)<\/p>/)?.[1];
  assert.equal(page().steps.find(step => step.title === "사진으로 묻기").text, hint);
});

test("버튼을 누르기 전에는 안내가 닫혀 있고 화면을 건드리지 않는다", () => {
  const app = page();
  assert.equal(app.tour.hidden, true);
  assert.equal(app.button.getAttribute("aria-label"), "사용법 안내");
  assert.deepEqual(app.siblings.map(node => node.inert), [false, false, true]);
  assert.equal(app.listeners.document.size + app.listeners.window.size, 0);
  assert.equal(app.tour.vars.size, 0);
});

test("버튼을 누르면 화면을 덮고 첫 대상 자리만 밝게 남기며 카드를 그 아래에 놓는다", () => {
  const app = page();
  app.button.click();
  assert.equal(app.tour.hidden, false);
  assert.equal(app.button.getAttribute("aria-expanded"), "true");
  assert.equal(app.step(), "1 / 7");
  assert.equal(app.title(), "질문 입력");
  // 마지막 문장은 태블릿 펜 글씨 안내다. 따로 여는 필기 패드가 아니라 기기가 이 칸 안에서 글자로 바꾼다.
  assert.equal(app.text(), "궁금한 학사 규정을 문장으로 물어보세요. 답에는 근거 조문이 함께 나와요. 학번, 이름 같은 개인정보는 입력하지 마세요. "
    + "펜 입력을 지원하는 태블릿에서는 입력 칸에 펜으로 바로 써도 글자로 바뀌어요.");
  // 밝은 자리는 대상보다 사방으로 8px 넓다. 카드는 자리 아래 14px에, 자리의 가운데에 맞춰 놓는다.
  assert.deepEqual(app.vars(), { "--guide-spot-top": "192px", "--guide-spot-left": "292px", "--guide-spot-width": "716px", "--guide-spot-height": "78px",
    "--guide-card-top": "284px", "--guide-card-left": "470px" });
  // 뒤 화면은 inert가 되어 눌리지도 초점을 받지도 않는다. 초점은 「다음」으로 간다.
  assert.deepEqual(app.siblings.map(node => node.inert), [true, true, true]);
  assert.equal(app.tour.inert, false);
  assert.equal(app.document.activeElement, app.get("#guide-next"));
  assert.equal(app.get("#guide-prev").hidden, true);
  assert.equal(app.get("#guide-next").textContent, "다음");
  // 다시 눌러도 처음으로 돌아가지 않는다.
  app.next();
  app.button.click();
  assert.equal(app.step(), "2 / 7");
});

test("사용법 버튼이 보이면 마지막 단계가 그 버튼을 가리킨다", () => {
  // 저장소 소유자 요청(2026-12-22)으로 사용법 버튼이 머리글 밖 구석에 있다. 넓은 화면은 머리글 아래 왼쪽(28px, 88px)이다.
  const app = page({ boxes: { ...homeBoxes, "#guide-button": box(28, 88, 44, 44) } });
  assert.deepEqual(walk(app), [...homeTitles, "사용법 다시 보기"]);
  app.button.click();
  for (let count = 0; count < 7; count += 1) app.next();
  assert.deepEqual([app.step(), app.title(), app.text(), app.get("#guide-next").textContent],
    ["8 / 8", "사용법 다시 보기", "이 버튼을 누르면 언제든 이 안내를 다시 볼 수 있어요.", "마치기"]);
  // 밝은 자리는 버튼보다 사방으로 8px 넓다.
  assert.deepEqual([app.vars()["--guide-spot-left"], app.vars()["--guide-spot-top"], app.vars()["--guide-spot-width"], app.vars()["--guide-spot-height"]], ["20px", "80px", "60px", "60px"]);
  // 머리글 단계는 이제 새 대화와 로그인만 말한다. 사용법 버튼 이야기는 이 마지막 단계로 옮겼다.
  const masthead = app.steps.find(step => step.target.includes(".masthead-actions"));
  assert.equal(masthead.title, "새 대화·로그인");
  assert.doesNotMatch(masthead.text, /사용법/);
  app.next();
  assert.equal(app.tour.hidden, true);
  assert.equal(app.document.activeElement, app.button);
});

test("다음과 이전으로 한 곳씩 옮기고 마지막 단계의 마치기는 안내를 닫는다", () => {
  const app = page();
  assert.deepEqual(walk(app), homeTitles);
  app.button.click();
  app.next();
  assert.equal(app.get("#guide-prev").hidden, false);
  assert.deepEqual([app.step(), app.title(), app.vars()["--guide-spot-left"]], ["2 / 7", "사진으로 묻기", "344px"]);
  app.prev();
  assert.deepEqual([app.step(), app.title(), app.get("#guide-prev").hidden], ["1 / 7", "질문 입력", true]);
  app.prev();
  assert.equal(app.step(), "1 / 7", "첫 단계에서 이전은 아무것도 하지 않는다");
  for (let count = 0; count < 6; count += 1) app.next();
  assert.deepEqual([app.step(), app.title(), app.get("#guide-next").textContent], ["7 / 7", "교내 주요 사이트", "마치기"]);
  app.next();
  assert.equal(app.tour.hidden, true);
});

test("닫으면 뒤 화면을 되살리고 초점을 가이드 버튼에 돌려준다", () => {
  for (const close of [app => app.skip(), app => app.key("Escape"), app => { for (let count = 0; count < 7; count += 1) app.next(); }]) {
    const app = page();
    app.button.click();
    close(app);
    assert.equal(app.tour.hidden, true);
    assert.equal(app.button.getAttribute("aria-expanded"), "false");
    // 안내가 inert로 만든 형제만 되살린다. 원래 inert이던 형제는 그대로다.
    assert.deepEqual(app.siblings.map(node => node.inert), [false, false, true]);
    assert.equal(app.document.activeElement, app.button);
    assert.equal(app.listeners.document.size + app.listeners.window.size, 0);
    assert.equal(app.get("#guide-next").textContent, "다음");
    // 다시 열면 첫 단계부터다.
    app.button.click();
    assert.equal(app.step(), "1 / 7");
  }
});

test("지금 화면에 보이지 않는 요소의 단계는 건너뛴다", () => {
  // 넓은 채팅 화면: 기능 카드와 바닥이 없고 화면 왼쪽 끝에 지난 대화 서랍의 손잡이가 보인다.
  const { "#feature-cards": cards, "#main-site-footer": footer, ...chat } = homeBoxes;
  const wide = page({ boxes: { ...chat, "#conversation-edge": edgeBox } });
  assert.deepEqual(walk(wide), ["질문 입력", "사진으로 묻기", "답변 모드", "지난 대화", "화면 설정", "새 대화·로그인"]);
  wide.button.click();
  for (let count = 0; count < 3; count += 1) wide.next();
  assert.deepEqual([wide.step(), wide.title()], ["4 / 6", "지난 대화"]);
  assert.match(wide.text(), /^화면 왼쪽 끝에 마우스를 올리거나 이 손잡이를 누르면 지난 대화 목록이 열려요\./);
  // 밝은 자리는 손잡이보다 사방으로 8px 넓되 왼쪽은 화면 안 4px에서 자른다. 카드는 손잡이 아래, 화면 왼쪽 여백(12px)에 붙는다.
  assert.deepEqual([wide.vars()["--guide-spot-left"], wide.vars()["--guide-spot-top"], wide.vars()["--guide-spot-width"], wide.vars()["--guide-spot-height"]], ["4px", "336px", "18px", "128px"]);
  assert.deepEqual([wide.vars()["--guide-card-left"], wide.vars()["--guide-card-top"]], ["12px", "478px"]);
  // 넓은 첫 화면에도 손잡이가 있다. 기능 바로가기 다음에 같은 단계가 나온다.
  const home = page({ boxes: { ...homeBoxes, "#conversation-edge": edgeBox } });
  assert.deepEqual(walk(home), [...homeTitles.slice(0, 4), "지난 대화", ...homeTitles.slice(4)]);
  // 좁은 채팅 화면: 손잡이가 없고 머리글의 대화 목록 버튼이 보인다. 같은 제목의 단계가 그 버튼을 가리키고 설명은 버튼에 맞는 글이다.
  const narrow = page({ boxes: { ...chat, "#conversation-toggle": box(12, 16, 44, 44) } });
  assert.deepEqual(walk(narrow), ["질문 입력", "사진으로 묻기", "답변 모드", "지난 대화", "화면 설정", "새 대화·로그인"]);
  narrow.button.click();
  for (let count = 0; count < 3; count += 1) narrow.next();
  assert.deepEqual([narrow.title(), narrow.vars()["--guide-spot-width"]], ["지난 대화", "60px"], "손잡이가 없으면 대화 목록 버튼을 가리킨다");
  assert.match(narrow.text(), /^지난 대화를 다시 열어요\./);
  // 좁은 첫 화면에는 손잡이도 버튼도 없다. 지난 대화 단계는 나오지 않는다(기본 화면이 그렇다).
  assert.equal(walk(page()).includes("지난 대화"), false);
  // 가리킬 요소가 하나도 없으면 열지 않는다.
  const none = page({ boxes: {} });
  none.button.click();
  assert.equal(none.tour.hidden, true);
  assert.equal(none.button.getAttribute("aria-expanded"), null);
  assert.deepEqual(none.siblings.map(node => node.inert), [false, false, true]);
});

test("공지 지도를 보는 법과 움직이는 법, 테크모를 옮기는 법을 알려 준다", () => {
  // 저장소 소유자 지적(2026-12-27): 안내에 테크모를 옮길 수 있다는 말도, 공지 지도를 보고 돌리는 법도 없었다.
  const map = box(120, 90, 1036, 480), pet = box(1130, 640, 110, 120);
  const home = page({ boxes: { ...homeBoxes, ".campus-map-body": map, "#pet": pet, "#guide-button": box(28, 88, 44, 44) } });
  assert.deepEqual(walk(home), [...homeTitles.slice(0, 4), "공지 지도", "지도 움직이기", ...homeTitles.slice(4), "테크모", "사용법 다시 보기"]);
  home.button.click();
  for (let count = 0; count < 4; count += 1) home.next();
  assert.deepEqual([home.step(), home.title()], ["5 / 11", "공지 지도"]);
  // 말풍선을 누르면 무엇이 열리는지, 빛나는 말풍선과 별이 무엇인지, 식단이 어디 있는지 적는다.
  for (const word of [/말풍선을 누르면 그 건물의 공지와 장소 안내가 열리고/, /학생회관과 생활관에서는 식단도/, /새 공지일수록 말풍선이 밝게/, /별을 누르면 즐겨찾기에/]) assert.match(home.text(), word);
  home.next();
  assert.deepEqual([home.step(), home.title()], ["6 / 11", "지도 움직이기"]);
  for (const word of [/옆으로 끌면 돌아가요/, /\+, − 버튼을 누르거나 두 손가락으로 벌리면/, /처음 모습으로 돌아가요/]) assert.match(home.text(), word);
  // 두 단계 모두 지도 자리를 밝힌다.
  assert.deepEqual([home.vars()["--guide-spot-left"], home.vars()["--guide-spot-top"], home.vars()["--guide-spot-width"], home.vars()["--guide-spot-height"]], ["112px", "82px", "1052px", "496px"]);
  for (let count = 0; count < 4; count += 1) home.next();
  assert.deepEqual([home.step(), home.title(), home.text()], ["10 / 11", "테크모", "테크모를 끌면 원하는 자리로 옮길 수 있어요. 끌지 않고 누르면 새 대화가 열려요."]);
  assert.equal(home.vars()["--guide-spot-left"], "1122px");
  // 지도 대신 글 목록이 나온 화면에서는 지도 자리의 높이가 0이다. 지도 단계는 나오지 않는다.
  assert.deepEqual(walk(page({ boxes: { ...homeBoxes, ".campus-map-body": box(120, 90, 1036, 0) } })), homeTitles);
  // 채팅 화면에는 지도가 없다. 홈 버튼을 가리키며 지도가 첫 화면에 있다고 알려 준다.
  const { "#feature-cards": cards, "#main-site-footer": footer, ...chat } = homeBoxes;
  const talk = page({ boxes: { ...chat, "#home-button": box(24, 18, 44, 44), "#pet": pet } });
  assert.deepEqual(walk(talk), ["질문 입력", "사진으로 묻기", "답변 모드", "홈", "화면 설정", "새 대화·로그인", "테크모"]);
  talk.button.click();
  for (let count = 0; count < 3; count += 1) talk.next();
  assert.equal(talk.text(), "첫 화면으로 돌아가요. 기능 카드와 공지 지도는 첫 화면에 있어요.");
});

test("+ 버튼이 있으면 첨부·바로가기 단계가 생기고, 줄에서 숨은 클립 버튼의 단계는 + 버튼을 가리킨다", () => {
  // + 메뉴가 켜진 줄에서는 화면 폭과 상관없이 클립 버튼이 줄에서 숨는다(quick-actions.css). 사진 단계는 건너뛰지 않고 + 버튼을 가리키며 그대로 나온다.
  // 펜 버튼은 2026-12-22에 없앴으므로 숨기는 규칙에도 없다.
  const quickStyles = readFileSync(new URL("../../app/chat_web/assets/quick-actions.css", import.meta.url), "utf8").replace(/\r\n/g, "\n").replace(/\/\*[\s\S]*?\*\//g, "");
  assert.match(quickStyles, /\n\.composer-row\[data-quick-actions\] > #photo-attach \{ display: none; \}\n/);
  assert.doesNotMatch(quickStyles, /handwriting/);
  assert.doesNotMatch(quickStyles, /@media[^{]*(?:max|min)-width/);
  const { "#photo-attach": clip, ...rest } = homeBoxes;
  const wide = page({ boxes: { ...rest, ".quick-toggle": box(308, 209, 44, 44) } });
  assert.deepEqual(walk(wide), [homeTitles[0], "첨부·바로가기", ...homeTitles.slice(1)]);
  wide.button.click();
  wide.next();
  assert.deepEqual([wide.step(), wide.title(), wide.vars()["--guide-spot-left"]], ["2 / 8", "첨부·바로가기", "300px"]);
  // 설명은 + 메뉴에 실제로 있는 네 가지를 그 순서대로 적는다. 예전 이름(빠른 실행)과 예전 항목(사진 질문, BISKIT, 손글씨 입력)은 쓰지 않는다.
  assert.equal(wide.text(), "+ 버튼을 누르면 사진 첨부, 졸업 요건 진단, 비교과 추천, 학사 일정을 바로 열 수 있어요.");
  assert.equal(wide.steps.some(step => /빠른 실행|사진 질문|BISKIT을|손글씨/.test(step.title + step.text)), false);
  wide.next();
  assert.deepEqual([wide.step(), wide.title(), wide.vars()["--guide-spot-left"]], ["3 / 8", "사진으로 묻기", "300px"], "클립 버튼이 숨어 있으면 + 버튼을 가리킨다");
  assert.match(wide.text(), /개인정보가 찍힌 사진은 올리지 마세요/);
  wide.next();
  assert.deepEqual([wide.step(), wide.title()], ["4 / 8", "답변 모드"]);
  // 좁은 화면도 같다. 사진 단계를 건너뛰지 않는다.
  const narrow = page({ boxes: { ...rest, ".quick-toggle": box(20, 209, 44, 44) }, width: 390, height: 844, card: [366, 240] });
  assert.deepEqual(walk(narrow), [homeTitles[0], "첨부·바로가기", ...homeTitles.slice(1)]);
  narrow.button.click();
  narrow.next();
  narrow.next();
  assert.deepEqual([narrow.step(), narrow.title(), narrow.vars()["--guide-spot-left"]], ["3 / 8", "사진으로 묻기", "12px"]);
  assert.match(narrow.text(), /개인정보가 찍힌 사진은 올리지 마세요/);
  narrow.next();
  assert.deepEqual([narrow.step(), narrow.title()], ["4 / 8", "답변 모드"]);
  // + 메뉴 스크립트가 돌지 않아 + 버튼이 없는 줄에서는 클립 버튼이 그대로 보인다. 그때는 사진 단계가 그 버튼을 가리킨다(후보의 첫째).
  const plain = page();
  plain.button.click();
  plain.next();
  assert.deepEqual([plain.step(), plain.title(), plain.vars()["--guide-spot-left"]], ["2 / 7", "사진으로 묻기", "344px"]);
  plain.next();
  assert.deepEqual([plain.step(), plain.title()], ["3 / 7", "답변 모드"]);
});

test("카드는 자리 아래가 모자라면 위에 놓고 화면 밖으로 나가지 않는다", () => {
  const app = page();
  app.button.click();
  for (let count = 0; count < 6; count += 1) app.next();
  // 바닥은 화면 끝까지 닿는다. 밝은 자리는 화면 안 4px로 자르고 카드는 그 위에 놓는다.
  assert.deepEqual(app.vars(), { "--guide-spot-top": "592px", "--guide-spot-left": "4px", "--guide-spot-width": "1272px", "--guide-spot-height": "204px",
    "--guide-card-top": "378px", "--guide-card-left": "460px" });
  // 오른쪽 끝의 대상: 카드는 화면 오른쪽 12px 안쪽에서 멈춘다.
  app.prev();
  assert.equal(app.vars()["--guide-card-left"], `${1280 - 360 - 12}px`);
  // 오른쪽에 자리가 없는 긴 대상은 카드를 왼쪽 옆에 놓는다.
  const right = page({ boxes: { ".composer-row": box(900, 40, 360, 740) } });
  right.button.click();
  assert.deepEqual([right.vars()["--guide-card-left"], right.vars()["--guide-card-top"]], [`${892 - 14 - 360}px`, "32px"]);
  // 위아래와 양옆이 모두 모자라면 위아래 가운데 넓은 쪽 화면 끝에 붙인다.
  const tight = page({ boxes: { ".composer-row": box(20, 150, 280, 300) }, width: 320, height: 500, card: [296, 240] });
  tight.button.click();
  assert.deepEqual([tight.vars()["--guide-card-top"], tight.vars()["--guide-card-left"]], ["12px", "12px"]);
});

test("대상이 화면 밖이면 화면 안으로 들이고 카드가 들어갈 만큼만 문서를 올린다", () => {
  const boxes = { ...homeBoxes, "#feature-cards": box(100, 300, 1000, 420), "#main-site-footer": box(0, 900, 1280, 200) };
  const app = page({ boxes });
  app.button.click();
  assert.deepEqual(app.scrolled, [], "화면 안에 있고 아래에 자리가 넉넉하면 옮기지 않는다");
  for (let count = 0; count < 3; count += 1) app.next();
  // 기능 카드 묶음(아래 720px) 밑에 카드(200 + 여백 34)가 들어가려면 566px 위여야 한다. 154px 올린다.
  assert.deepEqual([app.title(), app.scrolled], ["기능 바로가기", [[0, 154]]]);
  assert.equal(app.get("#feature-cards").brought, 0);
  for (let count = 0; count < 3; count += 1) app.next();
  assert.equal(app.get("#main-site-footer").brought, 1, "화면 아래로 벗어난 바닥은 먼저 화면 안으로 들인다");
  assert.deepEqual({ ...app.get("#main-site-footer").broughtWith }, { block: "nearest", inline: "nearest" });
  // 대상 윗변이 화면 위 20px보다 올라가게는 옮기지 않는다.
  const tall = page({ boxes: { "#feature-cards": box(100, 60, 1000, 700) } });
  tall.button.click();
  assert.deepEqual(tall.scrolled, [[0, 40]]);
});

test("Esc는 닫고 좌우 화살표는 단계를 옮기며 Tab은 카드의 버튼 안에서만 돈다", () => {
  const app = page();
  app.button.click();
  const [skip, prev, next] = ["skip", "prev", "next"].map(name => app.get(`#guide-${name}`));
  assert.equal(app.listeners.document.get("keydown").capture, true);
  // 첫 단계에서는 이전이 숨어 있어 그만 보기와 다음만 돈다.
  assert.equal(app.key("Tab").prevented, true);
  assert.equal(app.document.activeElement, skip);
  app.key("Tab");
  assert.equal(app.document.activeElement, next);
  app.key("Tab", { shiftKey: true });
  assert.equal(app.document.activeElement, skip);
  assert.equal(app.key("ArrowRight").prevented, true);
  assert.equal(app.step(), "2 / 7");
  // 초점이 카드 밖에 있으면 Tab은 첫 버튼, Shift+Tab은 마지막 버튼으로 보낸다.
  app.document.activeElement = null;
  app.key("Tab", { shiftKey: true });
  assert.equal(app.document.activeElement, next);
  app.document.activeElement = null;
  app.key("Tab");
  assert.equal(app.document.activeElement, skip);
  app.key("Tab");
  assert.equal(app.document.activeElement, prev);
  app.key("ArrowLeft");
  assert.equal(app.step(), "1 / 7");
  assert.equal(app.key("a").prevented, false, "다른 글쇠는 막지 않는다");
  assert.equal(app.key("Escape").prevented, true);
  assert.equal(app.tour.hidden, true);
});

test("창 크기가 바뀌거나 화면이 움직이면 자리를 다시 재고 대상이 사라지면 닫는다", () => {
  const app = page();
  app.button.click();
  assert.equal(app.listeners.window.get("scroll").capture, true);
  app.get(".composer-row").rect = box(300, 100, 700, 62);
  app.listeners.window.get("scroll").callback();
  assert.equal(app.vars()["--guide-spot-top"], "92px");
  app.get(".composer-row").rect = box(40, 120, 300, 62);
  app.listeners.window.get("resize").callback();
  assert.deepEqual([app.vars()["--guide-spot-left"], app.vars()["--guide-spot-width"]], ["32px", "316px"]);
  app.get(".composer-row").rect = null;
  app.listeners.window.get("resize").callback();
  assert.equal(app.tour.hidden, true);
});

test("첫 화면과 채팅 화면이 바뀌면 초점을 옮기지 않고 안내를 닫는다", () => {
  const app = page();
  assert.equal(app.observers.length, 1);
  assert.equal(app.observers[0].target, app.document.body);
  assert.deepEqual(JSON.parse(JSON.stringify(app.observers[0].options)), { attributes: true, attributeFilter: ["data-view"] });
  app.button.click();
  app.observers[0].callback();
  assert.equal(app.tour.hidden, true);
  assert.equal(app.document.activeElement, app.get("#guide-next"), "초점은 화면 전환이 정한 대로 둔다");
  assert.deepEqual(app.siblings.map(node => node.inert), [false, false, true]);
  // 감시 기능이 없는 브라우저에서도 안내는 열고 닫힌다.
  const plain = page({ withObserver: false });
  plain.button.click();
  plain.skip();
  assert.equal(plain.tour.hidden, true);
});

test("버튼 이름과 열려 있는 단계의 글은 언어를 따라 바뀐다", () => {
  const app = page();
  app.button.click();
  for (const [lang, name, title, skip, next] of [["en", "How-to guide", "Ask a question", "Skip", "Next"],
    ["zh", "使用指南", "输入问题", "跳过", "下一步"], ["ko", "사용법 안내", "질문 입력", "그만 보기", "다음"]]) {
    app.language(lang);
    assert.deepEqual([app.button.getAttribute("aria-label"), app.title(), app.get("#guide-skip").textContent, app.get("#guide-next").textContent],
      [name, title, skip, next]);
    assert.equal(app.step(), "1 / 7");
    assert.equal(app.tour.hidden, false);
  }
  app.language("en");
  for (let count = 0; count < 6; count += 1) app.next();
  assert.deepEqual([app.get("#guide-prev").textContent, app.get("#guide-next").textContent], ["Back", "Done"]);
});

test("단계의 제목·설명과 카드 버튼 글은 영어·중국어 사전에 모두 있다", () => {
  const app = page();
  assert.deepEqual([...app.steps].map(step => step.title), [homeTitles[0], "첨부·바로가기", ...homeTitles.slice(1, 4), "공지 지도", "지도 움직이기", "지난 대화", "지난 대화", "홈", ...homeTitles.slice(4, 6), "내 정보", ...homeTitles.slice(6), "테크모", "사용법 다시 보기"]);
  // 로그인한 화면에만 있는 프로필 버튼을 가리킨다. 누르면 무엇을 볼 수 있는지와, 고른 것이 이 브라우저에만 남는다는 것을 알린다.
  const mine = app.steps.find(step => step.title === "내 정보");
  assert.deepEqual([...mine.target], ["#profile-button"]);
  for (const word of ["학적 정보", "성적", "졸업 요건", "비교과 성향", "즐겨찾기", "이 브라우저에만"]) assert.ok(mine.text.includes(word), word);
  // + 버튼 단계는 + 버튼만 가리키고, 사진 단계는 클립 버튼이 줄에서 숨으면 + 버튼으로 물러난다.
  const targets = title => [...app.steps.find(step => step.title === title).target];
  assert.deepEqual(["첨부·바로가기", "사진으로 묻기"].map(targets), [[".quick-toggle"], ["#photo-attach", ".quick-toggle"]]);
  // 손글씨 단계와 펜 버튼은 2026-12-22에 없앴다. 어느 단계도 없는 버튼을 가리키지 않는다.
  assert.equal(app.steps.some(step => step.title === "손글씨로 입력" || step.target.some(selector => selector.includes("handwriting"))), false);
  // 기능 카드 단계: 카드를 누르면 그 기능이 열린다고만 적는다(네 카드는 바로 기능을 부르고, 두 카드만 그 자리에 패널을 편다).
  assert.equal(app.steps.find(step => step.title === "기능 바로가기").text, "자주 쓰는 여섯 가지 기능이에요. 카드를 누르면 그 기능이 열려요.");
  assert.doesNotMatch(script, /그 자리에 기능이 펼쳐져요|"빠른 실행"/);
  // 지난 대화 단계는 둘이다. 넓은 화면의 손잡이와 좁은 채팅 화면의 대화 목록 버튼을 따로 가리키고, 한 화면에는 둘 중 하나만 보인다.
  assert.deepEqual([...app.steps].filter(step => step.title === "지난 대화").map(step => [...step.target]), [["#conversation-edge"], ["#conversation-toggle"]]);
  for (const step of app.steps) assert.ok(Array.isArray(step.target) && step.target.length > 0, step.title);
  // 버튼에 보이던 「사용법」 글자는 2026-12-22에 버튼이 아이콘만 남는 구석 버튼이 되면서 없앴다. 이름은 aria-label(사용법 안내)이다.
  const words = [...app.steps.flatMap(step => [step.title, step.text]), "사용법 안내", "그만 보기", "이전", "다음", "마치기"];
  assert.equal(Object.hasOwn(app.texts.en, "사용법"), false);
  for (const lang of ["en", "zh"]) {
    for (const word of words) {
      assert.ok(Object.hasOwn(app.texts[lang], word), `${lang}: ${word}`);
      assert.notEqual(app.texts[lang][word], word, `${lang}: ${word}`);
      assert.doesNotMatch(app.texts[lang][word], /[가-힣]/, `${lang}: ${word}`);
    }
  }
  // 설명의 숫자는 답변 모드 메뉴의 설명과 같다.
  assert.match(script, /description: t\("바로 답해요 · 보통 1~3초"\)/);
  assert.match(script, /description: t\("생각 과정을 보여 주며 꼼꼼히 답해요 · 10~30초"\)/);
  assert.match(app.steps.find(step => step.title === "답변 모드").text, /1~3초.*10~30초/);
});

test("가이드 버튼이나 안내 층이 없는 문서에서는 아무것도 하지 않는다", () => {
  for (const options of [{ withButton: false }, { withTour: false }]) {
    const app = page(options);
    app.button.click();
    assert.equal(app.tour.hidden, true);
    assert.equal(app.observers.length, 0);
    assert.deepEqual(app.siblings.map(node => node.inert), [false, false, true]);
  }
});

test("안내 층은 화면 전체를 덮고 밝은 자리의 바깥 그림자가 나머지를 어둡게 한다", () => {
  const rule = selector => styles.match(new RegExp(`(?:^|\\n)${selector.replace(/[.[\]"=]/g, "\\$&")} \\{([^}]*)\\}`))?.[1].replace(/\s+/g, " ").trim();
  assert.equal(rule(".guide-tour"), "position: fixed; inset: 0; z-index: 50;");
  // 다른 층(확인 상자 40, 메뉴 30)보다 위다. 안내 층 위에는 화면 전환 로딩 화면(60) 하나만 있다.
  const layers = [...styles.matchAll(/z-index: (\d+)/g)].map(match => Number(match[1]));
  assert.deepEqual([...new Set(layers)].sort((a, b) => b - a).slice(0, 2), [60, 50]);
  const spot = rule(".guide-spot");
  assert.match(spot, /^position: fixed; top: var\(--guide-spot-top, 0px\); left: var\(--guide-spot-left, 0px\); width: var\(--guide-spot-width, 0px\); height: var\(--guide-spot-height, 0px\);/);
  assert.match(spot, /pointer-events: none;/);
  assert.match(spot, /box-shadow: 0 0 0 3px var\(--yellow\), 0 0 0 200vmax var\(--guide-dim\);/);
  assert.match(rule(".guide-card"), /^position: fixed; top: var\(--guide-card-top, 12px\); left: var\(--guide-card-left, 12px\); width: min\(360px, calc\(100vw - 24px\)\);/);
  assert.match(rule(".guide-card"), /background: var\(--popup\); color: var\(--ink\);/);
  // 어둠은 테마와 상관없는 짙은 남색이고 뒤 화면을 70% 넘게 가린다.
  const dim = styles.match(/--guide-dim: rgba\((\d+),(\d+),(\d+),(\.\d+)\);/);
  assert.ok(dim);
  assert.equal([...styles.matchAll(/--guide-dim:/g)].length, 1);
  assert.ok(dim.slice(1, 4).every(value => Number(value) <= 40) && Number(dim[4]) >= .7);
  // 카드 버튼은 손가락으로 누를 만한 높이다.
  assert.match(rule(".guide-actions button"), /min-height: 44px;/);
  // 자리와 카드의 위치는 --guide-* 변수로만 적는다. 다른 인라인 스타일은 쓰지 않는다.
  const start = script.indexOf("// 가이드 모드(사용법 안내)."), end = script.indexOf("// 가이드 모드 끝.", start);
  assert.deepEqual([...script.slice(start, end).matchAll(/\.style\b[^;\n]*/g)].map(match => match[0]), [".style.setProperty(`--guide-${name}`, `${value}px`)"]);
});

test("화면을 시작할 때 테마 다음에 가이드 모드를 준비한다", () => {
  assert.match(script, /renderLangButtons\(\);\s*setupTheme\(\);\s*setupGuide\(\);/);
});
