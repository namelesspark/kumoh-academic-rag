// 프로필 버튼과 둥근 메뉴(student-ring.js), 오른쪽 학적 정보 판(student-panel.js)의 검사.
// 두 파일은 chat.js의 이름을 그대로 쓴다. 여기서는 그 이름만 가짜로 채우고, 이름이 chat.js에 정말 있는지는 따로 본다.
// 기록·과목·공지는 모두 지어낸 것이다. 실제 모양과 움직임은 브라우저에서 따로 확인한다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";
import { fakePage, fakeRecord, settled } from "./fake_page.mjs";

const read = path => readFileSync(new URL(path, import.meta.url), "utf8");
const asset = name => read(`../../app/chat_web/assets/${name}`);
const [notices, records, panelScript, ringScript, chat] = ["related-notices.js", "student-record.js", "student-panel.js", "student-ring.js", "chat.js"].map(asset);
const styles = asset("student.css").replace(/\/\*[\s\S]*?\*\//g, ""), html = read("../../app/chat_web/index.html");
const texts = nodes => nodes.map(node => node.textContent);
const STARS = "kumoh-notice-stars:v1";
const starred = number => ({ id: `academic-${number}`, title: `가상 공지 ${number}`, url: `https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?mode=view&articleNo=${number}`, board: "학사안내", writer: "가상 부서", posted_on: "2099-01-04" });
const box = (left, top, width, height) => ({ left, top, width, height });

// 문서의 뼈대: 머리글(이름, 로그아웃), 졸업 카드, 지도, 테크모, 채팅의 뒤로 버튼.
function app({ width = 1440, height = 900, student = "demo-d08", record = fakeRecord(), saved = {}, reduced = false, missing = [], panelRect = null } = {}) {
  const page = fakePage({ width, height, reduced }), { make } = page, requests = [], storage = new Map(Object.entries(saved)), calls = [];
  const svg = make("svg");
  const label = make("span", { className: "demo-person" }), logout = make("button", { id: "demo-logout" }, "로그아웃");
  const identity = make("div", { id: "demo-identity" }, label, logout);
  const guide = make("button", { id: "guide-button" }), card = make("button", { className: "card" });
  card.dataset.feature = "graduation";
  const band = make("header", { className: "masthead" }, identity, guide);
  const mapTitle = make("h3", { id: "campus-map-title" }, "공지 지도"), map = make("section", { id: "campus-map" }, mapTitle);
  const pet = make("div", { id: "pet-dock" }), chatBack = make("button", { id: "chat-back" }, svg);
  const main = make("div", { id: "main-screen" }, band, chatBack, card, map, pet);
  page.body.append(main);
  page.body.setAttribute("data-view", "home");
  band.rect = box(0, 0, width, 76); logout.rect = box(width - 130, 16, 110, 44); pet.rect = box(width - 160, height - 200, 140, 184);
  const store = { record, wait: null };
  const listeners = { lang: [], student: [] };
  const context = createContext({
    ...page.globals,
    fetch: async path => {
      requests.push(path);
      const value = path.startsWith("/api/v1/activity-kinds") ? { kinds: [{ key: "major", label: "전공 역량", group: "purpose", office: null, notices: [] }] } : store.record;
      if (store.wait) await store.wait;
      return { ok: value !== null, json: async () => value };
    },
    localStorage: { getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, String(value)) },
    t: (line, values = {}) => line.replace(/\{(\w+)\}/g, (_, name) => values[name]),
    uiLang: "ko", studentLabel: "가상 학생 T08", chatView: false, featureCards: [card],
    selectedStudent: student ? { id: student, label: "가상 학생 T08" } : null,
    onLangChange: listener => listeners.lang.push(listener), onStudentChange: listener => listeners.student.push(listener),
    reducedMotion: () => reduced, historyStorage: () => context.localStorage, creditText: credits => `${credits}학점`,
    setChatView: on => { calls.push(["setChatView", on]); context.chatView = on; page.body.setAttribute("data-view", on ? "chat" : "home"); },
  });
  let kit = null;
  context.studentKit = () => kit ??= context.StudentRecord.kit({ doc: page.document, say: context.t, lang: () => context.uiLang, course: each => make("li", { className: "course" }, each.name),
    link: (url, name) => { const node = make("a", {}, name); node.setAttribute("href", url); return node; } });
  for (const [name, source] of [["related-notices.js", notices], ["student-record.js", records], ["student-panel.js", panelScript], ["student-ring.js", ringScript]]) if (!missing.includes(name)) runInContext(source, context, { filename: name });
  const panel = page.document.querySelector("#student-panel"), button = page.document.querySelector("#profile-button"), ring = page.document.querySelector("#profile-ring");
  if (panel) panel.rect = panelRect ?? (width <= 960 ? box(0, 0, width, height) : box(width - 432, 95, 432, height - 111));
  if (button) button.rect = box(width - 190, 16, 44, 44);
  const self = {
    page, context, requests, store, storage, calls, main, band, card, map, mapTitle, pet, logout, guide, panel, button, ring,
    body: panel?.querySelector(".student-body"), title: panel?.querySelector(".panel-title"),
    get focused() { return page.document.activeElement; },
    open: async (view, from) => { context.StudentPanel.open(view, from); await settled(); },
    change: async (kind, values) => { Object.assign(context, values); for (const listener of listeners[kind]) listener(); await settled(); },
    key: (key, values = {}) => page.send(self.focused, "keydown", { key, ...values }),
    item: id => ring.querySelector(`[data-ring="${id}"]`),
  };
  return self;
}

test("두 파일이 쓰는 chat.js의 이름은 chat.js의 맨 바깥에 정말 있다", () => {
  const code = `${panelScript}\n${ringScript}`.replace(/^\s*\/\/.*$/gm, "");
  for (const name of ["t", "uiLang", "studentLabel", "chatView", "featureCards", "selectedStudent", "onLangChange", "onStudentChange", "reducedMotion", "historyStorage", "creditText", "setChatView", "studentKit"]) {
    assert.match(code, new RegExp(`\\b${name}\\b`), name);
    assert.match(chat, new RegExp(`^(?:async )?(?:function ${name}\\(|(?:let|const) ${name} =)`, "m"), name);
  }
  // 불리는 차례: 기록 묶음 → 힌디어 글 → chat.js → 판 → 둥근 메뉴 → 지도.
  const order = ["student-record.js", "lang-hi.js", "chat.js", "student.css", "student-panel.js", "student-ring.js", "campus-map.js"].map(name => html.indexOf(`/chat-assets/${name}`));
  assert.ok(order[0] > 0);
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
  assert.doesNotMatch(`${panelScript}${ringScript}`, /innerHTML|outerHTML|insertAdjacentHTML|document\.write/);
  // 즐겨찾기한 공지는 지도가 적어 둔 것을 읽기만 한다. 두 파일이 같은 이름을 쓴다.
  assert.ok(asset("campus-map.js").includes(`"${STARS}"`) && panelScript.includes(`"${STARS}"`));
});

test("기록 묶음이 없으면 판도 프로필 버튼도 만들지 않고 머리글은 그대로다", () => {
  for (const missing of [["student-record.js"], ["student-panel.js"]]) {
    const view = app({ missing, student: null });
    assert.equal(view.page.document.querySelector("#profile-button"), null, missing[0]);
    assert.equal(view.page.document.querySelector("#demo-identity").hasAttribute("data-profile-ring"), false);
  }
});

// --- 학적 정보: 육각형 --------------------------------------------------------------------------

test("학적 정보는 요건 여섯을 육각형의 꼭짓점 아이콘으로 놓고, 같은 숫자를 아래 목록에도 글로 적는다", async () => {
  const view = app();
  await view.open("record");
  assert.equal(view.title.textContent, "학적 정보");
  assert.equal(view.body.querySelector(".student-who").textContent, "가상 학생 T08 가상 전공 · 2학년 2학기까지 이수");
  const nodes = view.body.querySelectorAll(".hexa-node"), rows = view.body.querySelectorAll(".hexa-row");
  assert.equal(nodes.length, 6);
  assert.deepEqual(nodes.map(node => node.getAttribute("aria-label")), ["총학점 130/130학점, 충족", "전공 75/75학점, 충족", "전공필수 4/6과목, 부족", "교양 39/39학점, 충족", "비교과 마일리지 880/1000점, 부족", "평점평균 1.87/2, 부족"]);
  assert.deepEqual(rows.map(row => row.querySelector(".hexa-row-name").textContent + row.querySelector(".record-amount").textContent), ["총학점130/130학점", "전공75/75학점", "전공필수4/6과목", "교양39/39학점", "비교과 마일리지880/1000점", "평점평균1.87/2"]);
  // 모자란 요건은 색만이 아니라 표시와 글로도 알린다.
  assert.deepEqual(nodes.map(node => node.classList.contains("lacking")), [false, false, true, false, true, true]);
  assert.deepEqual(texts(rows.map(row => row.querySelector(".badge"))), ["충족", "충족", "부족", "충족", "부족", "부족"]);
  // 그림은 장식이라 낭독기에 들리지 않는다. 바깥 점선이 졸업 기준이고 안쪽 면이 지금까지다.
  const chart = view.body.querySelector(".hexa-chart");
  assert.equal(chart.getAttribute("aria-hidden"), "true");
  const corners = name => chart.querySelector(name).getAttribute("points").split(" ").map(point => point.split(",").map(Number));
  const away = ([x, y]) => Math.hypot(x - 180, y - 162);
  assert.ok(corners(".hexa-goal").every(point => Math.abs(away(point) - 100) < 0.2));
  corners(".hexa-area").forEach((point, index) => assert.ok(Math.abs(away(point) - 100 * fakeRecord().axes[index].ratio) < 0.2, String(index)));
  assert.ok(view.body.querySelector(".student-note").textContent.includes("실제 학적 정보가 아니에요"));
});

test("아이콘은 닿으면 목록의 줄과 함께 밝아지고, 누르면 그 요건의 설명이 나타났다가 다시 누르면 사라진다", async () => {
  const view = app();
  await view.open("record");
  const nodes = view.body.querySelectorAll(".hexa-node"), rows = view.body.querySelectorAll(".hexa-row"), detail = view.body.querySelector(".hexa-detail");
  view.page.send(nodes[2], "pointerenter");
  assert.deepEqual([nodes[2].classList.contains("lit"), rows[2].classList.contains("lit")], [true, true]);
  view.page.send(nodes[2], "pointerleave");
  view.page.send(rows[4], "pointerenter");
  assert.deepEqual([nodes[2].classList.contains("lit"), nodes[4].classList.contains("lit")], [false, true]);
  nodes[0].focus();
  assert.equal(rows[0].classList.contains("lit"), true);
  assert.equal(detail.children.length, 0);
  nodes[2].click();
  assert.equal(detail.getAttribute("aria-live"), "polite");
  assert.equal(detail.querySelector(".record-need-head").textContent, "전공필수2과목 부족");
  assert.equal(detail.querySelector("a").getAttribute("href"), "https://cs.kumoh.ac.kr/ce/sub0501.do");
  assert.equal(detail.querySelectorAll(".record-need").length, 1);
  // 채운 요건을 누르면 채웠다는 것을 보인다. 눌린 아이콘은 늘 하나다.
  nodes[0].click();
  assert.equal(detail.querySelector(".record-need-head").textContent, "총학점충족");
  assert.deepEqual(nodes.map(node => node.getAttribute("aria-pressed")), ["true", "false", "false", "false", "false", "false"]);
  nodes[0].click();
  assert.equal(detail.children.length, 0);
  assert.ok(nodes.every(node => node.getAttribute("aria-pressed") === "false"));
});

test("요건 수가 달라도 꼭짓점을 고르게 놓는다", async () => {
  for (const count of [3, 5]) {
    const view = app({ record: fakeRecord({ axes: fakeRecord().axes.slice(0, count) }) });
    await view.open("record");
    assert.equal(view.body.querySelectorAll(".hexa-node").length, count);
    assert.equal(view.body.querySelector(".hexa-goal").getAttribute("points").split(" ").length, count);
  }
});

// --- 성적 -------------------------------------------------------------------------------------

test("성적은 학기별 평점평균의 선 그래프와 학기마다 들은 과목이고, 최근 학기부터 펼쳐 둔다", async () => {
  const view = app();
  await view.open("grades");
  assert.deepEqual(texts(view.body.querySelectorAll(".grade-facts dd")), ["1.87 / 4.50", "58 / 130"]);
  const spots = view.body.querySelectorAll(".grade-spot"), terms = view.body.querySelectorAll(".grade-term");
  // 점마다 학기, 평점평균, 학점을 글로도 알린다. 학사경고를 받은 학기는 그렇게 적는다.
  assert.deepEqual(spots.map(spot => spot.getAttribute("aria-label")), ["2099학년도 1학기 · 3.00 · 6학점", "2099학년도 2학기 · 1.90 · 3학점", "2100학년도 1학기 · 1.50 · 6학점 · 학사경고"]);
  assert.deepEqual(texts(view.body.querySelectorAll(".grade-value")), ["1.50"]);
  assert.deepEqual(terms.map(term => [term.querySelector("strong").textContent, term.open]), [["2100학년도 1학기", true], ["2099학년도 2학기", false], ["2099학년도 1학기", false]]);
  assert.deepEqual(terms.map(term => term.querySelector("summary").textContent), ["2100학년도 1학기1.50 · 6학점학사경고", "2099학년도 2학기1.90 · 3학점", "2099학년도 1학기3.00 · 6학점"]);
  // 그래프의 점은 평점평균이 높을수록 위에 있고, 점선은 학사경고 기준이다.
  const dots = view.body.querySelectorAll(".grade-dot").map(dot => Number(dot.getAttribute("cy"))), floor = Number(view.body.querySelector(".grade-floor").getAttribute("y1"));
  assert.ok(dots[0] < dots[1] && dots[1] < floor && floor < dots[2]);
  // 재수강으로 취소된 성적과 재수강한 성적을 가려 적는다.
  const rows = terms[1].querySelectorAll("tr");
  assert.deepEqual(texts(terms[1].querySelectorAll("tr")), ["과목구분학점성적", "가상 실험 XX0011전공필수3F 재수강으로 취소", "가상 응용 XX0012전공필수3C0"]);
  assert.ok(rows[1].classList.contains("replaced"));
  assert.ok(terms[0].querySelectorAll("tr")[1].textContent.includes("재수강"));
});

test("그래프의 점은 가리키거나 초점을 두면 설명이 뜨고, 누르면 그 학기의 과목이 펼쳐진다", async () => {
  const view = app();
  await view.open("grades");
  const [first] = view.body.querySelectorAll(".grade-spot"), tip = view.body.querySelector(".grade-tip");
  assert.equal(tip.hidden, true);
  for (const [on, off] of [["pointerenter", "pointerleave"], ["focus", "blur"]]) {
    view.page.send(first, on);
    assert.deepEqual([tip.hidden, tip.textContent], [false, "2099학년도 1학기 · 3.00 · 6학점"]);
    view.page.send(first, off);
    assert.equal(tip.hidden, true);
  }
  first.click();
  const last = view.body.querySelectorAll(".grade-term").at(-1);
  assert.equal(last.open, true);
  assert.equal(view.focused, last.querySelector("summary"));
});

test("학기가 하나뿐이면 선 그래프 없이 과목만 보인다", async () => {
  const view = app({ record: fakeRecord({ terms: fakeRecord().terms.slice(0, 1) }) });
  await view.open("grades");
  assert.equal(view.body.querySelector(".grade-chart"), null);
  assert.equal(view.body.querySelectorAll(".grade-term").length, 1);
});

// --- 졸업 요건, 비교과 성향, 즐겨찾기 --------------------------------------------------------------

test("졸업 요건 화면은 부족한 요건을 보이고, 전체 진단 버튼은 판을 닫고 졸업 요건 진단 카드를 누른다", async () => {
  for (const chatting of [false, true]) {
    const view = app();
    if (chatting) { view.context.chatView = true; view.page.body.setAttribute("data-view", "chat"); }
    await view.open("needs");
    // 여기서는 학사경고를 한 줄로만 알린다.
    assert.equal(view.body.querySelector(".record-warning").children.length, 1);
    assert.equal(view.body.querySelectorAll(".record-need").length, 3);
    view.body.children.find(node => node.textContent === "전체 진단 보기").click();
    assert.equal(view.context.StudentPanel.isOpen(), false);
    // 채팅 화면에서는 첫 화면으로 돌아간 다음에 카드를 누른다.
    if (chatting) { assert.equal(view.card.clicks, 0); assert.deepEqual(view.calls, [["setChatView", false]]); view.page.flush(); }
    assert.equal(view.card.clicks, 1);
  }
});

test("즐겨찾기 화면은 이 브라우저에 적어 둔 공지만 읽고, 지도로 가는 버튼은 지도 제목에 초점을 둔다", async () => {
  const view = app({ saved: { [STARS]: JSON.stringify([starred(1), { ...starred(2), url: "https://example.invalid/" }, starred(3), "글"]) } });
  await view.open("stars");
  assert.equal(view.title.textContent, "즐겨찾기한 공지");
  assert.equal(view.body.querySelectorAll(".related-notices").length, 2);
  // 서버에는 아무것도 묻지 않는다. 앞의 한 번은 프로필 버튼이 받은 학생 기록이다.
  assert.deepEqual(view.requests, ["/api/v1/student-record?student_id=demo-d08"]);
  view.body.children.at(-1).click();
  assert.equal(view.map.scrolls, 1);
  assert.equal(view.focused, view.mapTitle);
  for (const saved of [{}, { [STARS]: "깨진 글" }, { [STARS]: "{}" }]) {
    const empty = app({ saved });
    await empty.open("stars");
    assert.deepEqual(texts(empty.body.children), ["즐겨찾기한 공지가 없어요.", "공지 지도에서 고르기"]);
  }
});

test("위의 아이콘 줄로 다섯 화면을 오가고, 지금 화면만 눌린 모양이다", async () => {
  const view = app();
  await view.open("record");
  const tabs = view.panel.querySelectorAll(".student-tab");
  assert.deepEqual(tabs.map(tab => tab.getAttribute("aria-label")), ["학적 정보", "성적", "졸업 요건", "비교과 성향", "즐겨찾기한 공지"]);
  const titles = [];
  for (const tab of tabs) {
    view.body.scrollTop = 300;
    tab.click();
    await settled();
    titles.push(view.title.textContent);
    if (tab !== tabs[0]) assert.equal(view.body.scrollTop, 0);
    assert.deepEqual(tabs.filter(each => each.getAttribute("aria-pressed") === "true"), [tab]);
  }
  assert.deepEqual(titles, ["학적 정보", "성적", "졸업 요건", "비교과 성향", "즐겨찾기한 공지"]);
  // 모르는 화면을 열라고 하면 학적 정보를 연다.
  await view.open("없는 화면");
  assert.equal(view.title.textContent, "학적 정보");
});

// --- 판 여닫기 --------------------------------------------------------------------------------

test("판은 열면 제목에, 닫으면 연 버튼에 초점을 두고 닫힌 뒤에는 화면에서 사라진다", async () => {
  for (const leave of [view => view.panel.querySelector(".screen-back").click(), view => view.key("Escape")]) {
    const view = app();
    view.button.focus();
    await view.open("record", view.button);
    assert.equal(view.panel.hidden, false);
    assert.equal(view.page.body.getAttribute("data-student-panel"), "open");
    assert.equal(view.focused, view.title);
    leave(view);
    assert.equal(view.focused, view.button);
    assert.equal(view.page.body.hasAttribute("data-student-panel"), false);
    // 옆으로 미끄러져 나가는 동안은 보이고, 다 나가면 숨는다.
    assert.equal(view.panel.hidden, false);
    view.page.tick(400);
    assert.equal(view.panel.hidden, true);
    assert.equal(view.body.children.length, 0);
  }
  const still = app({ reduced: true });
  await still.open("record");
  still.context.StudentPanel.close();
  assert.equal(still.panel.hidden, true);
});

test("닫히는 동안 다시 열면 숨지 않는다", async () => {
  const view = app();
  await view.open("record");
  view.context.StudentPanel.close();
  view.page.tick(100);
  await view.open("grades");
  // 곧바로 또 닫아도 먼저 닫을 때 건 시계가 판을 일찍 숨기지 않는다.
  view.page.tick(100);
  view.context.StudentPanel.close();
  view.page.tick(200);
  assert.equal(view.panel.hidden, false);
  view.page.tick(200);
  assert.equal(view.panel.hidden, true);
  await view.open("grades");
  view.page.tick(1000);
  assert.equal(view.panel.hidden, false);
  assert.equal(view.title.textContent, "성적");
});

test("좁은 화면에서는 판이 대화 상자가 되어 뒤 화면을 막고, 넓은 화면에서는 가린 테크모만 막는다", async () => {
  const narrow = app({ width: 390, height: 844 });
  await narrow.open("record", narrow.button);
  assert.deepEqual([narrow.panel.getAttribute("role"), narrow.panel.getAttribute("aria-modal")], ["dialog", "true"]);
  assert.ok(narrow.main.children.every(node => node === narrow.panel || node.inert));
  narrow.key("Escape");
  assert.ok(narrow.main.children.every(node => !node.inert));
  assert.equal(narrow.focused, narrow.button);

  const wide = app();
  await wide.open("record");
  assert.equal(wide.panel.getAttribute("role"), null);
  assert.deepEqual(wide.main.children.filter(node => node.inert), [wide.pet]);
  // 창을 좁히면 뒤 화면까지 막고, 다시 넓히면 푼다.
  wide.page.resize(800);
  assert.equal(wide.band.inert, true);
  wide.page.resize(1440);
  assert.equal(wide.band.inert, false);
  wide.context.StudentPanel.close();
  assert.equal(wide.pet.inert, false);
  // 테크모를 다른 데로 옮겨 두었으면 막지 않는다.
  wide.pet.rect = box(20, 700, 140, 184);
  await wide.open("record");
  assert.equal(wide.pet.inert, false);
});

test("로그아웃하거나 사용법 안내를 열면 닫히고, 로그인하지 않았으면 열리지 않는다", async () => {
  const view = app();
  await view.open("record");
  view.guide.click();
  assert.equal(view.context.StudentPanel.isOpen(), false);
  await view.open("record");
  await view.change("student", { selectedStudent: null });
  assert.equal(view.context.StudentPanel.isOpen(), false);
  await view.open("record");
  assert.equal(view.context.StudentPanel.isOpen(), false);
});

test("화면 언어를 바꾸면 기록을 그 언어로 다시 받아 그리고, 먼저 보낸 요청의 늦은 답은 버린다", async () => {
  const view = app();
  await view.open("record");
  await view.change("lang", { uiLang: "en" });
  assert.ok(view.requests.includes("/api/v1/student-record?student_id=demo-d08&lang=en"));
  // 늦게 오는 답: 성적을 고른 뒤 바로 즐겨찾기로 옮겼으면 성적을 그리지 않는다.
  let release;
  view.store.wait = new Promise(resolve => { release = resolve; });
  await view.change("lang", { uiLang: "zh" });
  view.context.StudentPanel.open("grades");
  view.context.StudentPanel.open("stars");
  release();
  await settled();
  assert.equal(view.title.textContent, "즐겨찾기한 공지");
  assert.equal(view.body.querySelector(".grade-facts"), null);
});

test("기록을 받지 못하면 그렇다고 알리고, 다시 시도를 누르면 다시 받는다", async () => {
  const view = app({ record: null });
  await view.open("record");
  assert.equal(view.body.querySelector(".student-empty").textContent, "학적 정보를 불러오지 못했어요.");
  view.store.record = fakeRecord();
  view.body.querySelector(".retry").click();
  await settled();
  assert.equal(view.body.querySelectorAll(".hexa-node").length, 6);
  assert.equal(view.focused, view.title);
});

// --- 둥근 메뉴 --------------------------------------------------------------------------------

test("프로필 버튼은 로그아웃 앞에 서고, 학사경고 상태면 점과 이름으로 함께 알린다", async () => {
  const view = app();
  await settled();
  const identity = view.page.document.querySelector("#demo-identity");
  assert.deepEqual(identity.children.map(node => node.id || node.className), ["demo-person", "profile-button", "demo-logout"]);
  assert.equal(identity.hasAttribute("data-profile-ring"), true);
  assert.deepEqual([view.button.getAttribute("aria-haspopup"), view.button.getAttribute("aria-expanded"), view.button.getAttribute("aria-controls")], ["menu", "false", "profile-ring"]);
  assert.equal(view.button.getAttribute("aria-label"), "내 정보, 학사경고 있음");
  assert.equal(view.button.hasAttribute("data-warning"), true);
  view.store.record = fakeRecord({ profile: { ...fakeRecord().profile, id: "demo-d02" }, warning: { ...fakeRecord().warning, status: "past" } });
  await view.change("student", { selectedStudent: { id: "demo-d02" } });
  assert.equal(view.button.getAttribute("aria-label"), "내 정보");
  assert.equal(view.button.hasAttribute("data-warning"), false);
});

test("누르면 여섯 아이콘이 버튼 둘레에 고르게 뜨고 첫 아이콘에 초점이 간다", async () => {
  const view = app();
  await settled();
  view.button.click();
  assert.deepEqual([view.ring.hidden, view.ring.getAttribute("role"), view.button.getAttribute("aria-expanded")], [false, "menu", "true"]);
  const items = view.ring.querySelectorAll(".ring-item");
  assert.deepEqual(texts(items), ["학적 정보", "성적", "졸업 요건", "비교과 성향", "즐겨찾기 공지", "로그아웃"]);
  assert.ok(items.every(item => item.getAttribute("role") === "menuitem" && item.tabIndex === -1));
  assert.equal(view.focused, items[0]);
  // 아이콘은 가운데에서 같은 거리에 있고, 가운데 원에는 이름과 학년이 있다.
  for (const item of items) assert.ok(Math.abs(Math.hypot(...["--ring-dx", "--ring-dy"].map(name => Number.parseFloat(item.style.values.get(name)))) - 112) < 1);
  assert.equal(view.ring.querySelector(".ring-hub").textContent, "가상 학생 T082학년 2학기까지 이수");
  view.button.click();
  assert.equal(view.ring.inert, true);
  assert.equal(view.focused, view.button);
  view.page.tick(300);
  assert.equal(view.ring.hidden, true);
});

test("고리는 머리글을 가리지 않고 화면 밖으로 나가지 않으며, 작은 화면에서는 줄어든다", async () => {
  for (const [width, height, scale] of [[1440, 900, "1"], [390, 844, "1"], [360, 740, "1"], [320, 568, "0.9"], [844, 300, "0.85"]]) {
    const view = app({ width, height });
    view.button.click();
    const value = name => Number.parseFloat(view.ring.style.values.get(name)), room = 168 * value("--ring-scale");
    assert.equal(view.ring.style.values.get("--ring-scale"), scale, `${width}×${height}`);
    const x = value("--ring-x"), y = value("--ring-y");
    // 반올림한 값이라 1px까지는 봐준다.
    assert.ok(x - room >= 7 && x + room <= width - 7, `${width}: ${x}`);
    assert.ok(y - room >= 7 && y + room <= height - 7, `${height}: ${y}`);
    if (height > 500) assert.ok(y - room >= 76 + 7, `${width}×${height}: 머리글 아래`);
  }
});

test("고리는 방향키로 돌고, Home·End로 끝까지 가며, Esc와 Tab으로 닫힌다", async () => {
  const view = app();
  view.button.focus();
  view.key("ArrowDown");
  const items = view.ring.querySelectorAll(".ring-item");
  assert.equal(view.focused, items[0]);
  for (const [key, index] of [["ArrowRight", 1], ["ArrowDown", 2], ["ArrowLeft", 1], ["ArrowUp", 0], ["ArrowUp", 5], ["ArrowRight", 0], ["End", 5], ["Home", 0]]) {
    assert.equal(view.key(key).defaultPrevented, true, key);
    assert.equal(view.focused, items[index], key);
  }
  view.key("Escape");
  assert.equal(view.focused, view.button);
  assert.equal(view.button.getAttribute("aria-expanded"), "false");
  // 위쪽 화살표로 열면 마지막 아이콘부터다. Tab은 막지 않고 버튼으로 돌려놓아 거기서 다음 칸으로 간다.
  view.key("ArrowUp");
  assert.equal(view.focused, items[5]);
  assert.equal(view.key("Tab").defaultPrevented, false);
  assert.equal(view.focused, view.button);
  // 누르고 있어 되풀이되는 Enter는 메뉴를 여닫거나 고르지 않는다.
  assert.equal(view.key("Enter", { repeat: true }).defaultPrevented, true);
});

test("아이콘을 고르면 고리가 닫히고 그 화면이 오른쪽 판에 열리며, 판을 닫으면 프로필 버튼으로 돌아온다", async () => {
  for (const [id, title] of [["record", "학적 정보"], ["grades", "성적"], ["needs", "졸업 요건"], ["kinds", "비교과 성향"], ["stars", "즐겨찾기한 공지"]]) {
    const view = app();
    view.button.click();
    view.item(id).click();
    await settled();
    assert.equal(view.button.getAttribute("aria-expanded"), "false");
    assert.equal(view.title.textContent, title);
    assert.equal(view.focused, view.title);
    view.key("Escape");
    assert.equal(view.focused, view.button, id);
  }
  const view = app();
  view.button.click();
  view.item("leave").click();
  assert.equal(view.logout.clicks, 1);
  // 닫히는 중인 고리의 아이콘은 눌러도 아무 일이 없다.
  view.item("leave").click();
  assert.equal(view.logout.clicks, 1);
});

test("고리 밖이나 가운데 원을 누르면 닫히고, 화면이 바뀌거나 서랍이 열리거나 로그아웃하거나 문서가 움직여도 닫힌다", () => {
  const closes = {
    "고리 밖": view => view.page.send(view.map, "pointerdown"),
    "가운데 원": view => view.page.send(view.ring.querySelector(".ring-hub"), "pointerdown"),
    "채팅 화면": view => { view.page.body.setAttribute("data-view", "chat"); view.page.flush(); },
    "대화 서랍": view => { view.page.body.setAttribute("data-conversation-drawer", "open"); view.page.flush(); },
    "로그인 화면": view => { view.main.hidden = true; view.page.flush(); },
    "뒤로 가기": view => view.page.emit("popstate"),
    "문서 스크롤": view => { view.button.rect = box(1250, -40, 44, 44); view.page.scroll(view.main); },
  };
  for (const [name, close] of Object.entries(closes)) {
    const view = app();
    view.button.click();
    close(view);
    assert.equal(view.button.getAttribute("aria-expanded"), "false", name);
  }
  // 아이콘을 누르는 동안과 버튼이 제자리에 있는 작은 스크롤에서는 닫히지 않는다.
  const view = app();
  view.button.click();
  view.page.send(view.item("grades"), "pointerdown");
  view.page.scroll(view.main);
  assert.equal(view.button.getAttribute("aria-expanded"), "true");
  // 서랍이 열려 있거나 로그인하지 않았으면 고리가 뜨지 않는다.
  const drawer = app();
  drawer.page.body.setAttribute("data-conversation-drawer", "open");
  drawer.button.click();
  const visitor = app({ student: null });
  visitor.button.click();
  for (const each of [drawer, visitor]) assert.equal(each.ring.hidden, true);
});

// --- 모양의 약속 --------------------------------------------------------------------------------

function rule(selector, source = styles) {
  const found = [...source.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter(([, names]) => names.split(/,(?![^(]*\))/).some(name => name.trim() === selector));
  assert.ok(found.length > 0, selector);
  return found.map(([, , body]) => body).join(";");
}
const size = (selector, name) => Number(new RegExp(`(?:^|[;\\s])${name}:\\s*(-?[\\d.]+)px`).exec(rule(selector))?.[1]);
function block(header) {
  const start = styles.indexOf("{", styles.indexOf(header));
  let depth = 0;
  for (let index = start; index < styles.length; index++) {
    if (styles[index] === "{") depth++;
    if (styles[index] === "}" && --depth === 0) return styles.slice(start + 1, index);
  }
  throw new Error(header);
}

test("누르는 것은 모두 손가락으로 누를 만큼 크고, 손가락으로 쓰는 화면에서는 아이콘의 이름이 처음부터 보인다", () => {
  for (const [selector, name, least] of [[".profile-button", "width", 44], [".profile-button", "height", 44], [".ring-item", "--ring-size", 44], [".student-tab", "min-width", 44], [".student-tab", "height", 44],
    [".hexa-node", "min-width", 44], [".hexa-node", "height", 44], [".record-link", "min-height", 44], [".kind-tile", "min-height", 44], [".grade-term summary", "min-height", 44], [".grade-spot", "width", 24]]) {
    assert.ok(size(selector, name) >= least, `${selector} ${name}`);
  }
  const touch = block("@media (hover: none), (pointer: coarse)");
  assert.match(rule(".ring-item .ring-name", touch), /opacity: 1/);
});

test("움직임 줄이기에서는 전환을 모두 끄고, 투명 줄이기에서는 고리의 유리를 불투명하게 한다", () => {
  const moving = [...styles.slice(0, styles.indexOf("@media (prefers-reduced-motion: reduce)")).matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter(([, , body]) => /(?:^|[;\s])transition:/.test(body)).flatMap(([, names]) => names.split(",").map(name => name.trim()));
  const still = block("@media (prefers-reduced-motion: reduce)").split("{")[0].split(",").map(name => name.trim());
  assert.ok(moving.length >= 10);
  assert.deepEqual(moving.filter(name => !still.includes(name)), []);
  assert.doesNotMatch(styles, /@keyframes|animation:/);
  assert.match(block("@media (prefers-reduced-transparency: reduce)"), /backdrop-filter: none/);
});

test("색은 chat.css의 이름표만 쓰고, 층의 높이는 메뉴 30, 판 25(좁은 화면 35)다", () => {
  assert.doesNotMatch(styles, /#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(|url\(/i);
  assert.match(rule(".profile-ring"), /z-index: 30/);
  assert.match(rule(".student-panel"), /z-index: 25[\s\S]*z-index: 35/);
  // 판은 뒤가 비치지 않는다(저장소 소유자 요청: 「불투명하게」).
  assert.match(rule(".student-panel"), /background: var\(--relief-surface\)/);
  assert.doesNotMatch(rule(".student-panel"), /opacity|backdrop-filter/);
});
