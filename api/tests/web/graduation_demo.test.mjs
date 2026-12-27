// 졸업 요건 진단 화면 테스트. 브라우저와 서버를 띄우지 않고, 가짜 화면 객체와 가짜 서버 요청 함수(fetch)로
// chat.js를 그대로 실행한다. 숫자·이름·주소는 모두 가상 값이다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setImmediate } from "node:timers/promises";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("../../app/chat_web/assets/chat.js", import.meta.url), "utf8");
const hindi = readFileSync(new URL("../../app/chat_web/assets/lang-hi.js", import.meta.url), "utf8");  // chat.js보다 먼저 받는 힌디어 사전
const styles = readFileSync(new URL("../../app/chat_web/assets/chat.css", import.meta.url), "utf8");
const html = readFileSync(new URL("../../app/chat_web/index.html", import.meta.url), "utf8");
// 로그인 화면의 시연 계정 버튼. 실제 index.html에 적힌 순서 그대로 [학번, 설명 글]을 읽는다.
const demoButtons = [...html.matchAll(/<button type="button" data-demo-account="(\d+)"><strong>\d+<\/strong><span>([^<]*)<\/span><\/button>/g)]
  .map(([, number, label]) => [number, label]);

// 390px 화면에서 링크 안의 낭독용 글자가 표 밖으로 뻗어 페이지 폭이 621px로 늘어난 적이 있다(#41).
// 배치 자체는 브라우저에서 확인하고, 여기서는 그 원인을 막는 선언이 빠지지 않았는지만 본다.
test("근거 링크가 낭독용 글자의 위치 기준이 되고, 표는 자기 영역 안에서만 가로로 스크롤된다", () => {
  const declarations = selector => {
    const rules = [...styles.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
      .filter(([, selectors]) => selectors.split(",").some(part => part.trim() === selector));
    return rules.map(([, , body]) => body.replace(/\/\*.*?\*\//gs, "")).join(";");
  };

  assert.match(declarations(".sr-only"), /position:\s*absolute/);
  assert.match(declarations(".graduation .source-link"), /position:\s*relative/);
  assert.match(declarations(".evidence .source-link"), /position:\s*relative/);
  assert.match(declarations(".table-scroll"), /overflow-x:\s*auto/);
});

class FakeElement {
  children = [];
  listeners = new Map();
  attributes = new Map();
  textContent = "";
  className = "";
  value = "";
  parent = null;
  dataset = {};
  // 스크립트는 style로 CSS 변수만 넘긴다. 넘긴 값을 이름별로 적어 둔다.
  style = {
    values: new Map(),
    setProperty(name, value) { this.values.set(name, String(value)); },
    removeProperty(name) { this.values.delete(name); },
  };

  constructor(tagName) {
    this.tagName = tagName;
  }

  // 서버 값을 HTML로 해석하는 경로를 쓰면 테스트가 바로 실패한다.
  set innerHTML(_value) {
    throw new Error("innerHTML must not be used");
  }

  set outerHTML(_value) {
    throw new Error("outerHTML must not be used");
  }

  insertAdjacentHTML() {
    throw new Error("insertAdjacentHTML must not be used");
  }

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
    const index = this.parent.children.indexOf(this);
    if (index >= 0) this.parent.children.splice(index, 1);
    this.parent = null;
  }

  addEventListener(event, listener) {
    this.listeners.set(event, listener);
  }

  setAttribute(name, value) {
    this.attributes.set(name, String(value));
  }

  removeAttribute(name) {
    this.attributes.delete(name);
  }

  querySelectorAll(selector) {
    if (!selector.startsWith(".")) return [];
    const name = selector.slice(1);
    return descendants(this).filter(node => node.className.split(" ").includes(name));
  }

  // 다른 화면 테스트의 가짜 요소와 같이, 실제 DOM처럼 처음 찾은 요소나 null을 돌려준다.
  querySelector(selector) {
    return this.querySelectorAll(selector)[0] ?? null;
  }

  scrollIntoView() {}

  focus() {}
}

function descendants(node) {
  const found = [];
  for (const child of node.children) {
    if (child instanceof FakeElement) found.push(child, ...descendants(child));
  }
  return found;
}

function byTag(node, tagName) {
  return descendants(node).filter(child => child.tagName === tagName);
}

function text(node) {
  return typeof node === "string" ? node : node.textContent + node.children.map(text).join("");
}

const d02Student = { id: "demo-d02", label: "가상 학생 D02", scenario: "졸업 요건에 가까움", is_fictional: true };

// student는 로그인 요청에 서버가 돌려주는 가상 학생이다. login을 주면 로그인 요청의 응답을 그 함수가 대신 만든다.
// labels를 주면 학생 목록과 로그인 응답의 이름표를 주소의 ?lang= 값(없으면 ko)에 맞춰 그 표에서 고른다.
function loadChat(fetch, language = "ko", { student = d02Student, login, labels } = {}) {
  const elements = new Map();
  // 첫 화면의 졸업 요건 진단 카드와 비교과 추천 카드. 시작 버튼만 있던 패널은 없어졌고, 카드를 누르면 바로 졸업 요건 진단을 부른다.
  // 두 카드는 같은 요청을 보낸다(추천 프로그램은 졸업 요건 진단 결과 아래에 나온다).
  const [card, biskit] = ["graduation", "biskit"].map(feature => {
    const node = new FakeElement("button");
    node.dataset = { feature };
    return node;
  });
  // 로그인 화면의 시연 계정 버튼. 문서에 적힌 학번마다 하나씩 만든다.
  const accounts = demoButtons.map(([number]) => {
    const node = new FakeElement("button");
    node.dataset = { demoAccount: number };
    return node;
  });
  // 대화 기록을 읽은 저장 열쇠와 로그인 요청의 본문, 학생 목록·로그인 요청의 주소를 적어 둔다.
  const historyReads = [];
  const logins = [];
  const studentPaths = [];
  const context = {
    document: {
      addEventListener() {},
      querySelector(selector) {
        if (!elements.has(selector)) {
          elements.set(selector, new FakeElement(selector));
          if (selector === "#demo-students") elements.get(selector).hidden = true;
        }
        return elements.get(selector);
      },
      querySelectorAll: selector => (selector === "[data-feature]" ? [card, biskit] : selector === "[data-demo-account]" ? accounts : []),
      createElement: tag => new FakeElement(tag),
      createTextNode: value => value,
    },
    window: {
      matchMedia: () => ({ matches: false }),
      navigator: { language },
      localStorage: {
        getItem(key) {
          if (key.startsWith("kumoh-chat-history:")) historyReads.push(key);
          return null;
        },
        setItem() {},
        removeItem() {},
      },
    },
    URL,
    AbortSignal: { timeout: () => undefined },
    fetch: (path, options) => {
      // 영어·중국어 화면은 주소 끝에 ?lang=을 붙인다(#116). 가짜 서버는 붙은 언어와 상관없이 같은 가상 학생으로 답한다.
      const [bare, lang = "ko"] = path.split("?lang=");
      const named = labels ? { ...student, label: labels[lang] } : student;
      if (bare === "/api/v1/demo-login") {
        studentPaths.push(path);
        logins.push(JSON.parse(options.body));
        return login ? login() : Promise.resolve({ ok: true, status: 200, json: async () => ({ student: named }) });
      }
      if (bare !== "/api/v1/demo-students") return fetch(path, options);
      studentPaths.push(path);
      return Promise.resolve({ ok: true, json: async () => ({ students: [named] }) });
    },
  };
  runInNewContext(hindi, context, { filename: "lang-hi.js" });
  runInNewContext(script, context, { filename: "chat.js" });

  const page = {
    student,
    login: elements.get("#demo-login"),
    studentList: elements.get("#demo-student-list"), loginForm: elements.get("#login-form"), studentNumber: elements.get("#student-number"), studentPassword: elements.get("#student-password"),
    loginError: elements.get("#login-error"),
    label: elements.get("#demo-label"),
    transcript: elements.get("#transcript"),
    empty: elements.get("#empty"),
    card,
    biskit,
    accounts,
    historyReads,
    logins,
    studentPaths,
    greeting: elements.get("#main-greeting"),
    reset: elements.get("#reset"),
    composer: elements.get("#composer"),
    input: elements.get("#question"),
    status: elements.get("#status"),
    // chat.js가 만든 함수와 표를 같은 실행 환경에서 불러 본다.
    run: code => runInNewContext(code, context),
    // 언어 메뉴에서 고른 것처럼 화면 언어를 바꾼다. 언어를 따르는 함수들이 차례로 불린다.
    language: lang => runInNewContext(`applyLang(${JSON.stringify(lang)})`, context),
  };
  page.transcript.append(page.empty);
  return page;
}

function click(node) {
  node.listeners.get("click")({});
}

// 학번과 비밀번호는 시연 계정 규칙 그대로다: 학번은 2099000 + ID의 끝자리, 비밀번호는 ID + "-pass".
async function submitLogin(page, number = `2099000${page.student.id.slice(-1)}`, password = `${page.student.id}-pass`) {
  click(page.login);
  await setImmediate();
  page.studentNumber.value = number; page.studentPassword.value = password; page.loginForm.listeners.get("submit")({ preventDefault() {} }); await setImmediate();
}

async function selectStudent(page) {
  if (page.selected) return;
  await submitLogin(page);
  page.selected = true;
}

// 졸업 요건 진단 카드를 누른다. 비교과 추천 카드로 같은 흐름을 볼 때는 그 카드를 넘긴다.
async function pressCheck(page, card = page.card) {
  await selectStudent(page);
  click(card);
  await setImmediate();
}

function serving(payload, requests = []) {
  return async (path, options = {}) => {
    requests.push([path, options.method ?? "GET"]);
    return { ok: true, json: async () => payload };
  };
}

async function shown(payload) {
  const page = loadChat(serving(payload));
  await pressCheck(page);
  return page;
}

function readRows(page) {
  const tables = byTag(page.transcript, "table");
  assert.equal(tables.length, 1, "expected exactly one result table");
  const [tbody] = byTag(tables[0], "tbody");
  return tbody.children.map(row => {
    const [name, state, amount, note, basis] = row.children;
    assert.equal(row.children.length, 5);
    return {
      kind: row.className,
      label: text(name),
      status: text(state),
      amount: text(amount),
      note: note.children.map(text),
      basis: basis.children.filter(child => child.tagName === "p").map(text),
      links: byTag(basis, "a"),
    };
  });
}

function assertErrorInsteadOfTable(page) {
  assert.equal(byTag(page.transcript, "table").length, 0);
  const errors = page.transcript.querySelectorAll(".error");
  assert.equal(errors.length, 1);
  assert.match(text(errors[0]), /졸업 요건 진단 결과를 받지 못했어요\./);
}

const fictionalBasis = {
  applied_rule: "가상 기준",
  source_title: "가상 기준 문서 1쪽",
  source_url: "https://example.invalid/rules#page=1",
  checked_on: "2026-01-01",
};
const unconfirmedBasis = { applied_rule: "가상 기준", source_title: null, source_url: null, checked_on: null };

function entry(id, label, status, fields = {}) {
  return {
    id,
    label,
    status,
    current: null,
    required: null,
    shortfall: null,
    reason: null,
    basis: unconfirmedBasis,
    ...fields,
  };
}

// 이슈 #40의 「응답 형식」에 고정한 예시 그대로다.
const issueExample = {
  profile: {
    id: "demo-d02",
    label: "가상 학생 T01",
    department: "컴퓨터공학전공",
    admission_year: 2023,
    admission_type: "일반 신입학",
    track: "주전공 단일",
    is_fictional: true,
  },
  items: [
    {
      id: "total_credits",
      label: "학점",
      status: "short",
      current: null,
      required: null,
      shortfall: "세부 1건 부족",
      reason: null,
      basis: { applied_rule: "가상 기준", source_title: null, source_url: null, checked_on: null },
      details: [
        {
          id: "major",
          label: "전공",
          status: "short",
          current: "70학점",
          required: "75학점",
          shortfall: "5학점 부족",
          reason: null,
          basis: {
            applied_rule: "가상 기준",
            source_title: "가상 기준 문서 1쪽",
            source_url: "https://example.invalid/rules#page=1",
            checked_on: "2026-01-01",
          },
        },
      ],
    },
  ],
};

// 세 상위 항목이 각각 부족·충족·확인 필요인 가상 응답.
const threeItems = {
  profile: issueExample.profile,
  items: [
    entry("total_credits", "학점", "short", {
      shortfall: "세부 1건 부족",
      details: [
        entry("credits_total", "총학점", "met", { current: "40학점", required: "40학점", basis: fictionalBasis }),
        entry("msc", "수학·기초과학", "needs_check", { reason: "가상 기준값 확인 전" }),
        entry("major", "전공", "short", {
          current: "70학점",
          required: "75학점",
          shortfall: "5학점 부족",
          basis: fictionalBasis,
        }),
      ],
    }),
    entry("major_required", "전공필수", "met", {
      details: [
        entry("required_courses", "필수 과목", "met", { current: "3과목", required: "3과목" }),
        entry("thesis", "졸업논문", "met", { current: "합격", required: "합격" }),
      ],
    }),
    entry("extracurricular", "비교과", "needs_check", {
      reason: "세부 1건 확인 필요",
      details: [
        entry("mileage", "마일리지", "needs_check", { reason: "가상 잔여 학기 기록 없음" }),
      ],
    }),
  ],
};

test("졸업 요건 진단 카드를 한 번 누르면 요청 한 번을 보내고, 이슈의 예시 응답을 상위 행과 세부 행으로 그린다", async () => {
  const requests = [];
  const page = loadChat(serving(issueExample, requests));
  await pressCheck(page);

  assert.deepEqual(requests, [["/api/v1/graduation-demo?student_id=demo-d02", "GET"]]);
  assert.equal(page.transcript.children.includes(page.empty), false);

  const [caption] = byTag(page.transcript, "caption");
  assert.equal(text(caption), "가상 학생 T01 · 컴퓨터공학전공 · 2023학년도 입학 · 일반 신입학 · 주전공 단일");
  const headers = byTag(byTag(page.transcript, "thead")[0], "th");
  assert.deepEqual(headers.map(text), ["항목", "상태", "현재 / 기준", "부족·확인할 점", "적용 근거"]);
  assert.ok(headers.every(header => header.scope === "col"));

  const [item, detail] = readRows(page);
  assert.deepEqual(
    { ...item, links: item.links.length },
    { kind: "item", label: "학점", status: "부족", amount: "—", note: ["세부 1건 부족"], basis: ["가상 기준"], links: 0 },
  );
  assert.deepEqual(
    { ...detail, links: detail.links.length },
    {
      kind: "detail",
      label: "전공",
      status: "부족",
      amount: "70학점 / 75학점",
      note: ["5학점 부족"],
      basis: ["가상 기준", "가상 기준 문서 1쪽", "확인일 2026-01-01"],
      links: 1,
    },
  );

  const [link] = detail.links;
  assert.equal(link.attributes.get("href"), "https://example.invalid/rules#page=1");
  assert.equal(link.target, "_blank");
  assert.equal(link.rel, "noopener noreferrer");
  assert.equal(text(link), "공식 근거 보기 (전공 근거, 새 탭에서 열림)");
  assert.equal(page.card.disabled, false);
  assert.equal(page.status.textContent, "");
});

test("세 상위 항목과 세부 행을 받은 순서대로, 세 상태와 세부 부족량을 함께 보여 준다", async () => {
  const rows = readRows(await shown(threeItems));

  assert.deepEqual(rows.map(row => [row.kind, row.label, row.status]), [
    ["item", "학점", "부족"],
    ["detail", "총학점", "충족"],
    ["detail", "수학·기초과학", "확인 필요"],
    ["detail", "전공", "부족"],
    ["item", "전공필수", "충족"],
    ["detail", "필수 과목", "충족"],
    ["detail", "졸업논문", "충족"],
    ["item", "비교과", "확인 필요"],
    ["detail", "마일리지", "확인 필요"],
  ]);
  assert.deepEqual(rows[1].note, []);
  assert.equal(rows[1].amount, "40학점 / 40학점");
  assert.deepEqual(rows[3].note, ["5학점 부족"]);
  assert.deepEqual(rows[7].note, ["세부 1건 확인 필요"]);
});

test("상위 항목이 부족이어도 세부 행의 확인 필요와 이유는 그대로 보인다", async () => {
  const rows = readRows(await shown(threeItems));

  assert.equal(rows[0].status, "부족");
  assert.equal(rows[2].status, "확인 필요");
  assert.deepEqual(rows[2].note, ["가상 기준값 확인 전"]);
  assert.deepEqual(rows[2].basis, ["가상 기준"]);
});

test("모르는 status 값은 확인 필요로 표시한다", async () => {
  const unknown = ["done", "MET", "constructor", "", null, 7];
  const items = unknown.map((status, index) => entry(`unknown_${index}`, `가상 항목 ${index}`, status));
  const { status: _dropped, ...missing } = entry("unknown_missing", "가상 항목 누락", null);
  const rows = readRows(await shown({ profile: issueExample.profile, items: [...items, missing] }));

  assert.equal(rows.length, unknown.length + 1);
  for (const row of rows) {
    assert.equal(row.status, "확인 필요", row.label);
    assert.deepEqual(row.note, ["확인이 필요해요."], row.label);
  }
});

for (const [label, details] of [
  ["필드 없음", undefined],
  ["null", null],
  ["문자열", "가상 문자열"],
  ["객체", { id: "major" }],
]) {
  test(`details가 배열이 아니면(${label}) 상위 행만 보여 준다`, async () => {
    const item = entry("total_credits", "학점", "short", { shortfall: "세부 1건 부족" });
    if (details !== undefined) item.details = details;
    const rows = readRows(await shown({ profile: issueExample.profile, items: [item] }));

    assert.deepEqual(rows.map(row => [row.kind, row.label, row.status]), [["item", "학점", "부족"]]);
    assert.deepEqual(rows[0].note, ["세부 1건 부족"]);
  });
}

for (const [label, sourceUrl] of [
  ["주소 없음", null],
  ["빈 문자열", ""],
  ["HTTP 주소", "http://example.invalid/rules"],
  ["JavaScript 주소", "javascript:alert(1)"],
  ["계정 정보가 든 주소", "https://user:pass@example.invalid/rules"],
  ["공백이 든 주소", "https://example.invalid/rules "],
  ["상대 경로", "/rules"],
]) {
  test(`${label}이면 링크만 숨기고 근거 문구는 남긴다`, async () => {
    const detail = entry("major", "전공", "met", { basis: { ...fictionalBasis, source_url: sourceUrl } });
    const item = entry("total_credits", "학점", "met", { details: [detail] });
    const [, row] = readRows(await shown({ profile: issueExample.profile, items: [item] }));

    assert.equal(row.links.length, 0);
    assert.deepEqual(row.basis, ["가상 기준", "가상 기준 문서 1쪽", "확인일 2026-01-01"]);
  });
}

test("basis가 없어도 행을 그리고 적용 기준 확인 전이라고 적는다", async () => {
  const item = entry("total_credits", "학점", "met", { basis: null });
  const [row] = readRows(await shown({ profile: issueExample.profile, items: [item] }));

  assert.deepEqual(row.basis, ["적용 기준 확인 전"]);
  assert.equal(row.links.length, 0);
});

test("서버 값은 글자 그대로 넣고 HTML로 해석하지 않는다", async () => {
  const markup = "<img src=x onerror=alert(1)>";
  const item = entry("total_credits", markup, "short", {
    current: markup,
    required: markup,
    shortfall: markup,
    reason: markup,
    basis: { applied_rule: markup, source_title: markup, source_url: null, checked_on: markup },
  });
  const page = await shown({ profile: { id: "demo-d02", label: markup }, items: [item] });
  const [row] = readRows(page);

  assert.equal(text(byTag(page.transcript, "caption")[0]), markup);
  assert.equal(row.label, markup);
  assert.equal(row.amount, `${markup} / ${markup}`);
  assert.deepEqual(row.note, [markup, markup]);
  assert.deepEqual(row.basis, [markup, markup, `확인일 ${markup}`]);
  assert.equal(byTag(page.transcript, "img").length, 0);
});

test("서버가 오류 응답을 주면 표 대신 오류 문구를 보여 주고, 다시 시도하면 표가 나온다", async () => {
  const requests = [];
  let ok = false;
  const page = loadChat(async path => {
    requests.push(path);
    return { ok, json: async () => threeItems };
  });
  await pressCheck(page);

  assertErrorInsteadOfTable(page);
  assert.equal(page.card.disabled, false);

  ok = true;
  const [retry] = page.transcript.querySelectorAll(".retry");
  click(retry);
  await setImmediate();

  assert.deepEqual(requests, ["/api/v1/graduation-demo?student_id=demo-d02", "/api/v1/graduation-demo?student_id=demo-d02"]);
  assert.equal(page.transcript.querySelectorAll(".error").length, 0);
  assert.equal(readRows(page).length, 9);
});

test("서버에 연결하지 못하면 표 대신 오류 문구를 보여 준다", async () => {
  const page = loadChat(async () => {
    throw new TypeError("fictional network failure");
  });
  await pressCheck(page);

  assertErrorInsteadOfTable(page);
  assert.equal(page.card.disabled, false);
});

for (const [label, payload] of [
  ["items 없음", { profile: issueExample.profile }],
  ["빈 items", { profile: issueExample.profile, items: [] }],
  ["배열이 아닌 items", { profile: issueExample.profile, items: "가상 문자열" }],
  ["객체가 아닌 항목", { profile: issueExample.profile, items: [null] }],
  ["객체가 아닌 세부 행", { profile: issueExample.profile, items: [entry("a", "학점", "met", { details: [7] })] }],
  ["배열인 항목", { profile: issueExample.profile, items: [[]] }],
  ["배열인 세부 행", { profile: issueExample.profile, items: [entry("a", "학점", "met", { details: [[]] })] }],
  ["null 본문", null],
]) {
  test(`응답 형식이 어긋나면(${label}) 반쯤 그린 표 대신 오류 문구를 보여 준다`, async () => {
    assertErrorInsteadOfTable(await shown(payload));
  });
}

test("질문 요청의 잠금은 졸업 요건 진단의 별도 잠금과 분리한다", async () => {
  let answer;
  const page = loadChat((path, options = {}) => path === "/api/v1/chat" ? new Promise(resolve => { answer = resolve; }) : serving(threeItems)(path, options));
  await selectStudent(page);
  page.input.value = "가상 질문";
  page.composer.listeners.get("submit")({ preventDefault() {} });
  assert.notEqual(page.card.disabled, true);
  assert.notEqual(page.biskit.disabled, true);
  await setImmediate();
  answer({ ok: true, json: async () => ({ session_id: "fictional-session", answered: false }) });
  await setImmediate();
  assert.notEqual(page.card.disabled, true);
  assert.notEqual(page.biskit.disabled, true);
});

for (const [label, pick, waiting] of [["졸업 요건 진단 카드", page => page.card, "졸업 요건 진단 결과를 불러오는 중…"], ["비교과 추천 카드", page => page.biskit, "비교과 추천을 불러오는 중…"]]) {
  test(`${label}로 부른 결과를 기다리는 동안 두 카드가 잠기고, 다시 눌러도 요청은 한 번이며 질문도 보내지 않는다`, async () => {
    const requests = [];
    let respond;
    const page = loadChat(path => {
      requests.push(path);
      return new Promise(resolve => { respond = resolve; });
    });

    await selectStudent(page);
    click(pick(page));
    assert.equal(page.card.disabled, true);
    assert.equal(page.biskit.disabled, true);
    assert.equal(page.reset.disabled, true);
    assert.equal(page.status.textContent, waiting);
    // 가짜 카드는 잠겨도 눌린다. 잠금 표시와 별개로 동작도 막혀 있어야 한다.
    click(page.card);
    click(page.biskit);
    page.input.value = "가상 질문";
    page.composer.listeners.get("submit")({ preventDefault() {} });
    click(page.reset);
    await setImmediate();
    assert.deepEqual(requests, ["/api/v1/graduation-demo?student_id=demo-d02"]);

    respond({ ok: true, json: async () => threeItems });
    await setImmediate();
    assert.equal(readRows(page).length, 9);
    assert.equal(page.card.disabled, false);
    assert.equal(page.biskit.disabled, false);
    assert.equal(page.reset.disabled, false);
    assert.equal(page.status.textContent, "");
  });
}

test("다시 누르면 이전 결과 표를 새 표로 바꾼다", async () => {
  const requests = [];
  const page = loadChat(serving(threeItems, requests));
  await pressCheck(page);
  await pressCheck(page);

  assert.equal(requests.length, 2);
  assert.equal(page.transcript.children.length, 1);
  assert.equal(readRows(page).length, 9);
});

// ── 교내 비교과 시스템(BISKIT) 추천 카드 (#43) ──────────────────────────────────────────
// 프로그램 이름·주소·점수는 모두 가상 값이다. 화면은 주소가 학교 것인지 따지지 않고(서버 몫)
// 안전한 HTTPS인지만 다시 본다.

function program(title, fields = {}) {
  return {
    title,
    audience: "가상 재학생",
    eligibility: "eligible",
    apply_until: "2026-11-26",
    deadline_status: "open",
    event_on: null,
    mileage_status: "undisclosed",
    mileage_points: null,
    notice_url: "https://notice.example.invalid/view?articleNo=1",
    application_url: null,
    login_required: true,
    ...fields,
  };
}

function recommending(programs, fields = {}) {
  return {
    shortfall_points: 20,
    listed_on: "2026-11-13",
    evaluated_at: "2026-11-13T09:00:00+09:00",
    portal_url: "https://portal.example.invalid/",
    programs,
    ...fields,
  };
}

const d02Items = [
  entry("extracurricular", "비교과", "short", {
    shortfall: "세부 2건 부족",
    details: [
      entry("mileage", "마일리지", "short", { current: "480점", required: "500점", shortfall: "20점 부족" }),
      entry("career_counseling", "취업진로상담", "short", { current: "3회", required: "4회", shortfall: "1회 부족" }),
    ],
  }),
];

function d02(recommendations) {
  const payload = { profile: { ...issueExample.profile, label: "가상 학생 D02" }, items: d02Items };
  if (recommendations !== undefined) payload.biskit_recommendations = recommendations;
  return payload;
}

const d02Programs = [
  program("가상 진로 설명회", { apply_until: "2026-11-20", event_on: "2026-11-23" }),
  program("2027년 가상 해외 설명회", { audience: "가상 재학생·졸업생", apply_until: "2026-11-22", event_on: "2026-11-23" }),
  program("가상 학습법 특강", { audience: "가상 학부 재학생", mileage_status: "announced" }),
];

function readBiskit(page) {
  const sections = page.transcript.querySelectorAll(".biskit");
  assert.equal(sections.length, 1, "expected exactly one recommendation section");
  const [section] = sections;
  return {
    section,
    heading: text(byTag(section, "h3")[0]),
    listed: text(section.querySelectorAll(".source")[0]),
    portal: section.children.filter(child => child.tagName === "a"),
    cards: section.querySelectorAll(".program").map(card => ({
      title: text(byTag(card, "h4")[0]),
      when: text(card.querySelectorAll(".when")[0]),
      checks: card.querySelectorAll(".badge").map(text),
      mileage: card.querySelectorAll(".mileage").map(text),
      hints: card.querySelectorAll(".hint").map(text),
      links: byTag(card, "a"),
    })),
  };
}

function assertTableWithoutBiskit(page) {
  assert.equal(page.transcript.querySelectorAll(".biskit").length, 0);
  assert.equal(page.transcript.querySelectorAll(".error").length, 0);
  const rows = readRows(page);
  assert.deepEqual(rows.map(row => [row.label, row.amount, row.note]), [
    ["비교과", "—", ["세부 2건 부족"]],
    ["마일리지", "480점 / 500점", ["20점 부족"]],
    ["취업진로상담", "3회 / 4회", ["1회 부족"]],
  ]);
}

// 화면의 제목(카드 이름). 카드로 연 화면에는 「내 요청: …」 말풍선이 없고, 뒤로 버튼과 제목이 있다.
function screenTitle(page) {
  const titles = page.transcript.querySelectorAll(".panel-title");
  assert.equal(titles.length, 1);
  assert.equal(page.transcript.querySelectorAll(".question").length, 0);
  return text(titles[0]);
}

test("비교과 추천 카드도 졸업 요건 진단 카드와 같은 요청 한 번으로 같은 졸업 표와 추천 카드를 보여 주고, 화면 제목만 다르다", async () => {
  // 학생 기록 묶음(student-record.js)을 받지 못한 화면이다. 기록이 있을 때의 두 화면은 student_record.test.mjs가 본다.
  const shownBy = async pick => {
    const requests = [];
    const page = loadChat(serving(d02(recommending(d02Programs)), requests));
    await pressCheck(page, pick(page));
    assert.deepEqual(requests, [["/api/v1/graduation-demo?student_id=demo-d02", "GET"]]);
    const biskit = readBiskit(page);
    return {
      rows: readRows(page).map(row => [row.kind, row.label, row.status, row.amount, row.note]),
      heading: biskit.heading,
      programs: biskit.cards.map(card => [card.title, card.when]),
      turns: page.transcript.querySelectorAll(".turn").length,
      title: screenTitle(page),
    };
  };
  const { title: biskitTitle, ...viaBiskit } = await shownBy(page => page.biskit);
  const { title: cardTitle, ...viaCard } = await shownBy(page => page.card);
  assert.deepEqual([biskitTitle, cardTitle], ["비교과 추천", "졸업 요건 진단"]);
  assert.deepEqual(viaBiskit, viaCard);
  assert.equal(viaBiskit.rows.length, 3);
  assert.equal(viaBiskit.heading, "내 BISKIT 480/500점 · 20점 부족");
  assert.equal(viaBiskit.programs.length, 3);
  assert.equal(viaBiskit.turns, 1);
});

test("두 카드를 번갈아 눌러도 결과는 하나만 남고 요청은 누른 만큼만 나간다", async () => {
  const requests = [];
  const page = loadChat(serving(d02(recommending(d02Programs)), requests));
  await pressCheck(page);
  await pressCheck(page, page.biskit);

  assert.equal(requests.length, 2);
  assert.equal(page.transcript.children.length, 1);
  assert.equal(readBiskit(page).cards.length, 3);
  assert.equal(readRows(page).length, 3);
});

test("졸업 요건 진단 카드를 한 번 누르면 요청 한 번으로 D02의 졸업 표와 추천 카드가 함께 나온다", async () => {
  const requests = [];
  const page = loadChat(serving(d02(recommending(d02Programs)), requests));
  await pressCheck(page);

  assert.deepEqual(requests, [["/api/v1/graduation-demo?student_id=demo-d02", "GET"]]);
  const rows = readRows(page);
  assert.equal(rows[1].amount, "480점 / 500점");
  assert.deepEqual(rows[1].note, ["20점 부족"]);
  assert.equal(rows[2].amount, "3회 / 4회");
  assert.deepEqual(rows[2].note, ["1회 부족"]);

  const biskit = readBiskit(page);
  assert.equal(biskit.heading, "내 BISKIT 480/500점 · 20점 부족");
  assert.equal(biskit.listed, "목록 확인 2026년 11월 13일 · 접수 상태와 정원은 공식 페이지에서 확인");
  assert.deepEqual(biskit.cards.map(card => [card.title, card.when, card.mileage]), [
    ["가상 진로 설명회", "가상 재학생 · 신청 11월 20일까지 · 행사 2026년 11월 23일", []],
    [
      "2027년 가상 해외 설명회",
      "가상 재학생·졸업생 · 신청 11월 22일까지 · 행사 2026년 11월 23일",
      [],
    ],
    ["가상 학습법 특강", "가상 학부 재학생 · 신청 11월 26일까지", []],
  ]);
  for (const card of biskit.cards) {
    assert.deepEqual(card.checks, [], card.title);
    assert.deepEqual(card.hints, ["BISKIT 로그인 후 프로그램명으로 검색"], card.title);
    assert.equal(card.links.length, 1, card.title);
  }

  const [notice] = biskit.cards[2].links;
  assert.equal(notice.attributes.get("href"), "https://notice.example.invalid/view?articleNo=1");
  assert.equal(notice.target, "_blank");
  assert.equal(notice.rel, "noopener noreferrer");
  assert.equal(text(notice), "공식 공지 보기 (가상 학습법 특강, 새 탭에서 열림)");
  assert.equal(biskit.portal.length, 1);
  assert.equal(biskit.portal[0].attributes.get("href"), "https://portal.example.invalid/");

  // 추천 영역은 표 아래, 같은 답변 안에 놓인다.
  const [reply] = page.transcript.querySelectorAll(".reply");
  assert.equal(reply.children.at(-1), biskit.section);
  assert.equal(reply.children[0].className, "table-scroll");
});

test("프로그램 점수는 공개된 양의 정수만 표시하고 나머지는 줄을 만들지 않는다", async () => {
  const page = await shown(d02(recommending([
    program("가상 공개", { mileage_status: "published", mileage_points: 40 }),
    program("가상 지급 공지", { mileage_status: "announced", mileage_points: 40 }),
    program("가상 미공개", { mileage_status: "undisclosed", mileage_points: 40 }),
    program("가상 모르는 값", { mileage_status: "constructor", mileage_points: 40 }),
    program("가상 값 없음", { mileage_status: null }),
    program("가상 점수 누락", { mileage_status: "published", mileage_points: null }),
    program("가상 점수 글자", { mileage_status: "published", mileage_points: "40" }),
    program("가상 점수 0", { mileage_status: "published", mileage_points: 0 }),
    program("가상 음수", { mileage_status: "published", mileage_points: -1 }),
    program("가상 소수", { mileage_status: "published", mileage_points: 1.5 }),
  ])));
  const biskit = readBiskit(page);

  assert.deepEqual(biskit.cards.map(card => card.mileage), [
    ["마일리지 40점"],
    [], [], [], [], [], [], [], [], [],
  ]);
  assert.equal(biskit.section.querySelectorAll(".mileage").length, 1);
  assert.equal(biskit.heading, "내 BISKIT 480/500점 · 20점 부족");
  assert.doesNotMatch(text(biskit.section), /충족|채울|합계|80점/);
});

test("추천 제목은 졸업 응답의 현재 점수와 기준 점수가 부족 점수와 맞을 때만 표시한다", async () => {
  for (const [current, required] of [["0점", "20점"], ["480점", "500점"]]) {
    const payload = d02(recommending([]));
    payload.items = [entry("extracurricular", "가상 비교과", "short", {
      details: [entry("mileage", "가상 마일리지", "short", { current, required })],
    })];
    const biskit = readBiskit(await shown(payload));
    assert.equal(biskit.heading, `내 BISKIT ${current.slice(0, -1)}/${required} · 20점 부족`);
  }
});

test("점수 누락이나 형식 오류, 부족 점수 불일치가 있으면 기존 추천 제목을 표시한다", async () => {
  const mileage = fields => [entry("extracurricular", "가상 비교과", "short", {
    details: [entry("mileage", "가상 마일리지", "short", fields)],
  })];
  const cases = [
    [entry("credits", "가상 학점", "short", { current: "120학점", required: "130학점" })],
    [entry("mileage", "가상 최상위 마일리지", "short", { current: "480점", required: "500점" })],
    [entry("extracurricular", "가상 비교과", "short", { details: [] })],
    mileage({ current: "480점" }),
    mileage({ required: "500점" }),
    mileage({ current: 480, required: "500점" }),
    mileage({ current: "480", required: "500점" }),
    mileage({ current: "480.0점", required: "500점" }),
    mileage({ current: "-20점", required: "0점" }),
    mileage({ current: "480점 ", required: "500점" }),
    mileage({ current: "480점", required: "500점\n" }),
    mileage({ current: "479점", required: "500점" }),
    mileage({ current: "520점", required: "500점" }),
    mileage({ current: "9007199254740992점", required: "9007199254741012점" }),
  ];
  for (const items of cases) {
    const payload = { ...d02(recommending([])), items };
    assert.equal(readBiskit(await shown(payload)).heading, "BISKIT 추천 · 20점 부족", JSON.stringify(items));
  }
});

test("대상이나 마감이 확인됨이 아니면 카드에 확인 필요를 붙인다", async () => {
  const page = await shown(d02(recommending([
    program("가상 확인됨"),
    program("가상 대상 미확인", { eligibility: "needs_check" }),
    program("가상 마감 당일", { deadline_status: "needs_check" }),
    program("가상 둘 다", { eligibility: "needs_check", deadline_status: "needs_check" }),
    program("가상 모르는 값", { eligibility: "ELIGIBLE", deadline_status: null }),
    program("가상 마감일 없음", { apply_until: null }),
  ])));
  const { cards } = readBiskit(page);

  assert.deepEqual(cards.map(card => card.checks), [
    [],
    ["대상 확인 필요"],
    ["마감 시각 확인 필요"],
    ["대상 확인 필요", "마감 시각 확인 필요"],
    ["대상 확인 필요", "마감 시각 확인 필요"],
    [],
  ]);
  assert.equal(cards[5].when, "가상 재학생 · 신청 마감 확인 필요");
});

for (const [label, url] of [
  ["주소 없음", null],
  ["빈 문자열", ""],
  ["HTTP 주소", "http://notice.example.invalid/view"],
  ["JavaScript 주소", "javascript:alert(1)"],
  ["계정 정보가 든 주소", "https://user:pass@notice.example.invalid/view"],
  ["공백이 든 주소", "https://notice.example.invalid/view "],
  ["상대 경로", "/view"],
]) {
  test(`추천 카드의 주소가 ${label}이면 링크만 숨기고 나머지 내용은 남긴다`, async () => {
    const page = await shown(d02(recommending(
      [
        program("가상 로그인 필요", { notice_url: url, application_url: url, event_on: "2026-11-23" }),
        program("가상 로그인 불필요", { notice_url: url, application_url: url, login_required: false }),
      ],
      { portal_url: url },
    )));
    const biskit = readBiskit(page);
    const [login, open] = biskit.cards;

    assert.equal(byTag(biskit.section, "a").length, 0);
    assert.deepEqual(login.hints, ["공식 공지 확인 필요", "BISKIT 로그인 후 프로그램명으로 검색"]);
    assert.deepEqual(open.hints, ["공식 공지 확인 필요"]);
    assert.equal(login.title, "가상 로그인 필요");
    assert.equal(login.when, "가상 재학생 · 신청 11월 26일까지 · 행사 2026년 11월 23일");
    assert.deepEqual(login.mileage, []);
    assert.equal(readRows(page).length, 3);
  });
}

test("확인된 신청 주소가 오면 주소 그대로 신청 링크를 붙이고, 로그인이 필요하면 눈에 보이게 적는다", async () => {
  const loginPath = "https://apply.example.invalid/login?next=%2Fprograms%2F1";
  const page = await shown(d02(recommending([
    program("가상 로그인 경로", { application_url: loginPath, login_required: true }),
    program("가상 바로 신청", { application_url: "https://apply.example.invalid/programs/2", login_required: false }),
  ])));
  const [login, open] = readBiskit(page).cards;

  assert.deepEqual(login.links.map(link => link.attributes.get("href")), [
    "https://notice.example.invalid/view?articleNo=1",
    loginPath,
  ]);
  assert.equal(text(login.links[1]), "신청 페이지 열기 (가상 로그인 경로, 새 탭에서 열림)");
  assert.deepEqual(login.hints, ["BISKIT 로그인 필요"]);

  assert.equal(open.links.length, 2);
  assert.deepEqual(open.hints, []);
});

for (const [language, expected] of Object.entries({
  ko: {
    heading: "내 BISKIT 480/500점 · 20점 부족",
    fallback: "BISKIT 추천 · 20점 부족",
    listed: "목록 확인 2026년 11월 13일",
    official: "접수 상태와 정원은 공식 페이지에서 확인",
    dates: ["2026년 11월 13일", "11월 26일", "2026년 11월 23일"],
    when: "가상 재학생 · 신청 11월 26일까지 · 행사 2026년 11월 23일",
    invalid: "신청 2026-02-30까지 · 행사 가상 미정",
    missing: "신청 마감 확인 필요",
    checks: ["대상 확인 필요", "마감 시각 확인 필요"],
    mileage: "마일리지 30점",
    notice: "공식 공지 보기",
    application: "신청 페이지 열기",
    login: "BISKIT 로그인 필요",
    hints: ["공식 공지 확인 필요", "BISKIT 로그인 후 프로그램명으로 검색"],
    portal: "BISKIT 열기 (교내 비교과 시스템, 새 탭에서 열림)",
    newTab: title => ` (${title}, 새 탭에서 열림)`,
    empty: "지금 신청할 수 있는 프로그램을 확인하지 못했어요",
    lang: "",
  },
  "en-US": {
    heading: "My BISKIT 480/500 pts · 20 pts short",
    fallback: "BISKIT picks · 20 pts short",
    listed: "List checked November 13 2026",
    official: "Check the official page for status and capacity",
    dates: ["November 13 2026", "November 26", "November 23 2026"],
    when: "가상 재학생 · Apply by November 26 · Event November 23 2026",
    invalid: "Apply by 2026-02-30 · Event 가상 미정",
    missing: "Check the deadline",
    checks: ["Check eligibility", "Check closing time"],
    mileage: "Mileage 30 pts",
    notice: "View official notice",
    application: "Open application page",
    login: "BISKIT login required",
    hints: ["Check the official notice", "Log in to BISKIT and search by program name"],
    portal: "Open BISKIT (campus extracurricular system, opens in a new tab)",
    newTab: title => ` (${title}, opens in a new tab)`,
    empty: "We couldn't find programs open for application right now",
    lang: "&lang=en",
  },
  "zh-CN": {
    heading: "我的 BISKIT 480/500分 · 差20分",
    fallback: "BISKIT 推荐 · 差20分",
    listed: "列表确认于2026年11月13日",
    official: "报名状态和名额请在官方页面确认",
    dates: ["2026年11月13日", "11月26日", "2026年11月23日"],
    when: "가상 재학생 · 11月26日前报名 · 活动 2026年11月23日",
    invalid: "2026-02-30前报名 · 活动 가상 미정",
    missing: "需确认报名截止",
    checks: ["需确认对象", "需确认截止时间"],
    mileage: "里程 30分",
    notice: "查看官方公告",
    application: "打开报名页面",
    login: "需登录 BISKIT",
    hints: ["需确认官方公告", "登录 BISKIT 后按项目名称搜索"],
    portal: "打开 BISKIT（校内课外活动系统，在新标签页打开）",
    newTab: title => `（${title}，在新标签页打开）`,
    empty: "暂未找到可报名的项目",
    lang: "&lang=zh",
  },
})) {
  test(`BISKIT 추천 카드의 ${language} 문구와 서버 원문을 함께 표시한다`, async () => {
    const title = "<strong>가상 프로그램</strong>";
    const application = "https://apply.example.invalid/login?next=%2Fprograms%2F1";
    const requests = [];
    const page = loadChat(serving(d02(recommending([
      program(title, {
        application_url: application,
        event_on: "2026-11-23",
        eligibility: "unknown",
        deadline_status: "unknown",
        mileage_status: "published",
        mileage_points: 30,
      }),
      program("가상 날짜 오류", {
        audience: null,
        apply_until: "2026-02-30",
        event_on: "가상 미정",
        mileage_status: "published",
        mileage_points: "30",
        notice_url: null,
        application_url: "javascript:alert(1)",
      }),
      program("가상 날짜 누락", {
        audience: null,
        apply_until: null,
        mileage_points: 30,
        notice_url: "http://notice.example.invalid/",
      }),
    ])), requests), language);
    await pressCheck(page);

    const biskit = readBiskit(page);
    const [first, invalid, missing] = biskit.cards;
    // 영어·중국어 화면은 결과를 그 언어로 받는다(#116). 한국어 주소는 전과 같다.
    assert.deepEqual(requests, [[`/api/v1/graduation-demo?student_id=demo-d02${expected.lang}`, "GET"]]);
    assert.equal(biskit.heading, expected.heading);
    assert.equal(biskit.listed, `${expected.listed} · ${expected.official}`);
    assert.equal(text(biskit.portal[0]), expected.portal);
    assert.deepEqual(biskit.cards.map(card => card.title), [title, "가상 날짜 오류", "가상 날짜 누락"]);
    assert.deepEqual(biskit.cards.map(card => card.when), [expected.when, expected.invalid, expected.missing]);
    assert.deepEqual(byTag(biskit.section, "strong"), []);
    assert.deepEqual(byTag(biskit.section, "time").map(node => [node.dateTime, text(node)]), [
      ["2026-11-13", expected.dates[0]],
      ["2026-11-26", expected.dates[1]],
      ["2026-11-23", expected.dates[2]],
    ]);
    assert.deepEqual(first.checks, expected.checks);
    assert.deepEqual(biskit.cards.map(card => card.mileage), [[expected.mileage], [], []]);
    assert.deepEqual(first.links.map(text), [expected.notice, expected.application].map(label => label + expected.newTab(title)));
    assert.equal(first.links[1].attributes.get("href"), application);
    assert.deepEqual(first.hints, [expected.login]);
    for (const card of [invalid, missing]) {
      assert.deepEqual(card.hints, expected.hints);
      assert.deepEqual(card.links, []);
    }
  });

  test(`BISKIT 추천이 비거나 잘못돼도 ${language} 화면에서 졸업 표가 남는다`, async () => {
    const empty = d02(recommending([], { listed_on: null, portal_url: "javascript:alert(1)" }));
    empty.items = [{ ...d02Items[0], details: [] }];
    const page = loadChat(serving(empty), language);
    await pressCheck(page);
    const biskit = readBiskit(page);
    assert.equal(biskit.heading, expected.fallback);
    assert.equal(biskit.listed, expected.official);
    assert.deepEqual(biskit.cards, []);
    assert.deepEqual(biskit.portal, []);
    assert.deepEqual(biskit.section.querySelectorAll(".none").map(text), [expected.empty]);
    assert.equal(readRows(page).length, 1);

    const malformed = loadChat(serving(d02(recommending([null]))), language);
    await pressCheck(malformed);
    assertTableWithoutBiskit(malformed);
  });
}

test("추천 목록이 비면 안내 문구와 BISKIT 링크를 보여 준다", async () => {
  const page = await shown(d02(recommending([])));
  const biskit = readBiskit(page);

  assert.equal(biskit.heading, "내 BISKIT 480/500점 · 20점 부족");
  assert.deepEqual(biskit.cards, []);
  assert.deepEqual(biskit.section.querySelectorAll(".none").map(text), ["지금 신청할 수 있는 프로그램을 확인하지 못했어요"]);
  assert.equal(biskit.portal.length, 1);
  assert.equal(biskit.portal[0].attributes.get("href"), "https://portal.example.invalid/");
  assert.equal(text(biskit.portal[0]), "BISKIT 열기 (교내 비교과 시스템, 새 탭에서 열림)");
  assert.equal(readRows(page).length, 3);
});

for (const [label, recommendations] of [
  ["항목 없음", undefined],
  ["null", null],
  ["문자열", "가상 문자열"],
  ["배열", []],
  ["부족 점수 없음", recommending(d02Programs, { shortfall_points: undefined })],
  ["부족 점수 0", recommending(d02Programs, { shortfall_points: 0 })],
  ["부족 점수 글자", recommending(d02Programs, { shortfall_points: "20점 부족" })],
  ["부족 점수 소수", recommending(d02Programs, { shortfall_points: 19.5 })],
  ["배열이 아닌 programs", recommending("가상 문자열")],
  ["programs 없음", recommending(undefined)],
  ["객체가 아닌 프로그램", recommending([d02Programs[0], null])],
  ["배열인 프로그램", recommending([[]])],
  ["제목 없는 프로그램", recommending([program(null)])],
  ["제목이 숫자인 프로그램", recommending([program(123)])],
  [
    "로그인 여부가 글자인 프로그램",
    recommending([program("가상 글자 값", { application_url: "https://apply.example.invalid/login", login_required: "true" })]),
  ],
  ["로그인 여부가 숫자인 프로그램", recommending([d02Programs[0], program("가상 숫자 값", { login_required: 1 })])],
  ["로그인 여부가 null인 프로그램", recommending([program("가상 null 값", { login_required: null })])],
  ["로그인 여부가 없는 프로그램", recommending([program("가상 값 누락", { login_required: undefined })])],
  ["제목이 빈 글자인 프로그램", recommending([d02Programs[0], program("  ")])],
]) {
  test(`biskit_recommendations가 ${label}이면 추천 영역만 빼고 표는 그대로 그린다`, async () => {
    assertTableWithoutBiskit(await shown(d02(recommendations)));
  });
}

test("추천 카드도 서버 값을 글자 그대로 넣고 HTML로 해석하지 않는다", async () => {
  const markup = "<img src=x onerror=alert(1)>";
  const page = await shown(d02(recommending(
    [program(markup, { audience: markup, apply_until: markup, event_on: markup })],
    { listed_on: markup },
  )));
  const biskit = readBiskit(page);

  assert.equal(biskit.listed, `목록 확인 ${markup} · 접수 상태와 정원은 공식 페이지에서 확인`);
  assert.equal(biskit.cards[0].title, markup);
  assert.equal(biskit.cards[0].when, `${markup} · 신청 ${markup}까지 · 행사 ${markup}`);
  assert.equal(text(biskit.cards[0].links[0]), `공식 공지 보기 (${markup}, 새 탭에서 열림)`);
  assert.equal(byTag(page.transcript, "img").length, 0);
});

test("다시 누르면 추천 영역도 하나만 남고, 새 대화를 누르면 카드까지 지워진다", async () => {
  const page = await shown(d02(recommending(d02Programs)));
  await pressCheck(page);
  assert.equal(readBiskit(page).cards.length, 3);
  assert.equal(page.transcript.children.length, 1);

  click(page.reset);

  assert.equal(page.transcript.querySelectorAll(".biskit").length, 0);
  assert.equal(page.transcript.querySelectorAll(".program").length, 0);
  assert.equal(byTag(page.transcript, "table").length, 0);
  assert.deepEqual(page.transcript.children, [page.empty]);
});

test("새 대화를 누르면 결과 표도 지워진다", async () => {
  const page = await shown(threeItems);
  assert.equal(byTag(page.transcript, "table").length, 1);

  click(page.reset);

  assert.equal(byTag(page.transcript, "table").length, 0);
  assert.equal(page.transcript.children.length, 1);
  assert.equal(page.transcript.children[0], page.empty);

  await pressCheck(page);
  assert.equal(readRows(page).length, 9);
});

// ── 과목별 진단 (2026-12-22) ──────────────────────────────────────────────────────────────
// 과목별 이수 내역이 있는 가상 학생(D05~D07)의 응답에만 courses가 온다. 과목·학기·학점·성적은 모두 가상 값이다.
// 화면은 계산하지 않고 받은 값을 받은 순서대로 그린다. 색과 배치, 접어 둔 내역을 펴는 동작은 브라우저에서 따로 확인한다.

const d05Student = { id: "demo-d05", label: "가상 학생 D05", scenario: "2학년 · 계획대로", is_fictional: true };
const d05Profile = { ...issueExample.profile, id: "demo-d05", label: "가상 학생 D05" };
const markup = "<img src=x onerror=alert(1)>";
// 링크로 만들지 않는 주소들. 졸업 표의 근거 링크 검사와 같은 목록이다.
const unsafeUrls = [
  ["주소 없음", null],
  ["빈 문자열", ""],
  ["HTTP 주소", "http://example.invalid/rules"],
  ["JavaScript 주소", "javascript:alert(1)"],
  ["계정 정보가 든 주소", "https://user:pass@example.invalid/rules"],
  ["공백이 든 주소", "https://example.invalid/rules "],
  ["상대 경로", "/rules"],
];

// 교육과정표의 과목 한 줄.
function course(code, name, status, fields = {}) {
  return { code, name, credits: 3, planned: "1학년 1학기", status, taken: null, grade: null, prerequisite: null, prerequisite_met: null, ...fields };
}

// 학기별 내역의 수강 기록 한 줄.
function attempt(code, name, grade, fields = {}) {
  return { code, name, credits: 3, grade, replaced: false, ...fields };
}

const courseExample = {
  summary: { standing: "2학년 2학기까지 이수", next_term: "3학년 1학기", earned_credits: 67, required_credits: 130, gpa: "3.42", behind: 1, retake: 2 },
  sections: [
    {
      id: "major_required",
      label: "가상 전공필수",
      done: 1,
      total: 5,
      basis: fictionalBasis,
      courses: [
        course("FX101", "가상 프로그래밍 입문", "done", { taken: "2098학년도 1학기", grade: "B+" }),
        course("FX102", "가상 자료구조", "retake", {
          planned: "1학년 2학기", taken: "2098학년도 2학기", grade: "F", prerequisite: "가상 프로그래밍 입문", prerequisite_met: true,
        }),
        course("FX201", "가상 알고리즘", "behind", { planned: "2학년 1학기", prerequisite: "가상 자료구조", prerequisite_met: false }),
        course("FX301", "가상 운영체제", "upcoming", { planned: "3학년 1학기" }),
        course("FX401", "가상 종합설계", "open", { credits: 2, planned: "4학년 1학기" }),
      ],
    },
    {
      id: "basic_required",
      label: "가상 기초필수",
      done: 1,
      total: 1,
      basis: unconfirmedBasis,
      courses: [course("FB101", "가상 기초수학", "done", { taken: "2098학년도 1학기", grade: "A0" })],
    },
  ],
  paths: [
    {
      id: "advanced",
      label: "가상 심화 과정",
      status: "short",
      credits_earned: 30,
      credits_required: 75,
      choice_done: 1,
      choice_required: 3,
      basis: fictionalBasis,
      courses: [
        course("FC301", "가상 선택 하나", "done", { planned: "3학년 1학기", taken: "2099학년도 1학기", grade: "A+" }),
        course("FC302", "가상 선택 둘", "open", { planned: "3학년 2학기" }),
      ],
    },
    {
      id: "double", label: "가상 복수전공 과정", status: "met", credits_earned: 45, credits_required: 39,
      choice_done: null, choice_required: null, courses: [], basis: unconfirmedBasis,
    },
    {
      id: "minor", label: "가상 부전공 과정", status: "short", credits_earned: 7, credits_required: 21,
      choice_done: null, choice_required: null, courses: [], basis: unconfirmedBasis,
    },
  ],
  terms: [
    {
      label: "2098학년도 1학기",
      credits_earned: 9,
      courses: [
        attempt("FX101", "가상 프로그래밍 입문", "B+"),
        attempt("FB101", "가상 기초수학", "A0"),
        attempt(null, "가상 교양 글쓰기", "P"),
      ],
    },
    { label: "2098학년도 2학기", credits_earned: 0, courses: [attempt("FX102", "가상 자료구조", "F", { replaced: true })] },
  ],
};

// 한 부분만 채운 진단. 나머지 목록은 비어 있다.
function diagnosis(fields = {}) {
  return { summary: courseExample.summary, sections: [], paths: [], terms: [], ...fields };
}

function sectionOf(courses, fields = {}) {
  return diagnosis({ sections: [{ id: "fictional", label: "가상 묶음", done: 0, total: 1, courses, basis: unconfirmedBasis, ...fields }] });
}

function pathOf(fields = {}) {
  return diagnosis({
    paths: [{
      id: "fictional", label: "가상 요건", status: "short", credits_earned: 30, credits_required: 75,
      choice_done: null, choice_required: null, courses: [], basis: unconfirmedBasis, ...fields,
    }],
  });
}

function termOf(courses, fields = {}) {
  return diagnosis({ terms: [{ label: "가상 학기", credits_earned: 3, courses, ...fields }] });
}

function diagnosed(courses, fields = {}) {
  const payload = { profile: d05Profile, items: threeItems.items, ...fields };
  if (courses !== undefined) payload.courses = courses;
  return payload;
}

async function shownCourses(courses, fields) {
  const page = loadChat(serving(diagnosed(courses, fields)), "ko", { student: d05Student });
  await pressCheck(page);
  return page;
}

const tagged = node => `${node.tagName}.${node.className}`;
const courseOrder = ["section.course-summary", "section.course-required", "section.course-paths", "div.table-scroll", "details.course-terms", "p.notice"];

// 답변 말풍선 바로 안에 놓인 조각을 놓인 순서대로 읽는다.
function replyParts(page) {
  const replies = page.transcript.querySelectorAll(".reply");
  assert.equal(replies.length, 1, "expected exactly one reply");
  return replies[0].children.map(tagged);
}

function assertNoError(page) {
  assert.equal(page.transcript.querySelectorAll(".error").length, 0);
}

// 과목 한 줄. parts는 줄 안의 조각을 놓인 순서대로 적은 class 이름이다.
function readCourse(item) {
  assert.equal(item.tagName, "li");
  const [name] = item.querySelectorAll(".course-name");
  return {
    status: item.dataset.status,
    badge: item.querySelectorAll(".badge").map(badge => [badge.className, text(badge)]),
    name: name.textContent,
    code: item.querySelectorAll(".course-code").map(text),
    meta: item.querySelectorAll(".course-meta").map(text),
    taken: item.querySelectorAll(".course-taken").map(text),
    pre: item.querySelectorAll(".course-pre").map(node => [node.className, text(node)]),
    parts: item.children.map(child => child.className),
  };
}

// 요약의 칸 넷. [class 이름, 이름, 값] 순서다.
function readTiles(page) {
  const lists = page.transcript.querySelectorAll(".course-tiles");
  assert.equal(lists.length, 1);
  assert.equal(lists[0].tagName, "dl");
  return lists[0].children.map(tile => {
    assert.deepEqual(tile.children.map(child => child.tagName), ["dt", "dd"]);
    return [tile.className, ...tile.children.map(text)];
  });
}

// 필수 과목의 묶음들.
function readGroups(page) {
  return page.transcript.querySelectorAll(".course-group").map(group => {
    const [heading] = byTag(group, "h4");
    const lists = group.querySelectorAll(".course-list");
    assert.equal(lists.length, 1);
    assert.equal(lists[0].tagName, "ul");
    return {
      label: heading.textContent,
      count: heading.querySelectorAll(".count").map(text),
      courses: lists[0].children.map(readCourse),
      links: byTag(group, "a"),
      parts: group.children.map(tagged),
    };
  });
}

// 전공 이수요건의 카드들. progress는 진행 막대 안쪽 조각이 받은 CSS 변수다.
function readPaths(page) {
  return page.transcript.querySelectorAll(".course-path").map(card => {
    const [heading] = byTag(card, "h4");
    const bars = card.querySelectorAll(".path-bar");
    for (const bar of bars) {
      assert.equal(bar.attributes.get("aria-hidden"), "true");
      assert.equal(bar.children.length, 1);
    }
    return {
      tag: card.tagName,
      status: card.dataset.status,
      label: heading.textContent,
      badge: heading.querySelectorAll(".badge").map(badge => [badge.className, text(badge)]),
      amount: card.querySelectorAll(".path-amount").map(text),
      progress: bars.map(bar => [...bar.children[0].style.values]),
      choice: card.querySelectorAll(".path-choice").map(text),
      lists: card.querySelectorAll(".course-list").length,
      courses: card.querySelectorAll(".course").map(readCourse),
      links: byTag(card, "a"),
      parts: card.children.map(tagged),
    };
  });
}

// 학기별 이수 내역. 제목(h4)과 목록(ul)이 학기마다 한 쌍이다.
function readTerms(page) {
  const boxes = page.transcript.querySelectorAll(".course-terms");
  assert.equal(boxes.length, 1);
  const [summary, ...rest] = boxes[0].children;
  assert.equal(summary.tagName, "summary");
  assert.equal(rest.length % 2, 0);
  const terms = [];
  for (let index = 0; index < rest.length; index += 2) {
    const [heading, list] = rest.slice(index, index + 2);
    assert.equal(heading.tagName, "h4");
    assert.equal(tagged(list), "ul.course-list");
    terms.push({
      label: heading.textContent,
      count: heading.querySelectorAll(".count").map(text),
      courses: list.children.map(readCourse),
    });
  }
  return terms;
}

test("과목별 진단이 오면 요약 → 필수 과목 → 전공 이수요건 → 합계 표 → 학기별 내역 → 안내 순서로 놓는다", async () => {
  const requests = [];
  const page = loadChat(serving(diagnosed(courseExample), requests), "ko", { student: d05Student });
  await pressCheck(page);

  assert.deepEqual(requests, [["/api/v1/graduation-demo?student_id=demo-d05", "GET"]]);
  assertNoError(page);
  assert.deepEqual(replyParts(page), courseOrder);
  // 합계 표와 안내 문구는 과목별 진단이 없을 때와 같다.
  assert.equal(readRows(page).length, 9);
  assert.equal(text(page.transcript.querySelectorAll(".notice")[0]), "가상 이수 내역을 규칙으로 계산한 결과예요. 실제 학적 정보가 아니에요.");

  // 비교과 추천이 함께 오면 맨 아래에 붙는다.
  const withBiskit = await shownCourses(courseExample, { items: d02Items, biskit_recommendations: recommending(d02Programs) });
  assert.deepEqual(replyParts(withBiskit), [...courseOrder, "section.biskit"]);
  assert.equal(readBiskit(withBiskit).cards.length, 3);
});

for (const [label, courses] of [
  ["항목 없음", undefined],
  ["null", null],
  ["문자열", "가상 문자열"],
  ["숫자", 7],
  ["참", true],
  ["빈 배열", []],
  ["빈 객체", {}],
  ["summary 없음", { ...courseExample, summary: undefined }],
  ["summary가 null", { ...courseExample, summary: null }],
  ["summary가 문자열", { ...courseExample, summary: "가상 문자열" }],
  ["summary가 숫자", { ...courseExample, summary: 67 }],
  ["summary가 빈 배열", { ...courseExample, summary: [] }],
  ["summary가 값이 든 배열", { ...courseExample, summary: [courseExample.summary] }],
  ["sections 없음", { ...courseExample, sections: undefined }],
  ["sections가 null", { ...courseExample, sections: null }],
  ["sections가 문자열", { ...courseExample, sections: "가상 문자열" }],
  ["sections가 객체", { ...courseExample, sections: { 0: courseExample.sections[0], length: 1 } }],
  ["paths 없음", { ...courseExample, paths: undefined }],
  ["paths가 null", { ...courseExample, paths: null }],
  ["paths가 숫자", { ...courseExample, paths: 3 }],
  ["terms 없음", { ...courseExample, terms: undefined }],
  ["terms가 null", { ...courseExample, terms: null }],
  ["terms가 객체", { ...courseExample, terms: {} }],
]) {
  test(`courses가 ${label}이면 과목별 진단 없이 합계 표와 안내만 그린다`, async () => {
    const page = await shownCourses(courses);

    assertNoError(page);
    assert.deepEqual(replyParts(page), ["div.table-scroll", "p.notice"]);
    assert.equal(readRows(page).length, 9);
    for (const gone of ["course-summary", "course-required", "course-paths", "course-terms", "course"]) {
      assert.equal(page.transcript.querySelectorAll(`.${gone}`).length, 0, gone);
    }
  });
}

test("묶음·요건·학기·과목 하나의 꼴이 어긋나도 오류 없이 빈 자리 이름으로 그린다", async () => {
  const page = await shownCourses({
    summary: {},
    sections: [null, 7, "가상 문자열", [], {}, { label: "  ", courses: "가상 문자열" }, { label: "가상 묶음", courses: [null, 7, "가상 문자열", [], {}] }],
    paths: [null, 7, [], {}, { label: "가상 요건", choice_done: 0, choice_required: 1, courses: null }],
    terms: [null, 7, {}, { courses: "가상 문자열" }, { label: "가상 학기", courses: [null, 7, {}] }],
  });

  assertNoError(page);
  assert.deepEqual(replyParts(page), courseOrder);
  assert.equal(page.transcript.querySelectorAll(".course-standing").length, 0);
  assert.deepEqual(readTiles(page), [
    ["course-tile", "이수 학점", "—"], ["course-tile", "평점평균", "—"], ["course-tile", "미이수 필수", "—"], ["course-tile", "재수강 필요", "—"],
  ]);

  const groups = readGroups(page);
  assert.deepEqual(groups.map(group => [group.label, group.count, group.courses.length, group.links.length]), [
    ...Array(6).fill(["이름 없는 묶음", [], 0, 0]),
    ["가상 묶음", [], 5, 0],
  ]);
  for (const row of groups[6].courses) {
    assert.deepEqual(row, {
      status: "needs_check", badge: [["badge needs-check", "확인 필요"]], name: "이름 없는 과목",
      code: [], meta: [], taken: [], pre: [], parts: ["badge needs-check", "course-name"],
    });
  }

  const cards = readPaths(page);
  assert.deepEqual(cards.map(card => [card.label, card.status, card.badge, card.amount, card.progress, card.choice, card.lists, card.links.length]), [
    ...Array(4).fill(["이름 없는 요건", "short", [["badge short", "부족"]], [], [], [], 0, 0]),
    ["가상 요건", "short", [["badge short", "부족"]], [], [], ["선택필수 0 / 1과목"], 1, 0],
  ]);
  assert.equal(cards[4].courses.length, 0);

  const terms = readTerms(page);
  assert.deepEqual(terms.map(term => [term.label, term.count, term.courses.length]), [
    ["학기", [], 0], ["학기", [], 0], ["학기", [], 0], ["학기", [], 0], ["가상 학기", [], 3],
  ]);
  // 학기별 내역의 과목 줄은 이름만 남는다. 학점과 성적이 없어 그 자리를 만들지 않는다.
  for (const row of terms[4].courses) assert.deepEqual([row.name, row.meta, row.parts], ["이름 없는 과목", [], ["course-name"]]);
});

test("과목 상태 다섯 가지는 정해진 이름표로, 모르는 값은 확인 필요로 표시한다", async () => {
  const known = [
    ["done", "badge met", "이수"],
    ["retake", "badge short", "재수강 필요"],
    ["behind", "badge short", "미이수"],
    ["upcoming", "badge plain", "예정"],
    ["open", "badge plain", "선택 가능"],
  ];
  const unknown = ["DONE", " done", "met", "short", "needs_check", "constructor", "toString", "__proto__", "", null, 7, true];
  const rows = [...known.map(([status]) => status), ...unknown].map((status, index) => course(`FS${index}`, `가상 과목 ${index}`, status));
  const { status: _dropped, ...missing } = course("FS99", "가상 과목 누락", null);
  const [group] = readGroups(await shownCourses(sectionOf([...rows, missing])));

  assert.equal(group.courses.length, known.length + unknown.length + 1);
  assert.deepEqual(group.courses.slice(0, known.length).map(row => [row.status, ...row.badge[0]]), known);
  for (const row of group.courses.slice(known.length)) {
    assert.deepEqual([row.status, row.badge], ["needs_check", [["badge needs-check", "확인 필요"]]], row.name);
  }
  // 줄마다 이름표는 하나이고 줄의 맨 앞에 있다.
  for (const row of group.courses) {
    assert.equal(row.badge.length, 1, row.name);
    assert.equal(row.parts[0], row.badge[0][0], row.name);
  }
});

test("과목 줄은 이름표·이름과 과목 코드·학점과 편성 학기·이수 학기와 성적 순서로 적고, 없는 값의 자리는 만들지 않는다", async () => {
  const [group] = readGroups(await shownCourses(sectionOf([
    course("FX101", "가상 프로그래밍 입문", "done", { taken: "2098학년도 1학기", grade: "B+" }),
    course("FX102", "가상 학점만", "upcoming", { planned: null }),
    course("FX103", "가상 편성만", "upcoming", { credits: null, planned: "2학년 1학기" }),
    course("FX104", "가상 둘 다 없음", "upcoming", { credits: null, planned: "  " }),
    course("FX105", "가상 0학점", "upcoming", { credits: 0, planned: null }),
    course("FX106", "가상 끝없는 학점", "upcoming", { credits: Infinity, planned: null }),
    course("FX107", "가상 이수 학기만", "done", { taken: "2098학년도 2학기" }),
    course("FX108", "가상 성적만", "done", { grade: "A0" }),
    course(null, "가상 코드 없음", "open"),
    course("  ", "가상 빈 코드", "open"),
    course("FX111", null, "open"),
    course("FX112", "  ", "open"),
  ])));
  const rows = group.courses;

  assert.deepEqual(rows[0], {
    status: "done", badge: [["badge met", "이수"]], name: "가상 프로그래밍 입문", code: ["FX101"],
    meta: ["3학점 · 1학년 1학기 편성"], taken: ["2098학년도 1학기 · B+"], pre: [],
    parts: ["badge met", "course-name", "course-meta", "course-taken"],
  });
  assert.deepEqual(rows.slice(1, 6).map(row => row.meta), [["3학점"], ["2학년 1학기 편성"], [], ["0학점"], []]);
  assert.deepEqual(rows[3].parts, ["badge plain", "course-name"]);
  assert.deepEqual(rows.slice(6, 8).map(row => row.taken), [["2098학년도 2학기"], ["A0"]]);
  assert.deepEqual(rows.slice(8, 10).map(row => [row.name, row.code]), [["가상 코드 없음", []], ["가상 빈 코드", []]]);
  assert.deepEqual(rows.slice(10).map(row => [row.name, row.code]), [["이름 없는 과목", ["FX111"]], ["이름 없는 과목", ["FX112"]]]);
});

test("선수과목은 이수와 미이수를 나눠 적고, 선수과목이 없는 과목에는 그 줄이 없다", async () => {
  const pre = (prerequisite, met) => course("FX201", "가상 알고리즘", "behind", { prerequisite, prerequisite_met: met });
  const [group] = readGroups(await shownCourses(sectionOf([
    pre("가상 자료구조", true),
    pre("가상 자료구조", false),
    // 이수했다고 분명히 적힌 값(true)만 이수다. 값이 없거나 꼴이 다르면 미이수로 적는다.
    pre("가상 자료구조", null),
    pre("가상 자료구조", undefined),
    pre("가상 자료구조", "true"),
    pre("가상 자료구조", 1),
    pre(null, true),
    pre("", true),
    pre("  ", false),
    pre(undefined, undefined),
  ])));

  assert.deepEqual(group.courses.map(row => row.pre), [
    [["course-pre", "선수과목 가상 자료구조 이수"]],
    ...Array(5).fill([["course-pre unmet", "선수과목 가상 자료구조 미이수"]]),
    [], [], [], [],
  ]);
  // 선수과목 줄은 과목 줄의 맨 끝에 놓인다.
  assert.deepEqual(group.courses[0].parts, ["badge short", "course-name", "course-meta", "course-pre"]);
  assert.deepEqual(group.courses[6].parts, ["badge short", "course-name", "course-meta"]);
});

test("요약은 지금 자리와 다음 학기를 한 줄로, 숫자 넷을 칸 넷으로 보여 준다", async () => {
  const page = await shownCourses(courseExample);
  const [box] = page.transcript.querySelectorAll(".course-summary");

  assert.equal(box.attributes.get("aria-label"), "과목별 진단 요약");
  assert.deepEqual(box.children.map(tagged), ["p.course-standing", "dl.course-tiles"]);
  assert.equal(text(box.children[0]), "2학년 2학기까지 이수 · 다음 학기 3학년 1학기");
  assert.deepEqual(readTiles(page), [
    ["course-tile", "이수 학점", "67 / 130"],
    ["course-tile", "평점평균", "3.42"],
    ["course-tile warn", "미이수 필수", "1과목"],
    ["course-tile warn", "재수강 필요", "2과목"],
  ]);
});

test("지금 자리와 다음 학기는 있는 값만 적고, 둘 다 없으면 그 줄을 만들지 않는다", async () => {
  for (const [standing, next, expected] of [
    ["2학년 2학기까지 이수", null, ["2학년 2학기까지 이수"]],
    [null, "3학년 1학기", ["다음 학기 3학년 1학기"]],
    ["  ", "", []],
    [undefined, undefined, []],
  ]) {
    const page = await shownCourses(diagnosis({ summary: { ...courseExample.summary, standing, next_term: next } }));
    assert.deepEqual(page.transcript.querySelectorAll(".course-standing").map(text), expected);
    assert.equal(readTiles(page).length, 4);
  }
});

test("미이수·재수강 칸은 과목 수가 1 이상일 때만 강조하고, 학점과 평점 칸은 강조하지 않는다", async () => {
  for (const [behind, retake, expected] of [
    [0, 0, ["course-tile", "course-tile"]],
    [3, 0, ["course-tile warn", "course-tile"]],
    [0, 1, ["course-tile", "course-tile warn"]],
    [2, 4, ["course-tile warn", "course-tile warn"]],
  ]) {
    const tiles = readTiles(await shownCourses(diagnosis({ summary: { ...courseExample.summary, earned_credits: 0, gpa: "0.00", behind, retake } })));
    assert.deepEqual(tiles, [
      ["course-tile", "이수 학점", "0 / 130"],
      ["course-tile", "평점평균", "0.00"],
      [expected[0], "미이수 필수", `${behind}과목`],
      [expected[1], "재수강 필요", `${retake}과목`],
    ]);
  }
});

test("숫자가 아니어서 「—」를 적는 미이수·재수강 칸은 강조하지 않는다", async () => {
  const tiles = async summary => readTiles(await shownCourses(diagnosis({ summary: { ...courseExample.summary, ...summary } }))).slice(2);
  const plain = [["course-tile", "미이수 필수", "—"], ["course-tile", "재수강 필요", "—"]];

  // 0보다 크다고 읽힐 수 있는 값("3", [5], 끝없는 수)도 숫자가 아니면 강조하지 않는다.
  for (const broken of ["3", [5], Infinity, -Infinity, NaN, null, undefined, true, {}]) {
    assert.deepEqual(await tiles({ behind: broken, retake: broken }), plain, String(broken));
  }
  // 두 칸은 따로 본다. 한쪽 값이 어긋나도 다른 쪽의 강조는 그대로다.
  assert.deepEqual(await tiles({ behind: "3", retake: 2 }), [plain[0], ["course-tile warn", "재수강 필요", "2과목"]]);
  assert.deepEqual(await tiles({ behind: 1, retake: [5] }), [["course-tile warn", "미이수 필수", "1과목"], plain[1]]);
  // 0보다 작은 숫자도 강조하지 않는다.
  assert.deepEqual((await tiles({ behind: -1, retake: -2 })).map(([kind]) => kind), ["course-tile", "course-tile"]);
});

test("요약의 숫자가 숫자가 아니거나 끝이 없으면 「—」로 적는다", async () => {
  const values = async summary => readTiles(await shownCourses(diagnosis({ summary: { ...courseExample.summary, ...summary } }))).map(([, , value]) => value);

  for (const broken of [NaN, Infinity, -Infinity, "67", "", null, undefined, true]) {
    assert.deepEqual(await values({ earned_credits: broken, behind: broken, retake: broken }), ["—", "3.42", "—", "—"], String(broken));
    // 기준 학점만 어긋나면 이수 학점만 적는다.
    assert.deepEqual(await values({ required_credits: broken }), ["67", "3.42", "1과목", "2과목"], String(broken));
  }
  // 평점평균은 서버가 글자로 준다. 비었거나 끝이 없는 값은 「—」다.
  for (const broken of [NaN, Infinity, "", "  ", null, undefined, true]) {
    assert.deepEqual(await values({ gpa: broken }), ["67 / 130", "—", "1과목", "2과목"], String(broken));
  }
  assert.deepEqual(await values({ gpa: 3.5 }), ["67 / 130", "3.5", "1과목", "2과목"]);
});

test("필수 과목은 묶음마다 이름과 「이수 / 전체」 과목 수, 과목 줄을 받은 순서대로 적는다", async () => {
  const page = await shownCourses(courseExample);
  const [box] = page.transcript.querySelectorAll(".course-required");

  assert.deepEqual(box.children.map(tagged), ["h3.", "div.course-group", "div.course-group"]);
  assert.equal(text(box.children[0]), "필수 과목");
  const groups = readGroups(page);
  assert.deepEqual(groups.map(group => [group.label, group.count, group.parts]), [
    ["가상 전공필수", ["1 / 5과목"], ["h4.", "ul.course-list", "a.source-link"]],
    ["가상 기초필수", ["1 / 1과목"], ["h4.", "ul.course-list"]],
  ]);
  assert.deepEqual(groups[0].courses, [
    {
      status: "done", badge: [["badge met", "이수"]], name: "가상 프로그래밍 입문", code: ["FX101"],
      meta: ["3학점 · 1학년 1학기 편성"], taken: ["2098학년도 1학기 · B+"], pre: [],
      parts: ["badge met", "course-name", "course-meta", "course-taken"],
    },
    {
      status: "retake", badge: [["badge short", "재수강 필요"]], name: "가상 자료구조", code: ["FX102"],
      meta: ["3학점 · 1학년 2학기 편성"], taken: ["2098학년도 2학기 · F"], pre: [["course-pre", "선수과목 가상 프로그래밍 입문 이수"]],
      parts: ["badge short", "course-name", "course-meta", "course-taken", "course-pre"],
    },
    {
      status: "behind", badge: [["badge short", "미이수"]], name: "가상 알고리즘", code: ["FX201"],
      meta: ["3학점 · 2학년 1학기 편성"], taken: [], pre: [["course-pre unmet", "선수과목 가상 자료구조 미이수"]],
      parts: ["badge short", "course-name", "course-meta", "course-pre unmet"],
    },
    {
      status: "upcoming", badge: [["badge plain", "예정"]], name: "가상 운영체제", code: ["FX301"],
      meta: ["3학점 · 3학년 1학기 편성"], taken: [], pre: [], parts: ["badge plain", "course-name", "course-meta"],
    },
    {
      status: "open", badge: [["badge plain", "선택 가능"]], name: "가상 종합설계", code: ["FX401"],
      meta: ["2학점 · 4학년 1학기 편성"], taken: [], pre: [], parts: ["badge plain", "course-name", "course-meta"],
    },
  ]);
  assert.deepEqual(groups[1].courses.map(row => [row.status, row.name, row.taken]), [["done", "가상 기초수학", ["2098학년도 1학기 · A0"]]]);

  // 근거 링크는 안전한 주소가 온 묶음에만, 과목 목록 아래에 붙는다.
  const [link] = groups[0].links;
  assert.equal(link.attributes.get("href"), "https://example.invalid/rules#page=1");
  assert.equal(link.target, "_blank");
  assert.equal(link.rel, "noopener noreferrer");
  assert.equal(text(link), "공식 근거 보기 (가상 전공필수 근거, 새 탭에서 열림)");
  assert.equal(groups[1].links.length, 0);
});

test("묶음의 과목 수는 두 값이 모두 숫자일 때만 적는다", async () => {
  for (const [done, total, expected] of [
    [0, 3, ["0 / 3과목"]],
    [2, 2, ["2 / 2과목"]],
    [null, 3, []],
    [2, undefined, []],
    ["2", 3, []],
    [2, NaN, []],
    [Infinity, 3, []],
  ]) {
    const [group] = readGroups(await shownCourses(sectionOf([course("FX101", "가상 과목", "done")], { done, total })));
    assert.deepEqual(group.count, expected, `${done} / ${total}`);
    assert.equal(group.label, "가상 묶음");
    assert.equal(group.courses.length, 1);
  }
});

for (const [label, sourceUrl] of [...unsafeUrls, ["근거 없음", undefined]]) {
  test(`과목별 진단의 근거가 ${label}이면 링크만 숨기고 묶음과 요건은 그대로 그린다`, async () => {
    const basis = sourceUrl === undefined ? null : { ...fictionalBasis, source_url: sourceUrl };
    const page = await shownCourses({
      ...courseExample,
      sections: courseExample.sections.map(section => ({ ...section, basis })),
      paths: courseExample.paths.map(path => ({ ...path, basis })),
    });

    assertNoError(page);
    // 남는 링크는 합계 표의 근거 링크 하나뿐이다.
    for (const name of ["course-required", "course-paths"]) assert.equal(byTag(page.transcript.querySelectorAll(`.${name}`)[0], "a").length, 0, name);
    assert.deepEqual(readGroups(page).map(group => [group.label, group.courses.length]), [["가상 전공필수", 5], ["가상 기초필수", 1]]);
    assert.deepEqual(readPaths(page).map(card => [card.label, card.amount]), [
      ["가상 심화 과정", ["30 / 75학점"]], ["가상 복수전공 과정", ["45 / 39학점"]], ["가상 부전공 과정", ["7 / 21학점"]],
    ]);
  });
}

test("전공 이수요건은 길마다 충족 여부와 학점, 진행 막대를 카드 하나로 보여 준다", async () => {
  const page = await shownCourses(courseExample);
  const [box] = page.transcript.querySelectorAll(".course-paths");

  assert.deepEqual(box.children.map(tagged), ["h3.", "div.course-path-list"]);
  const [heading] = box.children;
  assert.equal(heading.textContent, "전공 이수요건");
  assert.deepEqual(heading.querySelectorAll(".count").map(text), ["기본전공과 함께 하나를 충족"]);
  assert.deepEqual(box.children[1].children.map(tagged), Array(3).fill("article.course-path"));

  const [advanced, double, minor] = readPaths(page);
  assert.deepEqual({ ...advanced, courses: advanced.courses.length, links: advanced.links.length }, {
    tag: "article", status: "short", label: "가상 심화 과정", badge: [["badge short", "부족"]],
    amount: ["30 / 75학점"], progress: [[["--path-progress", "40%"]]], choice: ["선택필수 1 / 3과목"], lists: 1, courses: 2, links: 1,
    parts: ["h4.", "p.path-amount", "span.path-bar", "p.path-choice", "ul.course-list", "a.source-link"],
  });
  assert.deepEqual(advanced.courses.map(row => [row.status, row.badge[0][1], row.name, row.code, row.meta, row.taken]), [
    ["done", "이수", "가상 선택 하나", ["FC301"], ["3학점 · 3학년 1학기 편성"], ["2099학년도 1학기 · A+"]],
    ["open", "선택 가능", "가상 선택 둘", ["FC302"], ["3학점 · 3학년 2학기 편성"], []],
  ]);
  assert.equal(advanced.links[0].attributes.get("href"), "https://example.invalid/rules#page=1");
  assert.equal(text(advanced.links[0]), "공식 근거 보기 (가상 심화 과정 근거, 새 탭에서 열림)");

  // 선택필수가 없는 길은 학점과 막대만 있다. 기준을 넘긴 학점은 그대로 적고 막대는 100%에서 멈춘다.
  assert.deepEqual({ ...double, courses: double.courses.length, links: double.links.length }, {
    tag: "article", status: "met", label: "가상 복수전공 과정", badge: [["badge met", "충족"]],
    amount: ["45 / 39학점"], progress: [[["--path-progress", "100%"]]], choice: [], lists: 0, courses: 0, links: 0,
    parts: ["h4.", "p.path-amount", "span.path-bar"],
  });
  assert.deepEqual([minor.status, minor.badge, minor.amount, minor.progress], ["short", [["badge short", "부족"]], ["7 / 21학점"], [[["--path-progress", "33%"]]]]);
});

test("진행 막대의 길이는 이수 학점의 비율을 반올림한 값이고 100%를 넘지 않는다", async () => {
  for (const [got, need, expected] of [
    [0, 75, "0%"],
    [30, 75, "40%"],
    [7, 21, "33%"],
    [14, 21, "67%"],
    [74, 75, "99%"],
    [75, 75, "100%"],
    [90, 75, "100%"],
    [1.5, 3, "50%"],
  ]) {
    const [card] = readPaths(await shownCourses(pathOf({ credits_earned: got, credits_required: need })));
    assert.deepEqual(card.amount, [`${got} / ${need}학점`]);
    assert.deepEqual(card.progress, [[["--path-progress", expected]]], `${got} / ${need}`);
  }
});

test("이수 학점이 0보다 작아도 진행 막대의 길이는 0% 아래로 내려가지 않는다", async () => {
  for (const got of [-0.4, -30, -75, -1000]) {
    const page = await shownCourses(pathOf({ credits_earned: got, credits_required: 75 }));
    const [card] = readPaths(page);
    assertNoError(page);
    assert.deepEqual(card.progress, [[["--path-progress", "0%"]]], String(got));
  }
});

test("기준 학점이 0이거나 두 학점 가운데 하나라도 숫자가 아니면 학점과 진행 막대를 그리지 않는다", async () => {
  for (const [got, need] of [
    [30, 0], [30, -75], [30, null], [30, undefined], [30, "75"], [30, NaN], [30, Infinity],
    [null, 75], [undefined, 75], ["30", 75], [NaN, 75], [Infinity, 75],
  ]) {
    const page = await shownCourses(pathOf({ credits_earned: got, credits_required: need, status: "met" }));
    const [card] = readPaths(page);
    assertNoError(page);
    assert.deepEqual([card.amount, card.progress], [[], []], `${got} / ${need}`);
    assert.equal(page.transcript.querySelectorAll(".path-bar").length, 0);
    // 이름과 충족 여부는 남는다.
    assert.deepEqual([card.label, card.status, card.badge, card.parts], ["가상 요건", "met", [["badge met", "충족"]], ["h4."]]);
  }
});

test("길의 상태는 충족일 때만 충족이고, 모르는 값은 부족으로 표시한다", async () => {
  const short = ["short", [["badge short", "부족"]]];
  for (const [status, expected] of [
    ["met", ["met", [["badge met", "충족"]]]],
    ["short", short], ["MET", short], ["done", short], ["constructor", short], ["", short], [null, short], [undefined, short], [true, short],
  ]) {
    const [card] = readPaths(await shownCourses(pathOf({ status })));
    assert.deepEqual([card.status, card.badge], expected, String(status));
  }
});

test("선택필수 줄과 그 과목 목록은 두 숫자가 모두 올 때만 그린다", async () => {
  const picks = [course("FC301", "가상 선택 하나", "done"), course("FC302", "가상 선택 둘", "open")];
  for (const [done, required, expected] of [
    [1, 3, ["선택필수 1 / 3과목"]],
    [0, 2, ["선택필수 0 / 2과목"]],
    [3, 3, ["선택필수 3 / 3과목"]],
    [null, null, []],
    [undefined, undefined, []],
    [1, null, []],
    [null, 3, []],
    ["1", 3, []],
    [1, NaN, []],
    [Infinity, 3, []],
  ]) {
    const [card] = readPaths(await shownCourses(pathOf({ choice_done: done, choice_required: required, courses: picks })));
    assert.deepEqual(card.choice, expected, `${done} / ${required}`);
    // 숫자가 없으면 과목이 와 있어도 목록을 그리지 않는다.
    assert.deepEqual([card.lists, card.courses.length], expected.length ? [1, 2] : [0, 0], `${done} / ${required}`);
  }
  // 숫자는 왔는데 과목 목록이 배열이 아니면 빈 목록을 그린다.
  const [card] = readPaths(await shownCourses(pathOf({ choice_done: 0, choice_required: 2, courses: "가상 문자열" })));
  assert.deepEqual([card.choice, card.lists, card.courses.length], [["선택필수 0 / 2과목"], 1, 0]);
});

test("학기별 이수 내역은 접어 둔 채로, 학기마다 이수 학점과 들은 과목을 적는다", async () => {
  const page = await shownCourses(courseExample);
  const [box] = page.transcript.querySelectorAll(".course-terms");

  // 처음에는 접혀 있다. 펼침 표시(open)를 켜지 않는다.
  assert.equal(box.tagName, "details");
  assert.equal(box.open, undefined);
  assert.equal(box.attributes.has("open"), false);
  assert.deepEqual(box.children.map(child => child.tagName), ["summary", "h4", "ul", "h4", "ul"]);
  assert.equal(text(box.children[0]), "학기별 이수 내역");

  const terms = readTerms(page);
  assert.deepEqual(terms.map(term => [term.label, term.count]), [["2098학년도 1학기", ["9학점"]], ["2098학년도 2학기", ["0학점"]]]);
  const row = (name, code, meta, pre = []) => ({
    status: undefined, badge: [], name, code, meta: [meta], taken: [], pre, parts: ["course-name", "course-meta", ...pre.map(([kind]) => kind)],
  });
  assert.deepEqual(terms[0].courses, [
    row("가상 프로그래밍 입문", ["FX101"], "3학점 · B+"),
    row("가상 기초수학", ["FB101"], "3학점 · A0"),
    // 교육과정표에 없는 과목은 과목 코드가 없다.
    row("가상 교양 글쓰기", [], "3학점 · P"),
  ]);
  // 재수강으로 취소된 성적에는 표시를 붙인다.
  assert.deepEqual(terms[1].courses, [row("가상 자료구조", ["FX102"], "3학점 · F", [["course-pre", "재수강으로 취소"]])]);
});

test("학기의 이수 학점은 숫자일 때만 적고, 취소 표시는 취소라고 분명히 온 성적에만 붙인다", async () => {
  for (const [credits, expected] of [[0, ["0학점"]], [18, ["18학점"]], [null, []], [undefined, []], ["18", []], [NaN, []], [Infinity, []]]) {
    const [term] = readTerms(await shownCourses(termOf([attempt("FX101", "가상 과목", "B+")], { credits_earned: credits })));
    assert.deepEqual([term.label, term.count], ["가상 학기", expected], String(credits));
  }
  const [term] = readTerms(await shownCourses(termOf([true, false, "true", 1, null, undefined].map((replaced, index) =>
    attempt(`FX10${index}`, `가상 과목 ${index}`, "F", { replaced })))));
  assert.deepEqual(term.courses.map(row => row.pre), [[["course-pre", "재수강으로 취소"]], [], [], [], [], []]);
  // 학점이나 성적이 없으면 있는 값만 적는다.
  const [bare] = readTerms(await shownCourses(termOf([
    attempt("FX101", "가상 학점만", null),
    attempt("FX102", "가상 성적만", "A0", { credits: null }),
  ])));
  assert.deepEqual(bare.courses.map(row => row.meta), [["3학점"], ["A0"]]);
});

test("학기별 내역의 과목 줄은 학점도 성적도 없으면 그 자리를 만들지 않는다", async () => {
  const [term] = readTerms(await shownCourses(termOf([
    attempt("FX101", "가상 둘 다 없음", null, { credits: null }),
    attempt("FX102", "가상 빈 글자", "  ", { credits: undefined }),
    // 취소 표시는 빈 자리 없이 이름 바로 뒤에 붙는다.
    attempt("FX103", "가상 취소", "", { credits: NaN, replaced: true }),
    attempt("FX104", "가상 학점만", null),
    attempt("FX105", "가상 성적만", "B0", { credits: null }),
  ])));

  assert.deepEqual(term.courses.map(row => [row.name, row.meta, row.parts]), [
    ["가상 둘 다 없음", [], ["course-name"]],
    ["가상 빈 글자", [], ["course-name"]],
    ["가상 취소", [], ["course-name", "course-pre"]],
    ["가상 학점만", ["3학점"], ["course-name", "course-meta"]],
    ["가상 성적만", ["B0"], ["course-name", "course-meta"]],
  ]);
});

test("과목별 진단도 서버 값을 글자 그대로 넣고 HTML로 해석하지 않는다", async () => {
  const page = await shownCourses({
    summary: { standing: markup, next_term: markup, earned_credits: 67, required_credits: 130, gpa: markup, behind: 0, retake: 0 },
    sections: [{
      id: markup, label: markup, done: 1, total: 1, basis: fictionalBasis,
      courses: [course(markup, markup, "done", { credits: markup, planned: markup, taken: markup, grade: markup, prerequisite: markup, prerequisite_met: false })],
    }],
    paths: [{
      id: markup, label: markup, status: markup, credits_earned: 30, credits_required: 75, choice_done: 1, choice_required: 2, basis: fictionalBasis,
      courses: [course(markup, markup, markup)],
    }],
    terms: [{ label: markup, credits_earned: 3, courses: [attempt(markup, markup, markup, { credits: markup, replaced: true })] }],
  });

  assertNoError(page);
  assert.equal(byTag(page.transcript, "img").length, 0);
  assert.deepEqual(page.transcript.querySelectorAll(".course-standing").map(text), [`${markup} · 다음 학기 ${markup}`]);
  assert.equal(readTiles(page)[1][2], markup);

  const [group] = readGroups(page);
  assert.equal(group.label, markup);
  assert.deepEqual(group.courses, [{
    status: "done", badge: [["badge met", "이수"]], name: markup, code: [markup],
    meta: [`${markup}학점 · ${markup} 편성`], taken: [`${markup} · ${markup}`], pre: [["course-pre unmet", `선수과목 ${markup} 미이수`]],
    parts: ["badge met", "course-name", "course-meta", "course-taken", "course-pre unmet"],
  }]);
  assert.equal(text(group.links[0]), `공식 근거 보기 (${markup} 근거, 새 탭에서 열림)`);

  const [card] = readPaths(page);
  assert.deepEqual([card.label, card.status, card.badge], [markup, "short", [["badge short", "부족"]]]);
  assert.deepEqual(card.courses.map(row => [row.status, row.name, row.code]), [["needs_check", markup, [markup]]]);

  const [term] = readTerms(page);
  assert.equal(term.label, markup);
  assert.deepEqual(term.courses.map(row => [row.name, row.code, row.meta]), [[markup, [markup], [`${markup}학점 · ${markup}`]]]);
});

test("다시 누르면 과목별 진단도 하나만 남고, 새 대화를 누르면 함께 지워진다", async () => {
  const page = await shownCourses(courseExample);
  await pressCheck(page);
  assert.equal(page.transcript.children.length, 1);
  assert.deepEqual(replyParts(page), courseOrder);

  click(page.reset);

  for (const gone of ["course-summary", "course-required", "course-paths", "course-terms", "course"]) {
    assert.equal(page.transcript.querySelectorAll(`.${gone}`).length, 0, gone);
  }
  assert.deepEqual(page.transcript.children, [page.empty]);
});

test("응답의 학생이 로그인한 학생과 다르면 과목별 진단도 표도 그리지 않고 오류 문구를 보여 준다", async () => {
  for (const profile of [{ ...d05Profile, id: "demo-d06" }, { ...d05Profile, id: undefined }, null]) {
    const page = await shownCourses(courseExample, { profile });

    assertErrorInsteadOfTable(page);
    for (const gone of ["course-summary", "course-required", "course-paths", "course-terms", "course"]) {
      assert.equal(page.transcript.querySelectorAll(`.${gone}`).length, 0, gone);
    }
  }
});

// ── 시연 계정 일곱 개 (2026-12-28) ────────────────────────────────────────────────────────
// 과목별 이수 내역이 있는 가상 학생 넷(D05~D08)이 늘어 시연 계정은 20990002~20990008의 일곱 개다. D08은 학사경고를 받은 학생이다.

const demoLabels = {
  "졸업 요건에 가까움": ["Nearly done", "接近毕业要求"],
  "학점이 많이 남음": ["Many credits left", "剩余学分较多"],
  "비교과 점수 부족": ["Few activities", "非学科积分不足"],
  "2학년 · 계획대로": ["Year 2 · on track", "大二 · 按计划"],
  "2학년 · 재수강 필요": ["Year 2 · retake", "大二 · 需重修"],
  "2학년 · 필수 밀림": ["Year 2 · behind", "大二 · 必修滞后"],
  "2학년 · 학사경고": ["Year 2 · warning", "大二 · 学业警告"],
};
const allowedIds = ["demo-d02", "demo-d03", "demo-d04", "demo-d05", "demo-d06", "demo-d07", "demo-d08"];
const refusedIds = ["demo-d01", "demo-d00", "demo-d09", "demo-d10", "demo-d055", "demo-d5", "DEMO-D05", " demo-d05", "demo-d05 ", "demo-d05\n", "browse", "", null, undefined, 5];

test("시연 계정 버튼 일곱 개는 저마다 자기 학번과 비밀번호를 채우고 요청은 보내지 않는다", () => {
  const requests = [];
  const page = loadChat(serving(threeItems, requests));

  assert.deepEqual(demoButtons.map(([number]) => number), ["20990002", "20990003", "20990004", "20990005", "20990006", "20990007", "20990008"]);
  assert.equal(page.accounts.length, 7);
  for (const [index, account] of page.accounts.entries()) {
    const [number] = demoButtons[index];
    click(account);
    assert.equal(page.studentNumber.value, number);
    assert.equal(page.studentPassword.value, `demo-d0${number.slice(-1)}-pass`);
  }
  assert.deepEqual(page.logins, []);
  assert.deepEqual(requests, []);

  // 표에 없는 학번이 적힌 버튼은 두 칸을 건드리지 않는다.
  for (const number of ["20990001", "20990009"]) {
    page.accounts[0].dataset.demoAccount = number;
    click(page.accounts[0]);
    assert.equal(page.studentNumber.value, "20990008", number);
    assert.equal(page.studentPassword.value, "demo-d08-pass", number);
  }
});

for (const id of ["demo-d05", "demo-d06", "demo-d07", "demo-d08"]) {
  test(`가상 학생 ${id}로 로그인하면 그 학생의 대화 기록과 졸업 요건 진단을 부른다`, async () => {
    const student = { id, label: `가상 학생 ${id.slice(-3).toUpperCase()}`, scenario: "가상 시나리오", is_fictional: true };
    const requests = [];
    const page = loadChat(serving(diagnosed(courseExample, { profile: { ...d05Profile, id } }), requests), "ko", { student });
    const number = `2099000${id.slice(-1)}`;
    await selectStudent(page);

    assert.deepEqual(page.logins, [{ student_number: number, password: `${id}-pass` }]);
    assert.equal(page.loginError.textContent, "");
    assert.equal(page.label.textContent, student.label);
    // 대화 기록은 둘러보기 기록이 아니라 그 학생의 저장 열쇠에서 읽는다.
    assert.equal(page.historyReads.at(-1), `kumoh-chat-history:v1:${id}`);

    click(page.card);
    await setImmediate();
    assert.deepEqual(requests, [[`/api/v1/graduation-demo?student_id=${id}`, "GET"]]);
    assert.deepEqual(replyParts(page), courseOrder);
  });
}

test("서버가 일곱 가상 학생 밖의 ID를 돌려주면 로그인하지 않는다", async () => {
  for (const id of refusedIds) {
    const requests = [];
    const page = loadChat(serving(threeItems, requests), "ko", {
      login: async () => ({ ok: true, status: 200, json: async () => ({ student: { ...d05Student, id } }) }),
    });
    await submitLogin(page, "20990005", "demo-d05-pass");

    assert.equal(page.logins.length, 1, String(id));
    assert.equal(page.loginError.textContent, "로그인하지 못했어요. 다시 시도해 주세요.", String(id));
    assert.equal(page.label.textContent, "", String(id));
    assert.equal(page.historyReads.some(key => key !== "kumoh-chat-history:v1:browse"), false, String(id));
    // 로그인되지 않았으므로 졸업 요건 진단 카드는 요청을 보내지 않는다.
    click(page.card);
    await setImmediate();
    assert.deepEqual(requests, [], String(id));
  }
});

test("학생 확인과 대화 기록 열쇠는 demo-d02부터 demo-d08까지만 받는다", () => {
  const page = loadChat(serving(threeItems));
  const valid = id => page.run(`validStudent(${JSON.stringify({ ...d05Student, id })})`);
  const key = id => page.run(`conversationKey(${id === undefined ? "undefined" : JSON.stringify(id)})`);

  for (const id of allowedIds) {
    assert.equal(valid(id), true, id);
    assert.equal(key(id), `kumoh-chat-history:v1:${id}`, id);
  }
  for (const id of refusedIds) {
    assert.equal(Boolean(valid(id)), false, String(id));
    // 받지 않는 값의 대화 기록은 둘러보기 기록과 같은 열쇠를 쓴다.
    assert.equal(key(id), "kumoh-chat-history:v1:browse", String(id));
  }
  // ID가 맞아도 가상 학생 표시나 이름·시나리오가 빠지면 받지 않는다.
  for (const fields of [{ is_fictional: false }, { is_fictional: "true" }, { label: null }, { scenario: 7 }]) {
    assert.equal(Boolean(page.run(`validStudent(${JSON.stringify({ ...d05Student, ...fields })})`)), false, JSON.stringify(fields));
  }
});

test("시연 계정 일곱 개의 설명 글은 영어·중국어 사전에 모두 있다", () => {
  assert.deepEqual(demoButtons.map(([, label]) => label), Object.keys(demoLabels));
  const korean = loadChat(serving(threeItems));
  for (const [language, table, column] of [["en-US", "en", 0], ["zh-CN", "zh", 1]]) {
    const page = loadChat(serving(threeItems), language);
    for (const [label, translations] of Object.entries(demoLabels)) {
      const source = JSON.stringify(label);
      // 로그인 화면의 고정 글은 사전에 열쇠가 있을 때만 바뀐다.
      assert.equal(page.run(`Object.hasOwn(uiText.${table}, ${source})`), true, `${table} ${label}`);
      assert.equal(page.run(`t(${source})`), translations[column], `${table} ${label}`);
      assert.equal(korean.run(`t(${source})`), label);
    }
  }
});

// ── 화면 언어(#116) ────────────────────────────────────────────────────────────────────────
// 한국어가 아닌 화면은 학생 목록·로그인·졸업 요건 진단을 ?lang=으로 받는다. 서버가 그 언어로 쓴 글을 흉내 내려고
// 가상 응답의 한글 글을 모두 「Fictional N」으로 바꾸고, 점수는 서버처럼 480 pts · 480分 · 480 अंक으로 적는다.
const hangul = /[\uac00-\ud7a3]/;
function latinOnly(value, lang, names = new Map()) {
  if (typeof value === "string") {
    const points = /^(\d+)점$/.exec(value);
    if (points) return { en: `${points[1]} pts`, zh: `${points[1]}分`, hi: `${points[1]} अंक` }[lang];
    if (!hangul.test(value)) return value;
    if (!names.has(value)) names.set(value, `Fictional ${names.size + 1}`);
    return names.get(value);
  }
  if (Array.isArray(value)) return value.map(item => latinOnly(item, lang, names));
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, latinOnly(item, lang, names)]));
  }
  return value;
}

// 말풍선 안에서 사람이 보거나 화면 낭독기가 읽는 글: 글자, aria-label, title.
function shownWords(node) {
  if (typeof node === "string") return [node];
  return [node.textContent, node.attributes.get("aria-label"), node.attributes.get("title"), node.title,
    ...node.children.flatMap(shownWords)].filter(word => typeof word === "string" && word);
}

const translatedLabels = { ko: "가상 학생 D05", en: "Fictional student D05", zh: "虚拟学生 D05", hi: "काल्पनिक छात्र D05" };

for (const [language, lang] of [["en-US", "en"], ["zh-CN", "zh"], ["hi-IN", "hi"]]) {
  test(`${language} 화면은 학생 목록·로그인·졸업 요건 진단을 그 언어로 받고, 과목별 진단과 추천 카드까지 한글 없이 그린다`, async () => {
    const payload = latinOnly({
      ...diagnosed(courseExample),
      items: d02Items,
      biskit_recommendations: recommending(d02Programs),
    }, lang);
    const requests = [];
    const page = loadChat(serving(payload, requests), language, { student: d05Student, labels: translatedLabels });
    await pressCheck(page);

    assert.deepEqual(page.studentPaths, [`/api/v1/demo-login?lang=${lang}`]);
    assert.deepEqual(requests, [[`/api/v1/graduation-demo?student_id=demo-d05&lang=${lang}`, "GET"]]);
    assert.equal(page.label.textContent, translatedLabels[lang]);
    assert.equal(page.greeting.textContent.includes(translatedLabels[lang]), true);
    assertNoError(page);
    assert.deepEqual(replyParts(page), [...courseOrder, "section.biskit"]);
    // 서버 점수 글(480 pts · 480分 · 480 अंक)도 읽어 BISKIT 제목에 숫자를 적는다.
    assert.match(readBiskit(page).heading, /480\/500/);
    const words = shownWords(page.transcript);
    assert.ok(words.length > 50, "검사할 글이 충분해야 한다");
    assert.deepEqual(words.filter(word => hangul.test(word)), []);
  });
}

test("한국어 화면의 같은 응답에는 한글 화면 문구가 그대로 남아, 위 검사가 빈 검사가 아니다", async () => {
  const page = loadChat(serving(latinOnly({ ...diagnosed(courseExample), items: d02Items }, "en")), "ko", { student: d05Student });
  await pressCheck(page);
  const korean = shownWords(page.transcript).filter(word => hangul.test(word));
  for (const word of ["항목", "상태", "적용 근거", "과목별 진단 요약", "필수 과목", "전공 이수요건", "학기별 이수 내역", "재수강 필요"]) {
    assert.ok(korean.some(found => found.includes(word)), word);
  }
});

test("화면 언어를 바꾸면 보이는 졸업 요건 진단 결과를 그 언어로 다시 받아 같은 자리에 다시 그린다", async () => {
  const requests = [];
  const answers = { ko: threeItems, en: latinOnly(threeItems, "en"), zh: latinOnly(threeItems, "zh") };
  let failing = false;
  const fetch = async (path, options = {}) => {
    requests.push(path);
    if (failing) return { ok: false, status: 503, json: async () => ({}) };
    return { ok: true, json: async () => answers[path.split("&lang=")[1] ?? "ko"] };
  };
  const page = loadChat(fetch, "ko", { student: d02Student, labels: { ko: "가상 학생 D02", en: "Fictional student D02", zh: "虚拟学生 D02" } });
  await pressCheck(page);
  const [turn] = page.transcript.querySelectorAll(".turn");
  const [reply] = page.transcript.querySelectorAll(".reply");
  const headers = () => byTag(byTag(page.transcript, "thead")[0], "th").map(text);
  assert.deepEqual(headers(), ["항목", "상태", "현재 / 기준", "부족·확인할 점", "적용 근거"]);
  assert.equal(screenTitle(page), "졸업 요건 진단");
  assert.equal(readRows(page)[0].label, "학점");

  page.language("en");
  // 화면의 제목은 바로 바뀌고, 결과는 다시 받은 뒤에 바뀐다.
  assert.equal(screenTitle(page), "Graduation check");
  assert.equal(readRows(page)[0].label, "학점");
  await setImmediate();
  await setImmediate();
  assert.deepEqual(requests, ["/api/v1/graduation-demo?student_id=demo-d02", "/api/v1/graduation-demo?student_id=demo-d02&lang=en"]);
  assert.deepEqual(headers(), ["Requirement", "Status", "Current / required", "Shortfall / to check", "Basis"]);
  assert.equal(readRows(page)[0].label, answers.en.items[0].label);
  assert.equal(readRows(page)[0].status, "Short");
  // 새 화면을 만들지 않고 같은 자리에서 바꾼다. 학생 이름표도 그 언어로 다시 받는다.
  assert.equal(page.transcript.querySelectorAll(".turn")[0], turn);
  assert.equal(page.transcript.querySelectorAll(".reply")[0], reply);
  assert.equal(page.transcript.querySelectorAll(".turn").length, 1);
  assert.equal(page.label.textContent, "Fictional student D02");
  assert.equal(page.greeting.textContent, "Hello, Fictional student D02");

  // 졸업 요건 진단을 받지 못하면 앞서 그린 영어 결과를 그대로 두고 오류를 보이지 않는다. 이름표는 따로 받으므로 바뀐다.
  failing = true;
  page.language("zh");
  await setImmediate();
  await setImmediate();
  assert.equal(screenTitle(page), "毕业检查");
  assert.equal(readRows(page)[0].label, answers.en.items[0].label);
  assertNoError(page);
  assert.equal(page.label.textContent, "虚拟学生 D02");

  // 한국어로 돌아오면 다시 받아 한국어 결과가 된다.
  failing = false;
  page.language("ko");
  await setImmediate();
  await setImmediate();
  assert.deepEqual(headers(), ["항목", "상태", "현재 / 기준", "부족·확인할 점", "적용 근거"]);
  assert.equal(readRows(page)[0].label, "학점");
  assert.equal(page.label.textContent, "가상 학생 D02");
  assert.equal(requests.at(-1), "/api/v1/graduation-demo?student_id=demo-d02");
  assert.equal(requests.filter(path => path.startsWith("/api/v1/graduation-demo")).length, 4);
});

test("다시 받는 사이 언어를 또 바꾸거나 결과를 지우면 늦게 온 응답은 버린다", async () => {
  const pending = [];
  const fetch = path => new Promise(resolve => pending.push({ path, resolve }));
  const page = loadChat(fetch, "ko");
  await selectStudent(page);
  click(page.card);
  await setImmediate();
  pending.shift().resolve({ ok: true, json: async () => threeItems });
  await setImmediate();
  await setImmediate();
  assert.equal(readRows(page)[0].label, "학점");

  // en으로 바꾼 뒤 응답이 오기 전에 zh로 바꾸면, 늦게 온 en 응답은 그리지 않는다.
  page.language("en");
  page.language("zh");
  const [en, zh] = pending.splice(0);
  assert.deepEqual([en.path, zh.path], ["/api/v1/graduation-demo?student_id=demo-d02&lang=en", "/api/v1/graduation-demo?student_id=demo-d02&lang=zh"]);
  const chinese = latinOnly(threeItems, "zh");
  zh.resolve({ ok: true, json: async () => chinese });
  await setImmediate();
  await setImmediate();
  en.resolve({ ok: true, json: async () => ({ ...threeItems, items: [entry("late", "늦은 영어 응답", "met")] }) });
  await setImmediate();
  await setImmediate();
  assert.equal(readRows(page)[0].label, chinese.items[0].label);
  assert.equal(byTag(byTag(page.transcript, "thead")[0], "th").map(text)[0], "项目");

  // 새 대화로 결과를 지운 뒤에 온 응답도 그리지 않는다.
  page.language("en");
  const [late] = pending.splice(0);
  click(page.reset);
  late.resolve({ ok: true, json: async () => latinOnly(threeItems, "en") });
  await setImmediate();
  await setImmediate();
  assert.equal(byTag(page.transcript, "table").length, 0);
});

test("결과를 받기 전이나 받지 못했을 때 언어를 바꾸면 다시 받지 않고 문구만 바꾼다", async () => {
  const requests = [];
  const page = loadChat(async path => {
    requests.push(path);
    return { ok: false, status: 503, json: async () => ({}) };
  });
  await pressCheck(page);
  assert.match(text(page.transcript.querySelectorAll(".error")[0]), /졸업 요건 진단 결과를 받지 못했어요\./);
  page.language("en");
  await setImmediate();
  assert.deepEqual(requests, ["/api/v1/graduation-demo?student_id=demo-d02"]);
  assert.equal(text(page.transcript.querySelectorAll(".error")[0]), "Could not get the graduation check.Try again");
  assert.equal(screenTitle(page), "Graduation check");
});

test("영어·중국어 화면의 단수와 학점·과목 단위는 사전을 따른다", () => {
  const page = loadChat(serving(threeItems), "en-US");
  assert.deepEqual(["creditText(1)", "creditText(3)", "courseCount(1)", "courseCount(2)"].map(page.run),
    ["1 credit", "3 credits", "1 course", "2 courses"]);
  const chinese = loadChat(serving(threeItems), "zh-CN");
  assert.deepEqual(["creditText(1)", "creditText(3)", "courseCount(1)", "courseCount(2)"].map(chinese.run),
    ["1学分", "3学分", "1门课", "2门课"]);
  const korean = loadChat(serving(threeItems));
  assert.deepEqual(["creditText(1)", "creditText(3)", "courseCount(1)", "courseCount(2)"].map(korean.run),
    ["1학점", "3학점", "1과목", "2과목"]);
});
