// 화면 전환 로딩 화면을 가짜 화면 객체와 가짜 시계로 확인한다. 브라우저와 서버를 띄우지 않는다.
// 학생과 서버 응답은 모두 가상 값이다. 실제 모양(로고·표식·흐려짐)은 브라우저에서 따로 본다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setImmediate } from "node:timers/promises";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8");
const script = read("assets/chat.js");
const hindi = read("assets/lang-hi.js");  // chat.js보다 먼저 받는 힌디어 사전
const html = read("index.html");
const styles = read("assets/chat.css").replace(/\/\*[\s\S]*?\*\//g, "");
const notes = readFileSync(new URL("../../../web/docs/UI_NOTES.md", import.meta.url), "utf8");

const students = [
  { id: "demo-d02", label: "가상 학생 D02", scenario: "졸업 요건에 가까움", is_fictional: true },
  { id: "demo-d03", label: "가상 학생 D03", scenario: "학점이 많이 남음", is_fictional: true },
];
const storageKey = "demo-student-id";
const lines = {
  ko: { boot: "화면을 준비하고 있어요…", main: "첫 화면을 여는 중이에요…", login: "로그인 화면을 여는 중이에요…" },
  en: { boot: "Getting things ready…", main: "Opening the home screen…", login: "Opening the sign-in screen…" },
  zh: { boot: "正在准备页面…", main: "正在打开主页…", login: "正在打开登录页面…" },
  hi: { boot: "स्क्रीन तैयार हो रही है…", main: "होम स्क्रीन खुल रही है…", login: "लॉग इन स्क्रीन खुल रही है…" },
};
const ok = payload => ({ ok: true, status: 200, json: async () => payload });
const flush = () => setImmediate();

function descendants(node) {
  return node.children.flatMap(child => child instanceof FakeElement ? [child, ...descendants(child)] : []);
}

class FakeElement {
  children = [];
  listeners = new Map();
  attributes = new Map();
  textContent = "";
  className = "";
  value = "";
  files = [];
  dataset = {};
  hidden = false;
  disabled = false;
  parent = null;

  constructor(tagName, focus) {
    this.tagName = tagName;
    this.onFocus = focus;
  }
  set innerHTML(_value) { throw new Error("서버 값을 HTML로 해석할 수 없음"); }
  append(...nodes) {
    for (const node of nodes) {
      if (node instanceof FakeElement) {
        node.remove();
        node.parent = this;
      }
      this.children.push(node);
    }
  }
  replaceChildren(...nodes) {
    for (const child of this.children) if (child instanceof FakeElement) child.parent = null;
    this.children = [];
    this.append(...nodes);
  }
  remove() {
    if (!this.parent) return;
    this.parent.children = this.parent.children.filter(child => child !== this);
    this.parent = null;
  }
  addEventListener(name, listener) { this.listeners.set(name, listener); }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  getAttribute(name) { return this.attributes.get(name) ?? null; }
  removeAttribute(name) { this.attributes.delete(name); }
  querySelectorAll(selector) {
    return descendants(this).filter(node => selector.startsWith(".")
      ? node.className.split(" ").includes(selector.slice(1))
      : node.tagName === selector);
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }
  contains(node) { return node === this || descendants(this).includes(node); }
  get parentElement() { return this.parent; }
  focus() { this.onFocus?.(this); }
  scrollIntoView() {}
}

// 문서를 연 뒤 endsAt ms에 스크립트가 끝난 화면을 만든다. 시계는 advance로만 간다.
// measurable=false는 performance가 없는 환경, timers=false는 타이머가 없는 환경, textLine=false는 안내 글 자리가 없는 문서다.
function loadPage({ endsAt = 120, saved = null, lang = null, reduced = false, measurable = true, timers: hasTimers = true, textLine = true,
  startViewTransition, listResult = () => ok({ students }), chatResult = () => ok({ session_id: "fictional-session", answered: false }) } = {}) {
  const elements = new Map();
  const requests = [];
  const timers = new Map();
  const focusHistory = [];
  const motionListeners = new Set();
  const motion = { matches: reduced, addEventListener: (event, listener) => { if (event === "change") motionListeners.add(listener); } };
  const storage = new Map(saved === null ? [] : [[storageKey, saved]]);
  let clock = endsAt;
  let nextTimer = 0;
  let focused = null;
  const create = tag => new FakeElement(tag, node => { focused = node; focusHistory.push(node); });
  const get = selector => {
    if (!elements.has(selector)) elements.set(selector, create(selector));
    return elements.get(selector);
  };
  // index.html의 처음 모양: 로그인 화면이 보이고 메인 화면은 숨어 있다. 로딩 화면은 boot 상태로 보인다.
  get("#main-screen").hidden = true;
  for (const id of ["demo-students", "demo-identity"]) get(`#${id}`).hidden = true;
  get(".demo-account").append(get("#demo-login"), get("#demo-identity"), get("#demo-students"));
  get("#demo-students").append(get("#demo-student-list"), get("#demo-notice"));
  const loader = get("#screen-loader");
  const states = [];
  loader.setAttribute = (name, value) => {
    if (name === "data-state") states.push(String(value));
    loader.attributes.set(name, String(value));
  };
  loader.attributes.set("data-state", "boot");
  const line = create("p");
  line.className = "screen-loader-text";
  line.textContent = lines.ko.boot;
  if (textLine) loader.append(line);
  const graduation = create("button");
  graduation.dataset = { action: "graduation" };
  const sessionStorage = {
    getItem: key => storage.get(key) ?? null,
    setItem(key, value) { storage.set(key, value); },
    removeItem(key) { storage.delete(key); },
  };
  const window = { matchMedia: query => query === "(prefers-reduced-motion: reduce)" ? motion : { matches: false }, sessionStorage };
  if (lang) window.localStorage = { getItem: key => key === "kumoh-chat-lang:v1" ? lang : null, setItem() {}, removeItem() {} };
  const context = {
    document: {
      body: get("body"),
      startViewTransition,
      addEventListener() {},
      querySelector: get,
      querySelectorAll: selector => selector === "[data-action]" ? [graduation] : [],
      createElement: create,
      createTextNode: value => value,
    },
    window,
    sessionStorage,
    URL,
    AbortSignal: { timeout: () => undefined },
    fetch: async (path, options = {}) => {
      requests.push({ path, options });
      if (path === "/api/v1/demo-students") return listResult();
      if (path === "/api/v1/demo-login") return ok({ student: students.find(student => `2099000${student.id.slice(-1)}` === JSON.parse(options.body).student_number) });
      return chatResult(path, options);
    },
  };
  if (measurable) context.performance = { now: () => clock };
  if (hasTimers) {
    context.setTimeout = (callback, delay) => { const id = ++nextTimer; timers.set(id, { callback, delay, due: clock + delay }); return id; };
    context.clearTimeout = id => { timers.delete(id); };
  }
  runInNewContext(hindi, context, { filename: "lang-hi.js" });
  runInNewContext(script, context, { filename: "chat.js" });
  get("#transcript").append(get("#empty"));
  const page = {
    get, loader, line, states, timers, requests, storage, focusHistory,
    get focused() { return focused; },
    get now() { return clock; },
    // 로딩 화면이 건 예약만 고른다. 로그인 축하(650ms) 같은 다른 예약과 섞이지 않게 시간으로 가른다.
    loaderTimers: () => [...timers.values()].filter(timer => timer.delay !== 650),
    // 시계를 ms만큼 돌리며 때가 된 예약을 순서대로 부른다.
    advance(ms) {
      const end = clock + ms;
      for (;;) {
        const next = [...timers].filter(([, timer]) => timer.due <= end).sort((a, b) => a[1].due - b[1].due || a[0] - b[0])[0];
        if (!next) break;
        timers.delete(next[0]);
        clock = Math.max(clock, next[1].due);
        next[1].callback();
      }
      clock = end;
    },
    setReducedMotion(matches) {
      motion.matches = matches;
      for (const listener of motionListeners) listener({ matches });
    },
    click(selector) { get(selector).listeners.get("click")({}); },
    async login(index = 0) {
      get("#student-number").value = `2099000${students[index].id.slice(-1)}`;
      get("#student-password").value = `${students[index].id}-pass`;
      get("#login-form").listeners.get("submit")({ preventDefault() {} });
      await flush();
    },
    ask() {
      get("#question").value = "가상 질문";
      get("#composer").listeners.get("submit")({ preventDefault() {} });
    },
    screen: () => get("#login-screen").hidden ? (get("#main-screen").hidden ? "none" : "main") : (get("#main-screen").hidden ? "login" : "both"),
    visible: () => loader.hidden === false,
    state: () => loader.getAttribute("data-state"),
  };
  return page;
}

// 첫 로딩이 끝나고 로딩 화면이 숨은 화면.
async function settledPage(options) {
  const page = loadPage(options);
  await flush();
  page.advance(2000);
  assert.equal(page.visible(), false);
  assert.equal(page.state(), "idle");
  page.states.length = 0;
  return page;
}

// ----- index.html -----

const loaderMarkup = /<div class="screen-loader" id="screen-loader" data-state="boot">[\s\S]*?\n {2}<\/div>\n/.exec(html)?.[0] ?? "";
const images = text => [...text.matchAll(/<img\b[^>]*>/g)].map(match => match[0]);

test("로딩 화면은 문서 맨 앞에서 보이는 채로 시작하고, 스타일은 머리에서 먼저 받는다", () => {
  assert.notEqual(loaderMarkup, "");
  // body의 첫 요소다. 앞에는 주석만 있다. 스크립트가 돌기 전에도 보이도록 hidden 없이 시작한다.
  const beforeLoader = html.slice(html.indexOf("<body>") + "<body>".length, html.indexOf(loaderMarkup));
  assert.equal(beforeLoader.replace(/<!--[\s\S]*?-->/g, "").trim(), "");
  assert.match(loaderMarkup, /^<div class="screen-loader" id="screen-loader" data-state="boot">/);
  assert.equal(html.split('id="screen-loader"').length, 2);
  for (const later of ['class="campus-backdrop"', 'id="login-screen"', 'id="main-screen"']) {
    assert.ok(html.indexOf(loaderMarkup) < html.indexOf(later), later);
  }
  // 모양은 머리에서 받는 chat.css가 정하고, 스크립트는 모두 defer라 그리기를 막지 않는다.
  const head = html.slice(0, html.indexOf("</head>"));
  assert.match(head, /<link rel="stylesheet" href="\/chat-assets\/chat\.css">/);
  for (const [tag] of html.matchAll(/<script\b[^>]*>/g)) assert.match(tag, / defer>$/);
  assert.doesNotMatch(loaderMarkup, /\sstyle=|\son\w+=/);
});

test("안내 글 한 줄만 알림으로 읽히고, 표식 세 개는 장식으로 숨긴다", () => {
  assert.match(loaderMarkup, /<p class="screen-loader-text" role="status" aria-live="polite">화면을 준비하고 있어요…<\/p>/);
  assert.equal(loaderMarkup.split('role="status"').length, 2);
  assert.equal(loaderMarkup.split("aria-live=").length, 2);
  // 층 자체에는 알림 역할을 주지 않는다. 읽을 것은 안내 글 한 줄뿐이다.
  assert.doesNotMatch(/^<div[^>]*>/.exec(loaderMarkup)[0], /role=|aria-live=/);
  assert.match(loaderMarkup, /<div class="screen-loader-marks" aria-hidden="true">(?:<span class="screen-loader-mark"><\/span>){3}<\/div>/);
  // 누를 것이 없다. 초점을 받는 요소도 없다.
  assert.doesNotMatch(loaderMarkup, /<button|<a\b|<input|tabindex/);
});

test("로고는 로그인 카드와 같은 공식 그림 두 장을 바탕 그림으로 쓰고, 스크립트를 기다리지 않고 처음부터 보인다", () => {
  assert.match(loaderMarkup, /<div class="screen-loader-brand" aria-hidden="true"><span class="screen-loader-logo logo-original"><\/span><span class="screen-loader-logo logo-reversed"><\/span><\/div>/);
  // 그림 요소를 쓰지 않는다. 문서의 그림 요소는 모두 숨긴 채 시작하는 그림 자리 안에 있고 스크립트가 받은 것을 확인한 뒤에만 보이는데,
  // 로딩 화면은 스크립트보다 먼저 보여야 한다. 바탕 그림은 받지 못해도 깨진 그림 표시가 나오지 않는다.
  assert.deepEqual(images(loaderMarkup), []);
  assert.doesNotMatch(loaderMarkup, /data-brand-slot|\shidden[\s>=]/);
  // 주소는 로그인 카드의 두 그림과 같다.
  const card = /<span class="login-brand" data-brand-slot hidden>((?:<img\b[^>]*>)+)<\/span>/.exec(html);
  assert.ok(card);
  const cardSources = images(card[1]).map(image => [/class="([^"]+)"/.exec(image)[1], /src="([^"]+)"/.exec(image)[1]]);
  assert.deepEqual(cardSources, [["logo-original", "/chat-assets/kumoh-signature.png"], ["logo-reversed", "/chat-assets/kumoh-signature-light.png"]]);
  for (const [name, source] of cardSources) assert.equal(value(first(`.screen-loader-logo.${name}`), "background-image"), `url("${source}")`);
  // 그림을 받지 못했을 때 대신 보일 학교 이름 글자는 두지 않는다. 글은 안내 한 줄뿐이다.
  const texts = [...loaderMarkup.matchAll(/>([^<]+)</g)].map(match => match[1].trim()).filter(Boolean);
  assert.deepEqual(texts, ["화면을 준비하고 있어요…"]);
  // 그림이나 다른 것으로 로고를 다시 그리지 않는다.
  assert.doesNotMatch(loaderMarkup, /<svg|<canvas|<picture/);
});

// ----- 첫 로딩 -----

test("저장된 학생이 없으면 문서를 연 지 600ms가 될 때까지 덮고, 흐려진 뒤 숨는다", async () => {
  const page = loadPage({ endsAt: 120 });
  await flush();
  // 스크립트가 넘겨받아 show가 되었다. 로그인 화면은 그 아래에 이미 그려져 있다.
  assert.deepEqual(page.states, ["show"]);
  assert.equal(page.visible(), true);
  assert.equal(page.screen(), "login");
  assert.equal(page.requests.length, 0);
  assert.deepEqual(page.loaderTimers().map(timer => timer.delay), [480]);
  page.advance(479);
  assert.equal(page.state(), "show");
  page.advance(1);
  assert.equal(page.now, 600);
  assert.equal(page.state(), "leaving");
  assert.equal(page.visible(), true);
  assert.deepEqual(page.loaderTimers().map(timer => timer.delay), [200]);
  page.advance(199);
  assert.equal(page.visible(), true);
  page.advance(1);
  assert.equal(page.visible(), false);
  assert.deepEqual(page.states, ["show", "leaving", "idle"]);
  assert.equal(page.timers.size, 0);
  // 첫 로딩에서는 글을 바꾸지 않는다. 숨을 때도 그대로라 읽기 도구가 읽을 것이 없다.
  assert.equal(page.line.textContent, lines.ko.boot);
  assert.equal(page.screen(), "login");
});

test("스크립트가 600ms보다 늦게 끝나면 기다리지 않고 바로 걷는다", async () => {
  const page = loadPage({ endsAt: 900 });
  await flush();
  assert.deepEqual(page.states, ["show", "leaving"]);
  assert.deepEqual(page.loaderTimers().map(timer => timer.delay), [200]);
  page.advance(200);
  assert.equal(page.visible(), false);
});

test("저장된 학생이 있으면 복원이 끝날 때까지 덮고, 로그인 화면을 스치지 않고 메인 화면으로 연다", async () => {
  let finish;
  const page = loadPage({ saved: "demo-d03", listResult: () => new Promise(resolve => { finish = resolve; }) });
  await flush();
  assert.deepEqual(page.requests.map(request => request.path), ["/api/v1/demo-students"]);
  // 최소 시간이 지나도 복원을 기다린다. 그동안 아래에는 로그인 화면이 있지만 이 층이 가린다.
  page.advance(3000);
  assert.equal(page.state(), "show");
  assert.equal(page.visible(), true);
  assert.equal(page.screen(), "login");
  finish(ok({ students }));
  await flush();
  // 화면은 복원과 함께 바뀌고, 그때까지 층은 보이는 채였다. 전환용 글로 바꾸지 않고 그대로 걷는다.
  assert.equal(page.screen(), "main");
  assert.equal(page.get("#demo-label").textContent, "가상 학생 D03");
  assert.equal(page.line.textContent, lines.ko.boot);
  assert.deepEqual(page.states, ["show", "leaving"]);
  assert.equal(page.visible(), true);
  page.advance(200);
  assert.equal(page.visible(), false);
  assert.equal(page.timers.size, 0);
});

test("복원이 일찍 끝나도 문서를 연 지 600ms가 될 때까지는 덮는다", async () => {
  const page = loadPage({ endsAt: 100, saved: "demo-d02" });
  await flush();
  assert.equal(page.screen(), "main");
  assert.equal(page.state(), "show");
  assert.deepEqual(page.loaderTimers().map(timer => timer.delay), [500]);
  page.advance(500);
  assert.equal(page.state(), "leaving");
  page.advance(200);
  assert.equal(page.visible(), false);
});

test("복원에 실패하면 걷고, 로그인 화면에 기존 오류 문구가 보인다", async () => {
  const page = loadPage({ endsAt: 700, saved: "demo-d02", listResult: () => { throw new Error("가상 실패"); } });
  await flush();
  assert.equal(page.screen(), "login");
  assert.match(page.get("#login-error").textContent, /로그인 정보를 불러오지 못했어요/);
  assert.deepEqual([...page.storage], [[storageKey, "demo-d02"]]);
  assert.deepEqual(page.states, ["show", "leaving"]);
  page.advance(200);
  assert.equal(page.visible(), false);
  assert.equal(page.line.textContent, lines.ko.boot);
});

test("복원 응답이 8초 넘게 오지 않으면 로그인 화면을 더 가리지 않고, 늦은 복원은 보통 전환으로 처리한다", async () => {
  let finish;
  const page = loadPage({ endsAt: 200, saved: "demo-d02", listResult: () => new Promise(resolve => { finish = resolve; }) });
  await flush();
  assert.deepEqual(page.loaderTimers().map(timer => timer.delay), [8000]);
  page.advance(7999);
  assert.equal(page.state(), "show");
  page.advance(1);
  assert.equal(page.state(), "leaving");
  page.advance(200);
  assert.equal(page.visible(), false);
  assert.equal(page.screen(), "login");
  // 늦게 온 복원은 첫 로딩이 아니다. 화면이 바뀌므로 전환용 글로 잠깐 덮는다.
  finish(ok({ students }));
  await flush();
  assert.equal(page.screen(), "main");
  assert.equal(page.visible(), true);
  assert.equal(page.state(), "show");
  assert.equal(page.line.textContent, lines.ko.main);
  page.advance(800);
  assert.equal(page.visible(), false);
});

test("스크립트가 8초 넘게 늦어 안전장치가 이미 걷은 뒤라면 다시 보이지 않는다", async () => {
  const page = loadPage({ endsAt: 9000, saved: "demo-d02" });
  assert.deepEqual(page.states, ["idle"]);
  assert.equal(page.visible(), false);
  await flush();
  assert.equal(page.screen(), "main");
  // 복원으로 화면이 바뀐 것은 보통 전환이다.
  assert.equal(page.line.textContent, lines.ko.main);
  assert.equal(page.state(), "show");
});

test("지난 시간을 잴 수 없는 환경에서는 최소 시간을 기다리지 않고, 복원은 기다린다", async () => {
  const page = loadPage({ measurable: false });
  await flush();
  assert.deepEqual(page.states, ["show", "leaving"]);
  page.advance(200);
  assert.equal(page.visible(), false);

  let finish;
  const waiting = loadPage({ measurable: false, saved: "demo-d02", listResult: () => new Promise(resolve => { finish = resolve; }) });
  await flush();
  assert.deepEqual(waiting.states, ["show"]);
  finish(ok({ students }));
  await flush();
  assert.equal(waiting.screen(), "main");
  assert.deepEqual(waiting.states, ["show", "leaving"]);
});

test("타이머가 없는 환경에서는 바로 숨기고, 화면 전환에서도 보이지 않는다", async () => {
  const page = loadPage({ timers: false });
  await flush();
  assert.equal(page.visible(), false);
  assert.deepEqual(page.states, ["show", "idle"]);
  page.click("#browse-main");
  assert.equal(page.screen(), "main");
  assert.equal(page.visible(), false);
  assert.equal(page.state(), "idle");
  assert.equal(page.line.textContent, lines.ko.boot);
});

test("안내 글 자리가 없는 문서에서는 층을 숨겨 두고 쓰지 않는다", async () => {
  const page = loadPage({ textLine: false });
  await flush();
  assert.equal(page.visible(), false);
  assert.deepEqual(page.states, []);
  assert.equal(page.timers.size, 0);
  page.click("#browse-main");
  assert.equal(page.screen(), "main");
  assert.equal(page.visible(), false);
  assert.equal(page.timers.size, 0);
});

// ----- 로그인 화면 ↔ 메인 화면 -----

test("둘러보기를 누르면 화면은 그 자리에서 바뀌고, 로딩 화면이 600ms 덮은 뒤 흐려져 숨는다", async () => {
  const page = await settledPage();
  page.click("#browse-main");
  // 화면 바꾸기는 예전처럼 같은 순간에 끝난다.
  assert.equal(page.screen(), "main");
  assert.equal(page.get("body").getAttribute("data-screen"), "main");
  assert.equal(page.visible(), true);
  assert.equal(page.state(), "show");
  assert.equal(page.line.textContent, lines.ko.main);
  assert.deepEqual(page.loaderTimers().map(timer => timer.delay), [600]);
  page.advance(599);
  assert.equal(page.state(), "show");
  page.advance(1);
  assert.equal(page.state(), "leaving");
  assert.equal(page.visible(), true);
  page.advance(200);
  assert.equal(page.visible(), false);
  assert.deepEqual(page.states, ["show", "leaving", "idle"]);
  assert.equal(page.timers.size, 0);
  // 숨을 때 글은 그대로다.
  assert.equal(page.line.textContent, lines.ko.main);
});

test("로그아웃과 머리글 로그인 버튼은 로그인 화면용 글로 덮고, 초점은 예전처럼 옮긴다", async () => {
  const page = await settledPage();
  page.click("#browse-main");
  page.advance(800);
  assert.equal(page.visible(), false);
  page.click("#demo-login");
  assert.equal(page.screen(), "login");
  assert.equal(page.visible(), true);
  assert.equal(page.line.textContent, lines.ko.login);
  assert.equal(page.focused, page.get("#student-number"));
  page.advance(800);
  assert.equal(page.visible(), false);

  // 로그인 성공: 축하 650ms 뒤 메인 화면으로 가며 초점은 프로필 버튼으로 간다. 그 순간부터 덮는다.
  await page.login();
  assert.equal(page.visible(), false);
  assert.equal(page.screen(), "login");
  page.advance(650);
  assert.equal(page.screen(), "main");
  assert.equal(page.visible(), true);
  assert.equal(page.line.textContent, lines.ko.main);
  assert.equal(page.focused, page.get("#profile-button"));
  page.advance(800);
  assert.equal(page.visible(), false);

  page.click("#demo-logout");
  assert.equal(page.screen(), "login");
  assert.equal(page.visible(), true);
  assert.equal(page.state(), "show");
  assert.equal(page.line.textContent, lines.ko.login);
  assert.equal(page.storage.size, 0);
  page.advance(800);
  assert.equal(page.visible(), false);
});

test("화면 전환 기능(View Transition)으로 메인 화면을 열 때도 화면이 바뀌는 순간에 덮는다", async () => {
  let starts = 0;
  const page = await settledPage({ startViewTransition(apply) {
    starts++;
    apply();
    return { ready: Promise.resolve(), updateCallbackDone: Promise.resolve(), finished: Promise.resolve() };
  } });
  await page.login();
  page.advance(650);
  await flush();
  assert.equal(starts, 1);
  assert.equal(page.screen(), "main");
  assert.equal(page.visible(), true);
  assert.equal(page.line.textContent, lines.ko.main);
  assert.equal(page.focusHistory.filter(node => node === page.get("#profile-button")).length, 1);
  page.advance(800);
  assert.equal(page.visible(), false);
});

test("보이는 화면이 그대로면 덮지 않고, 첫 화면↔채팅 전환과 기능 패널에서도 덮지 않는다", async () => {
  const page = await settledPage();
  // 로그인 화면에서 로그아웃 처리(같은 화면 다시 보이기).
  page.click("#demo-logout");
  assert.equal(page.screen(), "login");
  assert.equal(page.visible(), false);
  assert.equal(page.timers.size, 0);

  page.click("#browse-main");
  page.advance(800);
  page.states.length = 0;
  // 질문을 보내 채팅 화면으로 간다.
  page.ask();
  await flush();
  assert.equal(page.get("body").getAttribute("data-view"), "chat");
  assert.equal(page.visible(), false);
  assert.deepEqual(page.states, []);
  assert.ok(page.loaderTimers().every(timer => timer.delay !== 600 && timer.delay !== 200));
});

test("영어·중국어·힌디어 화면에서는 그 언어의 글로 덮는다", async () => {
  for (const lang of ["en", "zh", "hi"]) {
    const page = await settledPage({ lang });
    page.click("#browse-main");
    assert.equal(page.line.textContent, lines[lang].main, lang);
    page.advance(800);
    page.click("#demo-login");
    assert.equal(page.line.textContent, lines[lang].login, lang);
  }
  // 첫 로딩 글은 문서에 한국어로 적혀 있고, 고정 문구 번역이 사전에서 찾아 바꾼다.
  const tables = runInNewContext(`${hindi}\n${script.slice(0, script.indexOf("function trimConversations("))}\nuiText`, {});
  for (const lang of ["en", "zh", "hi"]) {
    for (const name of ["boot", "main", "login"]) assert.equal(tables[lang][lines.ko[name]], lines[lang][name], `${lang} ${name}`);
  }
  // 로딩 화면은 고정 문구 번역에서 빼지 않는다. 뺐다면 첫 로딩 글이 한국어로 남는다.
  const skip = script.slice(script.indexOf("const staticSkip = ["), script.indexOf('].join(", ")', script.indexOf("const staticSkip = [")));
  assert.doesNotMatch(skip, /screen-loader/);
});

test("움직임 줄이기 설정에서는 흐려지는 단계 없이 같은 시간 뒤 바로 숨는다", async () => {
  const boot = loadPage({ reduced: true });
  await flush();
  assert.deepEqual(boot.loaderTimers().map(timer => timer.delay), [480]);
  boot.advance(480);
  assert.deepEqual(boot.states, ["show", "idle"]);
  assert.equal(boot.visible(), false);
  assert.equal(boot.timers.size, 0);

  const page = await settledPage({ reduced: true });
  page.click("#browse-main");
  assert.equal(page.visible(), true);
  page.advance(599);
  assert.equal(page.visible(), true);
  page.advance(1);
  assert.equal(page.visible(), false);
  assert.deepEqual(page.states, ["show", "idle"]);
  assert.equal(page.timers.size, 0);

  // 덮는 도중 설정을 켜도 흐려지는 단계로 가지 않는다.
  const changed = await settledPage();
  changed.click("#browse-main");
  changed.advance(300);
  changed.setReducedMotion(true);
  changed.advance(300);
  assert.deepEqual(changed.states, ["show", "idle"]);
});

test("연달아 바뀌면 글을 바꾸고 시간을 다시 재며, 늦게 온 예약은 새 표시를 걷지 못한다", async () => {
  const page = await settledPage();
  page.click("#browse-main");
  page.advance(300);
  const [staleLeave] = page.loaderTimers();
  page.click("#demo-login");
  assert.equal(page.line.textContent, lines.ko.login);
  // 앞 예약은 지워지고 새 예약 하나만 남는다.
  assert.deepEqual(page.loaderTimers().map(timer => timer.delay), [600]);
  assert.notEqual(page.loaderTimers()[0], staleLeave);
  // 지운 예약을 직접 불러도 새 표시는 그대로다.
  staleLeave.callback();
  assert.equal(page.state(), "show");
  assert.equal(page.visible(), true);
  page.advance(599);
  assert.equal(page.state(), "show");
  page.advance(1);
  assert.equal(page.state(), "leaving");

  // 흐려지는 도중 다시 바뀌면 처음부터 다시 보인다. 앞서 건 숨김 예약은 새 표시를 숨기지 못한다.
  const [staleHide] = page.loaderTimers();
  assert.equal(staleHide.delay, 200);
  page.click("#browse-main");
  assert.equal(page.state(), "show");
  assert.equal(page.line.textContent, lines.ko.main);
  staleHide.callback();
  assert.equal(page.visible(), true);
  assert.equal(page.state(), "show");
  page.advance(600);
  assert.equal(page.state(), "leaving");
  page.advance(200);
  assert.equal(page.visible(), false);
  assert.equal(page.timers.size, 0);
});

test("첫 로딩 중에 화면이 바뀌어도 글과 예약을 건드리지 않고, 첫 로딩이 끝난 뒤의 전환부터 글을 바꾼다", async () => {
  let finish;
  const page = loadPage({ saved: "demo-d02", listResult: () => new Promise(resolve => { finish = resolve; }) });
  await flush();
  // 복원을 기다리는 동안 키보드로 둘러보기를 누른 경우. 화면은 바뀌지만 층은 첫 로딩 그대로다.
  page.click("#browse-main");
  assert.equal(page.screen(), "main");
  assert.equal(page.line.textContent, lines.ko.boot);
  assert.deepEqual(page.states, ["show"]);
  assert.deepEqual(page.loaderTimers().map(timer => timer.delay), [8000]);
  // 둘러보기가 복원을 물렸으므로 늦은 응답은 학생을 되살리지 않는다. 첫 로딩은 그래도 끝난다.
  finish(ok({ students }));
  await flush();
  assert.equal(page.get("#demo-identity").hidden, true);
  page.advance(1000);
  assert.equal(page.visible(), false);
  page.click("#demo-login");
  assert.equal(page.line.textContent, lines.ko.login);
});

// ----- chat.css -----

const split = text => [...text.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => [
  selector.replace(/\s+/g, " ").trim(),
  body.replace(/\s+/g, " ").trim(),
]);
const calmBlock = /@media \(prefers-reduced-motion: reduce\) \{([\s\S]*?)\n\}/g;
const rules = split(styles);
const loaderRules = rules.filter(([selector]) => selector.includes("screen-loader"));
const calmRules = [...styles.matchAll(calmBlock)].flatMap(match => split(match[1]));
// 보통 때의 규칙만 찾는다. 움직임 줄이기 묶음은 파일에서 더 앞에 있어, 빼지 않으면 같은 이름의 끄는 규칙이 먼저 잡힌다.
const usualRules = split(styles.replace(calmBlock, ""));
const first = selector => usualRules.find(([name]) => name === selector)?.[1] ?? "";
const value = (body, property) => new RegExp(`(?:^|; )${property}: ([^;]+);`).exec(body)?.[1];
// 글자 위치가 몇 겹의 중괄호 안인지 센다. 0이면 @media 같은 묶음 밖이다.
const depthAt = index => [...styles.slice(0, index)].reduce((depth, letter) => depth + (letter === "{" ? 1 : letter === "}" ? -1 : 0), 0);

test("층은 화면 전체를 덮는 불투명 면이고 다른 모든 층보다 위에서 누름을 막는다", () => {
  const layer = first(".screen-loader");
  assert.equal(value(layer, "position"), "fixed");
  assert.equal(value(layer, "inset"), "0");
  assert.equal(value(layer, "background"), "var(--bg)");
  // 바탕색은 두 테마 모두 불투명한 값이다.
  for (const [, color] of styles.matchAll(/--bg: ([^;]+);/g)) assert.match(color, /^#[0-9A-Fa-f]{6}$/);
  assert.ok([...styles.matchAll(/--bg: /g)].length >= 3);
  // 층 자신과 그 안의 어떤 규칙도 누름을 흘려보내거나 층을 비치게 하지 않는다.
  for (const [selector, body] of loaderRules) assert.doesNotMatch(body, /pointer-events|backdrop-filter/, selector);
  const layers = sheet => [...sheet.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/z-index: (-?\d+)/g)].map(match => Number(match[1]));
  const own = Number(value(layer, "z-index"));
  const others = [...layers(styles), ...layers(read("assets/composer.css")), ...layers(read("assets/student.css")), ...layers(read("assets/handwriting.css")), ...layers(read("assets/campus-map.css"))].filter(each => each !== own);
  assert.ok(own > Math.max(...others), `${own} > ${Math.max(...others)}`);
  assert.equal(layers(styles).filter(each => each === own).length, 1);
});

test("화면 전환(View Transition) 동안에도 맨 위에 그려지도록 전환 이름을 갖고, 기본 효과는 끈다", () => {
  // 이름을 가진 조각은 바탕 그림 위에 그려지는 순서대로 쌓인다. 화면이 움직이는 동안 메인 화면의 조각들(입력 줄, 테크모 등)이 이름을 가지므로
  // 이 층도 이름이 있어야 그 위에 온다. 그 조각들 가운데 층 번호를 가진 것이 있어, 이 층의 번호는 그보다 크다.
  const named = usualRules.filter(([, body]) => body.includes("view-transition-name")).map(([selector]) => selector);
  assert.ok(named.includes("body[data-chat-direction] .composer"));
  const heights = new Map(usualRules.filter(([selector, body]) => selector.startsWith("::view-transition-group(") && value(body, "z-index"))
    .flatMap(([selector, body]) => selector.split(", ").map(each => [each, Number(value(body, "z-index"))])));
  const own = heights.get("::view-transition-group(screen-loader)");
  assert.ok(heights.size > 1);
  for (const [selector, height] of heights) assert.ok(selector === "::view-transition-group(screen-loader)" || height < own, `${selector} ${height}`);
  assert.equal(named.at(-1), ".screen-loader");
  assert.equal(usualRules.filter(([selector]) => selector === ".screen-loader").at(-1)[1], "view-transition-name: screen-loader;");
  assert.equal(styles.split("view-transition-name: screen-loader").length, 2);
  // 서서히 짙어지거나 두 장이 더해져 밝아지지 않고 한 번에 덮는다.
  assert.equal(first("::view-transition-old(screen-loader), ::view-transition-new(screen-loader)"), "animation: none; mix-blend-mode: normal;");
  // 로그인 성공 때 화면을 바꾸는 코드는 그대로다. 전환 안에서 showScreen을 부르고 초점을 옮긴다.
  assert.match(script, /apply\(\) \{\s*if \(!current\(\) \|\| applied\) return;\s*applied = true;\s*showScreen\(true\);\s*(?:\/\/[^\n]*\n\s*)?\(document\.querySelector\?\.\("#profile-button"\) \?\? demoLogout\)\.focus\(\);\s*\}/);
  assert.match(script, /document\.startViewTransition\(pending\.apply\)/);
});

test("색은 기존 변수만 쓰고 새 색 값을 적지 않는다", () => {
  assert.ok(loaderRules.length >= 10);
  for (const [selector, body] of loaderRules) {
    assert.doesNotMatch(body, /#[0-9A-Fa-f]{3,8}\b|rgba?\(|hsla?\(|\b(?:white|black|transparent|currentColor)\b/, selector);
  }
  assert.equal(value(first(".screen-loader"), "color"), "var(--muted)");
  assert.equal(value(first(".screen-loader-text"), "color"), "var(--muted)");
  assert.equal(value(first(".screen-loader-mark"), "background"), "var(--accent)");
  // 쓰는 변수는 모두 :root에 이미 있던 이름이다. 로딩 화면만을 위한 변수는 만들지 않는다.
  const used = new Set(loaderRules.flatMap(([, body]) => [...body.matchAll(/var\((--[\w-]+)/g)].map(match => match[1])));
  assert.deepEqual([...used].sort(), ["--accent", "--bg", "--logo-original", "--logo-reversed", "--muted"]);
  assert.doesNotMatch(styles, /--screen-loader/);
});

test("로고에는 받침·테두리·그림자·필터·움직임을 주지 않고, 비율을 지킨 채 40px(좁은 화면 30px)로 보인다", () => {
  const logoRules = loaderRules.filter(([selector]) => /screen-loader-(?:logo|brand)/.test(selector));
  assert.deepEqual(logoRules.map(([selector]) => selector), [
    ".screen-loader-brand", ".screen-loader-logo", ".screen-loader-logo.logo-original", ".screen-loader-logo.logo-reversed",
    ".screen-loader-brand", ".screen-loader-logo",
  ]);
  for (const [selector, body] of logoRules) {
    // 바탕에는 공식 그림 한 장만 온다. 색이나 다른 그림을 깔지 않는다.
    assert.doesNotMatch(body, /background(?!-(?:image|position|size|repeat): )|border|box-shadow|filter|transform|animation|transition|opacity|padding|clip|mask|rotate|scale/, selector);
  }
  const logo = first(".screen-loader-logo");
  assert.equal(value(logo, "height"), "40px");
  assert.equal(value(logo, "aspect-ratio"), "782 / 113");
  assert.equal(value(logo, "max-width"), "100%");
  assert.equal(value(logo, "background-size"), "contain");
  assert.equal(value(logo, "background-repeat"), "no-repeat");
  assert.equal(value(logo, "background-position"), "center");
  // 테마에 맞는 한 장만 보인다(로그인 카드와 같은 변수). 보이지 않는 장은 받지 않는다.
  assert.equal(first(".screen-loader-logo.logo-original"), 'display: var(--logo-original); background-image: url("/chat-assets/kumoh-signature.png");');
  assert.equal(first(".screen-loader-logo.logo-reversed"), 'display: var(--logo-reversed); background-image: url("/chat-assets/kumoh-signature-light.png");');
  // 로고 줄은 높이를 미리 잡아, 그림을 늦게 받아도 아래 줄이 밀리지 않는다.
  assert.equal(value(first(".screen-loader-brand"), "height"), "40px");
  assert.match(styles, /@media \(max-width: 680px\) \{\s*\.screen-loader-brand \{ height: 30px; \}\s*\.screen-loader-logo \{ height: 30px; \}\s*\}/);
  // 표식은 로고와 떨어져 있다.
  assert.equal(value(first(".screen-loader-stack"), "gap"), "22px");
});

test("표식 세 개는 둥근 네모에서 원으로 바뀌었다 돌아오기를 1.2초 주기로 차례로 한다", () => {
  const mark = first(".screen-loader-mark");
  assert.equal(value(mark, "animation"), "screen-loader-morph 1.2s ease-in-out infinite");
  assert.equal(value(mark, "border-radius"), "3px");
  assert.equal(value(mark, "width"), value(mark, "height"));
  assert.equal(first(".screen-loader-mark:nth-child(2)"), "animation-delay: .2s;");
  assert.equal(first(".screen-loader-mark:nth-child(3)"), "animation-delay: .4s;");
  const steps = split(/@keyframes screen-loader-morph \{([\s\S]*?\})\s*\}/.exec(styles)[1]);
  assert.deepEqual(steps.map(([name]) => name), ["0%, 60%, 100%", "30%"]);
  // 처음과 끝은 멈춰 있을 때의 둥근 네모와 같고, 가운데서 원이 된다. 색과 자리는 바꾸지 않는다.
  assert.equal(value(steps[0][1], "border-radius"), value(mark, "border-radius"));
  assert.equal(value(steps[1][1], "border-radius"), "50%");
  for (const [name, body] of steps) assert.match(body, /^border-radius: [^;]+; transform: scale\([\d.]+\);$/, name);
  // 다른 서비스의 로딩 화면을 닮은 꼴(네모 넷의 격자, 돌린 네모, 궤도·점선)은 쓰지 않는다.
  for (const [selector, body] of loaderRules) assert.doesNotMatch(body, /rotate|dashed|dotted|grid-template|ellipse|offset-path/, selector);
});

test("걷을 때는 0.2초 흐려지고, 그 시간과 표시 시간이 스크립트의 값과 같다", () => {
  assert.equal(first('.screen-loader[data-state="leaving"]'), "animation: screen-loader-leave .2s ease-out forwards;");
  assert.match(styles, /@keyframes screen-loader-leave \{ from \{ opacity: 1; \} to \{ opacity: 0; \} \}/);
  assert.match(script, /const screenLoaderShowMs = 600;/);
  assert.match(script, /const screenLoaderLeaveMs = 200;/);
  assert.match(script, /const screenLoaderGiveUpMs = 8000;/);
  // 층의 상태는 속성으로만 바꾼다. 로딩 화면 코드는 style을 쓰지 않는다.
  const code = script.slice(script.indexOf("// 화면 전환 로딩 화면(2026-12-09)."), script.indexOf("function loginMessage("));
  assert.ok(code.length > 1000);
  assert.doesNotMatch(code, /\.style\b|classList|innerHTML/);
});

test("스크립트가 돌지 않으면 CSS만으로 8초 뒤 층이 보이지 않게 되고, 이 안전장치는 boot 상태에만 걸린다", () => {
  const failsafe = '.screen-loader[data-state="boot"]';
  // 지연 없이 10초짜리 한 번이다. 80%(8초)까지 보이고 그 뒤 끝 구간 전체가 hidden이다.
  // "8초 지연 + 0.01초"는 브라우저의 소수 계산 오차로 진행률이 1에 닿지 못해 숨겨지지 않았다(실제 브라우저에서 확인). 그 꼴로 돌아가지 않는다.
  assert.equal(first(failsafe), "animation: screen-loader-failsafe 10s linear forwards;");
  assert.match(styles, /@keyframes screen-loader-failsafe \{ 0%, 80% \{ visibility: visible; \} 80\.1%, 100% \{ visibility: hidden; \} \}/);
  assert.doesNotMatch(styles, /@keyframes screen-loader-failsafe \{ to \{/);
  // 조건 묶음 밖의 규칙이라 화면 크기나 설정과 상관없이 걸린다.
  assert.equal(depthAt(styles.indexOf(`${failsafe} {`)), 0);
  // 같은 선택자의 규칙은 파일 전체에 이 하나뿐이다. 뒤에서 덮어써 안전장치를 끄는 규칙이 없다.
  assert.equal(rules.filter(([selector]) => selector === failsafe).length, 1);
  // 움직임 줄이기 묶음은 안전장치를 끄지 않는다.
  assert.ok(calmRules.every(([selector]) => !selector.includes('data-state="boot"')));
  // 문서는 boot로 시작하고, 스크립트는 넘겨받은 뒤 boot로 되돌리지 않는다. 그래서 뒤의 표시에는 끼어들지 않는다.
  assert.match(loaderMarkup, /data-state="boot"/);
  assert.deepEqual([...script.matchAll(/setAttribute\("data-state", "(\w+)"\)/g)].map(match => match[1]).sort(), ["idle", "leaving", "show", "show"]);
});

test("움직임 줄이기 묶음은 표식을 멈추고 흐려짐을 없앤다", () => {
  const calm = selector => calmRules.find(([name]) => name === selector)?.[1];
  assert.equal(calm(".screen-loader-mark"), "animation: none !important;");
  assert.equal(calm('.screen-loader[data-state="leaving"]'), "animation: none !important; opacity: 0;");
  // 묶음 밖에서 움직임을 거는 로딩 화면 규칙은 안전장치를 빼고 모두 여기서 꺼진다.
  const moving = loaderRules.filter(([, body]) => /(?:^|; )animation: (?!none)/.test(body)).map(([selector]) => selector);
  assert.deepEqual(moving, [".screen-loader-mark", '.screen-loader[data-state="leaving"]', '.screen-loader[data-state="boot"]']);
  for (const [selector, body] of loaderRules) assert.doesNotMatch(body, /(?:^|; )transition(?:-[a-z]+)?: /, selector);
});

// ----- UI_NOTES.md -----

test("설계 문서에 로딩 화면 장이 있고 시간·안전장치·출처를 적는다", () => {
  const start = notes.indexOf("\n## 화면 전환 로딩 화면 (2026-12-09)\n");
  assert.notEqual(start, -1);
  const chapter = notes.slice(start, notes.indexOf("\n## ", start + 4));
  for (const kept of ["#screen-loader", "data-state", "600ms", "200ms", "8초", "role=\"status\"", "움직임 줄이기",
    "화면을 준비하고 있어요…", "첫 화면을 여는 중이에요…", "로그인 화면을 여는 중이에요…",
    "Getting things ready…", "Opening the home screen…", "Opening the sign-in screen…", "正在准备页面…", "正在打开主页…", "正在打开登录页面…",
    "https://www.kumoh.ac.kr/ko/sub01_01_02_01.do", "2026-12-09", "screen_loader.test.mjs"]) {
    assert.ok(chapter.includes(kept), kept);
  }
  // 문서 규칙: 주석을 닫는 글자를 넣지 않는다.
  assert.doesNotMatch(chapter, /-->|\?>|<\/pre>/);
});
