// 학생 선택 화면을 가짜 화면 객체와 서버 응답으로 확인한다. 학생과 이수 내역은 모두 가상 값이다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setImmediate } from "node:timers/promises";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8");
const script = read("assets/chat.js");
const html = read("index.html");
const css = read("assets/chat.css");
const students = [
  { id: "demo-d02", label: "가상 학생 D02", scenario: "졸업 요건에 가까움", is_fictional: true },
  { id: "demo-d03", label: "가상 학생 D03", scenario: "학점이 많이 남음", is_fictional: true },
  { id: "demo-d04", label: "가상 학생 D04", scenario: "비교과 점수 부족", is_fictional: true },
  // 과목별 이수 내역이 있는 가상 학생 셋(2026-12-22)과 학사경고를 받은 가상 학생(2026-12-28).
  { id: "demo-d05", label: "가상 학생 D05", scenario: "2학년 · 계획대로", is_fictional: true },
  { id: "demo-d06", label: "가상 학생 D06", scenario: "2학년 · 재수강 필요", is_fictional: true },
  { id: "demo-d07", label: "가상 학생 D07", scenario: "2학년 · 필수 밀림", is_fictional: true },
  { id: "demo-d08", label: "가상 학생 D08", scenario: "2학년 · 학사경고", is_fictional: true },
];
const storageKey = "demo-student-id";
const ok = payload => ({ ok: true, status: 200, json: async () => payload });
const flush = () => setImmediate();

function descendants(node) {
  return node.children.flatMap(child => child instanceof FakeElement ? [child, ...descendants(child)] : []);
}
function text(node) {
  return typeof node === "string" ? node : node.textContent + node.children.map(text).join("");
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
  set outerHTML(_value) { throw new Error("서버 값을 HTML로 해석할 수 없음"); }
  insertAdjacentHTML() { throw new Error("서버 값을 HTML로 해석할 수 없음"); }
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

function graduation(id = "demo-d02") {
  return {
    profile: { ...students.find(student => student.id === id), department: "가상 전공", admission_year: 2023 },
    items: [{
      id: "credits", label: "가상 학점", status: "met", current: "130학점", required: "130학점",
      shortfall: null, reason: null, basis: { applied_rule: "가상 기준" }, details: [],
    }],
    biskit_recommendations: null,
  };
}

function loadPage({ startViewTransition, motionRegistration = "addEventListener", initialReducedMotion = false, saved = null, storageFails = false, list = students, listResult = () => ok({ students: list }), loginResult = (_path, options) => ok({ student: students.find(student => `2099000${student.id.slice(-1)}` === JSON.parse(options.body).student_number) }), result = () => ok(graduation()) } = {}) {
  const elements = new Map();
  const requests = [];
  const documentListeners = new Map();
  const documentCapture = new Map();
  const timers = new Map();
  const focusHistory = [];
  const motionListeners = new Set();
  const motion = { matches: initialReducedMotion };
  if (motionRegistration === "addEventListener") {
    motion.addEventListener = (event, listener) => {
      if (event === "change") motionListeners.add(listener);
    };
  } else {
    motion.addListener = listener => motionListeners.add(listener);
  }
  const storage = new Map(saved === null ? [] : [[storageKey, saved]]);
  let nextTimer = 0;
  let focused = null;
  const create = tag => new FakeElement(tag, node => {
    focused = node;
    focusHistory.push(node);
    documentListeners.get("focusin")?.({ target: node });
  });
  const get = selector => {
    if (!elements.has(selector)) elements.set(selector, create(selector));
    return elements.get(selector);
  };
  // 첫 화면의 기능 카드. 졸업 요건 진단·비교과 추천 카드는 누르면 패널 없이 바로 졸업 요건 진단을 부르고, 로그인하지 않았으면 로그인으로 안내한다.
  const cards = ["graduation", "biskit", "photo", "ask"].map(feature => {
    const card = create("button");
    card.dataset = { feature };
    return card;
  });
  // 시연 계정 버튼은 실제 index.html에 적힌 학번으로 만든다. 문서에 없는 학번의 버튼은 생기지 않는다.
  const accounts = [...html.matchAll(/<button type="button" data-demo-account="(\d+)">/g)].map(([, number]) => {
    const button = create("button");
    button.dataset.demoAccount = number;
    return button;
  });
  for (const id of ["demo-students", "demo-identity"]) get(`#${id}`).hidden = true;
  get(".demo-account").append(get("#demo-login"), get("#demo-identity"), get("#demo-students"));
  get("#demo-students").append(get("#demo-student-list"), get("#demo-notice"));
  const sessionStorage = {
    getItem(key) { if (storageFails) throw new Error("저장소 사용 불가"); return storage.get(key) ?? null; },
    setItem(key, value) { if (storageFails) throw new Error("저장소 사용 불가"); storage.set(key, value); },
    removeItem(key) { if (storageFails) throw new Error("저장소 사용 불가"); storage.delete(key); },
  };
  runInNewContext(script, {
    document: {
      body: get("body"),
      startViewTransition,
      addEventListener(name, listener, capture = false) {
        documentListeners.set(name, listener);
        documentCapture.set(name, capture === true || capture.capture === true);
      },
      querySelector: get,
      querySelectorAll: selector => selector === "[data-feature]" ? cards : selector === "[data-demo-account]" ? accounts : [],
      createElement: create,
      createTextNode: value => value,
    },
    window: {
      matchMedia: query => query === "(prefers-reduced-motion: reduce)" ? motion : { matches: false },
      sessionStorage,
    },
    sessionStorage,
    URL,
    AbortSignal: { timeout: () => undefined },
    setTimeout(callback, delay) { const id = ++nextTimer; timers.set(id, { callback, delay }); return id; },
    clearTimeout(id) { timers.delete(id); },
    fetch: async (path, options = {}) => {
      requests.push({ path, options });
      return path === "/api/v1/demo-students" ? listResult() : path === "/api/v1/demo-login" ? loginResult(path, options) : result(path, options);
    },
  }, { filename: "chat.js" });
  get("#transcript").append(get("#empty"));
  return {
    get, cards, accounts, requests, storage, timers, focusHistory,
    setReducedMotion(matches) {
      motion.matches = matches;
      for (const listener of motionListeners) listener({ matches });
    },
    dispatch(name, target) { documentListeners.get(name)?.({ target }); },
    click(node) {
      const documentClick = () => documentListeners.get("click")?.({ target: node });
      if (documentCapture.get("click")) documentClick();
      click(node);
      if (!documentCapture.get("click")) documentClick();
    },
    get focused() { return focused; },
    choices: () => get("#demo-student-list").querySelectorAll("button"),
    tables: () => get("#transcript").querySelectorAll("table"),
    retries: () => get("#transcript").querySelectorAll(".retry"),
  };
}
function click(node) { node.listeners.get("click")({}); }
function submitLogin(page, index = 0) {
  const student = students[index];
  page.get("#student-number").value = `2099000${student.id.slice(-1)}`;
  page.get("#student-password").value = `${student.id}-pass`;
  page.get("#login-form").listeners.get("submit")({ preventDefault() {} });
}
async function select(page, index = 0) {
  submitLogin(page, index);
  await flush();
  for (const [id, timer] of page.timers) {
    if (timer.delay === 650) { page.timers.delete(id); timer.callback(); }
  }
  await flush();
}
function ask(page) {
  page.get("#question").value = "가상 질문";
  page.get("#composer").listeners.get("submit")({ preventDefault() {} });
}

test("시연 계정 버튼은 두 칸만 채우고 로그인 요청이나 저장을 하지 않는다", () => {
  const page = loadPage();
  // 문서의 버튼 일곱 개가 가상 학생 일곱 명과 같은 순서로 하나씩 짝이다. 버튼마다 자기 학번과 자기 비밀번호를 채운다.
  assert.equal(page.accounts.length, 7);
  assert.equal(students.length, 7);
  for (const [index, account] of page.accounts.entries()) {
    click(account);
    assert.equal(page.get("#student-number").value, `2099000${students[index].id.slice(-1)}`);
    assert.equal(page.get("#student-password").value, `${students[index].id}-pass`);
    assert.equal(page.requests.length, 0);
    assert.equal(page.storage.size, 0);
    assert.equal(text(page.get("#login-pet-line")), "좋아요, 로그인을 눌러 보세요");
  }
});

test("로그아웃하면 이전 계정의 일반 질문을 화면에서 치운다", async () => {
  const page = loadPage({ result: path => path === "/api/v1/chat" ? ok({ session_id: "fictional-session", answered: false }) : ok(graduation()) });
  await select(page);
  ask(page);
  await flush();
  const questionTurn = page.get("#transcript").children[0];
  click(page.cards[0]);
  await flush();
  click(page.get("#demo-logout"));
  assert.equal(page.get("#transcript").children.includes(questionTurn), false);
  assert.match(text(questionTurn), /가상 질문/);
});

test("서버가 성공하기 전에는 학생과 탭 저장값을 정하지 않는다", async () => {
  let finish;
  const page = loadPage({ loginResult: () => new Promise(resolve => { finish = resolve; }) });
  page.get("#student-number").value = "20990002";
  page.get("#student-password").value = "demo-d02-pass";
  page.get("#login-form").listeners.get("submit")({ preventDefault() {} });
  assert.equal(page.storage.size, 0);
  assert.equal(page.requests[0].path, "/api/v1/demo-login");
  assert.equal(page.requests[0].options.method, "POST");
  assert.deepEqual(JSON.parse(page.requests[0].options.body), { student_number: "20990002", password: "demo-d02-pass" });
  finish(ok({ student: students[0] }));
  await flush();
  assert.deepEqual([...page.storage], [[storageKey, "demo-d02"]]);
  assert.equal(page.get("#login-screen").hidden, false);
  const timer = [...page.timers.values()][0];
  assert.equal(timer.delay, 650);
  timer.callback();
  await flush();
  assert.equal(page.get("#login-screen").hidden, true);
  assert.equal(page.get("#main-screen").hidden, false);
  assert.equal(text(page.get("#demo-label")), students[0].label);
});

test("허용된 시연 학번의 비밀번호를 그대로 보내고 불일치는 로그인 화면에 남긴다", async () => {
  const page = loadPage({ loginResult: () => ({ ok: false, status: 401, json: async () => ({ detail: "학번 또는 비밀번호가 맞지 않아요" }) }) });
  page.get("#student-number").value = "20990002";
  page.get("#student-password").value = " 다른 비밀번호 ";
  page.get("#login-form").listeners.get("submit")({ preventDefault() {} });
  await flush();
  assert.deepEqual(JSON.parse(page.requests[0].options.body), { student_number: "20990002", password: " 다른 비밀번호 " });
  assert.equal(page.storage.size, 0);
  assert.match(text(page.get("#login-error")), /학번 또는 비밀번호가 맞지 않아요/);
  assert.match(text(page.get("#login-pet-line")), /쉿, 다시 한 번 확인해 볼까요\?/);
});

test("일곱 시연 학번 밖의 값은 서버로 보내지 않고 같은 불일치 문구를 표시한다", async () => {
  // 허용 범위는 20990002부터 20990008까지다. 바로 앞(20990001)과 바로 뒤(20990009)는 보내지 않는다.
  for (const number of ["", "20990001", "20990000", "20990009", "20990099", "2099000", "209900020", "209900050", " 20990002", "20990002 ", " 20990005", "20990007 ", "DEMO-D02", "demo-d05", "2099가002"]) {
    const page = loadPage();
    page.get("#student-number").value = number;
    page.get("#student-password").value = "가상 비밀번호";
    page.get("#login-form").listeners.get("submit")({ preventDefault() {} });
    await flush();
    assert.equal(page.requests.length, 0, number);
    assert.equal(page.storage.size, 0);
    assert.equal(page.get("#login-screen").hidden, false);
    assert.equal(text(page.get("#login-error")), "학번 또는 비밀번호가 맞지 않아요");
  }
});

test("둘러보기는 저장하지 않고 메인으로 가며 개인 기능은 로그인을 안내한다", async () => {
  // 졸업 요건 진단·비교과 추천 카드는 이수 내역이 있어야 한다. 누르면 요청 없이 로그인 화면으로 간다.
  for (const card of [0, 1]) {
    const page = loadPage();
    click(page.get("#browse-main"));
    assert.equal(page.get("#login-screen").hidden, true);
    assert.equal(page.get("#main-screen").hidden, false);
    assert.equal(page.get("#demo-login").hidden, false);
    assert.equal(page.storage.size, 0);
    click(page.cards[card]);
    await flush();
    assert.equal(page.get("#login-screen").hidden, false);
    assert.equal(page.get("#main-screen").hidden, true);
    assert.equal(text(page.get("#login-error")), "이 기능은 로그인한 뒤 쓸 수 있어요");
    assert.equal(page.focused, page.get("#student-number"));
    assert.equal(page.requests.length, 0);
    assert.equal(page.storage.size, 0);
  }
  // 규정 질문 카드는 로그인 없이 쓴다. 첫 화면에 머물고 초점이 질문 칸으로 간다.
  const page = loadPage();
  click(page.get("#browse-main"));
  click(page.cards[3]);
  await flush();
  assert.equal(page.get("#login-screen").hidden, true);
  assert.equal(page.get("#main-screen").hidden, false);
  assert.equal(text(page.get("#login-error")), "");
  assert.equal(page.focused, page.get("#question"));
  assert.equal(page.requests.length, 0);
});

test("로그인 안내를 받은 카드로 로그인한 뒤 다시 누르면 그 학생의 졸업 요건 진단을 보여 준다", async () => {
  for (const card of [0, 1]) {
    const page = loadPage({ result: () => ok(graduation("demo-d04")) });
    click(page.get("#browse-main"));
    click(page.cards[card]);
    assert.equal(page.tables().length, 0);
    await select(page, 2);
    assert.equal(text(page.get("#login-error")), "");
    assert.equal(page.get("#main-screen").hidden, false);
    click(page.cards[card]);
    await flush();
    assert.equal(page.requests.at(-1).path, "/api/v1/graduation-demo?student_id=demo-d04");
    assert.equal(page.requests.filter(request => request.path.startsWith("/api/v1/graduation-demo")).length, 1);
    assert.equal(page.tables().length, 1);
  }
});

test("둘러보기에서 질문한 뒤 머리글 로그인을 누르면 채팅 상태를 두고 로그인 화면을 연다", async () => {
  const page = loadPage({ result: () => ok({ session_id: "fictional-session", answered: false }) });
  const body = page.get("body");
  click(page.get("#browse-main"));
  ask(page);
  await flush();
  assert.equal(body.getAttribute("data-screen"), "main");
  assert.equal(body.getAttribute("data-view"), "chat");

  click(page.get("#demo-login"));
  assert.equal(body.getAttribute("data-screen"), "login");
  assert.equal(body.getAttribute("data-view"), "chat");
  assert.equal(page.get("#login-screen").hidden, false);
  assert.equal(page.get("#main-screen").hidden, true);
});

test("일곱 학생은 제출 뒤 ID 하나만 저장하고 로그아웃하면 개인 결과를 지운다", async () => {
  assert.equal(students.length, 7);
  for (let index = 0; index < students.length; index++) {
    const student = students[index];
    const page = loadPage({ result: () => ok(graduation(student.id)) });
    await select(page, index);
    // 로그인 요청에는 그 학생의 학번과 비밀번호가 그대로 실린다.
    assert.deepEqual(JSON.parse(page.requests[0].options.body), { student_number: `2099000${student.id.slice(-1)}`, password: `${student.id}-pass` });
    assert.deepEqual([...page.storage], [[storageKey, student.id]]);
    assert.equal(page.get("#demo-identity").hidden, false);
    // 졸업 요건 진단 카드와 비교과 추천 카드는 같은 결과를 부른다. 학생마다 번갈아 누른다.
    click(page.cards[index % 2]);
    await flush();
    assert.equal(page.tables().length, 1);
    assert.equal(page.requests.at(-1).path, `/api/v1/graduation-demo?student_id=${student.id}`);
    click(page.get("#demo-logout"));
    assert.equal(page.storage.size, 0);
    assert.equal(page.tables().length, 0);
    assert.equal(page.get("#login-screen").hidden, false);
    assert.equal(page.get("#student-password").value, "");
  }
});

test("둘러보기와 로그아웃 뒤 늦은 로그인 응답은 이전 화면을 되살리지 않는다", async () => {
  for (const destination of ["#browse-main", "#demo-logout"]) {
    let finish;
    const page = loadPage({ loginResult: () => new Promise(resolve => { finish = resolve; }) });
    page.get("#student-number").value = "20990002";
    page.get("#student-password").value = "demo-d02-pass";
    page.get("#login-form").listeners.get("submit")({ preventDefault() {} });
    click(page.get(destination));
    finish(ok({ student: students[0] }));
    await flush();
    assert.equal(page.storage.size, 0);
    assert.equal(page.get("#demo-identity").hidden, true);
    assert.equal(page.timers.size, 0);
  }
});

test("재제출 뒤 먼저 도착한 이전 계정 응답은 버린다", async () => {
  const pending = [];
  const page = loadPage({ loginResult: () => new Promise(resolve => pending.push(resolve)) });
  for (const student of students.slice(0, 2)) {
    page.get("#student-number").value = `2099000${student.id.slice(-1)}`;
    page.get("#student-password").value = `${student.id}-pass`;
    page.get("#login-form").listeners.get("submit")({ preventDefault() {} });
  }
  pending[0](ok({ student: students[0] }));
  await flush();
  assert.equal(page.storage.size, 0);
  pending[1](ok({ student: students[1] }));
  await flush();
  assert.deepEqual([...page.storage], [[storageKey, students[1].id]]);
});

test("취소한 축하 타이머를 직접 불러도 화면이 돌아가지 않는다", async () => {
  const page = loadPage();
  page.get("#student-number").value = "20990002";
  page.get("#student-password").value = "demo-d02-pass";
  page.get("#login-form").listeners.get("submit")({ preventDefault() {} });
  await flush();
  const oldTimer = [...page.timers.values()][0];
  click(page.get("#demo-logout"));
  oldTimer.callback();
  await flush();
  assert.equal(page.get("#login-screen").hidden, false);
  assert.equal(page.storage.size, 0);
});

test("저장 ID는 목록으로 확인해 복원하고 사라진 ID는 지운다", async () => {
  const page = loadPage({ saved: "demo-d04" });
  await flush();
  assert.deepEqual(page.requests.map(request => request.path), ["/api/v1/demo-students"]);
  assert.equal(text(page.get("#demo-label")), "가상 학생 D04");
  assert.equal(page.get("#demo-identity").hidden, false);
  assert.equal(page.timers.size, 0);
  const removed = loadPage({ saved: "demo-retired" });
  await flush();
  assert.equal(removed.storage.size, 0);
  assert.equal(removed.get("#demo-identity").hidden, true);
});

test("목록 조회가 일시 실패하면 ID를 남기고 탭 저장소가 막혀도 로그인한다", async () => {
  const failed = loadPage({ saved: "demo-d04", listResult: () => { throw new Error("가상 실패"); } });
  await flush();
  assert.deepEqual([...failed.storage], [[storageKey, "demo-d04"]]);
  assert.equal(failed.get("#demo-identity").hidden, true);
  assert.match(text(failed.get("#login-error")), /로그인 정보를 불러오지 못했어요/);
  const page = loadPage({ storageFails: true });
  await select(page);
  click(page.cards[0]);
  await flush();
  assert.equal(page.tables().length, 1);
  click(page.get("#demo-logout"));
  assert.equal(page.tables().length, 0);
});

test("로그아웃 뒤 늦은 졸업 결과와 예전 재시도는 이전 학생 결과를 만들지 않는다", async () => {
  let finish;
  const page = loadPage({ result: () => new Promise(resolve => { finish = resolve; }) });
  await select(page);
  click(page.cards[0]);
  click(page.get("#demo-logout"));
  await select(page, 1);
  finish(ok(graduation()));
  await flush();
  assert.equal(page.tables().length, 0);
  assert.equal(text(page.get("#demo-label")), "가상 학생 D03");
  const failed = loadPage({ result: () => { throw new Error("가상 실패"); } });
  await select(failed);
  click(failed.cards[0]);
  await flush();
  const retry = failed.retries()[0];
  click(failed.get("#demo-logout"));
  await select(failed, 1);
  const before = failed.requests.length;
  click(retry);
  await flush();
  assert.equal(failed.requests.length, before);
});


test("로그인 화면 전환의 동기·비동기 실패에도 메인으로 이동한다", async () => {
  for (const kind of ["throw", "ready", "updateCallbackDone", "finished"]) {
    const page = loadPage({ startViewTransition() {
      if (kind === "throw") throw new Error("가상 전환 실패");
      return Object.fromEntries(["ready", "updateCallbackDone", "finished"].map(name =>
        [name, name === kind ? Promise.reject(new Error("가상 전환 실패")) : new Promise(() => {})]));
    } });
    await select(page);
    await flush();
    assert.equal(page.get("#login-screen").hidden, true, kind);
    assert.equal(page.get("#main-screen").hidden, false, kind);
  }
});

function pendingLoginTransition(motionRegistration, onSkip = () => {}) {
  const promises = new Map();
  const transition = { skipTransition() { skips++; onSkip(page); } };
  for (const name of ["ready", "updateCallbackDone", "finished"]) {
    transition[name] = new Promise((resolve, reject) => promises.set(name, { resolve, reject }));
  }
  let apply;
  let starts = 0;
  let skips = 0;
  const page = loadPage({ motionRegistration, startViewTransition(callback) {
    starts++;
    apply = callback;
    return transition;
  } });
  return {
    page,
    get starts() { return starts; },
    get skips() { return skips; },
    updateDOM() { apply(); },
    settle(method) {
      for (const promise of promises.values()) promise[method](new Error("가상 전환 실패"));
    },
  };
}

function loginTimer(page) {
  const entry = [...page.timers].find(([, timer]) => timer.delay === 650);
  assert.ok(entry, "650ms 로그인 축하 예약");
  return entry;
}

// 로그인한 뒤 초점은 프로필 버튼으로 간다. 좁은 화면의 머리글에는 로그아웃 버튼이 없고 프로필 버튼만 있다.
function assertMainScreen(page) {
  assert.equal(page.get("#main-screen").hidden, false);
  assert.equal(page.get("#login-screen").hidden, true);
  assert.equal(page.get("body").getAttribute("data-screen"), "main");
  assert.equal(page.focusHistory.filter(node => node === page.get("#profile-button")).length, 1);
}

for (const registration of ["addEventListener", "addListener"]) {
  test(`${registration}: 동작 줄이기를 켠 채 로그인하고 축하 대기 중 껐다 켜면 즉시 이동한다`, async () => {
    let starts = 0;
    const page = loadPage({
      motionRegistration: registration,
      initialReducedMotion: true,
      startViewTransition() { starts++; },
    });
    submitLogin(page);
    await flush();
    const [id, { callback: lateTimer }] = loginTimer(page);
    const assertWaiting = () => {
      assert.equal(page.get("#login-screen").hidden, false);
      assert.equal(page.get("#main-screen").hidden, true);
      assert.equal(page.get("body").getAttribute("data-screen"), "login");
      assert.equal(page.focusHistory.includes(page.get("#profile-button")), false);
      assert.equal(page.timers.has(id), true);
      assert.equal(page.get("#pet-dock").getAttribute("data-state"), "found");
      assert.equal(starts, 0);
    };
    assertWaiting();
    page.setReducedMotion(false);
    assertWaiting();

    page.setReducedMotion(true);
    assertMainScreen(page);
    assert.equal(page.focused, page.get("#profile-button"));
    assert.equal(page.timers.has(id), false);
    assert.equal(page.get("#pet-dock").getAttribute("data-state"), "idle");
    assert.equal(starts, 0);

    const question = page.get("#question");
    question.focus();
    page.setReducedMotion(false);
    lateTimer();
    await flush();
    assertMainScreen(page);
    assert.equal(page.focused, question);
    assert.equal(starts, 0);
  });

  for (const supportsViewTransition of [true, false]) {
    test(`${registration}: 축하 대기 중 동작 줄이기를 켜면 메인으로 즉시 이동한다 (전환 기능 ${supportsViewTransition ? "있음" : "없음"})`, async () => {
      let starts = 0;
      const page = loadPage({ motionRegistration: registration, startViewTransition: supportsViewTransition ? () => { starts++; } : undefined });
      submitLogin(page);
      await flush();
      const [id, { callback: lateTimer }] = loginTimer(page);
      assert.equal(page.get("#login-screen").hidden, false);
      assert.equal(page.get("#pet-dock").getAttribute("data-state"), "found");

      page.setReducedMotion(true);
      assertMainScreen(page);
      assert.equal(page.focused, page.get("#profile-button"));
      assert.equal(page.timers.has(id), false);
      assert.equal(page.get("#pet-dock").getAttribute("data-state"), "idle");
      assert.equal(starts, 0);

      const question = page.get("#question");
      question.focus();
      page.setReducedMotion(false);
      lateTimer();
      await flush();
      assertMainScreen(page);
      assert.equal(page.focused, question);
      assert.equal(starts, 0);
    });
  }

  for (const settle of ["resolve", "reject"]) {
    test(`${registration}: 화면 갱신 대기 중 즉시 이동한 뒤 늦은 갱신과 ${settle}를 무시한다`, async () => {
      const pending = pendingLoginTransition(registration, page => {
        assertMainScreen(page);
        assert.equal(page.focused, page.get("#profile-button"));
      });
      const { page } = pending;
      submitLogin(page);
      await flush();
      const [id, { callback: lateTimer }] = loginTimer(page);
      page.timers.delete(id);
      lateTimer();
      assert.equal(pending.starts, 1);
      assert.equal(page.get("#login-screen").hidden, false);

      page.setReducedMotion(true);
      assertMainScreen(page);
      assert.equal(page.focused, page.get("#profile-button"));
      assert.equal(pending.skips, 1);

      const question = page.get("#question");
      question.focus();
      lateTimer();
      pending.updateDOM();
      pending.settle(settle);
      await flush();
      page.setReducedMotion(false);
      await flush();
      assertMainScreen(page);
      assert.equal(page.focused, question);
      assert.equal(pending.starts, 1);
      assert.equal(pending.skips, 1);
    });
  }

  test(`${registration}: 로그아웃한 학생의 대기 중인 화면 전환은 설정을 켜도 적용하지 않는다`, async () => {
    const pending = pendingLoginTransition(registration);
    const { page } = pending;
    submitLogin(page);
    await flush();
    const [id, { callback: lateTimer }] = loginTimer(page);
    page.timers.delete(id);
    lateTimer();
    assert.equal(pending.starts, 1);
    click(page.get("#demo-logout"));
    const focused = page.focused;
    const focusCount = page.focusHistory.length;
    const assertLoggedOut = () => {
      assert.equal(page.get("#main-screen").hidden, true);
      assert.equal(page.get("#login-screen").hidden, false);
      assert.equal(page.get("body").getAttribute("data-screen"), "login");
      assert.equal(page.focused, focused);
      assert.equal(page.focusHistory.length, focusCount);
      assert.equal(page.storage.size, 0);
    };
    page.setReducedMotion(true);
    assertLoggedOut();
    assert.equal(pending.skips, 0);
    lateTimer();
    pending.updateDOM();
    pending.settle("reject");
    await flush();
    page.setReducedMotion(false);
    assertLoggedOut();
    assert.equal(pending.starts, 1);
    assert.equal(pending.skips, 0);
  });
}
