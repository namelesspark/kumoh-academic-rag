// 서버·브라우저 없이 가상 화면과 가상 응답으로 첫 화면의 기능 카드와 패널 동작을 확인한다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setImmediate } from "node:timers/promises";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8");
const script = read("assets/chat.js");
const html = read("index.html");
const styles = read("assets/chat.css");
// 카드 여섯 개의 순서는 index.html과 같다. 앞의 네 카드는 누르면 바로 그 기능을 부르고(패널이 없다),
// 뒤의 두 카드(학사 일정·캠퍼스 안내)만 카드 목록 자리에 패널을 연다.
const features = ["graduation", "biskit", "photo", "ask", "calendar", "campus"];
const [GRADUATION, BISKIT, PHOTO, ASK, CALENDAR, CAMPUS] = features.keys();
const actionCards = [GRADUATION, BISKIT, PHOTO, ASK];
const panelCards = [CALENDAR, CAMPUS];
const graduationPath = "/api/v1/graduation-demo?student_id=demo-d02";
// 졸업 요건 진단·비교과 추천 카드는 대화 영역에 자기 화면을 연다. 화면의 제목은 카드 이름과 같고, 열면 초점을 받는다.
const screenNames = new Map([[GRADUATION, "졸업 요건 진단"], [BISKIT, "비교과 추천"]]);
function assertScreenTitle(node, index) {
  assert.equal(node?.tagName, "H2");
  assert.equal(node.attributes.has("data-panel-title"), true);
  assert.equal(node.tabIndex, -1);
  assert.equal(node.children.at(-1).textContent, screenNames.get(index));
}

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

function loadPage({ transition, reduced = false, legacy = false, legacyMotion = false, abort = false, now = "2027-02-10T03:00:00Z" } = {}) {
  let focused;
  const focusCalls = [];
  // 초점을 받는 순간에 잠겨 있었는지 적는다. 브라우저는 잠긴 버튼에 초점을 주지 않는다.
  const focusLocked = [];
  let calm = reduced;
  // 브라우저처럼 처리기를 여러 개 받는다. 보내기 버튼 모핑(#137)도 같은 설정 변화를 듣는다.
  const motionChanges = [];
  const requests = [];
  const response = deferred();
  const responses = [response];
  const timers = new Map();
  let timerId = 0;
  class Element {
    tagName = "BUTTON";
    children = [];
    listeners = new Map();
    attributes = new Map();
    dataset = {};
    value = "";
    hidden = false;
    disabled = false;
    files = [];
    textContent = "";
    clicks = 0;
    parts = new Map();
    addEventListener(type, listener) { this.listeners.set(type, listener); }
    setAttribute(key, value) { this.attributes.set(key, String(value)); }
    removeAttribute(key) { this.attributes.delete(key); }
    // chat.js는 펼침 표시를 패널을 가진 카드(aria-controls가 있는 카드)에만 적으므로 속성이 있는지 묻는다.
    hasAttribute(key) { return this.attributes.has(key); }
    getAttribute(key) { return this.attributes.has(key) ? this.attributes.get(key) : null; }
    querySelector(selector) { return this.parts.get(selector) ?? null; }
    querySelectorAll() { return []; }
    append(...nodes) { for (const node of nodes) if (node instanceof Element) node.parent = this; this.children.push(...nodes); }
    replaceChildren(...nodes) { for (const child of this.children) if (child instanceof Element) child.parent = null; this.children = []; this.append(...nodes); }
    contains(node) { for (let at = node; at; at = at.parent) if (at === this) return true; return false; }
    remove() { if (this.parent) this.parent.children = this.parent.children.filter(node => node !== this); this.parent = null; }
    focus(options) { focused = this; focusCalls.push(this); focusLocked.push(this.disabled); this.focusOptions = options; }
    click() { this.clicks++; this.listeners.get("click")?.({}); }
    scrollIntoView() {}
  }
  const elements = new Map();
  const cards = [];
  // 패널은 학사 일정·캠퍼스 안내 카드에만 있다. 카드 번호로 찾는다.
  const panels = new Map();
  if (!legacy) {
    for (const [index, feature] of features.entries()) {
      const card = new Element();
      card.className = "card";
      card.type = "button";
      card.dataset.feature = feature;
      cards.push(card);
      if (!panelCards.includes(index)) continue;
      card.setAttribute("aria-controls", `panel-${feature}`);
      card.setAttribute("aria-expanded", "false");
      const panel = new Element();
      panel.tagName = "SECTION";
      panel.className = "feature-panel";
      panel.dataset.panel = feature;
      panel.id = `panel-${feature}`;
      panel.hidden = true;
      panel.parts.set("[data-panel-title]", new Element());
      panel.parts.get("[data-panel-title]").tabIndex = -1;
      panel.parts.set("[data-panel-close]", new Element());
      panel.parts.set("[data-panel-content]", new Element());
      panels.set(index, panel);
    }
  }
  const document = {
    body: new Element(),
    // 언어를 바꿔 패널 글을 다시 그릴 때 초점이 어디 있었는지 본다.
    get activeElement() { return focused; },
    addEventListener() {},
    querySelector(selector) {
      if (selector === "#ai-mode-button") return null;
      if (selector === "#feature-cards" && legacy) return null;
      if (!elements.has(selector)) {
        elements.set(selector, new Element());
        if (selector === "#demo-students") elements.get(selector).hidden = true;
      }
      return elements.get(selector);
    },
    querySelectorAll(selector) {
      return ({ "[data-feature]": cards, "[data-panel]": [...panels.values()] })[selector] ?? [];
    },
    createElement: tag => { const node = new Element(); node.tagName = tag.toUpperCase(); return node; },
    createTextNode: value => value,
  };
  if (transition !== undefined) document.startViewTransition = transition;
  const context = {
    document,
    window: { matchMedia(query) {
      const isMotion = query.includes("reduced-motion");
      if (!isMotion) return { matches: false };
      let registered = false;
      const register = listener => {
        assert.equal(registered, false);
        registered = true;
        motionChanges.push(listener);
      };
      if (legacyMotion) return { matches: calm, addListener: register };
      return {
        matches: calm,
        addEventListener(type, listener) {
          assert.equal(type, "change");
          register(listener);
        },
        addListener() { assert.fail("현대식 API가 있으면 addListener를 호출하지 않는다"); },
      };
    } },
    fetch: (...args) => {
      // 학생 목록과 로그인은 화면 언어(?lang=)와 상관없이 같은 가상 학생으로 답하고, 요청 목록에 넣지 않는다.
      const bare = args[0].split("?lang=")[0];
      if (bare === "/api/v1/demo-login") return Promise.resolve({ ok: true, status: 200, json: async () => ({ student: { id: "demo-d02", label: "가상 학생 D02", scenario: "졸업 요건에 가까움", is_fictional: true } }) });
      if (bare === "/api/v1/demo-students") return Promise.resolve({ ok: true, json: async () => ({ students: [
        { id: "demo-d02", label: "가상 학생 D02", scenario: "졸업 요건에 가까움", is_fictional: true },
      ] }) });
      requests.push(args);
      const pending = responses[requests.length - 1] ?? deferred();
      responses[requests.length - 1] = pending;
      // abort를 켜면 브라우저처럼 끊긴 요청이 바로 실패한다(이미 답한 요청에는 아무 일도 없다).
      if (abort) args[1]?.signal?.addEventListener?.("abort", () => pending.reject(new DOMException("virtual abort", "AbortError")));
      return pending.promise;
    },
    Date: class extends Date {
      constructor(...args) { super(...(args.length ? args : [now])); }
      static now() { return new Date(now).getTime(); }
    },
    setTimeout: callback => { timers.set(++timerId, callback); return timerId; },
    clearTimeout: id => timers.delete(id),
    AbortSignal: { timeout: milliseconds => ({ timeoutMs: milliseconds }) },
    URL,
    ...(abort ? { AbortController } : {}),
  };
  runInNewContext(script, context);
  runInNewContext('selectedStudent = { id: "demo-d02", label: "가상 학생 D02", scenario: "졸업 요건에 가까움", is_fictional: true };', context);
  const get = selector => elements.get(selector);
  return {
    async selectStudent() {
      get("#demo-login").click();
      await setImmediate();
      get("#student-number").value = "20990002"; get("#student-password").value = "demo-d02-pass"; get("#login-form").listeners.get("submit")({ preventDefault() {} }); await setImmediate();
    },
    cards, requests, response, responses, get, timers, document, body: document.body,
    evaluate: code => runInNewContext(code, context),
    panel: index => panels.get(index),
    content: index => panels.get(index).querySelector("[data-panel-content]"),
    finish: (body, index = requests.length - 1) => responses[index].resolve({ ok: true, json: async () => body }),
    tick: () => { const pending = [...timers.values()]; timers.clear(); pending.forEach(callback => callback()); },
    focus: () => focused,
    focusCalls,
    focusLocked,
    reduce: value => { calm = value; for (const listener of motionChanges) listener({ matches: value }); },
    close: index => panels.get(index).querySelector("[data-panel-close]").click(),
  };
}

// index가 null이면 카드 목록이 보이고 두 패널이 모두 닫힌 상태다. 숫자면 그 카드의 패널만 열린 상태다.
function assertState(page, index) {
  assert.equal(page.get("#feature-cards").hidden, index !== null);
  for (const current of panelCards) {
    assert.equal(page.panel(current).hidden, current !== index);
    assert.equal(page.cards[current].attributes.get("aria-expanded"), String(current === index));
  }
}

// 카드 여섯 개의 잠금 상태. 요청 중에는 바로 기능을 부르는 네 카드만 잠긴다.
const locked = page => page.cards.map(card => card.disabled);
const lockedActions = features.map((_, index) => actionCards.includes(index));
const unlocked = features.map(() => false);

// 패널을 연 뒤 그 패널의 조회를 빈 응답으로 끝낸다. 조회가 끝나야 요청 중 잠금이 풀려 다른 기능을 부를 수 있다.
async function settlePanel(page, index) {
  page.finish(index === CALENDAR ? { events: [] } : { places: [] });
  await setImmediate();
  assert.equal(page.evaluate("busy"), false);
}

test("index.html의 카드에는 아이콘과 이름만 있고, 시작 버튼만 있던 네 패널과 설명 글은 남아 있지 않다", () => {
  // 주석은 빼고 요소만 본다.
  const markup = html.replace(/<!--[\s\S]*?-->/g, "");
  const removed = ["data-action", "card-text", "panel-text", ...actionCards.map(index => `panel-${features[index]}`)];
  for (const gone of removed) assert.equal(markup.includes(gone), false, gone);

  const cards = [...markup.matchAll(/<button type="button" class="card" data-feature="([a-z]+)"([^>]*)>([\s\S]*?)<\/button>/g)];
  assert.deepEqual(cards.map(([, feature]) => feature), features);
  for (const [index, [, feature, attributes, body]] of cards.entries()) {
    // 카드 안에는 아이콘과 이름을 담은 제목 줄 하나만 있다.
    assert.match(body.trim(), /^<span class="card-heading"><span class="feature-badge" aria-hidden="true"><svg\b[\s\S]*?<\/svg><\/span><span class="card-title">[^<]+<\/span><\/span>$/, feature);
    // 패널을 여는 두 카드만 패널을 가리킨다. 바로 기능을 부르는 카드는 펼침 상태를 알리지 않는다.
    assert.equal(attributes, panelCards.includes(index) ? ` aria-controls="panel-${feature}" aria-expanded="false"` : "", feature);
  }

  const panels = [...markup.matchAll(/<section class="feature-panel" id="panel-([a-z]+)" data-panel="([a-z]+)" aria-labelledby="panel-([a-z]+)-title" hidden>([\s\S]*?)<\/section>/g)];
  assert.deepEqual(panels.map(([, ...names]) => names.slice(0, 3)), panelCards.map(index => Array(3).fill(features[index])));
  assert.equal(markup.split("data-panel=").length - 1, panelCards.length);
  for (const [, feature, , , body] of panels) {
    // 패널에는 머리(뒤로 버튼·제목)와 chat.js가 채우는 내용 칸만 있다. 설명 문단은 없다.
    assert.doesNotMatch(body, /<p\b/, feature);
    assert.match(body.trim(), /^<div class="panel-head">\s*<button type="button" class="screen-back" data-panel-close><svg\b[\s\S]*?<\/svg>뒤로<\/button>\s*<h4 class="panel-title" id="panel-[a-z]+-title" data-panel-title tabindex="-1">[\s\S]*?<\/h4>\s*<\/div>\s*<div data-panel-content aria-live="polite"><\/div>$/, feature);
  }

  // 스타일과 스크립트에도 설명 글 규칙과 시작 버튼 찾기가 남아 있지 않다.
  assert.doesNotMatch(styles, /\.card-text|\.panel-text/);
  assert.doesNotMatch(script, /\[data-action\]|card-text|panel-text/);
  for (const gone of ["졸업 체크 시작", "졸업 체크와 추천 보기", "질문 입력하기"]) {
    assert.equal(script.includes(gone), false, gone);
  }
});

// 로그인 화면의 「둘러보기」로 들어온 첫 화면. 학생이 정해지지 않았다.
function browse(options) {
  const page = loadPage(options);
  page.get("#browse-main").click();
  assert.equal(page.evaluate("selectedStudent"), null);
  assert.equal(page.get("#main-screen").hidden, false);
  return page;
}
const loginGuide = "이 기능은 로그인한 뒤 쓸 수 있어요";

test("둘러보기의 졸업 요건 진단·비교과 카드는 로그인으로 안내하고 나머지 카드는 그대로 동작한다", () => {
  for (const index of [GRADUATION, BISKIT]) {
    const page = browse();
    page.cards[index].click();
    assert.equal(page.get("#login-screen").hidden, false);
    assert.equal(page.get("#main-screen").hidden, true);
    assert.equal(page.requests.length, 0);
    assert.equal(page.get("#login-error").textContent, loginGuide);
    assert.equal(page.focus(), page.get("#student-number"));
    assertState(page, null);
    assert.deepEqual(locked(page), unlocked);
  }
  const photo = browse();
  photo.cards[PHOTO].click();
  assert.equal(photo.get("#photo-file").clicks, 1);
  assert.equal(photo.focus(), photo.get("#photo-attach"));
  const ask = browse();
  ask.cards[ASK].click();
  assert.equal(ask.focus(), ask.get("#question"));
  for (const page of [photo, ask]) {
    assert.equal(page.get("#main-screen").hidden, false);
    assert.equal(page.get("#login-error").textContent, "");
    assert.equal(page.requests.length, 0);
  }
  for (const index of panelCards) {
    const page = browse();
    page.cards[index].click();
    assertState(page, index);
    assert.equal(page.get("#main-screen").hidden, false);
    assert.equal(page.get("#login-error").textContent, "");
    assert.equal(page.requests.length, 1);
  }
});

test("둘러보기에서 로그인 안내를 받은 뒤 로그인하면 같은 카드가 졸업 요건 진단 요청을 보낸다", async () => {
  for (const index of [GRADUATION, BISKIT]) {
    const page = browse();
    page.cards[index].click();
    assert.equal(page.get("#main-screen").hidden, true);
    assert.equal(page.requests.length, 0);
    await page.selectStudent();
    // 로그인 축하가 끝나면 첫 화면으로 돌아온다.
    page.tick();
    assert.equal(page.get("#main-screen").hidden, false);
    assert.equal(page.get("#login-error").textContent, "");
    page.cards[index].click();
    assert.equal(page.get("#main-screen").hidden, false);
    assert.deepEqual(page.requests.map(([url]) => url), [graduationPath]);
  }
});

test("둘러보기에서는 다른 요청 중에도 졸업 요건 진단·비교과 카드가 요청 없이 로그인으로 안내한다", () => {
  for (const index of [GRADUATION, BISKIT]) {
    const page = browse();
    page.cards[CALENDAR].click();
    assert.equal(page.evaluate("busy"), true);
    page.cards[index].click();
    assert.equal(page.get("#main-screen").hidden, true);
    assert.equal(page.get("#login-error").textContent, loginGuide);
    assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/academic-calendar/2027/1"]);
  }
});

test("네 기능 카드는 패널 없이 그 기능을 한 번씩 부르고, 졸업 요건 진단·비교과 카드만 화면으로 커진다", async () => {
  for (const index of [GRADUATION, BISKIT]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    page.cards[index].click();
    assertState(page, null);
    // 학사 일정·캠퍼스 안내와 같은 움직임이다(저장소 소유자 요청, 2026-12-29). 화면이 바뀌기 전에는 요청하지 않는다.
    assert.equal(queue.pending.length, 1);
    assert.equal(page.requests.length, 0);
    queue.pending[0].apply();
    // 결과는 대화 영역에 연 화면에 나온다. 초점은 그 화면의 제목으로 간다.
    assertScreenTitle(page.focus(), index);
    assert.deepEqual(page.requests.map(([url]) => url), [graduationPath]);
    assert.equal(page.get("#photo-file").clicks, 0);
    assert.equal(page.get("#status").textContent, index === BISKIT ? "비교과 추천을 불러오는 중…" : "졸업 요건 진단 결과를 불러오는 중…");
    page.response.resolve({ ok: false });
    queue.pending[0].finish();
    await setImmediate();
    assert.equal(page.requests.length, 1);
    assert.equal(page.get("#status").textContent, "");
  }

  const queue = transitions();
  const photo = loadPage({ transition: queue.start });
  photo.cards[PHOTO].click();
  assertState(photo, null);
  // 숨긴 파일 입력은 초점을 받지 못한다. 초점은 입력창 왼쪽의 사진 버튼에 둔다.
  assert.equal(photo.focus(), photo.get("#photo-attach"));
  // 파일 창은 한 번만 연다. 사진 버튼을 대신 눌러 여는 방식이 아니라 파일 입력을 바로 부른다.
  assert.equal(photo.get("#photo-file").clicks, 1);
  assert.equal(photo.get("#photo-attach").clicks, 0);

  const ask = loadPage({ transition: queue.start });
  ask.cards[ASK].click();
  assertState(ask, null);
  assert.equal(ask.focus(), ask.get("#question"));
  assert.equal(ask.get("#photo-file").clicks, 0);

  for (const page of [photo, ask]) {
    assert.equal(page.requests.length, 0);
    assert.equal(page.evaluate("busy"), false);
    assert.equal(actionCards.some(index => page.cards[index].disabled), false);
  }
  // 사진과 질문은 열 화면이 없어 움직이지 않는다.
  assert.equal(queue.pending.length, 0);
});

function transitions() {
  const pending = [];
  const start = update => {
    const ready = deferred();
    const done = deferred();
    const finished = deferred();
    const entry = {
      update,
      ready: ready.promise,
      updateCallbackDone: done.promise,
      finished: finished.promise,
      skipTransition() {
        entry.skipped = true;
        entry.skipCount = (entry.skipCount ?? 0) + 1;
        entry.onSkip?.();
      },
      apply() { update(); done.resolve(); ready.resolve(); },
      finish() { finished.resolve(); },
      fail() { ready.reject(new Error("virtual transition failure")); done.reject(new Error("virtual callback failure")); finished.reject(new Error("virtual finish failure")); },
    };
    pending.push(entry);
    return entry;
  };
  return { start, pending };
}

test("기존 화면에는 카드·패널·전환 API가 없어도 실행된다", () => {
  const page = loadPage({ legacy: true });
  page.get("#reset").click();
  assert.equal(page.focus(), page.get("#question"));
});

test("미지원 환경에서 학사 일정·캠퍼스 안내 카드의 열기·닫기와 초점 복귀가 바로 동작한다", () => {
  for (const index of panelCards) {
    const page = loadPage();
    const card = page.cards[index];
    card.click();
    assertState(page, index);
    assert.equal(page.focus(), page.panel(index).querySelector("[data-panel-title]"));
    page.close(index);
    assertState(page, null);
    assert.equal(page.focus(), card);
  }
});

test("함수가 아닌 전환 속성은 호출하지 않는다", () => {
  const page = loadPage({ transition: {} });
  page.cards[4].click();
  assertState(page, 4);
});

test("닫은 카드의 떠오름 억제는 다음 포인터와 키보드 조작에서 해제한다", () => {
  const page = loadPage();
  const card = page.cards[4];
  for (const type of ["pointerleave", "pointerdown", "keydown"]) {
    card.click();
    page.close(4);
    assert.equal(card.attributes.has("data-restored"), true);
    card.listeners.get(type)({});
    assert.equal(card.attributes.has("data-restored"), false);
  }
});

test("지원 환경에서 열고 닫는 동안 원래 카드에만 모핑 표시를 두고 완료하면 지운다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start });
  const others = () => page.cards.filter(card => card !== page.cards[4]).some(card => card.attributes.has("data-morph"));
  page.cards[4].click();
  assert.equal(page.cards[4].attributes.has("data-morph"), true);
  assert.equal(others(), false);
  queue.pending[0].apply();
  assertState(page, 4);
  queue.pending[0].finish();
  await setImmediate();
  assert.equal(page.cards[4].attributes.has("data-morph"), false);
  page.close(4);
  assert.equal(page.cards[4].attributes.has("data-morph"), true);
  assert.equal(others(), false);
  queue.pending[1].apply();
  assertState(page, null);
  assert.equal(page.focus(), page.cards[4]);
  queue.pending[1].finish();
  await setImmediate();
  assert.equal(page.cards[4].attributes.has("data-morph"), false);
});

test("전환 시작이 예외를 던져도 같은 상태 변경과 초점 이동을 한다", () => {
  const page = loadPage({ transition() { throw new Error("virtual unsupported transition"); } });
  page.cards[5].click();
  assertState(page, 5);
  page.close(5);
  assertState(page, null);
  assert.equal(page.focus(), page.cards[5]);
  assert.equal(page.cards[5].attributes.has("data-morph"), false);
});

test("비동기 전환 실패에서도 패널을 열고 표시를 정리한다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start });
  page.cards[5].click();
  queue.pending[0].fail();
  await setImmediate();
  assertState(page, 5);
  assert.equal(page.focus(), page.panel(5).querySelector("[data-panel-title]"));
  assert.equal(page.cards[5].attributes.has("data-morph"), false);
});

test("사용 중 움직임 줄이기를 바꾸면 다음 열기와 닫기에서 바로 반영한다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start, reduced: true });
  page.cards[4].click();
  assertState(page, 4);
  page.close(4);
  assert.equal(queue.pending.length, 0);
  page.reduce(false);
  page.cards[4].click();
  queue.pending[0].apply();
  page.reduce(true);
  page.close(4);
  assertState(page, null);
  assert.equal(queue.pending.length, 1);
  queue.pending[0].finish();
  await setImmediate();
  assertState(page, null);
});

test("연속 조작 뒤 이전 콜백과 완료가 도착해도 마지막 패널과 초점을 유지한다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start });
  page.cards[4].click();
  page.cards[5].click();
  assert.equal(queue.pending[0].skipped, true);
  queue.pending[1].apply();
  queue.pending[0].apply();
  queue.pending[0].finish();
  await setImmediate();
  assertState(page, 5);
  assert.equal(page.cards[5].attributes.has("data-morph"), true);
  // 건너뛴 학사 일정은 조회하지 않는다. 마지막에 연 캠퍼스 안내만 조회한다.
  assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/campus-guide"]);
  page.close(5);
  queue.pending[2].apply();
  queue.pending[1].finish();
  queue.pending[2].finish();
  await setImmediate();
  assertState(page, null);
  assert.equal(page.focus(), page.cards[5]);
});

for (const legacyMotion of [false, true]) {
  const listener = legacyMotion ? "addListener" : "addEventListener";
  for (const reject of [false, true]) {
    test(`${listener}로 패널을 여닫는 중 동작 줄이기를 켜면 늦은 ${reject ? "거부" : "완료"}에도 화면과 초점을 한 번만 적용한다`, async () => {
      const queue = transitions();
      const page = loadPage({ transition: queue.start, legacyMotion });
      const card = page.cards[5];
      const title = page.panel(5).querySelector("[data-panel-title]");
      const initialFocus = page.focusCalls.slice();
      const assertApplied = (index, target, focusCalls) => {
        assertState(page, index);
        assert.equal(page.focus(), target);
        assert.deepEqual(page.focusCalls, focusCalls);
        assert.equal(card.attributes.has("data-morph"), false);
        assert.equal(page.body.dataset.featureDirection, undefined);
      };
      const settleLate = async transition => {
        if (reject) {
          transition.update();
          transition.fail();
        } else {
          transition.apply();
          transition.finish();
        }
        await setImmediate();
      };

      card.click();
      const [opening] = queue.pending;
      assert.equal(card.attributes.has("data-morph"), true);
      assert.equal(page.body.dataset.featureDirection, "open");
      assertState(page, null);
      assert.deepEqual(page.focusCalls, initialFocus);

      page.reduce(false);
      assert.equal(opening.skipCount, undefined);
      assertState(page, null);

      const openedFocus = [...initialFocus, title];
      opening.onSkip = () => assertApplied(5, title, openedFocus);
      page.reduce(true);
      assert.equal(opening.skipCount, 1);
      assertApplied(5, title, openedFocus);
      // 건너뛰며 연 패널도 조회는 한 번만 한다.
      assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/campus-guide"]);

      page.reduce(false);
      page.close(5);
      const closing = queue.pending[1];
      await settleLate(opening);
      assertState(page, 5);
      assert.equal(page.focus(), title);
      assert.deepEqual(page.focusCalls, openedFocus);
      assert.equal(card.attributes.has("data-morph"), true);
      assert.equal(page.body.dataset.featureDirection, "back");
      assert.equal(closing.skipCount, undefined);

      const closedFocus = [...openedFocus, card];
      closing.onSkip = () => assertApplied(null, card, closedFocus);
      page.reduce(true);
      assert.equal(closing.skipCount, 1);
      assertApplied(null, card, closedFocus);

      page.reduce(false);
      await settleLate(closing);
      assertApplied(null, card, closedFocus);
      page.reduce(true);
      assertApplied(null, card, closedFocus);
      assert.equal(opening.skipCount, 1);
      assert.equal(closing.skipCount, 1);
      assert.equal(queue.pending.length, 2);
      assert.equal(page.requests.length, 1);
      assert.equal(page.timers.size, 0);
    });
  }

  test(`${listener}로 동작 줄이기를 켜도 focus: false로 연 학사일정은 초점을 유지하고 한 번만 조회한다`, async () => {
    const queue = transitions();
    const page = loadPage({ transition: queue.start, legacyMotion });
    const index = features.indexOf("calendar");
    const field = page.get("#question");
    field.focus();
    const initialFocus = page.focusCalls.slice();
    page.evaluate('changeFeature(featureCards.find(card => card.dataset.feature === "calendar"), { focus: false })');
    const [transition] = queue.pending;
    assertState(page, null);
    assert.equal(page.requests.length, 0);
    const assertCalendar = () => {
      assertState(page, index);
      assert.equal(page.focus(), field);
      assert.deepEqual(page.focusCalls, initialFocus);
      assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/academic-calendar/2027/1"]);
    };
    transition.onSkip = assertCalendar;
    page.reduce(true);
    assert.equal(transition.skipCount, 1);
    assertCalendar();

    page.reduce(false);
    page.finish({ events: [] });
    await setImmediate();
    transition.apply();
    transition.finish();
    await setImmediate();
    assertCalendar();
    assert.equal(queue.pending.length, 1);
  });
}

test("열기 콜백 전에 닫아도 원래 카드로 초점을 돌리고 늦은 열기를 무시한다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start });
  page.cards[5].click();
  page.close(5);
  queue.pending[1].apply();
  queue.pending[0].apply();
  queue.pending[1].finish();
  queue.pending[0].finish();
  await setImmediate();
  assertState(page, null);
  assert.equal(page.focus(), page.cards[5]);
  // 열리지 않은 패널은 조회하지 않는다.
  assert.equal(page.requests.length, 0);
});

test("패널을 여는 전환 중에 기능 카드를 눌러도 기능은 바로 실행하고 늦은 전환은 패널과 초점을 되돌리지 않는다", async () => {
  // 화면이 바뀌기 전(전환 콜백 전)에 누른 경우. 패널은 열린 적이 없어 조회도 하지 않는다.
  for (const [index, target] of [[PHOTO, "#photo-attach"], [ASK, "#question"]]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    page.cards[CALENDAR].click();
    page.cards[index].click();
    assert.equal(queue.pending[0].skipped, true);
    assert.equal(page.get("#photo-file").clicks, index === PHOTO ? 1 : 0);
    queue.pending[0].apply();
    queue.pending[0].finish();
    await setImmediate();
    assertState(page, null);
    assert.equal(page.focus(), page.get(target));
    assert.equal(page.cards[CALENDAR].attributes.has("data-morph"), false);
    assert.equal(page.body.dataset.featureDirection, undefined);
    assert.equal(queue.pending.length, 1);
    assert.equal(page.requests.length, 0);
  }

  // 화면은 바뀌었고 전환이 아직 끝나지 않은 경우. 받은 내용을 놓기 전이라 요청 중 잠금이 걸려 있어 눌러도 바뀌지 않는다.
  const queue = transitions();
  const page = loadPage({ transition: queue.start });
  page.cards[CALENDAR].click();
  queue.pending[0].apply();
  page.finish({ events: [] });
  await setImmediate();
  page.cards[PHOTO].click();
  assert.equal(page.get("#photo-file").clicks, 0);
  assertState(page, CALENDAR);
  queue.pending[0].finish();
  await setImmediate();
  assert.equal(page.evaluate("busy"), false);
  page.cards[PHOTO].click();
  assert.equal(page.get("#photo-file").clicks, 1);
  assertState(page, null);
  // 숨긴 파일 입력은 초점을 받지 못한다. 초점은 입력창 왼쪽의 사진 버튼에 남는다.
  assert.equal(page.focus(), page.get("#photo-attach"));
  assert.equal(queue.pending.length, 1);
  assert.equal(page.requests.length, 1);
});

test("닫기를 연달아 누르거나 Escape를 반복해도 닫기 전환과 원 카드 초점을 유지한다", async () => {
  for (const escape of [false, true]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    page.cards[5].click();
    queue.pending[0].apply();
    queue.pending[0].finish();
    await setImmediate();
    const close = () => {
      if (escape) page.panel(5).listeners.get("keydown")({ key: "Escape", preventDefault() {} });
      else page.close(5);
    };
    close();
    close();
    assert.equal(queue.pending.length, 2);
    queue.pending[1].apply();
    queue.pending[1].finish();
    await setImmediate();
    assertState(page, null);
    assert.equal(page.focus(), page.cards[5]);
  }
});

test("패널 안 Escape만 닫으며 다른 키와 숨은 패널의 Escape는 무시한다", () => {
  const page = loadPage();
  page.cards[4].click();
  let prevented = 0;
  const key = (index, value) => page.panel(index).listeners.get("keydown")({ key: value, preventDefault() { prevented++; } });
  key(4, "Enter");
  key(5, "Escape");
  assertState(page, 4);
  key(4, "Escape");
  assertState(page, null);
  assert.equal(prevented, 1);
  assert.equal(page.focus(), page.cards[4]);
});

test("열린 패널은 기능 카드를 누르면 곧바로 닫히고 초점은 그 기능이 정한 곳으로 간다", async () => {
  // 패널이 열리면 카드 목록이 숨는다. 다른 스크립트가 숨은 카드를 대신 눌러도 어긋나지 않는지 본다.
  for (const opened of panelCards) {
    for (const [index, target] of [[GRADUATION, null], [BISKIT, null], [PHOTO, "#photo-attach"], [ASK, "#question"]]) {
      const queue = transitions();
      const page = loadPage({ transition: queue.start });
      page.cards[opened].click();
      queue.pending[0].apply();
      queue.pending[0].finish();
      await settlePanel(page, opened);
      assertState(page, opened);
      assert.equal(page.focus(), page.panel(opened).querySelector("[data-panel-title]"));

      page.cards[index].click();
      assertState(page, null);
      // 닫을 때는 전환을 새로 시작하지 않고, 닫힌 카드로 초점을 돌리지도 않는다. 졸업 요건 진단·비교과 추천은 자기 화면을 여는 전환 하나만 시작한다.
      const graduation = [GRADUATION, BISKIT].includes(index);
      assert.equal(queue.pending.length, graduation ? 2 : 1);
      if (graduation) {
        assert.equal(page.cards[index].attributes.has("data-morph"), true);
        queue.pending[1].apply();
        queue.pending[1].finish();
        await setImmediate();
      }
      if (target) assert.equal(page.focus(), page.get(target));
      else assertScreenTitle(page.focus(), index);
      assert.equal(page.focusCalls.includes(page.cards[opened]), false);
      assert.equal(page.cards.some(card => card.attributes.has("data-morph")), false);
      assert.equal(page.body.dataset.featureDirection, undefined);
      // 기능은 한 번만 부른다. 닫힌 패널의 조회 뒤에 졸업 요건 진단 요청 하나만 더 나간다.
      assert.deepEqual(page.requests.slice(1).map(([url]) => url), graduation ? [graduationPath] : []);
      assert.equal(page.get("#photo-file").clicks, index === PHOTO ? 1 : 0);
      assert.equal(page.get("#photo-attach").clicks, 0);
    }
  }
});

const petLine = page => page.get("#pet-line").textContent;
const submitQuestion = (page, question = "가상 규정 질문") => {
  page.get("#question").value = question;
  page.get("#composer").listeners.get("submit")({ preventDefault() {} });
};

test("사진 버튼은 파일 창을 한 번 열고, 요청 중에는 파일 입력과 함께 잠겨 열지 않는다", async () => {
  const page = loadPage();
  const attach = page.get("#photo-attach");
  const file = page.get("#photo-file");
  attach.click();
  assert.equal(file.clicks, 1);
  assert.equal(page.requests.length, 0);

  submitQuestion(page);
  assert.equal(page.evaluate("activeConversation.pending"), true);
  assert.equal(attach.disabled, true);
  assert.equal(file.disabled, true);
  // 가짜 버튼은 잠겨도 눌린다. 잠금 표시와 별개로 동작도 막혀 있어야 한다.
  attach.click();
  assert.equal(file.clicks, 1);

  page.response.resolve({ ok: false });
  await setImmediate();
  assert.equal(page.requests[1][0], "/api/v1/chat");
  page.responses[1].resolve({ ok: false });
  await setImmediate();
  assert.equal(attach.disabled, false);
  assert.equal(file.disabled, false);
  attach.click();
  assert.equal(file.clicks, 2);
});

test("졸업 요건 진단·비교과 추천 카드는 같은 요청을 한 번 보내고, 요청 중에는 네 기능 카드를 잠갔다가 끝나면 푼다", async () => {
  for (const index of [GRADUATION, BISKIT]) {
    const page = loadPage();
    await page.selectStudent();
    assert.deepEqual(locked(page), unlocked);
    page.cards[index].click();
    assertState(page, null);
    assertScreenTitle(page.focus(), index);
    assert.deepEqual(page.requests.map(([url]) => url), [graduationPath]);
    // 패널을 여는 두 카드는 잠그지 않는다. 요청 중에 열면 패널 안에서 다시 시도를 안내한다.
    assert.deepEqual(locked(page), lockedActions);

    // 가짜 버튼은 잠겨도 눌린다. 잠금 표시와 별개로 동작도 막혀 있어야 한다.
    const focusCalls = page.focusCalls.length;
    for (const action of actionCards) page.cards[action].click();
    assert.equal(page.requests.length, 1);
    assert.equal(page.get("#photo-file").clicks, 0);
    assert.equal(page.focusCalls.length, focusCalls);
    assertState(page, null);

    page.response.resolve({ ok: false });
    await setImmediate();
    assert.deepEqual(locked(page), unlocked);
    // 풀린 뒤에는 다시 눌린다.
    page.cards[PHOTO].click();
    assert.equal(page.get("#photo-file").clicks, 1);
    page.cards[index].click();
    assert.deepEqual(page.requests.map(([url]) => url), [graduationPath, graduationPath]);
    assert.deepEqual(locked(page), lockedActions);
  }
});

test("패널이 안내를 불러오는 동안에도 네 기능 카드를 잠그고, 눌러도 패널을 닫거나 기능을 부르지 않는다", async () => {
  for (const index of panelCards) {
    const page = loadPage();
    page.cards[index].click();
    assert.equal(page.evaluate("busy"), true);
    assert.deepEqual(locked(page), lockedActions);

    const focused = page.focus();
    for (const action of actionCards) page.cards[action].click();
    assertState(page, index);
    assert.equal(page.focus(), focused);
    assert.equal(page.requests.length, 1);
    assert.equal(page.get("#photo-file").clicks, 0);

    await settlePanel(page, index);
    assert.deepEqual(locked(page), unlocked);
    page.cards[ASK].click();
    assertState(page, null);
    assert.equal(page.focus(), page.get("#question"));
  }
});

test("패널 조회가 실패하거나 패널을 닫은 뒤 늦게 끝나도 기능 카드의 잠금은 풀린다", async () => {
  for (const index of panelCards) {
    const failed = loadPage();
    failed.cards[index].click();
    assert.deepEqual(locked(failed), lockedActions);
    failed.response.reject(new Error("fictional network failure"));
    await setImmediate();
    assert.deepEqual(locked(failed), unlocked);

    const closed = loadPage();
    closed.cards[index].click();
    closed.close(index);
    // 패널은 닫혔지만 보낸 조회는 아직 끝나지 않았다. 요청을 끊을 수 없는 브라우저(이 가짜 화면의 기본값)의 경우다.
    // 끊을 수 있으면 닫을 때 요청을 끊고 잠금도 바로 푼다. 그 경우는 아래 「…닫으면 요청을 끊고 잠금을 바로 풀며…」 검사가 본다.
    assertState(closed, null);
    assert.deepEqual(locked(closed), lockedActions);
    closed.cards[PHOTO].click();
    assert.equal(closed.get("#photo-file").clicks, 0);
    await settlePanel(closed, index);
    assert.deepEqual(locked(closed), unlocked);
    closed.cards[PHOTO].click();
    assert.equal(closed.get("#photo-file").clicks, 1);
  }
});

test("질문에 답하는 동안에는 그 대화만 잠겨 기능 카드는 잠기지 않는다", async () => {
  const page = loadPage();
  submitQuestion(page);
  assert.equal(page.evaluate("activeConversation.pending"), true);
  assert.equal(page.evaluate("busy"), false);
  assert.deepEqual(locked(page), unlocked);
  // 졸업 요건 진단은 첫 화면의 기능이다. 채팅 화면에서 답을 기다리는 동안 잠기지 않은 카드가 눌려도 졸업 요건 진단 요청은 나가지 않는다.
  page.cards[GRADUATION].click();
  page.cards[BISKIT].click();
  assert.equal(page.requests.length, 1);
  page.response.resolve({ ok: false });
  await setImmediate();
  page.responses[1].resolve({ ok: false });
  await setImmediate();
  assert.deepEqual(page.requests.map(([url]) => url).filter(url => url === graduationPath), []);
  assert.deepEqual(locked(page), unlocked);
});

test("패널을 연 채 질문을 보낸 뒤 새 대화로 돌아오면 카드 목록을 복원한다", async () => {
  const page = loadPage();
  page.cards[4].click();
  // 패널의 조회가 끝나야 질문을 보낼 수 있다.
  await settlePanel(page, 4);
  page.get("#question").value = "가상 규정 질문";
  page.get("#composer").listeners.get("submit")({ preventDefault() {} });
  assert.equal(page.requests.length, 2);
  page.responses[1].resolve({ ok: false });
  await setImmediate();
  page.responses[2].resolve({ ok: false });
  await setImmediate();
  page.get("#reset").click();
  assertState(page, null);
  assert.equal(page.focus(), page.get("#question"));
  assert.equal(page.get("#transcript").children[0], page.get("#empty"));
});

function descendants(node) {
  return typeof node === "string" ? [] : [node, ...node.children.flatMap(descendants)];
}

function text(node) {
  if (typeof node === "string") return node;
  return node.textContent + node.children.map(text).join(" ");
}

const guideSource = { title: "가상 안내 출처", url: "https://example.invalid/guide", checked_on: "2027-02-01" };
const calendarEvent = (audience, starts_on, ends_on = starts_on) => ({ audience, starts_on, ends_on, sources: [guideSource] });
const campusPlace = (id = "fictional-hall") => ({
  id, name: `가상 장소 ${id}`, purpose: "가상 학생 안내", location: "가상 건물 1층",
  map_number: null, hours: null, audience: null, cost: null, directions: null, valid_period: null,
  sources: [guideSource],
});
const petState = page => page.get("#pet-dock").attributes.get("data-state");
const retryButton = page => descendants(page.content(4)).find(node => node.textContent === "다시 시도");
function calendarList(page) {
  const root = page.content(4).children[0];
  descendants(root).find(node => Object.hasOwn(node.dataset, "acalViewToggle")).click();
  return root;
}

test("학사 일정은 열 때 한 번 조회하고 표시 월에 걸치는 일정을 시작일순으로 표시한다", async () => {
  const page = loadPage();
  page.cards[4].click();
  page.cards[4].click();
  assert.equal(page.requests.length, 1);
  assert.equal(page.requests[0][0], "/api/v1/academic-calendar/2027/1");
  assert.equal(petState(page), "searching");
  page.finish({ events: [
    calendarEvent("가상 내일", "2027-02-11"), calendarEvent("가상 어제", "2027-02-09"),
    calendarEvent("가상 오늘", "2027-02-10"), calendarEvent("가상 진행 중", "2027-02-08", "2027-02-12"),
    calendarEvent("가상 다른 달", "2027-03-01"),
  ] });
  await setImmediate();
  const content = calendarList(page);
  assert.equal(content.children[0].tagName, "H5");
  assert.match(content.children[0].textContent, /2027학년도 1학기/);
  const rows = descendants(content).filter(node => node.className === "evidence");
  for (const row of rows) {
    assert.equal(row.tagName, "SECTION");
    assert.equal(row.className, "evidence");
  }
  const shown = text(content);
  assert.deepEqual(
    rows.map(row => text(row).match(/가상 (진행 중|어제|오늘|내일|다른 달)/)?.[0]),
    ["가상 진행 중", "가상 어제", "가상 오늘", "가상 내일"],
  );
  assert.match(shown, /2027년/);
  assert.doesNotMatch(shown, /\d{1,2}:\d{2}|남은 시간|마감 시각/);
  assert.equal(page.requests.length, 1);
  assert.equal(petState(page), "found");
  page.tick();
  assert.equal(petState(page), "answer");
});

test("한국 표준시 자정에 종료 일정의 테크모 상태를 바꾼다", async () => {
  for (const [now, state] of [["2027-02-10T14:59:59Z", "found"], ["2027-02-10T15:00:00Z", "hold"]]) {
    const page = loadPage({ now });
    page.cards[4].click();
    page.finish({ events: [calendarEvent("가상 경계 일정", "2027-02-10")] });
    await setImmediate();
    assert.equal(petState(page), state);
  }
});

test("빈 일정은 표시 월에 일정이 없음을 알리고 답변을 보류한다", async () => {
  const page = loadPage();
  page.cards[4].click();
  page.finish({ events: [] });
  await setImmediate();
  const content = calendarList(page);
  assert.match(text(content), /2027학년도 1학기/);
  assert.match(text(content), /없/);
  assert.equal(petState(page), "hold");
});

test("시작일과 종료일이 같으면 한 번만 적고 범위 일정은 양쪽 날짜를 적는다", async () => {
  const page = loadPage();
  page.cards[4].click();
  page.finish({ events: [calendarEvent("가상 하루", "2027-02-11"), calendarEvent("가상 기간", "2027-02-12", "2027-02-13")] });
  await setImmediate();
  const times = descendants(calendarList(page)).filter(node => node.tagName === "TIME");
  assert.equal(times.filter(node => node.dateTime === "2027-02-11").length, 1);
  assert.equal(times.filter(node => node.dateTime === "2027-02-12").length, 1);
  assert.equal(times.filter(node => node.dateTime === "2027-02-13").length, 1);
});

test("연도 없는 날짜·없는 날짜·역순 날짜는 응답 전체를 오류로 처리한다", async () => {
  for (const invalid of [calendarEvent("가상 잘못된 일정", "02-11"), calendarEvent("가상 잘못된 일정", "2027-02-30"), calendarEvent("가상 잘못된 일정", "2027-02-12", "2027-02-11")]) {
    const page = loadPage();
    page.cards[4].click();
    page.finish({ events: [calendarEvent("가상 정상 일정", "2027-02-11"), invalid] });
    await setImmediate();
    assert.equal(petState(page), "error");
    assert.doesNotMatch(text(page.content(4)), /가상 정상 일정/);
    assert.ok(retryButton(page));
  }
});

test("실패 뒤 다시 시도를 연타해도 한 번 조회하고 성공 후 잠금을 푼다", async () => {
  const page = loadPage();
  page.cards[4].click();
  page.response.resolve({ ok: false, status: 503 });
  await setImmediate();
  assert.equal(petState(page), "error");
  const retry = retryButton(page);
  assert.ok(retry);
  retry.click();
  retry.click();
  assert.equal(page.requests.length, 2);
  page.finish({ events: [] });
  await setImmediate();
  assert.equal(page.evaluate("busy"), false);
  assert.equal(petState(page), "hold");
});

test("연결 실패와 본문 해석 실패는 패널 안에서 다시 시도할 수 있다", async () => {
  for (const failure of ["network", "body"]) {
    const page = loadPage();
    page.cards[4].click();
    if (failure === "network") page.response.reject(new Error("fictional network failure"));
    else page.response.resolve({ ok: true, json: async () => { throw new SyntaxError("fictional body failure"); } });
    await setImmediate();
    assert.equal(petState(page), "error");
    assert.ok(retryButton(page));
    assert.equal(page.evaluate("busy"), false);
  }
});

test("다른 요청 중 연 패널은 새 요청과 펫 변경 없이 다시 시도를 보여 준다", async () => {
  const page = loadPage();
  await page.selectStudent();
  // 졸업 요건 진단 카드는 패널 없이 바로 요청을 보낸다.
  page.cards[0].click();
  assert.equal(page.requests[0][0], graduationPath);
  assert.equal(page.evaluate("busy"), true);
  page.cards[4].click();
  assertState(page, 4);
  assert.equal(page.requests.length, 1);
  assert.equal(petState(page), "searching");
  assert.ok(retryButton(page));
  retryButton(page).click();
  assert.equal(page.requests.length, 1);
  page.response.resolve({ ok: false });
  await setImmediate();
  retryButton(page).click();
  assert.equal(page.requests.length, 2);
  page.finish({ events: [] });
  await setImmediate();
  assert.equal(page.evaluate("busy"), false);
});

test("닫거나 다른 패널로 옮긴 뒤 도착한 응답은 내용을 무시하고 펫의 대기를 끝낸다", async () => {
  for (const close of [true, false]) {
    const page = loadPage();
    page.cards[4].click();
    if (close) page.close(4);
    else page.cards[5].click();
    assertState(page, close ? null : 5);
    const before = text(page.content(4));
    page.finish({ events: [calendarEvent("가상 늦은 일정", "2027-02-11")] });
    await setImmediate();
    assert.equal(text(page.content(4)), before);
    assert.equal(petState(page), "idle");
    assert.equal(page.get("#pet-dots").hidden, true);
    assert.equal(page.evaluate("busy"), false);
    if (close) continue;
    // 옮겨 간 캠퍼스 안내는 앞선 조회가 끝나기 전에 열려 새 요청 없이 다시 시도를 보여 준다. 끝난 뒤에 누르면 조회한다.
    // 요청을 끊을 수 없는 브라우저의 경우다. 끊을 수 있으면 앞 요청을 끊고 바로 조회한다(아래 「…다른 패널로 바로 옮기면…」 검사).
    assert.equal(page.requests.length, 1);
    descendants(page.content(5)).find(node => node.textContent === "다시 시도").click();
    assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/academic-calendar/2027/1", "/api/v1/campus-guide"]);
  }
});

test("일정·장소의 축하 중 닫거나 기능 카드를 눌러도 답변 표시로 넘어간다", async () => {
  for (const index of [4, 5]) {
    for (const close of [true, false]) {
      const page = loadPage();
      page.cards[index].click();
      page.finish(index === 4 ? { events: [calendarEvent("가상 일정", "2027-02-11")] } : { places: [campusPlace()] });
      await setImmediate();
      assert.equal(petState(page), "found");
      if (close) page.close(index);
      else page.cards[ASK].click();
      assertState(page, null);
      page.tick();
      assert.equal(petState(page), "answer");
      assert.equal(page.get("#pet-dots").hidden, true);
    }
  }
});

test("패널 조회의 제한 시간 실패는 잠금을 풀고 다시 시도할 수 있다", async () => {
  for (const index of [4, 5]) {
    const page = loadPage();
    page.cards[index].click();
    assert.equal(page.requests[0][1].signal.timeoutMs, 30_000);
    const error = new Error("fictional request timeout");
    error.name = "TimeoutError";
    page.response.reject(error);
    await setImmediate();
    assert.equal(page.evaluate("busy"), false);
    assert.equal(petState(page), "error");
    assert.equal(page.get("#pet-dots").hidden, true);
    descendants(page.content(index)).find(node => node.textContent === "다시 시도").click();
    assert.equal(page.requests.length, 2);
    page.finish(index === 4 ? { events: [] } : { places: [] });
    await setImmediate();
    assert.equal(page.evaluate("busy"), false);
    assert.equal(petState(page), "hold");
  }
});

test("장소 목록은 응답 순서를 지키고 새 요청 없이 상세와 목록의 초점을 옮긴다", async () => {
  const page = loadPage();
  page.cards[5].click();
  assert.equal(page.requests[0][0], "/api/v1/campus-guide");
  page.finish({ places: [campusPlace("second"), { ...campusPlace("first"), hours: "가상 운영 시간", directions: "https://example.invalid/plain-text" }] });
  await setImmediate();
  const buttons = descendants(page.content(5)).filter(node => node.tagName === "button" || node.tagName === "BUTTON").filter(node => node.listeners.has("click"));
  assert.match(text(buttons[0]), /second/);
  assert.match(text(buttons[1]), /first/);
  buttons[1].click();
  assert.equal(page.requests.length, 1);
  assert.match(text(page.focus()), /first/);
  assert.match(text(page.content(5)), /가상 건물 1층/);
  assert.match(text(page.content(5)), /가상 운영 시간/);
  assert.doesNotMatch(text(page.content(5)), /확인 필요/);
  assert.equal(descendants(page.content(5)).filter(node => node.attributes.has("href")).length, 1);
  const back = descendants(page.content(5)).find(node => node.textContent === "목록으로");
  assert.ok(back);
  back.click();
  assert.match(text(page.focus()), /first/);
  assert.equal(page.requests.length, 1);
});

// 서버가 화면 언어로 쓴 장소 글을 흉내 낸 가상 응답(#116).
const englishPlace = (id = "fictional-hall") => ({
  ...campusPlace(id), name: `Fictional place ${id}`, purpose: "Fictional student help", location: "Fictional Bldg., 1st floor",
  hours: "Fictional hours", sources: [{ ...guideSource, title: "Fictional guide source" }],
});
const chinesePlace = (id = "fictional-hall") => ({
  ...campusPlace(id), name: `虚拟地点 ${id}`, purpose: "虚拟学生服务", location: "虚拟楼 1层",
  hours: "虚拟开放时间", sources: [{ ...guideSource, title: "虚拟指南出处" }],
});
const hangul = /[\uac00-\ud7a3]/;
const clickable = node => descendants(node).filter(child => child.listeners.has("click"));

test("캠퍼스 안내는 화면 언어로 받고, 언어를 바꾸면 그 언어로 다시 받아 열린 상세와 초점을 지킨다", async () => {
  const page = loadPage();
  page.cards[5].click();
  page.finish({ places: [{ ...campusPlace("first"), hours: "가상 운영 시간" }] });
  await setImmediate();
  clickable(page.content(5))[0].click();
  const title = page.focus();
  assert.equal(title.textContent, "가상 장소 first");
  assert.match(text(page.content(5)), /위치 · 가상 건물 1층/);

  page.evaluate('applyLang("en")');
  assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/campus-guide", "/api/v1/campus-guide?lang=en"]);
  // 다시 받는 동안 잠그거나 테크모를 바꾸지 않는다.
  assert.equal(page.evaluate("busy"), false);
  page.finish({ places: [englishPlace("first")] });
  await setImmediate();
  const content = text(page.content(5));
  assert.match(content, /Location · Fictional Bldg\., 1st floor/);
  assert.match(content, /Hours · Fictional hours/);
  assert.match(content, /Back to list/);
  assert.doesNotMatch(content, hangul);
  // 상세는 열린 채이고, 제목에 있던 초점은 새 제목으로 옮긴다.
  assert.equal(page.focus().textContent, "Fictional place first");
  assert.notEqual(page.focus(), title);

  // 목록으로 돌아가도 새 요청 없이 그 언어의 목록이다.
  clickable(page.content(5)).find(node => node.textContent === "Back to list").click();
  assert.match(text(page.focus()), /Fictional place first · Fictional student help/);
  assert.equal(page.requests.length, 2);

  // 받지 못하면 앞서 그린 영어 목록을 그대로 두고 오류를 보이지 않는다.
  page.evaluate('applyLang("zh")');
  page.responses[2].resolve({ ok: false, status: 503, json: async () => ({}) });
  await setImmediate();
  assert.match(text(page.content(5)), /Fictional place first/);
  assert.doesNotMatch(text(page.content(5)), /다시 시도|Try again|重试/);

  // 영어 글이 보이는 채로 영어로 돌아오면 다시 받지 않는다. 중국어로 받는 사이 영어로 돌아왔으면 늦게 온 중국어는 버린다.
  page.evaluate('applyLang("en")');
  assert.equal(page.requests.length, 3);
  page.evaluate('applyLang("zh")');
  page.evaluate('applyLang("en")');
  assert.deepEqual(page.requests.slice(3).map(([url]) => url), ["/api/v1/campus-guide?lang=zh"]);
  page.finish({ places: [chinesePlace("first")] }, 3);
  await setImmediate();
  assert.match(text(page.content(5)), /Fictional place first/);
  assert.doesNotMatch(text(page.content(5)), /虚拟/);

  // 다시 중국어로 바꾸면 받아 바꾸고, 목록의 같은 장소 단추에 있던 초점은 새 단추로 옮긴다.
  page.evaluate('applyLang("zh")');
  page.finish({ places: [chinesePlace("first")] }, 4);
  await setImmediate();
  assert.match(text(page.content(5)), /虚拟地点 first · 虚拟学生服务/);
  assert.doesNotMatch(text(page.content(5)), /Fictional/);
  assert.equal(page.focus().textContent, "虚拟地点 first · 虚拟学生服务");
  assert.equal(page.requests.length, 5);
});

test("학사 일정·캠퍼스 안내를 닫은 뒤에는 언어를 바꿔도 다시 받지 않는다", async () => {
  const page = loadPage();
  page.cards[5].click();
  page.finish({ places: [campusPlace("first")] });
  await setImmediate();
  page.close(5);
  page.evaluate('applyLang("en")');
  assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/campus-guide"]);
  // 영어 화면에서 여는 패널은 처음부터 영어로 받는다.
  page.cards[4].click();
  assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/campus-guide", "/api/v1/academic-calendar/2027/1?lang=en"]);
});

test("빈 캠퍼스 안내의 안내 문구와 상세의 이름표는 사전을 따른다", async () => {
  const page = loadPage();
  page.evaluate('applyLang("zh")');
  page.cards[5].click();
  assert.equal(page.requests[0][0], "/api/v1/campus-guide?lang=zh");
  page.finish({ places: [] });
  await setImmediate();
  assert.match(text(page.content(5)), /没有可显示的地点。/);
  assert.doesNotMatch(text(page.content(5)), hangul);
});

test("장소 목록과 필수 글자 필드의 잘못된 응답은 오류로 처리한다", async () => {
  for (const result of [{ places: {} }, { places: [{ ...campusPlace(), id: 3 }] }, { places: [{ ...campusPlace(), name: null }] }, { places: [{ ...campusPlace(), purpose: undefined }] }, { places: [{ ...campusPlace(), location: 3 }] }]) {
    const page = loadPage();
    page.cards[5].click();
    page.finish(result);
    await setImmediate();
    assert.equal(petState(page), "error");
    assert.match(text(page.content(5)), /다시 시도/);
  }
});

test("빈 장소 목록은 항목을 만들지 않고 답변을 보류한다", async () => {
  const page = loadPage();
  page.cards[5].click();
  page.finish({ places: [] });
  await setImmediate();
  assert.equal(petState(page), "hold");
  assert.match(text(page.content(5)), /없/);
  assert.equal(descendants(page.content(5)).filter(node => node.listeners.has("click")).length, 0);
});

test("출처는 안전한 주소와 날짜 확인일을 함께 갖출 때만 링크로 만든다", async () => {
  const page = loadPage();
  page.cards[4].click();
  const sources = [guideSource, { ...guideSource, title: "가상 위험 주소", url: "javascript:alert(1)" }, { ...guideSource, title: "가상 확인일 없음", checked_on: null }];
  page.finish({ events: [{ ...calendarEvent("가상 링크 일정", "2027-02-11"), sources }] });
  await setImmediate();
  const content = calendarList(page);
  assert.equal(descendants(content).filter(node => node.attributes.has("href")).length, 1);
  assert.match(text(content), /가상 위험 주소/);
  assert.match(text(content), /가상 확인일 없음/);
  // 출처 칸에는 출처 줄만 있다. 출처 아래에 붙던 안내 글은 없다.
  const boxes = descendants(content).filter(node => node.className === "sources");
  assert.equal(boxes.length, 1);
  assert.deepEqual(boxes[0].children.map(line => text(line).match(/가상 [^(·]+/)?.[0].trim()), ["가상 안내 출처", "가상 위험 주소", "가상 확인일 없음"]);
  assert.doesNotMatch(text(content), /다시 확인/);
});

test("전환 콜백 전에 새 대화를 눌러도 늦은 전환이 패널을 다시 열지 않는다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start });
  page.cards[4].click();
  page.get("#reset").click();
  queue.pending[0].apply();
  queue.pending[0].finish();
  await setImmediate();
  assertState(page, null);
  assert.equal(page.focus(), page.get("#question"));
  assert.equal(page.requests.length, 0);
});

// --- 졸업 요건 진단·비교과 추천도 같은 움직임으로 열고 닫는다(저장소 소유자 요청, 2026-12-29) ---------------------------

// 대화 영역에 연 화면. 없으면 undefined다.
const openedScreen = page => page.get("#transcript").children.find(node => node.className?.split(" ").includes("feature-screen"));
const backButton = page => descendants(openedScreen(page)).find(node => node.className === "screen-back");

test("졸업 요건 진단·비교과 추천 화면은 누른 카드에서 커져 열리고, 뒤로 가면 그 카드로 줄어든다", async () => {
  for (const index of [GRADUATION, BISKIT]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    const card = page.cards[index];
    const marked = () => page.cards.filter(node => node.attributes.has("data-morph"));
    card.click();
    assert.deepEqual(marked(), [card]);
    assert.equal(page.body.dataset.featureDirection, "open");
    assert.equal(openedScreen(page), undefined);
    queue.pending[0].apply();
    const screen = openedScreen(page);
    assertScreenTitle(page.focus(), index);
    queue.pending[0].finish();
    await setImmediate();
    assert.deepEqual(marked(), []);
    assert.equal(page.body.dataset.featureDirection, undefined);
    page.response.resolve({ ok: false });
    await setImmediate();

    backButton(page).click();
    assert.deepEqual(marked(), [card]);
    assert.equal(page.body.dataset.featureDirection, "back");
    // 화면을 바꾸는 콜백 전에는 열린 화면이 그대로 있다. 한 번 더 눌러도 전환은 하나다.
    assert.equal(openedScreen(page), screen);
    backButton(page).click();
    assert.equal(queue.pending.length, 2);
    queue.pending[1].apply();
    assert.equal(openedScreen(page), undefined);
    assert.equal(page.focus(), card);
    // 마우스가 그 자리에 있어도 카드가 바로 떠오르지 않는다.
    assert.equal(card.attributes.has("data-restored"), true);
    queue.pending[1].finish();
    await setImmediate();
    assert.deepEqual(marked(), []);
    assert.equal(page.body.dataset.featureDirection, undefined);
    assert.equal(page.requests.length, 1);
  }
});

test("움직임 줄이기이거나 전환을 쓸 수 없으면 졸업 요건 진단·비교과 추천 화면이 바로 열리고 닫힌다", () => {
  const broken = () => { throw new Error("virtual unsupported transition"); };
  for (const index of [GRADUATION, BISKIT]) {
    const queue = transitions();
    for (const options of [{}, { transition: broken }, { transition: queue.start, reduced: true }]) {
      const page = loadPage(options);
      page.cards[index].click();
      assertScreenTitle(page.focus(), index);
      assert.equal(page.requests.length, 1);
      backButton(page).click();
      assert.equal(openedScreen(page), undefined);
      assert.equal(page.focus(), page.cards[index]);
      assert.equal(page.cards[index].attributes.has("data-morph"), false);
      assert.equal(page.body.dataset.featureDirection, undefined);
    }
    assert.equal(queue.pending.length, 0);
  }
});

test("여는 중에 로그아웃하거나 질문을 보내면 움직임을 남기지 않고, 로그아웃한 뒤에는 화면도 요청도 없다", async () => {
  const out = transitions();
  const left = loadPage({ transition: out.start });
  left.cards[GRADUATION].click();
  left.get("#demo-logout").click();
  assert.equal(out.pending[0].skipCount, 1);
  out.pending[0].apply();
  out.pending[0].finish();
  await setImmediate();
  assert.equal(openedScreen(left), undefined);
  assert.equal(left.requests.length, 0);
  assert.equal(left.cards[GRADUATION].attributes.has("data-morph"), false);
  assert.equal(left.body.dataset.featureDirection, undefined);

  // 질문을 보내면 채팅 화면으로 옮기기 전에 열던 패널을 마저 놓는다. 돌아오면 그 패널이 열려 있다.
  const asked = transitions();
  const page = loadPage({ transition: asked.start });
  page.cards[CAMPUS].click();
  submitQuestion(page);
  assert.equal(asked.pending[0].skipCount, 1);
  assertState(page, CAMPUS);
  assert.equal(page.cards[CAMPUS].attributes.has("data-morph"), false);
  assert.equal(page.body.dataset.featureDirection, undefined);
});

// 새 검사들이 함께 쓰는 것. 가상 학생의 진단 결과와, 지금까지 시작된 화면 전환을 모두 끝내는 함수다.
const fictionalDiagnosis = { ok: true, status: 200, json: async () => ({ profile: { id: "demo-d02", label: "가상 학생 D02" }, items: [{ id: "total_credits", label: "가상 학점", status: "met", current: "40학점", required: "40학점", basis: null }] }) };
const settler = queue => { let seen = 0; return async () => { for (const each of queue.pending.slice(seen)) { each.apply(); each.finish(); } seen = queue.pending.length; await setImmediate(); }; };
const busyState = page => [page.evaluate("busy"), page.evaluate("assistantState"), page.get("#status").textContent];

test("졸업 요건 진단 화면을 둔 채 질문을 보내고 채팅 화면에서 로그아웃하면, 그 화면이 첫 화면으로 되돌아오지 않는다", async () => {
  for (const index of [GRADUATION, BISKIT]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    const settle = settler(queue);
    page.cards[index].click();
    await settle();
    page.response.resolve(fictionalDiagnosis);
    await setImmediate();
    page.tick();
    await setImmediate();
    const screen = openedScreen(page);
    assert.equal(screen.dataset.fill, "show");
    submitQuestion(page);
    // 채팅 화면으로 옮기면서 첫 화면의 내용(열어 둔 화면)을 떼어 둔다.
    await settle();
    assert.equal(page.body.attributes.get("data-view"), "chat");
    assert.equal(openedScreen(page), undefined);
    page.get("#demo-logout").click();
    // 첫 화면으로 되돌리는 콜백은 로그아웃 처리가 끝난 뒤에 온다. 그때 떼어 둔 화면을 다시 붙이면 안 되고, 카드 묶음이 놓여야 한다.
    // 로그아웃한 그 자리에서, 접어 둔 것 안에도 앞 학생의 화면이 남아 있지 않다.
    assert.equal(page.evaluate("homeNodes").includes(screen), false);
    await settle();
    assert.equal(page.body.attributes.get("data-view"), "home");
    assert.equal(openedScreen(page), undefined);
    assert.deepEqual(page.get("#transcript").children, [page.get("#empty")]);
    // 다음 사람이 들어와 첫 화면이 보일 때에도 앞 학생의 화면은 없고, 카드는 잠겨 있지 않다.
    await page.selectStudent();
    page.tick();
    await settle();
    page.tick();
    await settle();
    assert.equal(page.get("#main-screen").hidden, false);
    assert.deepEqual(page.get("#transcript").children, [page.get("#empty")]);
    assert.equal(page.evaluate("graduationTurn"), null);
    assert.deepEqual(locked(page), unlocked);
    // 같은 카드를 누르면 새 화면이 열린다.
    page.cards[index].click();
    await settle();
    assert.notEqual(openedScreen(page), undefined);
    assert.notEqual(openedScreen(page), screen);
  }
});

test("아직 불러오는 중인 졸업 요건 진단·비교과 추천 화면을 닫으면 잠금을 바로 풀고, 뒤늦게 끝난 그 요청은 새 요청의 잠금을 풀지 않는다", async () => {
  for (const reduced of [false, true]) for (const index of [GRADUATION, BISKIT]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start, reduced, abort: true });
    const settle = settler(queue);
    const card = page.cards[index];
    card.click();
    await settle();
    assert.deepEqual(locked(page), lockedActions);
    backButton(page).click();
    // 요청은 끊겼다. 끊긴 요청이 돌아오기 전에, 카드가 화면에 돌아오기 전에 잠금이 풀려 있다. 상태 줄과 테크모도 평소로 돌아와 있다.
    assert.equal(page.requests[0][1].signal.aborted, true);
    assert.deepEqual(busyState(page), [false, "idle", ""]);
    assert.deepEqual(locked(page), unlocked);
    await settle();
    assert.equal(openedScreen(page), undefined);
    assert.equal(page.focus(), card);
    assert.equal(page.focusLocked.at(-1), false);
    assert.equal(page.requests.length, 1);
  }
  // 답은 왔지만 학생 기록을 아직 기다리는 중에 닫은 요청은 끊어도 바로 끝나지 않는다. 그 요청이 뒤늦게 끝나도 새 요청의 잠금은 그대로이고,
  // 새 요청은 제 차례에 끝나며 잠금을 푼다(풀었다는 표시가 요청마다 따로 있다).
  for (const index of [GRADUATION, BISKIT]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start, abort: true });
    const settle = settler(queue);
    page.evaluate("globalThis.recordDone = []; globalThis.StudentRecord = { load: () => new Promise(done => { recordDone.push(done); }) }");
    const card = page.cards[index];
    card.click();
    await settle();
    page.response.resolve(fictionalDiagnosis);
    await setImmediate();
    assert.deepEqual(locked(page), lockedActions);
    backButton(page).click();
    assert.deepEqual(busyState(page), [false, "idle", ""]);
    assert.deepEqual(locked(page), unlocked);
    await settle();
    assert.equal(page.focus(), card);
    assert.equal(page.focusLocked.at(-1), false);
    card.click();
    await settle();
    assert.deepEqual(locked(page), lockedActions);
    page.evaluate("recordDone[0](null)");
    await setImmediate();
    assert.deepEqual(locked(page), lockedActions);
    assert.equal(openedScreen(page).dataset.fill, "wait");
    page.responses[1].resolve(fictionalDiagnosis);
    await setImmediate();
    page.evaluate("recordDone[1](null)");
    await setImmediate();
    assert.equal(openedScreen(page).dataset.fill, "show");
    assert.deepEqual(locked(page), unlocked);
  }
});

test("아직 불러오는 중인 학사 일정·캠퍼스 안내를 닫으면 요청을 끊고 잠금을 바로 풀며, 뒤늦게 끝난 그 요청은 새 요청의 잠금을 풀지 않는다", async () => {
  for (const index of panelCards) {
    const page = loadPage({ abort: true });
    page.cards[index].click();
    assert.deepEqual(locked(page), lockedActions);
    page.close(index);
    // 요청은 끊겼고, 끊긴 요청이 돌아오기 전에 이미 풀려 있다. 상태 줄과 테크모도 평소로 돌아와 있다.
    assert.equal(page.requests[0][1].signal.aborted, true);
    assertState(page, null);
    assert.deepEqual(busyState(page), [false, "idle", ""]);
    assert.deepEqual(locked(page), unlocked);
    page.cards[PHOTO].click();
    assert.equal(page.get("#photo-file").clicks, 1);
    // 같은 패널을 바로 다시 열면 새로 조회한다. 끊긴 앞 요청이 끝나도 새 요청의 잠금은 그대로다.
    page.cards[index].click();
    assert.equal(page.requests.length, 2);
    assert.deepEqual(locked(page), lockedActions);
    await setImmediate();
    assert.deepEqual(locked(page), lockedActions);
    assert.equal(page.panel(index).dataset.fill, "wait");
    await settlePanel(page, index);
    assert.deepEqual(locked(page), unlocked);
    // 다 받은 패널을 닫을 때는, 그사이 다른 요청이 걸어 둔 잠금을 풀지 않는다.
    page.evaluate('setBusy(true, "가상 요청을 보내는 중…")');
    page.close(index);
    assert.equal(page.evaluate("busy"), true);
    assert.equal(page.get("#status").textContent, "가상 요청을 보내는 중…");
  }
});

test("불러오는 중인 패널에서 다른 패널로 바로 옮기면 앞 요청을 끊고, 옮겨 간 패널은 「다시 시도」 없이 바로 조회한다", async () => {
  const page = loadPage({ abort: true });
  page.cards[CALENDAR].click();
  page.cards[CAMPUS].click();
  assertState(page, CAMPUS);
  assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/academic-calendar/2027/1", "/api/v1/campus-guide"]);
  assert.deepEqual(page.requests.map(([, options]) => options.signal.aborted), [true, false]);
  assert.equal(descendants(page.content(CAMPUS)).some(node => node.textContent === "다시 시도"), false);
  assert.deepEqual(locked(page), lockedActions);
  // 끊긴 일정 요청이 끝나도 장소 요청의 잠금은 그대로이고, 닫힌 일정 패널에는 아무것도 그리지 않는다.
  const before = text(page.content(CALENDAR));
  await setImmediate();
  assert.deepEqual(locked(page), lockedActions);
  assert.equal(text(page.content(CALENDAR)), before);
  await settlePanel(page, CAMPUS);
  assert.deepEqual(locked(page), unlocked);
  assert.equal(petState(page), "hold");
});

test("답은 왔고 여는 움직임이 끝나기를 기다리는 패널을 닫아도 잠금을 바로 푼다", async () => {
  for (const index of panelCards) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start, abort: true });
    page.cards[index].click();
    // 화면은 바뀌었지만 여는 움직임(queue.pending[0])은 아직 끝나지 않았다.
    queue.pending[0].apply();
    await setImmediate();
    page.finish(index === CALENDAR ? { events: [] } : { places: [] });
    await setImmediate();
    assert.deepEqual(locked(page), lockedActions);
    page.close(index);
    assert.deepEqual(busyState(page), [false, "idle", ""]);
    assert.deepEqual(locked(page), unlocked);
    for (const each of queue.pending) { each.apply(); each.finish(); }
    await setImmediate();
    await setImmediate();
    assertState(page, null);
    assert.deepEqual(locked(page), unlocked);
    assert.equal(page.evaluate("panelRequest"), null);
  }
});

test("다 받은 졸업 요건 진단 화면을 닫을 때는, 다른 요청이 걸어 둔 잠금을 풀지 않는다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start, abort: true });
  const settle = settler(queue);
  page.cards[GRADUATION].click();
  await settle();
  page.response.resolve(fictionalDiagnosis);
  await setImmediate();
  page.tick();
  await setImmediate();
  assert.equal(openedScreen(page).dataset.fill, "show");
  assert.equal(page.evaluate("busy"), false);
  // 사진 질문처럼, 화면이 아직 바뀌기 전에 다른 요청이 잠금을 건 때다.
  page.evaluate('setBusy(true, "가상 요청을 보내는 중…")');
  backButton(page).click();
  await settle();
  assert.equal(openedScreen(page), undefined);
  assert.equal(page.evaluate("busy"), true);
  assert.equal(page.get("#status").textContent, "가상 요청을 보내는 중…");
});

test("요청을 끊을 수 없는 브라우저에서 답은 왔고 학생 기록을 기다리는 중에 닫아도, 닫히는 움직임을 기다리지 않고 잠금을 푼다", async () => {
  for (const index of [GRADUATION, BISKIT]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    page.evaluate("globalThis.StudentRecord = { load: () => new Promise(done => { globalThis.recordDone = done; }) }");
    page.cards[index].click();
    queue.pending[0].apply();
    queue.pending[0].finish();
    await setImmediate();
    page.response.resolve(fictionalDiagnosis);
    await setImmediate();
    assert.equal(openedScreen(page).dataset.fill, "wait");
    assert.deepEqual(locked(page), lockedActions);
    backButton(page).click();
    assert.deepEqual(locked(page), lockedActions);
    // 닫히는 움직임(queue.pending[1])은 끝내지 않는다.
    page.evaluate("recordDone(null)");
    await setImmediate();
    assert.deepEqual(locked(page), unlocked);
    assert.equal(queue.pending.length, 2);
  }
});

test("닫은 화면의 요청이 닫히는 움직임 도중에 끝나면, 움직임이 끝나기를 기다리지 않고 잠금을 푼다", async () => {
  // 요청을 끊을 수 없을 때(AbortController가 없을 때)에도 그렇다. 닫히는 움직임(queue.pending[1])은 끝내지 않고 본다.
  for (const index of [GRADUATION, BISKIT]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    page.cards[index].click();
    queue.pending[0].apply();
    queue.pending[0].finish();
    await setImmediate();
    backButton(page).click();
    assert.deepEqual(locked(page), lockedActions);
    page.response.reject(new Error("virtual network failure"));
    await setImmediate();
    assert.deepEqual(locked(page), unlocked);
    assert.equal(queue.pending.length, 2);
  }
  for (const index of panelCards) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    page.cards[index].click();
    queue.pending[0].apply();
    queue.pending[0].finish();
    await setImmediate();
    assert.deepEqual(locked(page), lockedActions);
    page.close(index);
    page.response.resolve({ ok: false });
    await setImmediate();
    assert.deepEqual(locked(page), unlocked);
    assert.equal(queue.pending.length, 2);
  }
});

test("졸업 요건 진단을 불러오는 중에 로그아웃하면 요청을 끊고 잠금을 바로 풀어, 다음에 들어온 사람이 기다리지 않는다", async () => {
  for (const animated of [true, false]) {
    const queue = transitions();
    const page = loadPage({ ...(animated ? { transition: queue.start } : {}), abort: true });
    const settle = settler(queue);
    page.cards[GRADUATION].click();
    await settle();
    assert.equal(page.evaluate("busy"), true);
    assert.deepEqual(locked(page), lockedActions);
    page.get("#demo-logout").click();
    // 요청은 끊겼고, 끊긴 요청이 돌아오기 전에 이미 풀려 있다.
    assert.equal(page.requests[0][1].signal.aborted, true);
    assert.equal(page.evaluate("busy"), false);
    assert.deepEqual(locked(page), unlocked);
    assert.equal(page.get("#status").textContent, "");
    await settle();
    assert.equal(openedScreen(page), undefined);
    // 다음에 들어온 사람이 연 요청의 잠금은, 앞 사람의 끊긴 요청이 끝난 뒤에도 그대로다.
    await page.selectStudent();
    page.tick();
    await settle();
    page.cards[BISKIT].click();
    await settle();
    assert.equal(page.requests.length, 2);
    assert.deepEqual(locked(page), lockedActions);
    assert.notEqual(openedScreen(page), undefined);
  }
});

test("접어 둔 뒤에 닫았거나 다시 받은 화면은, 채팅 화면에서 돌아올 때 닫히지 않는 화면으로 되살아나지 않는다", async () => {
  const start = async () => {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    const settle = settler(queue);
    page.cards[GRADUATION].click();
    await settle();
    page.response.resolve({ ok: false });
    await setImmediate();
    return { page, settle, screen: openedScreen(page) };
  };
  const endRequests = async page => { for (const each of page.responses) each.resolve({ ok: false }); await setImmediate(); await setImmediate(); };
  const cardsShown = page => page.get("#transcript").children.length === 1 && page.get("#transcript").children[0] === page.get("#empty");

  // 질문을 보내고, 채팅 화면으로 바뀌는 콜백이 오기 전에 화면의 「뒤로」를 누른다.
  const closed = await start();
  const back = backButton(closed.page);
  submitQuestion(closed.page);
  back.click();
  await closed.settle();
  await endRequests(closed.page);
  closed.page.get("#chat-back").click();
  await closed.settle();
  assert.equal(closed.page.body.attributes.get("data-view"), "home");
  assert.equal(openedScreen(closed.page), undefined);
  assert.equal(cardsShown(closed.page), true);

  // 질문을 보내고, 콜백이 오기 전에 「다시 시도」를 누른다. 돌아오면 새로 받은 화면이 열려 있고 「뒤로」로 닫힌다.
  const retried = await start();
  const retry = descendants(retried.screen).find(node => node.className === "retry");
  submitQuestion(retried.page);
  retry.click();
  await retried.settle();
  await endRequests(retried.page);
  retried.page.get("#chat-back").click();
  await retried.settle();
  assert.equal(retried.page.body.attributes.get("data-view"), "home");
  assert.notEqual(openedScreen(retried.page), retried.screen);
  assert.equal(openedScreen(retried.page), retried.page.evaluate("graduationTurn"));
  backButton(retried.page).click();
  await retried.settle();
  assert.equal(openedScreen(retried.page), undefined);
  assert.equal(cardsShown(retried.page), true);

  // 채팅 화면에서 「뒤로」를 누르고, 콜백이 오기 전에 「새 대화」를 누른다.
  const fresh = await start();
  submitQuestion(fresh.page);
  await fresh.settle();
  await endRequests(fresh.page);
  fresh.page.get("#chat-back").click();
  fresh.page.get("#reset").click();
  await fresh.settle();
  assert.equal(fresh.page.body.attributes.get("data-view"), "home");
  assert.equal(openedScreen(fresh.page), undefined);
  assert.equal(cardsShown(fresh.page), true);
});

test("닫는 중에 다른 카드를 열면 닫던 화면은 마저 닫고, 여는 중에 다른 카드를 열면 열던 화면은 버린다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start });
  page.cards[CALENDAR].click();
  queue.pending[0].apply();
  queue.pending[0].finish();
  await settlePanel(page, CALENDAR);
  page.close(CALENDAR);
  // 닫는 콜백이 오기 전에 졸업 요건 진단을 연다.
  page.cards[GRADUATION].click();
  assertState(page, null);
  assert.equal(queue.pending[1].skipCount, 1);
  assert.equal(queue.pending.length, 3);
  // 졸업 요건 진단의 콜백이 오기 전에 비교과 추천을 연다. 버린 졸업 요건 진단은 늦은 콜백이 와도 열리지 않는다.
  page.cards[BISKIT].click();
  assert.equal(queue.pending[2].skipCount, 1);
  queue.pending[2].apply();
  assert.equal(openedScreen(page), undefined);
  queue.pending[3].apply();
  for (const each of queue.pending) each.finish();
  await setImmediate();
  assertScreenTitle(page.focus(), BISKIT);
  assert.equal(page.get("#transcript").children.filter(node => node === openedScreen(page)).length, 1);
  assert.deepEqual(page.requests.slice(1).map(([url]) => url), [graduationPath]);
  assert.equal(page.cards.some(card => card.attributes.has("data-morph")), false);
});

test("열려 있는 화면에서 다시 시도하면 움직이지 않고 같은 자리에서 다시 받는다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start });
  page.cards[GRADUATION].click();
  queue.pending[0].apply();
  queue.pending[0].finish();
  page.response.resolve({ ok: false });
  await setImmediate();
  descendants(openedScreen(page)).find(node => node.textContent === "다시 시도").click();
  assert.equal(queue.pending.length, 1);
  assertScreenTitle(page.focus(), GRADUATION);
  assert.deepEqual(page.requests.map(([url]) => url), [graduationPath, graduationPath]);
});

test("내용을 받는 동안은 기다린다는 표시(wait)를, 받았거나 받지 못했으면 다 됐다는 표시(show)를 판에 둔다", async () => {
  const filled = page => page.panel(CAMPUS).dataset.fill;
  const page = loadPage();
  page.cards[CAMPUS].click();
  assert.equal(filled(page), "wait");
  page.finish({ places: [campusPlace()] });
  await setImmediate();
  assert.equal(filled(page), "show");
  for (const answer of [{ ok: false, status: 500, json: async () => ({}) }, { ok: true, status: 200, json: async () => ({ places: "가상" }) }]) {
    const failed = loadPage();
    failed.cards[CAMPUS].click();
    failed.response.resolve(answer);
    await setImmediate();
    assert.equal(filled(failed), "show");
    assert.ok(descendants(failed.content(CAMPUS)).some(node => node.textContent === "다시 시도"));
  }
  // 다른 요청을 기다리는 중이라 받지 못하는 안내도 기다리는 모습으로 남지 않는다.
  const busy = loadPage();
  busy.evaluate("setBusy(true)");
  busy.cards[CAMPUS].click();
  assert.equal(filled(busy), "show");

  for (const index of [GRADUATION, BISKIT]) {
    const waiting = loadPage();
    waiting.cards[index].click();
    const screen = openedScreen(waiting);
    assert.equal(screen.dataset.fill, "wait");
    // 같은 글을 상태 줄이 읽어 주므로 화면의 글은 읽기 도구에 숨긴다.
    const [hint] = descendants(screen).filter(node => node.className === "hint");
    assert.equal(hint.textContent, waiting.get("#status").textContent);
    assert.equal(hint.attributes.get("aria-hidden"), "true");
    waiting.response.resolve({ ok: false });
    await setImmediate();
    assert.equal(screen.dataset.fill, "show");
    assert.equal(descendants(screen).some(node => node.className === "hint"), false);
  }
});

test("카드가 커지는 중에 받은 답은 다 커진 뒤에 놓고, 그사이 닫으면 놓지 않는다", async () => {
  const answered = body => ({ ok: true, status: 200, json: async () => body });
  const failure = { ok: false, status: 500, json: async () => ({}) };
  const item = { id: "total_credits", label: "가상 학점", status: "met", current: "40학점", required: "40학점", basis: null };
  const result = answered({ profile: { id: "demo-d02", label: "가상 학생 D02" }, items: [item] });
  for (const [index, answer] of [[CAMPUS, answered({ places: [campusPlace()] })], [CAMPUS, failure], [GRADUATION, result], [GRADUATION, failure], [BISKIT, result], [BISKIT, failure]]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    page.cards[index].click();
    queue.pending[0].apply();
    const screen = index === CAMPUS ? page.panel(CAMPUS) : openedScreen(page);
    const inside = () => descendants(index === CAMPUS ? page.content(CAMPUS) : screen);
    const hints = () => inside().filter(node => node.className === "hint").length;
    page.response.resolve(answer);
    await setImmediate();
    // 움직이는 동안에는 기다리는 모습 그대로다.
    assert.deepEqual([screen.dataset.fill, hints(), page.evaluate("busy"), page.evaluate("assistantState")], ["wait", 1, true, "searching"]);
    queue.pending[0].finish();
    await setImmediate();
    assert.deepEqual([screen.dataset.fill, hints(), page.evaluate("busy")], ["show", 0, false]);
    assert.equal(inside().some(node => node.textContent === "다시 시도"), answer === failure);

    // 답을 받은 뒤 다 커지기 전에 닫으면, 놓지 않고 잠금만 푼다. 브라우저는 건너뛴 움직임을 바로 끝낸다.
    const closing = transitions();
    const left = loadPage({ transition: closing.start });
    left.cards[index].click();
    closing.pending[0].apply();
    closing.pending[0].onSkip = closing.pending[0].finish;
    const gone = index === CAMPUS ? left.panel(CAMPUS) : openedScreen(left);
    left.response.resolve(answer);
    await setImmediate();
    if (index === CAMPUS) left.close(CAMPUS);
    else backButton(left).click();
    await setImmediate();
    assert.deepEqual([gone.dataset.fill, left.evaluate("busy"), left.evaluate("assistantState")], ["wait", false, "idle"]);
    closing.pending[1].apply();
    closing.pending[1].finish();
    await setImmediate();
    assertState(left, null);
    assert.equal(left.focus(), left.cards[index]);
  }
});

test("연 화면의 제목에 초점을 줄 때 페이지를 멋대로 옮기지 않고, 제목이 화면 밖일 때만 보일 만큼 옮긴다", () => {
  const page = loadPage();
  const title = page.panel(CALENDAR).querySelector("[data-panel-title]");
  const calls = [];
  title.focus = options => calls.push(["focus", options?.preventScroll]);
  title.scrollIntoView = options => calls.push(["scroll", options?.block]);
  page.cards[CALENDAR].click();
  assert.deepEqual(calls, [["focus", true], ["scroll", "nearest"]]);
});

// 화면이 움직이는 동안 브라우저가 만드는 움직임의 흉내. 조각 하나에 이름이 다른 움직임이 둘일 수 있다.
const partMoves = names => names.map(([pseudoElement, animationName]) => {
  const move = { animationName, effect: { pseudoElement, getKeyframes: () => [{ easing: "가상 빠르기", width: "7px" }, {}], setKeyframes: frames => { move.frames = JSON.parse(JSON.stringify(frames)); } } };
  return move;
});

test("커지는 판은 카드 자리에서 화면 자리로 가고, 판 안의 그림은 제자리에 있으며, 아이콘과 이름은 아이콘 크기에 맞춰 커진다", async () => {
  const seat = (left, top, width, height) => () => ({ left, top, width, height, right: left + width, bottom: top + height });
  const place = (page, node, box, icon, heading, selector) => {
    node.getBoundingClientRect = seat(...box);
    for (const [part, size] of [[".feature-badge", icon], [selector, heading]]) {
      node.parts.set(part, Object.assign(page.document.createElement("span"), { getBoundingClientRect: seat(...size) }));
    }
  };
  const names = [["::view-transition-group(feature-morph)", "판"], ["::view-transition-old(feature-morph)", "part-out"], ["::view-transition-old(feature-morph)", "part-still"],
    ["::view-transition-new(feature-morph)", "part-in"], ["::view-transition-new(feature-morph)", "part-still"], ["::view-transition-group(feature-name)", "이름"], ["::view-transition-group(root)", "바탕"]];
  const queue = transitions();
  const page = loadPage({ transition: queue.start });
  page.evaluate("window.innerHeight = 900");
  const card = page.cards[CALENDAR], panel = page.panel(CALENDAR);
  place(page, card, [100, 600, 200, 80], [110, 620, 20, 20], [110, 615, 120, 30], ".card-heading, .panel-title");
  place(page, panel, [40, 300, 1000, 5000], [60, 330, 40, 40], [50, 320, 300, 60], ".card-heading, .panel-title");
  let moves = partMoves(names);
  page.document.getAnimations = () => moves;

  card.click();
  queue.pending[0].apply();
  await setImmediate();
  const frames = () => Object.fromEntries(moves.map(({ animationName, effect, frames }) => [`${effect.pseudoElement.replace("::view-transition-", "")} ${animationName}`, frames]));
  // 화면이 아무리 길어도 판은 화면 아래 끝(900px)에서 24px 아래까지만 자란다.
  assert.deepEqual(frames()["group(feature-morph) 판"], [
    { transform: "translate(100px, 600px)", width: "200px", height: "80px", easing: "가상 빠르기" },
    { transform: "translate(40px, 300px)", width: "1000px", height: "624px" },
  ]);
  // 판의 왼쪽 위가 (-60, -300) 움직이므로 그림은 그만큼 반대로 간다. 카드 그림은 처음 자리에, 화면 그림은 끝 자리에 멈춰 있다.
  assert.deepEqual(frames()["old(feature-morph) part-still"].map(frame => frame.objectPosition), ["0px 0px", "60px 300px"]);
  assert.deepEqual(frames()["new(feature-morph) part-still"].map(frame => frame.objectPosition), ["-60px -300px", "0px 0px"]);
  // 카드의 아이콘은 화면의 절반 크기다. 그 배율로 줄인 묶음의 아이콘이 카드의 아이콘 자리에 정확히 온다: 105 + .5 × 10 = 110, 615 + .5 × 10 = 620.
  assert.deepEqual(frames()["group(feature-name) 이름"].map(frame => frame.transform), ["translate(105px, 615px) scale(0.5)", "translate(50px, 320px) scale(1)"]);
  // 나타나고 사라지는 움직임과 바탕은 건드리지 않는다.
  for (const name of ["old(feature-morph) part-out", "new(feature-morph) part-in", "group(root) 바탕"]) assert.equal(frames()[name], undefined, name);
  queue.pending[0].finish();
  await setImmediate();

  // 닫을 때는 같은 자리를 거꾸로 간다. 이번에는 카드의 묶음을 두 배로 키워 화면의 아이콘 자리에 맞춘다: 60 + 2 × 0 = 60, 320 + 2 × 5 = 330.
  moves = partMoves(names);
  page.close(CALENDAR);
  queue.pending[1].apply();
  await setImmediate();
  assert.deepEqual(frames()["group(feature-morph) 판"].map(({ transform, height }) => [transform, height]), [["translate(40px, 300px)", "624px"], ["translate(100px, 600px)", "80px"]]);
  assert.deepEqual(frames()["group(feature-name) 이름"].map(frame => frame.transform), ["translate(60px, 320px) scale(2)", "translate(110px, 615px) scale(1)"]);
});

// ── 끝난 요청 뒤에 남던 테크모의 「찾는 중」, 채팅에서 돌아올 때의 초점 ─────────────────────────
const pendingDots = page => page.get("#pet-dots").hidden === false;
const turns = async (count = 3) => { for (let step = 0; step < count; step++) await setImmediate(); };

test("보고 있지 않은 대화의 답이 실패하면, 테크모가 찾는 중에 머물지 않는다", async () => {
  const page = loadPage();
  submitQuestion(page);
  const asked = page.evaluate("activeConversation");
  assert.equal(asked.pending, true);
  assert.equal(petState(page), "searching");
  assert.equal(pendingDots(page), true);
  // 답을 기다리는 동안 새 대화로 옮긴다. 기다리는 대화는 목록에 남는다.
  page.get("#new-conversation").click();
  assert.equal(page.evaluate("activeConversation"), null);
  assert.equal(page.evaluate("conversations").includes(asked), true);
  assert.equal(petState(page), "searching");
  // 스트림도, 이어서 다시 묻는 JSON 요청도 실패한다.
  page.response.resolve({ ok: false });
  await turns();
  assert.equal(page.requests[1][0], "/api/v1/chat");
  page.responses[1].resolve({ ok: false });
  await turns();
  assert.equal(asked.pending, false);
  // 실패는 그 대화에 읽지 않음으로 남고, 보고 있지 않으므로 오류 모습을 띄우지 않는다.
  assert.equal(asked.unread, true);
  assert.equal(petState(page), "idle");
  assert.equal(pendingDots(page), false);
});

test("답을 기다리던 대화를 지우면, 테크모가 찾는 중에 머물지 않는다", async () => {
  for (const abort of [true, false]) {
    const page = loadPage({ abort });
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    assert.equal(petState(page), "searching");
    // 확인 창에서 「삭제」를 누르면 이 함수가 돈다. 요청을 끊을 수 있는 브라우저에서는 여기서 끊는다.
    page.evaluate("removeConversation(activeConversation)");
    assert.equal(page.evaluate("conversations").includes(asked), false);
    // 지우는 그 자리에서 돌아온다. 요청을 끊을 수 없는 브라우저에서도 그 요청이 끝나기를 기다리지 않는다.
    assert.equal(petState(page), "idle", String(abort));
    assert.equal(pendingDots(page), false);
    await turns();
    if (abort) assert.equal(page.requests[0][1].signal.aborted, true);
    else {
      assert.equal(asked.pending, true);
      for (let index = 0; index < 3; index++) {
        page.responses[index]?.resolve({ ok: false });
        await turns();
      }
    }
    // 뒤늦게 끝난 요청은 테크모를 바꾸지 않는다.
    assert.equal(asked.pending, false, String(abort));
    assert.equal(petState(page), "idle", String(abort));
    assert.equal(pendingDots(page), false);
  }
});

test("다른 대화가 아직 답을 기다리면, 한 대화의 실패가 테크모의 찾는 중을 지우지 않는다", async () => {
  const page = loadPage();
  submitQuestion(page, "가상 첫 질문");
  const first = page.evaluate("activeConversation");
  page.get("#new-conversation").click();
  submitQuestion(page, "가상 둘째 질문");
  const second = page.evaluate("activeConversation");
  assert.notEqual(second, first);
  assert.deepEqual([first.pending, second.pending], [true, true]);
  assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/chat/stream", "/api/v1/chat/stream"]);
  // 보고 있지 않은 첫 대화가 실패한다. 둘째 대화는 아직 답을 기다린다.
  page.responses[0].resolve({ ok: false });
  await turns();
  page.responses[2].resolve({ ok: false });
  await turns();
  assert.deepEqual([first.pending, second.pending], [false, true]);
  assert.equal(petState(page), "searching");
  assert.equal(pendingDots(page), true);
  // 보고 있는 둘째 대화가 실패하면 오류 모습이 된다. 찾는 중을 지우는 일이 그 모습을 평소로 덮지 않는다.
  page.responses[1].resolve({ ok: false });
  await turns();
  page.responses[3].resolve({ ok: false });
  await turns();
  assert.equal(second.pending, false);
  assert.equal(petState(page), "error");
});

test("잠금을 건 요청이 남아 있으면, 대화의 실패가 테크모의 찾는 중을 지우지 않는다", async () => {
  const page = loadPage();
  submitQuestion(page);
  const asked = page.evaluate("activeConversation");
  page.get("#chat-back").click();
  assert.equal(page.body.attributes.get("data-view"), "home");
  // 첫 화면에서 졸업 요건 진단을 부른다. 이 요청은 잠금을 걸고 테크모를 찾는 중으로 둔다.
  page.cards[GRADUATION].click();
  assert.equal(page.evaluate("busy"), true);
  assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/chat/stream", graduationPath]);
  page.responses[0].resolve({ ok: false });
  await turns();
  page.responses[2].resolve({ ok: false });
  await turns();
  assert.equal(asked.pending, false);
  assert.equal(page.evaluate("busy"), true);
  assert.equal(petState(page), "searching");
  assert.equal(pendingDots(page), true);
});

test("학사 일정·캠퍼스 안내를 연 채 채팅 화면에 갔다가 「뒤로」로 돌아오면, 초점이 그 패널의 제목으로 간다", async () => {
  for (const index of panelCards) {
    const page = loadPage();
    page.cards[index].click();
    await settlePanel(page, index);
    assertState(page, index);
    const title = page.panel(index).querySelector("[data-panel-title]");
    submitQuestion(page);
    assert.equal(page.body.attributes.get("data-view"), "chat");
    // 패널을 열 때 초점이 이미 그 제목에 갔다. 그대로 두면 「뒤로」가 초점을 보내지 않아도 통과하므로, 돌아오기 전에 다른 곳에 둔다.
    page.get("#question").focus();
    assert.equal(page.focus(), page.get("#question"));
    page.get("#chat-back").click();
    assert.equal(page.body.attributes.get("data-view"), "home");
    // 패널은 열린 그대로이고 카드 줄은 숨어 있다. 초점은 숨은 카드가 아니라 패널의 제목으로 간다.
    assertState(page, index);
    assert.equal(page.focus(), title);
    // 패널을 닫은 뒤 같은 길로 돌아오면 전처럼 규정 질문 카드로 간다.
    page.close(index);
    assertState(page, null);
    page.evaluate("setChatView(true)");
    page.get("#question").focus();
    page.get("#chat-back").click();
    assert.equal(page.focus(), page.cards[ASK]);
  }
});

test("보고 있지 않은 두 대화가 답을 기다리면, 하나가 실패해도 테크모는 찾는 중이다", async () => {
  const page = loadPage();
  submitQuestion(page, "가상 첫 질문");
  const first = page.evaluate("activeConversation");
  page.get("#new-conversation").click();
  submitQuestion(page, "가상 둘째 질문");
  const second = page.evaluate("activeConversation");
  // 두 대화를 모두 떠나 새 대화 화면에 있다. 보고 있는 대화는 없다.
  page.get("#new-conversation").click();
  assert.equal(page.evaluate("activeConversation"), null);
  assert.deepEqual([first.pending, second.pending], [true, true]);
  page.responses[0].resolve({ ok: false });
  await turns();
  page.responses[2].resolve({ ok: false });
  await turns();
  assert.deepEqual([first.pending, second.pending], [false, true]);
  assert.equal(petState(page), "searching");
  assert.equal(pendingDots(page), true);
  // 남은 대화까지 실패하면 그때 평소로 돌아온다.
  page.responses[1].resolve({ ok: false });
  await turns();
  page.responses[3].resolve({ ok: false });
  await turns();
  assert.equal(second.pending, false);
  assert.equal(petState(page), "idle");
  assert.equal(pendingDots(page), false);
});

test("보관한 대화가 아직 답을 기다리면, 다른 대화의 실패가 테크모의 찾는 중을 지우지 않는다", async () => {
  const page = loadPage();
  submitQuestion(page, "가상 첫 질문");
  const first = page.evaluate("activeConversation");
  // 목록의 메뉴에서 「보관」을 고르면 이 함수가 돈다. 보던 대화를 보관하면 새 대화 화면으로 넘어가고, 요청은 그대로 간다.
  page.evaluate("menuRecord = activeConversation; menuOrigin = null; runMenu('archive')");
  assert.equal(first.archived, true);
  assert.equal(first.pending, true);
  assert.equal(page.evaluate("activeConversation"), null);
  submitQuestion(page, "가상 둘째 질문");
  const second = page.evaluate("activeConversation");
  page.get("#new-conversation").click();
  page.responses[1].resolve({ ok: false });
  await turns();
  page.responses[2].resolve({ ok: false });
  await turns();
  assert.deepEqual([first.pending, second.pending], [true, false]);
  assert.equal(petState(page), "searching");
  assert.equal(pendingDots(page), true);
});

test("사진으로 물은 대화를 지우면, 사진을 읽는 요청이 끝나기 전에도 테크모와 상태 줄이 그 대화를 기다리지 않는다", async () => {
  // 사진을 읽는 요청에는 끊는 신호가 없다. 대화를 지워도 요청은 끝까지 간다.
  for (const how of ["하나 지우기", "보고 있지 않을 때 지우기", "모두 지우기", "보고 있지 않을 때 모두 지우기"]) {
    const page = loadPage({ abort: true });
    page.get("#photo-file").files = [{ type: "image/png", size: 100, slice() { return "가상 사진"; } }];
    submitQuestion(page, "가상 사진 질문");
    const asked = page.evaluate("activeConversation");
    assert.equal(asked.photo, true);
    assert.equal(asked.pending, true);
    assert.deepEqual(page.requests.map(([url]) => url), ["/api/v1/photo-input"]);
    assert.equal(petState(page), "searching");
    assert.equal(page.get("#status").textContent, "사진에서 글자를 읽는 중…");
    if (how === "하나 지우기") page.evaluate("removeConversation(activeConversation)");
    else if (how === "보고 있지 않을 때 지우기") {
      // 새 대화 화면으로 옮긴 뒤, 목록에 남은 그 대화를 지운다.
      page.get("#new-conversation").click();
      assert.equal(page.evaluate("activeConversation"), null);
      assert.equal(petState(page), "searching");
      page.evaluate("removeConversation(conversations[0])");
    } else {
      if (how === "보고 있지 않을 때 모두 지우기") {
        // 새 대화 화면으로 옮긴 뒤 모두 지운다. 보고 있던 대화가 기다리던 것이 아니어도 테크모를 살핀다.
        page.get("#new-conversation").click();
        assert.equal(page.evaluate("activeConversation"), null);
        assert.equal(petState(page), "searching");
      }
      page.get("#clear-conversations").click();
      page.evaluate("confirmDelete").click();
    }
    assert.equal(page.evaluate("conversations.length"), 0, how);
    // 요청은 아직 끝나지 않았다. 그래도 목록에 답을 기다리는 대화가 없으므로 평소로 돌아온다.
    assert.equal(asked.pending, true, how);
    assert.equal(petState(page), "idle", how);
    assert.equal(pendingDots(page), false, how);
    // 상태 줄의 「사진에서 글자를 읽는 중…」도 지운 그 자리에서 사라진다. 두면 요청이 끝난 뒤에도 남는다.
    assert.equal(page.get("#status").textContent, "", how);
    // 뒤늦게 끝난 요청은 테크모도 상태 줄도 바꾸지 않는다.
    page.responses[0].resolve({ ok: false, status: 500 });
    await turns();
    assert.equal(asked.pending, false, how);
    assert.equal(petState(page), "idle", how);
    assert.equal(page.get("#status").textContent, "", how);
  }
});

test("답을 기다리는 대화가 남아 있으면, 다른 대화를 지워도 테크모는 찾는 중이다", async () => {
  const page = loadPage({ abort: true });
  submitQuestion(page, "가상 첫 질문");
  const first = page.evaluate("activeConversation");
  page.get("#new-conversation").click();
  submitQuestion(page, "가상 둘째 질문");
  const second = page.evaluate("activeConversation");
  assert.deepEqual([first.pending, second.pending], [true, true]);
  // 보고 있던 둘째 대화를 지운다. 그 요청은 끊기고, 첫 대화는 아직 답을 기다린다.
  page.evaluate("removeConversation(activeConversation)");
  assert.equal(petState(page), "searching");
  await turns();
  assert.equal(page.requests[1][1].signal.aborted, true);
  assert.deepEqual([first.pending, second.pending], [true, false]);
  assert.equal(petState(page), "searching");
  assert.equal(pendingDots(page), true);
  // 답을 다 받은 대화를 지울 때도 같다.
  page.evaluate("conversations.unshift({ id: 'conversation-done', time: 1, title: '가상 끝난 대화', messages: [], turns: [], photo: false, unread: false })");
  page.evaluate("removeConversation(conversations[0])");
  assert.equal(page.evaluate("conversations.length"), 1);
  assert.equal(page.evaluate("conversations[0]"), first);
  assert.equal(petState(page), "searching");
});

test("「다시 답하기」로 다시 물은 답이 보고 있지 않을 때 실패해도, 테크모가 찾는 중에 머물지 않는다", async () => {
  const page = loadPage();
  submitQuestion(page);
  const asked = page.evaluate("activeConversation");
  // 첫 답은 제대로 온다(나누어 받지 못해 한 번에 받는다).
  page.response.resolve({ ok: false });
  await turns();
  page.finish({ session_id: "가상-세션", answered: true, answer: "가상 답입니다.", citations: [] }, 1);
  await turns(6);
  assert.equal(asked.pending, false);
  assert.equal(asked.messages.length, 2);
  const again = descendants(asked.turns[0]).find(node => node.className === "turn-regenerate");
  assert.ok(again);
  assert.equal(again.disabled, false);
  again.click();
  assert.equal(asked.pending, true);
  assert.equal(petState(page), "searching");
  assert.equal(pendingDots(page), true);
  // 답을 기다리는 동안 새 대화로 옮긴다. 다시 물은 요청은 나누어 받는 것도, 한 번에 받는 것도 실패한다.
  page.get("#new-conversation").click();
  assert.equal(page.evaluate("activeConversation"), null);
  const sent = page.requests.length;
  page.responses[sent - 1].resolve({ ok: false });
  await turns(6);
  for (let index = sent; index < page.requests.length; index++) page.responses[index].resolve({ ok: false });
  await turns(6);
  assert.equal(asked.pending, false);
  // 앞서 받은 답은 그대로 남는다.
  assert.equal(asked.messages.length, 2);
  assert.equal(petState(page), "idle");
  assert.equal(pendingDots(page), false);
});

test("잠금을 건 요청이 남아 있으면, 대화를 지워도 테크모는 찾는 중이다(잠금)", async () => {
  for (const how of ["하나 지우기", "모두 지우기"]) {
    const page = loadPage({ abort: true });
    // 답이 실패로 끝난 대화 하나를 만들어 두고 첫 화면으로 돌아온다.
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    page.response.resolve({ ok: false });
    await turns();
    page.responses[1].resolve({ ok: false });
    await turns();
    assert.equal(asked.pending, false);
    page.get("#chat-back").click();
    // 졸업 요건 진단을 부른다. 이 요청은 잠금을 걸고 테크모를 찾는 중으로 둔다.
    page.cards[GRADUATION].click();
    assert.equal(page.evaluate("busy"), true);
    assert.equal(petState(page), "searching");
    // 지울 대화는 첫 화면으로 돌아온 뒤에도 「보던 대화」다. 상태 줄에는 잠금을 건 요청의 문구가 있다.
    assert.equal(page.evaluate("activeConversation"), asked);
    const loading = page.get("#status").textContent;
    assert.notEqual(loading, "");
    if (how === "하나 지우기") page.evaluate("removeConversation(conversations[0])");
    else {
      page.get("#clear-conversations").click();
      page.evaluate("confirmDelete").click();
    }
    assert.equal(page.evaluate("conversations.length"), 0, how);
    assert.equal(page.evaluate("busy"), true, how);
    assert.equal(petState(page), "searching", how);
    assert.equal(pendingDots(page), true, how);
    assert.equal(page.get("#status").textContent, loading, how);
  }
});

test("대화를 지워도 테크모의 오류 모습과 답변 표시는 그대로다", async () => {
  for (const how of ["하나 지우기", "모두 지우기"]) {
    const page = loadPage({ abort: true });
    // 보고 있는 대화의 답이 실패하면 오류 모습이 된다.
    submitQuestion(page);
    page.response.resolve({ ok: false });
    await turns();
    page.responses[1].resolve({ ok: false });
    await turns();
    assert.equal(petState(page), "error", how);
    if (how === "하나 지우기") page.evaluate("removeConversation(activeConversation)");
    else {
      page.get("#clear-conversations").click();
      page.evaluate("confirmDelete").click();
    }
    assert.equal(page.evaluate("conversations.length"), 0, how);
    assert.equal(petState(page), "error", how);
    // 보고 있지 않은 대화에 답이 오면 「답변이 도착했어요」가 된다. 다른 대화를 지워도 그 표시는 남는다.
    const sent = page.requests.length;
    submitQuestion(page, "가상 둘째 질문");
    const asked = page.evaluate("activeConversation");
    page.get("#new-conversation").click();
    page.responses[sent].resolve({ ok: false });
    await turns();
    page.finish({ session_id: "가상-세션", answered: true, answer: "가상 답입니다.", citations: [] }, sent + 1);
    await turns(6);
    assert.equal(asked.pending, false, how);
    assert.equal(asked.unread, true, how);
    assert.equal(petState(page), "answer", how);
    if (how === "하나 지우기") {
      page.evaluate("conversations.unshift({ id: 'conversation-done', time: 1, title: '가상 끝난 대화', messages: [], turns: [], photo: false, unread: false })");
      page.evaluate("removeConversation(conversations[0])");
    } else {
      // 답이 온 그 대화까지 모두 지워도 표시는 그대로다.
      page.get("#clear-conversations").click();
      page.evaluate("confirmDelete").click();
      assert.equal(page.evaluate("conversations.length"), 0, how);
    }
    assert.equal(petState(page), "answer", how);
  }
});

test("답을 기다리는 동안 불러오던 학사 일정·캠퍼스 안내를 닫아도, 테크모는 찾는 중으로 남는다", async () => {
  // 불러오던 학사 일정·캠퍼스 안내를 닫으면 잠금이 결과 없이 풀린다. 전에는 그때 테크모를 평소로 돌려, 답을 기다리는 중인데도
  // 「궁금한 점을 물어보세요」가 됐다. 전부터 있던 일이고, 2026-12-30에 실제 사이트에서 캠퍼스 안내로 세 코드를 견주어 확인했다.
  // 2026-12-29의 고침 전에는 닫은 요청이 끝날 때, 그 뒤로는 닫는 순간에 그랬다.
  for (const index of panelCards) {
    const page = loadPage({ abort: true });
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    assert.equal(asked.pending, true);
    page.get("#chat-back").click();
    assert.equal(page.body.attributes.get("data-view"), "home");
    assert.equal(petState(page), "searching");
    // 첫 화면에서 카드를 누르고, 내용이 오기 전에 닫는다.
    page.cards[index].click();
    const panel = page.requests.length - 1;
    assert.equal(page.evaluate("busy"), true);
    page.close(index);
    assert.equal(page.requests[panel][1].signal.aborted, true);
    assert.equal(page.evaluate("busy"), false);
    assert.deepEqual(locked(page), unlocked);
    // 답은 아직 기다리는 중이다. 테크모도 그대로 찾는 중이고 대기 점도 남아 있다.
    assert.equal(asked.pending, true);
    assert.equal(petState(page), "searching");
    assert.equal(pendingDots(page), true);
    // 그 답이 실패로 끝나면(스트림도, 이어서 다시 묻는 요청도 실패) 테크모는 찾는 중에 머물지 않는다.
    page.responses[0].resolve({ ok: false });
    await turns();
    assert.equal(page.requests.at(-1)[0], "/api/v1/chat");
    page.responses[page.requests.length - 1].resolve({ ok: false });
    await turns();
    assert.equal(asked.pending, false);
    assert.equal(petState(page), "idle");
    assert.equal(pendingDots(page), false);
  }
  // 사진을 읽는 중인 대화가 있을 때도 같다.
  for (const index of panelCards) {
    const page = loadPage({ abort: true });
    const { asked } = await askWithPhoto(page);
    page.get("#chat-back").click();
    page.cards[index].click();
    assert.equal(page.evaluate("busy"), true);
    page.close(index);
    assert.equal(page.evaluate("busy"), false);
    assert.equal(asked.pending, true);
    assert.equal(petState(page), "searching");
    assert.equal(pendingDots(page), true);
  }
  // 요청을 끊을 수 없는 브라우저에서는 닫아도 그 요청이 끝날 때까지 잠금이 남는다. 그 요청이 끝나 잠금이 풀릴 때도 테크모는 찾는 중으로 남는다.
  for (const index of panelCards) {
    const page = loadPage();
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    page.get("#chat-back").click();
    page.cards[index].click();
    const panel = page.requests.length - 1;
    page.close(index);
    assert.equal(page.evaluate("busy"), true);
    assert.equal(petState(page), "searching");
    page.finish(index === CALENDAR ? { events: [] } : { places: [campusPlace()] }, panel);
    await turns(6);
    assert.deepEqual([page.evaluate("busy"), asked.pending, petState(page)], [false, true, "searching"]);
    assert.equal(pendingDots(page), true);
  }
  // 기다리는 대화가 지금 보고 있는 대화가 아니어도, 목록의 맨 위가 아니어도, 보관한 대화여도 같다(restAssistant와 같은 조건이다).
  const away = {
    // 목록의 「새 대화」로 넘어가, 보고 있는 대화가 없다.
    "목록의 새 대화": async page => { page.get("#new-conversation").click(); },
    // 그 대화를 보관하면 새 대화 화면으로 넘어간다.
    "보관": async page => { page.evaluate("menuRecord = activeConversation; menuOrigin = null; runMenu('archive')"); },
    // 더 새 대화에서 물은 답은 이미 끝났다(스트림도, 이어서 다시 묻는 요청도 실패). 기다리는 대화는 목록에서 그 아래에 있다.
    "더 새 대화의 답은 끝남": async page => {
      page.get("#new-conversation").click();
      submitQuestion(page, "가상 다른 질문");
      page.responses[page.requests.length - 1].resolve({ ok: false });
      await turns();
      assert.equal(page.requests.at(-1)[0], "/api/v1/chat");
      page.responses[page.requests.length - 1].resolve({ ok: false });
      await turns();
      assert.equal(page.evaluate("activeConversation.pending"), false);
      assert.equal(page.evaluate("conversations.indexOf(activeConversation)"), 0);
    },
  };
  for (const [how, leave] of Object.entries(away)) for (const index of panelCards) {
    const page = loadPage({ abort: true });
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    await leave(page);
    assert.notEqual(page.evaluate("activeConversation"), asked, how);
    assert.equal(asked.archived === true, how === "보관", how);
    assert.equal(asked.pending, true, how);
    page.get("#chat-back").click();
    assert.equal(page.body.attributes.get("data-view"), "home", how);
    page.cards[index].click();
    assert.equal(page.evaluate("busy"), true, how);
    page.close(index);
    assert.equal(page.evaluate("busy"), false, how);
    assert.equal(asked.pending, true, how);
    assert.equal(petState(page), "searching", how);
    assert.equal(pendingDots(page), true, how);
  }
  // 기다리는 대화가 없으면 전과 같이 평소로 돌아온다.
  for (const index of panelCards) {
    const page = loadPage({ abort: true });
    page.cards[index].click();
    page.close(index);
    assert.deepEqual(busyState(page), [false, "idle", ""]);
    assert.equal(pendingDots(page), false);
  }
});

// 위 검사는 잠금을 늘 첫 화면에서, 로그인한 학생으로, 새 대화의 첫 질문으로 풀었고, 기다리는 대화가 없는 경우는 빈 목록으로만 보았다.
// 아래 여덟 검사는 그 밖의 경우를 본다(2026-12-30의 검토가 짚은 빈 곳이다).
test("답이 끝난 대화만 남아 있을 때 불러오던 학사 일정·캠퍼스 안내를 닫으면, 테크모는 평소로 돌아온다", async () => {
  for (const index of panelCards) {
    const page = loadPage({ abort: true });
    // 답이 실패로 끝난 대화 하나. 기다리는 대화는 없다.
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    page.response.resolve({ ok: false });
    await turns();
    page.responses[1].resolve({ ok: false });
    await turns();
    assert.equal(asked.pending, false);
    assert.equal(page.evaluate("conversations.length"), 1);
    page.get("#chat-back").click();
    page.cards[index].click();
    assert.deepEqual([page.evaluate("busy"), petState(page)], [true, "searching"]);
    page.close(index);
    assert.deepEqual(busyState(page), [false, "idle", ""]);
    assert.equal(pendingDots(page), false);
  }
});

test("저장소에서 읽어 온 모양의 대화(기다림 표시가 없는 기록)만 있을 때 불러오던 안내를 닫으면, 테크모는 평소로 돌아온다", async () => {
  for (const index of panelCards) {
    const page = loadPage({ abort: true });
    // 저장소에서 읽어 온 대화에는 pending이 없다. trimConversations가 남기는 필드와 switchHistoryAccount가 붙이는 필드만 있다.
    // 이 가짜 화면에는 저장소가 없어, 그 모양의 기록을 직접 넣는다.
    page.evaluate("conversations.unshift({ id: 'conversation-stored', time: 1, unread: false, archived: false, title: '가상 저장된 대화', messages: [{ role: 'question', text: '가상 질문', time: 1, sources: [] }], saved: true, committedMessages: [] })");
    assert.equal(page.evaluate("'pending' in conversations[0]"), false);
    page.cards[index].click();
    assert.deepEqual([page.evaluate("busy"), petState(page)], [true, "searching"]);
    page.close(index);
    assert.deepEqual(busyState(page), [false, "idle", ""]);
    assert.equal(pendingDots(page), false);
  }
});

test("이미 답을 받은 대화에서 이어 물어 기다리는 동안 불러오던 안내를 닫아도, 테크모는 찾는 중으로 남는다", async () => {
  for (const index of panelCards) {
    const page = loadPage({ abort: true });
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    page.response.resolve({ ok: false });
    await turns();
    page.finish({ session_id: "가상-세션", answered: true, answer: "가상 답입니다.", citations: [] }, 1);
    await turns(6);
    assert.equal(asked.pending, false);
    assert.equal(asked.saved, true);
    // 같은 대화에서 이어 묻는다.
    submitQuestion(page, "가상 이어 묻는 질문");
    assert.equal(page.evaluate("activeConversation"), asked);
    assert.equal(asked.pending, true);
    page.get("#chat-back").click();
    page.cards[index].click();
    assert.equal(page.evaluate("busy"), true);
    page.close(index);
    assert.equal(page.evaluate("busy"), false);
    assert.equal(asked.pending, true);
    assert.equal(petState(page), "searching");
    assert.equal(pendingDots(page), true);
  }
});

test("학사 일정·캠퍼스 안내를 불러오는 동안 다른 대화의 답이 도착하면, 그 안내를 닫아 잠금이 풀려도 「답변이 도착했어요」가 남는다", async () => {
  for (const index of panelCards) {
    const page = loadPage({ abort: true });
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    page.get("#chat-back").click();
    page.cards[index].click();
    const panel = page.requests.length - 1;
    assert.equal(page.evaluate("busy"), true);
    // 안내를 불러오는 동안 기다리던 답이 온다. 첫 화면에 있으므로 알림 표시가 된다.
    page.responses[0].resolve({ ok: false });
    await turns();
    assert.equal(page.requests.at(-1)[0], "/api/v1/chat");
    page.finish({ session_id: "가상-세션", answered: true, answer: "가상 답입니다.", citations: [] });
    await turns(6);
    assert.equal(asked.pending, false);
    assert.equal(petState(page), "answer");
    // 불러오던 안내를 닫아 잠금이 풀린다. 요청이 남긴 표시는 그대로 둔다.
    page.close(index);
    assert.equal(page.requests[panel][1].signal.aborted, true);
    assert.equal(page.evaluate("busy"), false);
    assert.equal(petState(page), "answer");
    assert.equal(pendingDots(page), false);
  }
});

test("둘러보기에서도, 답을 기다리는 동안 불러오던 학사 일정·캠퍼스 안내를 닫으면 테크모는 찾는 중으로 남는다", async () => {
  for (const index of panelCards) {
    const page = browse({ abort: true });
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    assert.equal(page.evaluate("selectedStudent"), null);
    page.get("#chat-back").click();
    page.cards[index].click();
    assert.equal(page.evaluate("busy"), true);
    page.close(index);
    assert.equal(page.evaluate("busy"), false);
    assert.equal(asked.pending, true);
    assert.equal(petState(page), "searching");
    assert.equal(pendingDots(page), true);
  }
});

test("닫은 안내의 요청이 채팅 화면에 있는 동안 끝나 잠금이 풀리면, 기다리는 대화가 없을 때 테크모는 찾는 중에 머물지 않는다", async () => {
  for (const index of panelCards) {
    // 요청을 끊을 수 없는 브라우저: 닫아도 그 요청이 끝날 때까지 잠금이 남는다.
    const page = loadPage();
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    page.response.resolve({ ok: false });
    await turns();
    page.responses[1].resolve({ ok: false });
    await turns();
    assert.equal(asked.pending, false);
    page.get("#chat-back").click();
    page.cards[index].click();
    const panel = page.requests.length - 1;
    page.close(index);
    assert.deepEqual([page.evaluate("busy"), petState(page)], [true, "searching"]);
    // 잠금이 남은 채 끝난 대화를 연다.
    page.evaluate("openConversation(conversations[0])");
    assert.equal(page.body.attributes.get("data-view"), "chat");
    page.finish(index === CALENDAR ? { events: [] } : { places: [campusPlace()] }, panel);
    await turns(6);
    assert.deepEqual(busyState(page), [false, "idle", ""]);
    assert.equal(pendingDots(page), false);
  }
});

test("닫은 안내의 요청이 채팅 화면에 있는 동안 끝나 잠금이 풀려도, 답을 기다리는 대화가 있으면 테크모는 찾는 중으로 남는다", async () => {
  for (const index of panelCards) {
    // 요청을 끊을 수 없는 브라우저: 닫아도 그 요청이 끝날 때까지 잠금이 남는다.
    const page = loadPage();
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    page.get("#chat-back").click();
    page.cards[index].click();
    const panel = page.requests.length - 1;
    page.close(index);
    assert.deepEqual([page.evaluate("busy"), petState(page)], [true, "searching"]);
    // 잠금이 남은 채 답을 기다리는 그 대화로 돌아간다.
    page.evaluate("openConversation(conversations[0])");
    assert.equal(page.body.attributes.get("data-view"), "chat");
    assert.equal(page.evaluate("activeConversation"), asked);
    page.finish(index === CALENDAR ? { events: [] } : { places: [campusPlace()] }, panel);
    await turns(6);
    assert.deepEqual([page.evaluate("busy"), asked.pending, petState(page)], [false, true, "searching"]);
    assert.equal(pendingDots(page), true);
  }
});

test("요청을 끊을 수 없는 브라우저에서 답을 기다리는 동안 닫은 졸업 요건 진단·비교과 추천의 요청이 끝나도, 테크모는 찾는 중으로 남는다", async () => {
  for (const index of [GRADUATION, BISKIT]) {
    const page = loadPage();
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    page.get("#chat-back").click();
    page.cards[index].click();
    const panel = page.requests.length - 1;
    assert.equal(page.requests[panel][0], graduationPath);
    assert.equal(page.evaluate("busy"), true);
    backButton(page).click();
    // 끊을 수 없어 잠금이 남고, 테크모도 찾는 중이다.
    assert.deepEqual([page.evaluate("busy"), petState(page)], [true, "searching"]);
    page.responses[panel].resolve(fictionalDiagnosis);
    await turns(6);
    assert.deepEqual([page.evaluate("busy"), asked.pending, petState(page)], [false, true, "searching"]);
    assert.equal(pendingDots(page), true);
  }
});

// 아래 세 검사는 2026-12-30의 다음 검토가 더 찾은 빈 곳이다. 읽지 않은 답만 남아 있을 때, 잠금이 걸린 채 채팅 화면에 있을 때,
// 그리고 지금은 그대로 둔 졸업 요건 진단·비교과 추천 화면을 닫을 때를 본다.
test("첫 화면에서 받아 아직 읽지 않은 답만 남아 있을 때 불러오던 학사 일정·캠퍼스 안내를 닫으면, 테크모는 찾는 중에 머물지 않고 평소로 돌아온다", async () => {
  for (const index of panelCards) {
    const page = loadPage({ abort: true });
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    page.get("#chat-back").click();
    // 첫 화면에 있는 동안 답이 온다. 읽지 않은 답으로 남고, 기다리는 대화는 없다.
    page.responses[0].resolve({ ok: false });
    await turns();
    page.finish({ session_id: "가상-세션", answered: true, answer: "가상 답입니다.", citations: [] });
    await turns(6);
    assert.deepEqual([asked.pending, asked.unread, petState(page)], [false, true, "answer"]);
    // 그 뒤에 카드를 누르면 찾는 중이 되고, 내용이 오기 전에 닫으면 잠금이 결과 없이 풀린다.
    page.cards[index].click();
    assert.deepEqual([page.evaluate("busy"), petState(page)], [true, "searching"]);
    page.close(index);
    assert.deepEqual(busyState(page), [false, "idle", ""]);
    assert.equal(pendingDots(page), false);
  }
});

test("잠금이 걸린 채 채팅 화면에 있는 동안 보고 있지 않은 대화의 답이 실패해도, 테크모는 잠금이 풀릴 때까지 찾는 중이다", async () => {
  const page = loadPage({ abort: true });
  // 답이 실패로 끝난 대화 하나와, 새 대화에서 물어 답을 기다리는 대화 하나.
  submitQuestion(page, "가상 첫 질문");
  page.response.resolve({ ok: false });
  await turns();
  page.responses[1].resolve({ ok: false });
  await turns();
  page.get("#new-conversation").click();
  submitQuestion(page, "가상 둘째 질문");
  const waiting = page.evaluate("activeConversation");
  const stream = page.requests.length - 1;
  assert.equal(waiting.pending, true);
  page.get("#chat-back").click();
  // 학사 일정을 불러오는 동안(잠금) 끝난 대화를 연다.
  page.cards[CALENDAR].click();
  page.evaluate("openConversation(conversations.find(record => !record.pending))");
  assert.notEqual(page.evaluate("activeConversation"), waiting);
  assert.deepEqual([page.body.attributes.get("data-view"), page.evaluate("busy"), petState(page)], ["chat", true, "searching"]);
  // 보고 있지 않은 대화의 답이 실패로 끝난다(스트림도, 이어서 다시 묻는 요청도 실패). 잠금을 건 요청이 아직 돌고 있으므로 테크모는 그대로다.
  page.responses[stream].resolve({ ok: false });
  await turns();
  page.responses[page.requests.length - 1].resolve({ ok: false });
  await turns();
  assert.equal(waiting.pending, false);
  assert.deepEqual([page.evaluate("busy"), petState(page)], [true, "searching"]);
  assert.equal(pendingDots(page), true);
});

test("답을 기다리는 동안 졸업 요건 진단·비교과 추천 화면을 닫으면, 테크모는 지금도 평소로 돌아간다(잠금을 풀 때의 규칙 밖이다)", async () => {
  // UI_NOTES가 「지금도 평소로 돌린다」고 적어 둔 남은 일이다. 고치면 이 검사와 그 문장을 함께 바꾼다.
  for (const index of [GRADUATION, BISKIT]) for (const when of ["불러오는 중", "다 불러온 뒤"]) {
    const label = `${screenNames.get(index)} / ${when}`;
    const page = loadPage({ abort: true });
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    page.get("#chat-back").click();
    page.cards[index].click();
    const panel = page.requests.length - 1;
    assert.equal(page.requests[panel][0], graduationPath, label);
    if (when === "다 불러온 뒤") {
      page.responses[panel].resolve(fictionalDiagnosis);
      await turns(6);
      assert.deepEqual([page.evaluate("busy"), petState(page)], [false, "found"], label);
    } else assert.deepEqual([page.evaluate("busy"), petState(page)], [true, "searching"], label);
    backButton(page).click();
    await turns();
    assert.equal(page.evaluate("busy"), false, label);
    assert.equal(asked.pending, true, label);
    assert.equal(petState(page), "idle", label);
    assert.equal(pendingDots(page), false, label);
  }
});

// 상태 줄의 진행 문구(사진 요청). 채팅 화면에서 보고 있는 대화의 것만 보인다.
const statusText = page => page.get("#status").textContent;
const READING = "사진에서 글자를 읽는 중…";
const ASKING = "읽은 글자로 답을 찾는 중…";
const attachPhoto = page => { page.get("#photo-file").files = [{ type: "image/png", size: 100, slice() { return "가상 사진"; } }]; };
// 답이 실패로 끝난 글 대화 하나를 만들어 두고, 새 대화에서 사진으로 묻는다. 사진을 읽는 요청은 page.requests의 마지막 것이다.
async function askWithPhoto(page) {
  submitQuestion(page, "가상 글 질문");
  page.response.resolve({ ok: false });
  await turns();
  page.responses[1].resolve({ ok: false });
  await turns();
  const written = page.evaluate("activeConversation");
  page.get("#new-conversation").click();
  attachPhoto(page);
  submitQuestion(page, "가상 사진 질문");
  page.get("#photo-file").files = [];
  const asked = page.evaluate("activeConversation");
  assert.equal(asked.photo, true);
  assert.equal(page.requests.at(-1)[0], "/api/v1/photo-input");
  return { written, asked, reading: page.requests.length - 1 };
}

test("다른 대화를 지워도 보던 대화의 진행 문구는 상태 줄에 그대로다", async () => {
  const page = loadPage({ abort: true });
  const { written, asked } = await askWithPhoto(page);
  assert.equal(statusText(page), READING);
  page.evaluate("removeConversation(conversations.find(record => !record.photo))");
  assert.equal(page.evaluate("conversations.includes(activeConversation)"), true);
  assert.equal(page.evaluate("conversations.length"), 1);
  assert.equal(written.pending, false);
  assert.equal(page.evaluate("activeConversation"), asked);
  assert.equal(asked.pending, true);
  assert.equal(statusText(page), READING);
  assert.equal(petState(page), "searching");
});

test("사진을 읽는 동안 다른 대화를 열면 상태 줄이 비고, 돌아오면 그 대화의 진행 문구가 다시 보인다", async () => {
  const page = loadPage({ abort: true });
  const { written, asked, reading } = await askWithPhoto(page);
  assert.equal(statusText(page), READING);
  // 전에는 다른 대화를 열어도 「사진에서 글자를 읽는 중…」이 남았고, 요청이 끝난 뒤에도 지워지지 않았다.
  page.evaluate("openConversation(conversations.find(record => !record.photo))");
  assert.equal(page.evaluate("activeConversation"), written);
  assert.equal(statusText(page), "");
  page.evaluate("openConversation(conversations.find(record => record.photo))");
  assert.equal(page.evaluate("activeConversation"), asked);
  assert.equal(statusText(page), READING);
  page.evaluate("openConversation(conversations.find(record => !record.photo))");
  assert.equal(statusText(page), "");
  // 보고 있지 않을 때 요청이 끝난다. 상태 줄은 빈 채로 남는다.
  page.responses[reading].resolve({ ok: false, status: 500 });
  await turns(6);
  assert.equal(asked.pending, false);
  assert.equal(statusText(page), "");
  // 끝난 대화로 돌아가도 진행 문구는 없다.
  page.evaluate("openConversation(conversations.find(record => record.photo))");
  assert.equal(statusText(page), "");
});

test("사진을 읽는 동안 첫 화면으로 가면 상태 줄이 비고, 그 대화로 돌아오면 지금 단계의 문구가 다시 보인다", async () => {
  // 첫 화면에는 대화가 보이지 않는다. 「뒤로」, 머리글의 홈 버튼, 머리글의 로고, 브라우저의 뒤로 가기는 모두 보던 대화를 그대로 둔 채 첫 화면으로 간다.
  // 전에는 그때 첫 화면의 지도 아래에 「사진에서 글자를 읽는 중…」이 남았다. 2026-12-30에 실제 사이트에서 「뒤로」, 홈 버튼,
  // 브라우저의 뒤로 가기로 확인했다(로고는 이 검사로만 본다).
  const ways = {
    "뒤로": page => page.get("#chat-back").click(),
    "머리글의 홈 버튼": page => page.get("#home-button").click(),
    "머리글의 로고": page => page.get("#main-screen .brand").click(),
    // 브라우저의 뒤로 가기(popstate)가 부르는 그대로다.
    "브라우저의 뒤로 가기": page => page.evaluate("setChatView(false, false)"),
  };
  const reopen = page => page.evaluate("openConversation(conversations.find(record => record.photo))");
  const returns = {
    "목록에서 그 대화를 엶": reopen,
    // 브라우저의 앞으로 가기(popstate)가 부르는 그대로다. 대화를 다시 여는 코드를 거치지 않고 화면만 바뀐다.
    "브라우저의 앞으로 가기": page => page.evaluate("setChatView(true, false)"),
  };
  for (const [how, leave] of Object.entries(ways)) {
    const page = loadPage({ abort: true });
    const { asked, reading } = await askWithPhoto(page);
    assert.equal(statusText(page), READING, how);
    leave(page);
    assert.equal(page.body.attributes.get("data-view"), "home", how);
    assert.equal(page.evaluate("activeConversation"), asked, how);
    assert.equal(asked.pending, true, how);
    assert.equal(statusText(page), "", how);
    // 요청은 아직 돌고 있으므로 테크모는 그대로 찾는 중이다.
    assert.equal(petState(page), "searching", how);
    // 그 대화로 돌아오면 다시 보인다. 목록에서 그 대화를 열 때도, 브라우저의 앞으로 가기로 돌아올 때도 그렇다.
    // 상태 줄에는 한 번만 쓴다(화면 읽기 도구가 같은 안내를 두 번 읽지 않게). 첫 화면으로 가며 비울 때도 한 번이다.
    const status = page.get("#status");
    let text = status.textContent, written = 0;
    Object.defineProperty(status, "textContent", { configurable: true, get: () => text, set: value => { written++; text = value; } });
    for (const [back, comeBack] of Object.entries(returns)) {
      // 브라우저의 앞으로 가기로 돌아올 수 있는 것은 브라우저의 뒤로 가기로 나갔을 때뿐이다.
      // 「뒤로」·홈 버튼·로고는 채팅 화면의 방문 기록을 첫 화면의 것으로 바꿔 놓아, 앞으로 갈 곳이 남지 않는다.
      if (back === "브라우저의 앞으로 가기" && how !== "브라우저의 뒤로 가기") continue;
      written = 0;
      comeBack(page);
      assert.equal(page.body.attributes.get("data-view"), "chat", `${how}, ${back}`);
      assert.equal(page.evaluate("activeConversation"), asked, `${how}, ${back}`);
      assert.equal(statusText(page), READING, `${how}, ${back}`);
      assert.equal(written, 1, `${how}, ${back}`);
      written = 0;
      leave(page);
      assert.equal(page.body.attributes.get("data-view"), "home", `${how}, ${back}`);
      assert.equal(statusText(page), "", `${how}, ${back}`);
      assert.equal(written, 1, `${how}, ${back}`);
    }
    // 첫 화면에 있는 동안 글자를 다 읽으면, 다음 단계의 문구도 첫 화면에는 나타나지 않는다.
    page.finish({ recognized_text: "가상 판독문", reasons: [] }, reading);
    await turns(6);
    assert.equal(page.requests.at(-1)[0], "/api/v1/photo-question", how);
    assert.equal(asked.pending, true, how);
    assert.equal(statusText(page), "", how);
    reopen(page);
    assert.equal(statusText(page), ASKING, how);
    // 첫 화면에 있는 동안 요청이 끝나면 빈 채로 남고, 끝난 대화로 돌아가도 문구는 없다.
    leave(page);
    assert.equal(statusText(page), "", how);
    page.responses[page.requests.length - 1].resolve({ ok: false, status: 500 });
    await turns(6);
    assert.equal(asked.pending, false, how);
    assert.equal(statusText(page), "", how);
    reopen(page);
    assert.equal(statusText(page), "", how);
  }
});

test("화면이 움직이며 바뀔 때, 진행 문구는 화면이 실제로 놓이는 때에 맞춰 나타나고 사라진다", async () => {
  // 화면 전환을 지원하는 브라우저에서는 화면을 바꿔 달라고 한 때, 화면이 놓이는 때, 움직임이 끝나는 때가 서로 다르다.
  // 화면이 놓이기 전에는 앞의 화면이 보이고, 놓인 뒤에는 움직임이 끝나기 전에도 새 화면이 보인다. 문구는 놓이는 때에 맞춘다.
  const queue = transitions();
  const page = loadPage({ transition: queue.start, abort: true });
  const view = () => page.body.attributes.get("data-view");
  // 기다리던 화면 바꿈을 놓기만 한다(apply). 움직임은 end로 따로 끝낸다(finish).
  let seen = 0;
  const place = () => { const fresh = queue.pending.slice(seen); seen = queue.pending.length; for (const each of fresh) each.apply(); return fresh; };
  const end = async fresh => { for (const each of fresh) each.finish(); await setImmediate(); };
  // 첫 화면에서 사진 질문을 보낸다. 채팅 화면이 놓이기 전에는 문구가 첫 화면에 나타나지 않는다.
  attachPhoto(page);
  submitQuestion(page, "가상 사진 질문");
  page.get("#photo-file").files = [];
  const asked = page.evaluate("activeConversation");
  assert.equal(asked.photo, true);
  assert.equal(asked.pending, true);
  assert.notEqual(view(), "chat");
  assert.equal(statusText(page), "");
  let moving = place();
  assert.equal(moving.length, 1);
  assert.equal(view(), "chat");
  assert.equal(statusText(page), READING);
  await end(moving);
  assert.equal(statusText(page), READING);
  const returns = [
    "openConversation(conversations.find(record => record.photo))",
    // 브라우저의 앞으로 가기(popstate)가 부르는 그대로다.
    "setChatView(true, false)",
  ];
  for (const back of returns) {
    // 첫 화면으로 갈 때: 첫 화면이 놓이기 전까지는 채팅 화면이 보이므로 문구가 그대로 있고, 놓이는 때에 비운다.
    page.get("#chat-back").click();
    assert.equal(view(), "chat", back);
    assert.equal(statusText(page), READING, back);
    moving = place();
    assert.equal(moving.length, 1, back);
    assert.equal(view(), "home", back);
    assert.equal(statusText(page), "", back);
    await end(moving);
    assert.equal(statusText(page), "", back);
    // 그 대화로 돌아갈 때: 채팅 화면이 놓이기 전에는 문구를 쓰지 않고, 놓이는 때에 쓴다.
    page.evaluate(back);
    assert.equal(view(), "home", back);
    assert.equal(statusText(page), "", back);
    moving = place();
    assert.equal(moving.length, 1, back);
    assert.equal(view(), "chat", back);
    assert.equal(page.evaluate("activeConversation"), asked, back);
    assert.equal(statusText(page), READING, back);
    await end(moving);
    assert.equal(statusText(page), READING, back);
  }
});

test("사진의 글자를 다 읽었을 때 다른 화면을 보고 있으면, 다음 단계의 진행 문구가 그 화면에 끼어들지 않는다", async () => {
  const page = loadPage({ abort: true });
  const { asked, reading } = await askWithPhoto(page);
  page.get("#new-conversation").click();
  assert.equal(page.evaluate("activeConversation"), null);
  assert.equal(statusText(page), "");
  // 글자를 다 읽으면 읽은 글자로 답을 묻는 요청이 이어서 나간다. 전에는 이때 「읽은 글자로 답을 찾는 중…」이 보고 있는 화면에 나타났다.
  page.finish({ recognized_text: "가상 판독문", reasons: [] }, reading);
  await turns(6);
  assert.equal(page.requests.at(-1)[0], "/api/v1/photo-question");
  assert.equal(asked.pending, true);
  assert.equal(statusText(page), "");
  // 그 대화를 열면 지금 단계의 문구가 보인다.
  page.evaluate("openConversation(conversations.find(record => record.photo))");
  assert.equal(statusText(page), ASKING);
  page.responses[page.requests.length - 1].resolve({ ok: false, status: 500 });
  await turns(6);
  assert.equal(asked.pending, false);
  assert.equal(statusText(page), "");
});

test("사진을 읽는 동안 로그아웃하면, 다음에 들어온 사람에게 진행 문구가 남지 않는다", async () => {
  const page = loadPage({ abort: true });
  const { asked, reading } = await askWithPhoto(page);
  assert.equal(statusText(page), READING);
  page.get("#demo-logout").click();
  assert.equal(page.evaluate("selectedStudent"), null);
  assert.equal(statusText(page), "");
  // 사진을 읽는 요청은 끊을 수 없어 로그아웃 뒤에 끝난다. 그때도 상태 줄을 건드리지 않는다.
  page.responses[reading].resolve({ ok: false, status: 500 });
  await turns(6);
  assert.equal(asked.pending, false);
  assert.equal(statusText(page), "");
});

// 아래 여덟 검사는 상태 줄을 그 밖의 경우에서 본다(2026-12-30의 검토가 짚은 빈 곳이다). 끝난 사진 대화와 글로 물은 대화,
// 보관한 사진 대화, 둘러보기, 움직임 줄이기, 잠금이 걸린 채 첫 화면으로 돌아갈 때, 같은 문구를 다시 쓰지 않는지, 움직임이 놓이기 전의 단계 바뀜이다.
test("끝난 사진 대화를 열면, 다른 대화가 답을 기다리는 중이어도 상태 줄에 지난 진행 문구가 나오지 않는다", async () => {
  const page = loadPage({ abort: true });
  const { asked, reading } = await askWithPhoto(page);
  assert.equal(statusText(page), READING);
  // 사진 요청이 실패로 끝난다. 대화에는 마지막 단계의 문구가 적힌 채 남는다.
  page.responses[reading].resolve({ ok: false, status: 500 });
  await turns(6);
  assert.equal(asked.pending, false);
  assert.equal(asked.progress, READING);
  assert.equal(statusText(page), "");
  // 새 대화에서 글로 물어 답을 기다린다.
  page.get("#new-conversation").click();
  submitQuestion(page, "가상 새 질문");
  const waiting = page.evaluate("activeConversation");
  assert.notEqual(waiting, asked);
  assert.equal(waiting.pending, true);
  // 끝난 사진 대화를 연다. 기다리는 대화는 따로 있지만, 이 대화의 문구는 지난 것이다.
  page.evaluate("openConversation(conversations.find(record => record.photo))");
  assert.equal(page.evaluate("activeConversation"), asked);
  assert.equal(statusText(page), "");
  // 첫 화면에 다녀와도 같다.
  page.get("#chat-back").click();
  page.evaluate("setChatView(true, false)");
  assert.equal(page.body.attributes.get("data-view"), "chat");
  assert.equal(statusText(page), "");
});

test("글로 물어 답을 기다리는 대화에는, 첫 화면에 다녀오거나 목록에서 다시 열어도 사진 진행 문구가 나오지 않는다", async () => {
  const page = loadPage({ abort: true });
  submitQuestion(page);
  const asked = page.evaluate("activeConversation");
  assert.equal(asked.pending, true);
  assert.equal(statusText(page), "");
  for (const comeBack of ["openConversation(conversations[0])", "setChatView(true, false)"]) {
    page.get("#chat-back").click();
    assert.equal(page.body.attributes.get("data-view"), "home", comeBack);
    assert.equal(statusText(page), "", comeBack);
    page.evaluate(comeBack);
    assert.equal(page.body.attributes.get("data-view"), "chat", comeBack);
    assert.equal(page.evaluate("activeConversation"), asked, comeBack);
    assert.equal(asked.pending, true, comeBack);
    assert.equal(statusText(page), "", comeBack);
  }
});

test("보관한 사진 대화를 다시 열면, 아직 읽는 중인 그 대화의 진행 문구가 보인다", async () => {
  const page = loadPage({ abort: true });
  const { asked } = await askWithPhoto(page);
  page.evaluate("menuRecord = activeConversation; menuOrigin = null; runMenu('archive')");
  assert.equal(asked.archived, true);
  assert.equal(page.evaluate("activeConversation"), null);
  assert.equal(statusText(page), "");
  page.evaluate("openConversation(conversations.find(record => record.photo))");
  assert.equal(page.evaluate("activeConversation"), asked);
  assert.equal(asked.archived, true);
  assert.equal(asked.pending, true);
  assert.equal(statusText(page), READING);
});

test("둘러보기(로그인하지 않음)에서도, 사진을 읽는 동안 첫 화면으로 가면 상태 줄이 비고 돌아오면 다시 보인다", async () => {
  const page = browse({ abort: true });
  const { asked } = await askWithPhoto(page);
  assert.equal(page.evaluate("selectedStudent"), null);
  assert.equal(statusText(page), READING);
  page.get("#chat-back").click();
  assert.equal(page.body.attributes.get("data-view"), "home");
  assert.equal(asked.pending, true);
  assert.equal(statusText(page), "");
  page.evaluate("setChatView(true, false)");
  assert.equal(page.evaluate("activeConversation"), asked);
  assert.equal(statusText(page), READING);
});

test("움직임 줄이기를 켠 브라우저에서도, 사진을 읽는 동안 첫 화면으로 가면 상태 줄이 바로 비고 돌아오면 다시 보인다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start, reduced: true, abort: true });
  attachPhoto(page);
  submitQuestion(page, "가상 사진 질문");
  page.get("#photo-file").files = [];
  const asked = page.evaluate("activeConversation");
  // 움직임 없이 바로 바뀐다.
  assert.equal(queue.pending.length, 0);
  assert.equal(page.body.attributes.get("data-view"), "chat");
  assert.equal(statusText(page), READING);
  page.get("#chat-back").click();
  assert.equal(queue.pending.length, 0);
  assert.equal(page.body.attributes.get("data-view"), "home");
  assert.equal(statusText(page), "");
  page.evaluate("setChatView(true, false)");
  assert.equal(queue.pending.length, 0);
  assert.equal(page.evaluate("activeConversation"), asked);
  assert.equal(statusText(page), READING);
});

test("잠금이 걸려 있는 동안 채팅 화면에서 첫 화면으로 돌아가도, 상태 줄에 잠금을 건 요청의 문구가 그대로다", async () => {
  const ways = {
    "뒤로": page => page.get("#chat-back").click(),
    "머리글의 홈 버튼": page => page.get("#home-button").click(),
    "머리글의 로고": page => page.get("#main-screen .brand").click(),
    "브라우저의 뒤로 가기": page => page.evaluate("setChatView(false, false)"),
  };
  for (const [how, leave] of Object.entries(ways)) {
    const page = loadPage({ abort: true });
    const { asked } = await askWithPhoto(page);
    page.get("#chat-back").click();
    page.cards[CALENDAR].click();
    const panel = page.requests.length - 1;
    assert.equal(page.evaluate("busy"), true, how);
    const locked = statusText(page);
    assert.equal(["", READING, ASKING].includes(locked), false, locked);
    // 잠금이 걸린 채 사진 대화를 열었다가 다시 첫 화면으로 간다. 학사 일정은 아직 불러오는 중이다.
    page.evaluate("openConversation(conversations.find(record => record.photo))");
    assert.equal(page.body.attributes.get("data-view"), "chat", how);
    assert.equal(statusText(page), locked, how);
    leave(page);
    assert.equal(page.body.attributes.get("data-view"), "home", how);
    assert.equal(page.evaluate("busy"), true, how);
    assert.equal(statusText(page), locked, how);
    // 잠금이 풀리면 첫 화면에서는 비운다.
    page.finish({ events: [] }, panel);
    await turns(6);
    assert.equal(page.evaluate("busy"), false, how);
    assert.equal(asked.pending, true, how);
    assert.equal(statusText(page), "", how);
  }
});

test("이미 보고 있는 사진 대화를 목록에서 다시 누르거나 앞으로 가기를 해도, 같은 진행 문구를 상태 줄에 다시 쓰지 않는다", async () => {
  const page = loadPage({ abort: true });
  const { asked } = await askWithPhoto(page);
  assert.equal(statusText(page), READING);
  const status = page.get("#status");
  let text = status.textContent, written = 0;
  Object.defineProperty(status, "textContent", { configurable: true, get: () => text, set: value => { written++; text = value; } });
  for (const again of ["openConversation(conversations.find(record => record.photo))", "setChatView(true, false)"]) {
    page.evaluate(again);
    assert.equal(page.body.attributes.get("data-view"), "chat", again);
    assert.equal(page.evaluate("activeConversation"), asked, again);
    assert.equal(statusText(page), READING, again);
    assert.equal(written, 0, again);
  }
});

test("첫 화면으로 가는 움직임이 놓이기 전에 사진의 글자를 다 읽으면, 아직 보이는 채팅 화면에 다음 단계의 문구가 나오고 첫 화면이 놓일 때 빈다", async () => {
  const queue = transitions();
  const page = loadPage({ transition: queue.start, abort: true });
  let seen = 0;
  const place = () => { const fresh = queue.pending.slice(seen); seen = queue.pending.length; for (const each of fresh) each.apply(); return fresh; };
  attachPhoto(page);
  submitQuestion(page, "가상 사진 질문");
  page.get("#photo-file").files = [];
  const asked = page.evaluate("activeConversation");
  const reading = page.requests.length - 1;
  assert.equal(place().length, 1);
  assert.equal(statusText(page), READING);
  // 「뒤로」를 눌렀지만 첫 화면은 아직 놓이지 않았다. 그사이 글자를 다 읽는다.
  page.get("#chat-back").click();
  assert.equal(page.body.attributes.get("data-view"), "chat");
  page.finish({ recognized_text: "가상 판독문", reasons: [] }, reading);
  await turns(6);
  assert.equal(page.requests.at(-1)[0], "/api/v1/photo-question");
  assert.equal(asked.pending, true);
  assert.equal(page.body.attributes.get("data-view"), "chat");
  assert.equal(statusText(page), ASKING);
  // 첫 화면이 놓이면 비운다.
  assert.equal(place().length, 1);
  assert.equal(page.body.attributes.get("data-view"), "home");
  assert.equal(statusText(page), "");
});

// 아래 두 검사도 그 검토가 찾은 빈 곳이다. 대화 메뉴나 삭제 확인 창이 떠 있는 채 화면이 바뀔 때와, 「뒤로」로 나갔다가 채팅 화면만
// 다시 놓일 때를 본다.
test("대화 메뉴나 삭제 확인 창이 떠 있는 채 브라우저의 뒤로 가기·앞으로 가기로 화면이 바뀌어도, 진행 문구는 놓인 화면에 맞는다", async () => {
  const opens = {
    "대화 메뉴": page => page.evaluate("menuRecord = activeConversation; menuOrigin = null"),
    "삭제 확인 창": page => page.evaluate("askDelete(activeConversation, null)"),
  };
  const floating = page => Boolean(page.evaluate("menuRecord") || page.evaluate("confirmRequest"));
  for (const [what, open] of Object.entries(opens)) {
    const page = loadPage({ abort: true });
    const { asked } = await askWithPhoto(page);
    assert.equal(statusText(page), READING, what);
    // 떠 있는 채로 브라우저의 뒤로 가기(popstate)가 온다. 떠 있던 것은 취소로 닫히고 첫 화면이 놓인다.
    open(page);
    assert.equal(floating(page), true, what);
    page.evaluate("setChatView(false, false)");
    assert.equal(page.body.attributes.get("data-view"), "home", what);
    assert.equal(floating(page), false, what);
    assert.equal(asked.pending, true, what);
    assert.equal(statusText(page), "", what);
    // 첫 화면에서 다시 띄운 채 브라우저의 앞으로 가기(popstate)가 온다.
    open(page);
    assert.equal(floating(page), true, what);
    page.evaluate("setChatView(true, false)");
    assert.equal(page.body.attributes.get("data-view"), "chat", what);
    assert.equal(floating(page), false, what);
    assert.equal(page.evaluate("activeConversation"), asked, what);
    assert.equal(statusText(page), READING, what);
  }
});

test("「뒤로」로 나갔다가 채팅 화면만 다시 놓일 때도(setChatView(true, false)), 진행 문구는 상태 줄에 한 번만 쓴다", async () => {
  // 둘째 검사가 「뒤로」·홈 버튼·로고 뒤의 이 짝을 건너뛰면서, 이 길에서 한 번만 쓰는지를 보는 곳이 없어졌다.
  const page = loadPage({ abort: true });
  const { asked } = await askWithPhoto(page);
  page.get("#chat-back").click();
  assert.equal(page.body.attributes.get("data-view"), "home");
  assert.equal(statusText(page), "");
  const status = page.get("#status");
  let text = status.textContent, written = 0;
  Object.defineProperty(status, "textContent", { configurable: true, get: () => text, set: value => { written++; text = value; } });
  page.evaluate("setChatView(true, false)");
  assert.equal(page.body.attributes.get("data-view"), "chat");
  assert.equal(page.evaluate("activeConversation"), asked);
  assert.equal(statusText(page), READING);
  assert.equal(written, 1);
});

test("첫 화면에서 새 질문을 보내면, 앞서 보던 대화의 진행 문구가 새 대화에 남지 않는다", async () => {
  const page = loadPage({ abort: true });
  const { asked } = await askWithPhoto(page);
  // 첫 화면으로 돌아와도 보던 대화는 그대로다. 다만 첫 화면에서는 그 대화의 진행 문구를 보이지 않는다.
  page.get("#chat-back").click();
  assert.equal(page.evaluate("activeConversation"), asked);
  assert.equal(statusText(page), "");
  // 첫 화면에서 보낸 질문은 새 대화가 된다.
  submitQuestion(page, "가상 새 질문");
  const fresh = page.evaluate("activeConversation");
  assert.notEqual(fresh, asked);
  assert.equal(fresh.pending, true);
  assert.equal(asked.pending, true);
  assert.equal(page.body.attributes.get("data-view"), "chat");
  assert.equal(statusText(page), "");
  // 사진 대화의 문구는 그 대화에 적혀 있다. 그 대화를 열면 다시 보인다.
  page.evaluate("openConversation(conversations.find(record => record.photo))");
  assert.equal(statusText(page), READING);
});

test("보고 있지 않은 다른 대화의 요청이 끝나도, 보던 대화의 진행 문구를 다시 쓰지 않는다", async () => {
  const page = loadPage({ abort: true });
  attachPhoto(page);
  submitQuestion(page, "가상 사진 질문 하나");
  const first = page.evaluate("activeConversation");
  page.get("#new-conversation").click();
  attachPhoto(page);
  submitQuestion(page, "가상 사진 질문 둘");
  page.get("#photo-file").files = [];
  const second = page.evaluate("activeConversation");
  assert.deepEqual([first.pending, second.pending], [true, true]);
  page.evaluate("openConversation(conversations.find(record => record.title.endsWith('하나')))");
  assert.equal(page.evaluate("activeConversation"), first);
  assert.equal(statusText(page), READING);
  // 상태 줄에 글을 쓰는 횟수를 센다. 같은 글을 다시 쓰면 화면 읽기 도구가 같은 안내를 한 번 더 읽는다.
  const status = page.get("#status");
  let text = status.textContent, written = 0;
  Object.defineProperty(status, "textContent", { configurable: true, get: () => text, set: value => { written++; text = value; } });
  page.responses[1].resolve({ ok: false, status: 500 });
  await turns(6);
  assert.equal(second.pending, false);
  assert.equal(first.pending, true);
  assert.equal(statusText(page), READING);
  assert.equal(written, 0);
});

test("잠금이 풀리면, 보고 있는 대화의 진행 문구가 상태 줄에 다시 보인다", async () => {
  const page = loadPage({ abort: true });
  const { asked, reading } = await askWithPhoto(page);
  page.get("#chat-back").click();
  assert.equal(page.evaluate("activeConversation"), asked);
  // 첫 화면에서는 진행 문구를 보이지 않는다.
  assert.equal(statusText(page), "");
  // 학사 일정을 열면 잠금이 걸린다. 그동안에는 잠금을 건 요청의 문구가 보인다.
  page.cards[CALENDAR].click();
  const panel = page.requests.length - 1;
  assert.equal(page.evaluate("busy"), true);
  const locked = statusText(page);
  assert.equal(["", READING, ASKING].includes(locked), false, locked);
  // 잠금이 걸린 채 사진 대화로 돌아간다. 잠금을 건 요청의 문구가 그대로다.
  page.evaluate("openConversation(conversations.find(record => record.photo))");
  assert.equal(page.body.attributes.get("data-view"), "chat");
  assert.equal(page.evaluate("busy"), true);
  assert.equal(statusText(page), locked);
  // 일정이 다 오면 잠금이 풀린다. 사진은 아직 읽는 중이고 그 대화를 보고 있으므로 그 문구가 다시 보인다. 전에는 빈 채로 남았다.
  page.finish({ events: [] }, panel);
  await turns(6);
  assert.equal(page.evaluate("busy"), false);
  assert.equal(asked.pending, true);
  assert.equal(statusText(page), READING);
  // 사진 요청이 끝나면 비운다.
  page.responses[reading].resolve({ ok: false, status: 500 });
  await turns(6);
  assert.equal(asked.pending, false);
  assert.equal(statusText(page), "");
  // 기다리는 대화가 없을 때 잠금이 풀리면 상태 줄은 빈다.
  page.get("#chat-back").click();
  assert.equal(page.body.attributes.get("data-view"), "home");
  page.close(CALENDAR);
  page.cards[CAMPUS].click();
  assert.equal(page.evaluate("busy"), true);
  page.finish({ places: [] });
  await turns(6);
  assert.equal(page.evaluate("busy"), false);
  assert.equal(statusText(page), "");
});

test("잠금이 걸려 있는 동안에는, 사진 요청의 단계가 바뀌거나 끝나도 상태 줄에 잠금을 건 요청의 문구가 그대로다", async () => {
  // 잠금이 걸린 채 사진 대화로 돌아가 있을 때(채팅 화면)와, 첫 화면에 머물 때를 모두 본다.
  for (const where of ["채팅 화면", "첫 화면"]) for (const ending of ["다음 단계", "끝"]) {
    const label = where + " / " + ending;
    const page = loadPage({ abort: true });
    const { asked, reading } = await askWithPhoto(page);
    page.get("#chat-back").click();
    page.cards[CAMPUS].click();
    const panel = page.requests.length - 1;
    assert.equal(page.evaluate("busy"), true, label);
    const locked = statusText(page);
    assert.equal(["", READING, ASKING].includes(locked), false, locked);
    if (where === "채팅 화면") page.evaluate("openConversation(conversations.find(record => record.photo))");
    assert.equal(page.body.attributes.get("data-view"), where === "채팅 화면" ? "chat" : "home", label);
    assert.equal(statusText(page), locked, label);
    // 전에는 글자를 다 읽으면 잠금 문구 위에 「읽은 글자로 답을 찾는 중…」을 썼고, 사진 요청이 끝나면 잠금 문구를 지웠다.
    if (ending === "끝") page.responses[reading].resolve({ ok: false, status: 500 });
    else page.finish({ recognized_text: "가상 판독문", reasons: [] }, reading);
    await turns(6);
    assert.equal(asked.pending, ending !== "끝", label);
    assert.equal(page.evaluate("busy"), true, label);
    assert.equal(statusText(page), locked, label);
    // 잠금이 풀리면 보고 있는 대화의 지금 단계 문구로 맞춘다. 끝난 대화면 비운다. 첫 화면에서는 어느 쪽이든 비운다.
    page.finish({ places: [] }, panel);
    await turns(6);
    assert.equal(page.evaluate("busy"), false, label);
    const stage = ending === "끝" ? "" : ASKING;
    assert.equal(statusText(page), where === "채팅 화면" ? stage : "", label);
    // 첫 화면에 있었으면, 그 대화로 돌아갈 때 지금 단계의 문구가 보인다.
    if (where === "첫 화면") {
      page.evaluate("openConversation(conversations.find(record => record.photo))");
      assert.equal(statusText(page), stage, label);
    }
  }
});

test("잠금이 걸려 있는 동안 새 대화를 시작해도, 상태 줄에 잠금을 건 요청의 문구가 그대로다", async () => {
  // 새 대화는 목록의 「새 대화」, 테크모, 보던 대화를 보관하는 메뉴로 시작한다. 셋 다 잠금 중에도 눌린다.
  for (const how of ["목록의 새 대화", "테크모", "보던 대화 보관"]) {
    const page = loadPage({ abort: true });
    const { asked, reading } = await askWithPhoto(page);
    page.get("#chat-back").click();
    assert.equal(page.evaluate("activeConversation"), asked, how);
    assert.equal(statusText(page), "", how);
    page.cards[CALENDAR].click();
    const panel = page.requests.length - 1;
    assert.equal(page.evaluate("busy"), true, how);
    const locked = statusText(page);
    assert.equal(["", READING, ASKING].includes(locked), false, locked);
    // 전에는 여기서 상태 줄을 바로 비워, 보내기는 잠긴 채 이유를 적은 문구만 사라졌다.
    if (how === "목록의 새 대화") page.get("#new-conversation").click();
    else if (how === "테크모") page.get("#pet").click();
    else page.evaluate("menuRecord = activeConversation; menuOrigin = null; runMenu('archive')");
    assert.equal(page.evaluate("activeConversation"), null, how);
    assert.equal(page.body.attributes.get("data-view"), "chat", how);
    assert.equal(page.evaluate("busy"), true, how);
    assert.equal(page.get("#send").disabled, true, how);
    assert.equal(statusText(page), locked, how);
    // 잠금이 풀리면 비운다. 사진은 아직 읽는 중이지만 그 대화를 보고 있지 않다.
    page.finish({ events: [] }, panel);
    await turns(6);
    assert.equal(page.evaluate("busy"), false, how);
    assert.equal(asked.pending, true, how);
    assert.equal(statusText(page), "", how);
    page.responses[reading].resolve({ ok: false, status: 500 });
    await turns(6);
    assert.equal(asked.pending, false, how);
    assert.equal(statusText(page), "", how);
  }
});

test("한국어가 아닌 화면에서도 진행 문구는 그 언어로 한 번만 적히고, 언어를 바꾸면 따라 바뀐다", async () => {
  const READING_EN = "Reading the text in the photo…", READING_ZH = "正在读取照片中的文字…";
  const page = loadPage({ abort: true });
  page.evaluate('applyLang("en")');
  attachPhoto(page);
  submitQuestion(page, "가상 사진 질문 하나");
  const first = page.evaluate("activeConversation");
  assert.equal(first.pending, true);
  assert.equal(statusText(page), READING_EN);
  // 대화에는 옮기기 전의 글을 적어 둔다. 옮긴 글을 적어 두면 언어를 바꾼 뒤에도 앞 언어로 남는다.
  assert.equal(first.progress, READING);
  page.get("#new-conversation").click();
  assert.equal(statusText(page), "");
  attachPhoto(page);
  submitQuestion(page, "가상 사진 질문 둘");
  page.get("#photo-file").files = [];
  const second = page.evaluate("activeConversation");
  assert.deepEqual([first.pending, second.pending], [true, true]);
  page.evaluate("openConversation(conversations.find(record => record.title.endsWith('하나')))");
  assert.equal(page.evaluate("activeConversation"), first);
  assert.equal(statusText(page), READING_EN);
  // 보고 있지 않은 대화의 요청이 끝나도 같은 글을 다시 쓰지 않는다. 옮기기 전의 글과 견주면 한국어가 아닌 화면에서는 늘 다르다고 보아 다시 쓴다.
  const status = page.get("#status");
  let text = status.textContent, written = 0;
  Object.defineProperty(status, "textContent", { configurable: true, get: () => text, set: value => { written++; text = value; } });
  page.responses[1].resolve({ ok: false, status: 500 });
  await turns(6);
  assert.equal(second.pending, false);
  assert.equal(first.pending, true);
  assert.equal(statusText(page), READING_EN);
  assert.equal(written, 0);
  // 언어를 바꾸면 그 언어로 다시 적는다. 다른 대화를 보다 돌아와도 지금 언어다.
  page.evaluate('applyLang("zh")');
  assert.equal(statusText(page), READING_ZH);
  page.get("#new-conversation").click();
  assert.equal(statusText(page), "");
  page.evaluate("openConversation(conversations.find(record => record.title.endsWith('하나')))");
  assert.equal(statusText(page), READING_ZH);
  page.evaluate('applyLang("ko")');
  assert.equal(statusText(page), READING);
});

test("머리글의 홈 버튼을 눌러 돌아오면, 숨는 그 버튼에 초점이 남지 않고 뒤로 버튼으로 돌아올 때와 같은 자리로 간다", async () => {
  for (const index of panelCards) {
    const page = loadPage();
    page.cards[index].click();
    await settlePanel(page, index);
    const title = page.panel(index).querySelector("[data-panel-title]");
    submitQuestion(page);
    assert.equal(page.body.attributes.get("data-view"), "chat");
    // 글쇠로 누른 버튼은 초점을 쥐고 있고, Windows의 Chrome·Edge는 마우스로 누른 버튼에도 초점을 준다.
    // 그 버튼이 첫 화면에서 숨으면 초점이 갈 곳을 잃고, 열어 둔 패널을 Esc로 닫을 수 없었다.
    const home = page.get("#home-button");
    home.focus();
    home.click();
    assert.equal(page.body.attributes.get("data-view"), "home");
    assert.equal(home.hidden, true);
    assertState(page, index);
    assert.equal(page.focus(), title);
    // 패널을 닫은 뒤에는 규정 질문 카드로 간다.
    page.close(index);
    assertState(page, null);
    page.evaluate("setChatView(true)");
    home.focus();
    home.click();
    assert.equal(page.focus(), page.cards[ASK]);
    // 초점이 다른 곳(입력 칸)에 있으면 전처럼 옮기지 않는다. 누른 버튼에 초점을 주지 않는 브라우저(macOS의 Safari 등)에서 마우스로 누를 때가 그렇다.
    page.evaluate("setChatView(true)");
    page.get("#question").focus();
    home.click();
    assert.equal(page.body.attributes.get("data-view"), "home");
    assert.equal(page.focus(), page.get("#question"));
    // 그런 브라우저에서 초점이 본문에 있었으면 돌아온 뒤에도 본문에 있다. 이 이동이 잃게 한 초점이 아니어서 옮기지 않는다(아직 다루지 않는 경우다).
    page.evaluate("setChatView(true)");
    page.body.focus();
    home.click();
    assert.equal(page.body.attributes.get("data-view"), "home");
    assert.equal(page.focus(), page.body);
  }
});

test("답 안의 버튼이 초점을 쥔 채 브라우저의 뒤로 가기로 돌아오면, 사라진 그 버튼에 초점이 남지 않고 뒤로 버튼으로 돌아올 때와 같은 자리로 간다", async () => {
  for (const index of panelCards) {
    const page = loadPage();
    page.cards[index].click();
    await settlePanel(page, index);
    const title = page.panel(index).querySelector("[data-panel-title]");
    submitQuestion(page);
    const asked = page.evaluate("activeConversation");
    // 답이 온다(나누어 받지 못해 한 번에 받는다). 답 아래에 「다시 답하기」 버튼이 생긴다. 0번 요청은 패널이 보낸 것이다.
    page.responses[page.requests.length - 1].resolve({ ok: false });
    await turns();
    page.finish({ session_id: "가상-세션", answered: true, answer: "가상 답입니다.", citations: [] });
    await turns(6);
    assert.equal(asked.pending, false);
    assert.equal(page.body.attributes.get("data-view"), "chat");
    // 답 안의 버튼이 초점을 쥐고 있는 때다. 글쇠(Tab)로 옮겨 왔거나, 「다시 답하기」의 답이 다 온 뒤 앱이 그 버튼에 초점을 돌려준 때(#203)가 그렇다.
    // 그 뒤 브라우저의 뒤로 가기를 눌러도 초점은 거기 남는다.
    const transcript = page.get("#transcript");
    const inTurn = descendants(asked.turns[0]).find(node => node.className === "turn-regenerate");
    assert.ok(inTurn, "답 아래에 다시 답하기 버튼이 있어야 한다");
    assert.equal(transcript.contains(inTurn), true);
    inTurn.focus();
    assert.equal(page.focus(), inTurn);
    // 브라우저의 뒤로 가기(popstate)가 부르는 그대로다.
    page.evaluate("setChatView(false, false)");
    assert.equal(page.body.attributes.get("data-view"), "home");
    assert.equal(transcript.contains(inTurn), false);
    assertState(page, index);
    assert.equal(page.focus(), title);
    // 패널을 닫은 뒤에는 규정 질문 카드로 간다.
    page.close(index);
    assertState(page, null);
    page.evaluate("setChatView(true)");
    assert.equal(transcript.contains(inTurn), true);
    inTurn.focus();
    page.evaluate("setChatView(false, false)");
    assert.equal(page.focus(), page.cards[ASK]);
    // 초점이 다른 곳(입력 칸)에 있으면 전처럼 옮기지 않는다.
    page.evaluate("setChatView(true)");
    page.get("#question").focus();
    page.evaluate("setChatView(false, false)");
    assert.equal(page.focus(), page.get("#question"));
    // 「다시 답하기」를 누른 직후는 다르다. 답을 기다리는 동안 그 버튼이 잠기고, 브라우저는 잠긴 버튼의 초점을 본문으로 떨어뜨린다(#203).
    // 그때 브라우저의 뒤로 가기로 돌아오면 초점은 이미 본문에 있다. 이 이동이 잃게 한 초점이 아니어서 옮기지 않는다(아직 다루지 않는 경우다).
    page.evaluate("setChatView(true)");
    inTurn.focus();
    inTurn.click();
    assert.equal(asked.pending, true);
    assert.equal(inTurn.disabled, true);
    page.body.focus();
    page.evaluate("setChatView(false, false)");
    assert.equal(page.body.attributes.get("data-view"), "home");
    assert.equal(page.focus(), page.body);
  }
});

test("학사 일정·캠퍼스 안내의 「다시 시도」를 누르면, 사라지는 그 버튼에 초점이 남지 않고 패널의 제목으로 간다", async () => {
  for (const index of panelCards) {
    const page = loadPage();
    page.cards[index].click();
    page.response.resolve({ ok: false, status: 503 });
    await setImmediate();
    const content = page.content(index), title = page.panel(index).querySelector("[data-panel-title]");
    const retry = descendants(content).find(node => node.className === "retry");
    assert.ok(retry);
    // 브라우저에서 누른 버튼은 초점을 받는다. 다시 받는 동안 그 버튼이 화면에서 사라지면 초점이 갈 곳을 잃고, Esc로 패널을 닫을 수 없었다.
    retry.focus();
    retry.click();
    assert.equal(page.requests.length, 2);
    assert.equal(descendants(content).includes(retry), false);
    assert.equal(page.focus(), title);
    // 제목이 화면 밖에 있어도 화면을 끌어 올리지 않는다.
    assert.equal(title.focusOptions?.preventScroll, true);
    // 초점이 패널 밖(입력 칸)에 있으면 옮기지 않는다. 누른 버튼이 초점을 받지 않는 브라우저가 그렇다.
    page.responses[1].resolve({ ok: false, status: 503 });
    await setImmediate();
    const again = descendants(content).find(node => node.className === "retry");
    assert.ok(again);
    page.get("#question").focus();
    again.click();
    assert.equal(page.requests.length, 3);
    assert.equal(page.focus(), page.get("#question"));
  }
});
