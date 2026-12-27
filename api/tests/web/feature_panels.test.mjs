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

function loadPage({ transition, reduced = false, legacy = false, legacyMotion = false, now = "2027-02-10T03:00:00Z" } = {}) {
  let focused;
  const focusCalls = [];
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
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren(...nodes) { this.children = nodes; }
    remove() {}
    focus() { focused = this; focusCalls.push(this); }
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
    cards, requests, response, responses, get, timers, body: document.body,
    evaluate: code => runInNewContext(code, context),
    panel: index => panels.get(index),
    content: index => panels.get(index).querySelector("[data-panel-content]"),
    finish: (body, index = requests.length - 1) => responses[index].resolve({ ok: true, json: async () => body }),
    tick: () => { const pending = [...timers.values()]; timers.clear(); pending.forEach(callback => callback()); },
    focus: () => focused,
    focusCalls,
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

test("네 기능 카드는 패널과 화면 전환 없이 그 기능을 한 번씩 바로 부른다", async () => {
  for (const index of [GRADUATION, BISKIT]) {
    const queue = transitions();
    const page = loadPage({ transition: queue.start });
    page.cards[index].click();
    assertState(page, null);
    assert.equal(queue.pending.length, 0);
    // 결과는 대화 영역에 연 화면에 나온다. 초점은 그 화면의 제목으로 간다.
    assertScreenTitle(page.focus(), index);
    assert.deepEqual(page.requests.map(([url]) => url), [graduationPath]);
    assert.equal(page.get("#photo-file").clicks, 0);
    assert.equal(page.get("#status").textContent, index === BISKIT ? "비교과 추천을 불러오는 중…" : "졸업 요건 진단 결과를 불러오는 중…");
    page.response.resolve({ ok: false });
    await setImmediate();
    assert.equal(page.requests.length, 1);
    assert.equal(page.get("#status").textContent, "");
  }

  const queue = transitions();
  const photo = loadPage({ transition: queue.start });
  photo.cards[PHOTO].click();
  assertState(photo, null);
  // 숨긴 파일 입력은 초점을 받지 못한다. 초점은 입력창 왼쪽의 클립 버튼에 둔다.
  assert.equal(photo.focus(), photo.get("#photo-attach"));
  // 파일 창은 한 번만 연다. 클립 버튼을 대신 눌러 여는 방식이 아니라 파일 입력을 바로 부른다.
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

  // 화면은 바뀌었고 전환이 아직 끝나지 않은 경우. 패널 조회가 끝난 뒤라 요청 중 잠금은 풀려 있다.
  const queue = transitions();
  const page = loadPage({ transition: queue.start });
  page.cards[CALENDAR].click();
  queue.pending[0].apply();
  await settlePanel(page, CALENDAR);
  assertState(page, CALENDAR);
  page.cards[PHOTO].click();
  assert.equal(page.get("#photo-file").clicks, 1);
  assertState(page, null);
  queue.pending[0].finish();
  await setImmediate();
  assertState(page, null);
  // 숨긴 파일 입력은 초점을 받지 못한다. 초점은 입력창 왼쪽의 클립 버튼에 남는다.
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

test("열린 패널은 기능 카드를 누르면 전환 없이 닫히고 초점은 그 기능이 정한 곳으로 간다", async () => {
  // 패널이 열려 카드 목록이 숨은 동안에는 + 메뉴(quick-actions.js)가 같은 카드를 대신 누른다.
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
      // 닫을 때는 전환을 새로 시작하지 않고, 닫힌 카드로 초점을 돌리지도 않는다.
      assert.equal(queue.pending.length, 1);
      if (target) assert.equal(page.focus(), page.get(target));
      else assertScreenTitle(page.focus(), index);
      assert.equal(page.focusCalls.includes(page.cards[opened]), false);
      assert.equal(page.cards[opened].attributes.has("data-morph"), false);
      assert.equal(page.body.dataset.featureDirection, undefined);
      // 기능은 한 번만 부른다. 닫힌 패널의 조회 뒤에 졸업 요건 진단 요청 하나만 더 나간다.
      const graduation = [GRADUATION, BISKIT].includes(index);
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

test("클립 버튼은 파일 창을 한 번 열고, 요청 중에는 파일 입력과 함께 잠겨 열지 않는다", async () => {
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
    // 패널은 닫혔지만 보낸 조회는 아직 끝나지 않았다.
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
