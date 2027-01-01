// 학생 기록 묶음(student-record.js) 검사: 기록 받기, 부족한 요건과 바로 가기 버튼, 학사경고, 비교과 성향.
// 채팅 답과 졸업·비교과 화면이 이 묶음을 쓰는 모습은 chat.js를 함께 실행해서 본다. 이름·숫자·공지는 모두 지어낸 것이다.
// 오른쪽 판과 둥근 메뉴는 student_panel.test.mjs가 본다. 실제 모양은 브라우저에서 따로 확인한다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";
import { fakePage, fakeRecord, settled } from "./fake_page.mjs";

const read = path => readFileSync(new URL(path, import.meta.url), "utf8");
const asset = name => read(`../../app/chat_web/assets/${name}`);
const script = asset("student-record.js"), notices = asset("related-notices.js"), chat = asset("chat.js"), html = read("../../app/chat_web/index.html");
const plain = value => JSON.parse(JSON.stringify(value));
const texts = nodes => nodes.map(node => node.textContent);
const KIND_KEY = "kumoh-activity-kinds:v1";

// 번호가 큰 공지가 더 새 공지다.
const kindNotice = number => ({ title: `가상 모집 공지 ${number}`, url: `https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?mode=view&articleNo=${number}`, board: "학사안내", writer: "가상 부서", posted_on: `2099-01-0${number}` });
const mobility = { label: "가상 모빌리티 학과", url: "https://mobility.kumoh.ac.kr/" };
const fakeKinds = () => ({ kinds: [
  { key: "major", label: "전공 역량", group: "purpose", office: { label: "가상 공학 부서", url: "https://abeek.kumoh.ac.kr/" }, notices: [kindNotice(4), kindNotice(1)] },
  { key: "career", label: "진로 탐색", group: "purpose", office: null, notices: [kindNotice(3)] },
  { key: "mind", label: "심리 안정", group: "purpose", office: { label: "학생상담센터", url: "https://consult.kumoh.ac.kr/" }, notices: [] },
  { key: "volunteer", label: "봉사", group: "purpose", office: null, notices: [] },
  { key: "car", label: "자동차·모빌리티", group: "field", office: mobility, notices: [kindNotice(5), kindNotice(4)] },
  { key: "robot", label: "로보틱스", group: "field", office: mobility, notices: [] },
] });
const tile = (board, key) => board.querySelectorAll(".kind-tile").find(each => each.dataset.kind === key);
const pressed = board => board.querySelectorAll(".kind-tile").filter(each => each.getAttribute("aria-pressed") === "true").map(each => each.dataset.kind);
const found = board => board.querySelectorAll(".related-notices li").map(item => [item.querySelector(".notice-link").textContent.replace(/ \(.*$/, ""), texts(item.querySelectorAll(".notice-marks span"))]);
const places = board => board.querySelectorAll(".kind-places .record-link").map(link => [link.textContent, link.getAttribute("href")]);

// 묶음을 새 화면에 싣는다. 받은 요청은 적어 두고 serve가 돌려주는 값을 서버 답으로 쓴다. null이면 실패한 요청이다.
function load({ serve = () => null, saved = {}, page = fakePage() } = {}) {
  const requests = [], storage = new Map(Object.entries(saved));
  const context = createContext({
    ...page.globals,
    fetch: async (path, options) => {
      requests.push({ path, options });
      const value = serve(path);
      return { ok: value !== null, status: value === null ? 500 : 200, json: async () => value };
    },
    localStorage: { getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, String(value)), removeItem: key => storage.delete(key) },
  });
  runInContext(notices, context);
  runInContext(script, context);
  const words = [];
  const kit = context.StudentRecord.kit({
    doc: page.document,
    say: (line, values = {}) => { words.push(line); return line.replace(/\{(\w+)\}/g, (_, name) => values[name]); },
    link: (url, label, hint) => { const node = page.make("a", {}, label); node.setAttribute("href", url); node.setAttribute("title", hint); return node; },
    course: each => page.make("li", { className: "course" }, each.name),
    lang: () => context.lang ?? "ko",
  });
  return { page, context, requests, storage, kit, words, Records: context.StudentRecord };
}
const show = (tools, node) => { tools.page.body.append(node); return node; };

// --- 받기 ------------------------------------------------------------------------------------

test("기록은 시연 학생 일곱의 것만, 화면 언어를 붙여 한 번씩 받는다", async () => {
  const tools = load({ serve: path => { const record = fakeRecord(); record.profile.id = /student_id=([\w-]+)/.exec(path)[1]; return record; } });
  for (const id of ["demo-d02", "demo-d08"]) assert.equal((await tools.Records.load(id)).profile.id, id);
  await tools.Records.load("demo-d08", "ko");
  await tools.Records.load("demo-d08", "zh");
  assert.deepEqual(tools.requests.map(each => each.path), ["/api/v1/student-record?student_id=demo-d02", "/api/v1/student-record?student_id=demo-d08", "/api/v1/student-record?student_id=demo-d08&lang=zh"]);
  // 시연 학생이 아니면 서버에 묻지도 않는다. 학번처럼 보이는 글도 주소에 실리지 않는다.
  for (const id of ["demo-d01", "demo-d09", "20990008", "", null, undefined, 8]) assert.equal(await tools.Records.load(id), null, String(id));
  assert.equal(tools.requests.length, 3);
});

test("받지 못했거나 모양이 어긋난 기록은 null이고, 다음에 다시 받는다", async () => {
  const answers = [null, "글", { ...fakeRecord(), axes: [] }, { ...fakeRecord(), warning: null }, { ...fakeRecord(), profile: { ...fakeRecord().profile, id: "demo-d02" } },
    { ...fakeRecord(), profile: { ...fakeRecord().profile, is_fictional: false } }, fakeRecord()];
  let turn = 0;
  const tools = load({ serve: () => answers[turn++] });
  for (let index = 0; index < answers.length - 1; index++) assert.equal(await tools.Records.load("demo-d08"), null, String(index));
  assert.equal((await tools.Records.load("demo-d08")).profile.label, "가상 학생 T08");
  assert.equal(turn, answers.length);
});

test("채팅 답에서 남기는 것은 주제와 학교 사이트 버튼뿐이다", () => {
  const { Records } = load();
  const record = { student_id: "demo-d08", topic: "graduation", headline: "가상", shortages: [{ key: "gpa" }], basis: [{}], actions: [
    { key: "biskit", label: "  BISKIT 찾기  ", url: "https://biskit.kumoh.ac.kr/", extra: "덤" },
    { key: "biskit", label: "같은 버튼", url: "https://biskit.kumoh.ac.kr/" },
    { key: "unknown", label: "모르는 버튼", url: "https://biskit.kumoh.ac.kr/" },
    { key: "counseling_center", label: "바깥 주소", url: "https://kumoh.ac.kr.example.invalid/" },
    { key: "department_notices", label: "", url: "https://cs.kumoh.ac.kr/" },
  ] };
  assert.deepEqual(plain(Records.clean(record)), { topic: "graduation", actions: [{ key: "biskit", label: "BISKIT 찾기", url: "https://biskit.kumoh.ac.kr/" }] });
  for (const value of [null, undefined, "graduation", 7, {}, { topic: "unknown" }]) assert.equal(Records.clean(value), null);
  // 다르게 읽힐 수 있는 주소는 모두 버린다.
  for (const url of ["http://biskit.kumoh.ac.kr/", "https://biskit.kumoh.ac.kr@example.invalid/", "https://user@biskit.kumoh.ac.kr/", "https://biskit.kumoh.ac.kr:8443/", "https://biskit.kumoh.ac.kr/ 가상", "https://biskit.kumoh.ac.kr\\example.invalid", "javascript:alert(1)", null]) {
    assert.deepEqual(plain(Records.clean({ topic: "graduation", actions: [{ key: "biskit", label: "가상", url }] }).actions), [], String(url));
  }
});

test("주제, 버튼, 비교과 갈래의 이름은 서버가 쓰는 이름과 같다", () => {
  const list = name => [...new RegExp(`const ${name} = \\[([^\\]]*)\\]`).exec(script)[1].matchAll(/"([\w-]+)"/g)].map(match => match[1]);
  const python = path => read(`../../app/${path}`);
  const kinds = [...python("services/activity_kinds.py").matchAll(/^ {4}Kind\("(\w+)", "/gm)].map(match => match[1]);
  assert.ok(kinds.length > 3);
  assert.deepEqual(list("KINDS"), kinds);
  const topics = /RecordTopic = Literal\[([^\]]*)\]/.exec(python("schemas/student_record.py"))[1];
  assert.deepEqual([...script.matchAll(/\["(\w+)", "(?:needs|kinds|grades|record)"\]/g)].map(match => match[1]).sort(), [...topics.matchAll(/"(\w+)"/g)].map(match => match[1]).sort());
  for (const key of list("ACTIONS")) assert.ok(python("services/student_record.py").includes(`"${key}": (`), key);
});

// --- 부족한 요건 -------------------------------------------------------------------------------

test("부족한 요건마다 얼마나 모자란지, 어떻게 채우는지, 무엇을 들을지, 어디로 갈지를 차례로 보인다", async () => {
  const tools = load({ serve: () => fakeRecord() });
  const record = await tools.Records.load("demo-d08");
  const box = show(tools, tools.kit.needs(record));
  assert.equal(box.querySelector("h3").textContent, "졸업까지 부족한 요건 3가지");
  const [major, extra, gpa] = box.querySelectorAll(".record-need");
  assert.deepEqual(major.children.map(node => node.className), ["record-need-head", "record-meter short", "record-how", "record-parts", "course-list", "record-link"]);
  assert.equal(major.querySelector(".record-need-head").textContent, "전공필수2과목 부족");
  assert.equal(major.querySelector(".record-amount").textContent, "4/6과목");
  // 이미 채운 세부 항목은 할 일이 아니므로 빠진다.
  assert.deepEqual(texts(major.querySelectorAll(".record-parts li")), ["가상 남은 항목2과목 부족1/3과목"]);
  // 세부 항목에도 큰 항목과 같은 막대가 있다(2027-01-01: 취업진로에는 막대가 있는데 그 안의 진로상담은 글자뿐이었다).
  const row = major.querySelector(".record-parts li");
  assert.deepEqual(row.children.map(node => node.className), ["", "record-missing", "record-meter short"]);
  assert.equal(row.querySelector(".record-bar").children[0].style.values?.["--record-ratio"] ?? row.querySelector(".record-bar").children[0].style.getPropertyValue?.("--record-ratio"), "33.3%");
  assert.deepEqual(texts(major.querySelectorAll(".course")), ["가상 자료구조다음 학기 신청 가능", "가상 운영체제"]);
  // 전공필수가 모자라면 학과 공지로, 비교과가 모자라면 BISKIT으로 바로 간다(저장소 소유자 요청, 2026-12-27).
  assert.deepEqual([major, extra].map(node => node.querySelector("a").getAttribute("href")), ["https://cs.kumoh.ac.kr/ce/sub0501.do", "https://biskit.kumoh.ac.kr/"]);
  assert.equal(gpa.querySelector("a"), null);
  // 모자란 양을 숫자로 셀 수 없으면 숫자 대신 그렇다고 적는다.
  assert.equal(gpa.querySelector(".record-missing").textContent, "아직 채우지 못함");
  // 과목 목록이 있는 칸만 한 줄을 다 쓴다.
  assert.deepEqual([major, extra, gpa].map(node => node.classList.contains("wide")), [true, false, false]);
  // 막대는 같은 말을 숫자로 옆에 적으므로 낭독기에 들리지 않는다. 길이는 0과 100% 사이다.
  for (const bar of box.querySelectorAll(".record-bar")) {
    assert.equal(bar.getAttribute("aria-hidden"), "true");
    const ratio = Number.parseFloat(bar.children[0].style.values.get("--record-ratio"));
    assert.ok(ratio >= 0 && ratio <= 100);
  }
  assert.equal(box.querySelector(".record-met").textContent, "충족 총학점 · 전공 · 교양");
  assert.equal(box.querySelector(".record-unchecked h4").textContent, "이 기록만으로 알 수 없는 요건 2가지");
  assert.deepEqual(texts(box.querySelectorAll(".record-unchecked li")), ["졸업논문 가상 사유입니다.", "취업진로교육 가상 사유입니다."]);
});

test("모자란 요건이 없으면 없다고 적고, 채운 요건과 알 수 없는 요건만 남긴다", async () => {
  const tools = load({ serve: () => fakeRecord({ shortages: [], unchecked: [] }) });
  const box = show(tools, tools.kit.needs(await tools.Records.load("demo-d08")));
  assert.equal(box.querySelector("h3").textContent, "부족한 졸업 요건이 없어요");
  assert.equal(box.querySelectorAll(".record-need").length, 0);
  assert.equal(box.querySelector(".record-unchecked"), null);
});

test("학사경고는 지금 상태면 할 일과 상담센터 버튼까지, 지난 일이면 한 줄과 까닭만, 받은 적이 없으면 아무것도 보이지 않는다", async () => {
  const tools = load({ serve: () => fakeRecord() });
  const record = await tools.Records.load("demo-d08");
  const box = show(tools, tools.kit.warning(record));
  assert.equal(box.querySelector("h3").textContent, "학사경고 지금 학사경고 상태입니다.");
  assert.deepEqual(texts(box.querySelectorAll("li")), ["가상 상담을 받아야 합니다.", "가상 수강신청이 제한됩니다."]);
  assert.equal(box.querySelector("a").getAttribute("href"), "https://consult.kumoh.ac.kr/");
  assert.ok(box.classList.contains("current"));
  assert.equal(tools.kit.warning(record, true).children.length, 1);
  const past = tools.kit.warning({ ...record, warning: { ...record.warning, status: "past", steps: ["가상 까닭입니다."] } });
  assert.equal(past.querySelector("a"), null);
  assert.equal(past.classList.contains("current"), false);
  assert.deepEqual(texts(past.querySelectorAll("li")), ["가상 까닭입니다."]);
  for (const status of ["none", undefined, "가상"]) assert.equal(tools.kit.warning({ ...record, warning: { ...record.warning, status } }), null);
});

test("비교과 점수 칸은 모자라면 채우는 방법을, 다 채웠으면 채웠다는 표시를 보이고 어느 쪽이든 BISKIT으로 갈 수 있다", async () => {
  const tools = load({ serve: () => fakeRecord() });
  const record = await tools.Records.load("demo-d08");
  const short = show(tools, tools.kit.mileage(record));
  assert.equal(short.querySelector("h3").textContent, "비교과 마일리지 120점 부족");
  assert.equal(short.querySelector(".record-how").textContent, "BISKIT에서 프로그램을 찾아 신청하면 됩니다.");
  assert.equal(short.querySelector("a").textContent, "BISKIT에서 비교과 찾기");
  // 다 채운 학생의 기록에는 BISKIT 버튼이 오지 않는다. 그때는 화면이 정해 둔 주소로 만든다.
  const full = tools.kit.mileage({ ...record, shortages: [], actions: [] });
  assert.equal(full.querySelector("h3").textContent, "비교과 마일리지 충족");
  assert.equal(full.querySelector(".record-how"), null);
  assert.deepEqual([full.querySelector("a").textContent, full.querySelector("a").getAttribute("href")], ["BISKIT 열기", "https://biskit.kumoh.ac.kr/"]);
  assert.equal(tools.kit.mileage({ ...record, axes: record.axes.filter(each => each.key !== "extracurricular") }), null);
});

// --- 비교과 성향 -------------------------------------------------------------------------------

test("고른 비교과 갈래는 이 브라우저에만 적고 서버로 보내지 않는다", async () => {
  const tools = load({ serve: fakeKinds });
  const board = show(tools, tools.kit.kinds());
  assert.equal(board.querySelector(".kind-wait").textContent, "불러오는 중…");
  await settled();
  // 고르기 전에는 결과도 갈 곳도 없다.
  assert.deepEqual([pressed(board), board.querySelector(".kind-results").children.length], [[], 0]);
  const mind = tile(board, "mind");
  mind.focus();
  mind.click();
  // 고르는 동안 칸을 새로 만들지 않으므로 키보드 초점이 그대로 있다.
  assert.equal(tools.page.document.activeElement, mind);
  assert.equal(tile(board, "mind"), mind);
  tile(board, "car").click();
  tile(board, "major").click();
  // 고른 차례와 상관없이 정해진 차례로 적는다.
  assert.deepEqual(JSON.parse(tools.storage.get(KIND_KEY)), ["major", "mind", "car"]);
  assert.deepEqual(pressed(board), ["major", "mind", "car"]);
  mind.click();
  tile(board, "car").click();
  assert.deepEqual(JSON.parse(tools.storage.get(KIND_KEY)), ["major"]);
  // 요청은 모든 갈래를 받는 주소 하나뿐이다. 주소에도 본문에도 고른 갈래가 없다.
  assert.deepEqual(tools.requests.map(each => [each.path, each.options.method, each.options.body]), [["/api/v1/activity-kinds", undefined, undefined]]);
});

test("갈래의 이름은 어느 폭에서나 아이콘의 오른쪽에 온다", () => {
  const css = read("../../app/chat_web/assets/student.css").replace(/\/\*[\s\S]*?\*\//g, "");
  const base = /^\.kind-tile \{([\s\S]*?)\}/m.exec(css)[1];
  for (const rule of ["display: flex", "align-items: center", "justify-content: center"]) assert.ok(base.includes(rule), rule);
  // 세로로 쌓거나 다른 배치로 바꾸는 규칙이 없어야 한다(저장소 소유자 요청, 2026-12-29).
  const tiles = [...css.matchAll(/([^{}]*\.kind-tile\b[^{}]*)\{([^{}]*)\}/g)];
  assert.ok(tiles.length > 5);
  for (const [, selector, body] of tiles) assert.doesNotMatch(body, /flex-(?:direction|flow|wrap)|(?:^|[\s;])grid|display: (?!flex)/, selector.trim());
  // 칸 수는 판의 폭으로 정하고, 가장 좁을 때도 두 칸이다.
  assert.match(css, /\.kind-tiles \{ --kind-columns: 2; display: grid; grid-template-columns: repeat\(var\(--kind-columns\), minmax\(0, 1fr\)\);/);
});

test("갈래는 목적과 분야 두 묶음으로 서고, 칸마다 그림과 이름이 있다", async () => {
  const tools = load({ serve: fakeKinds });
  const board = show(tools, tools.kit.kinds());
  await settled();
  const groups = board.querySelectorAll(".kind-group");
  assert.deepEqual(groups.map(group => [group.getAttribute("role"), group.getAttribute("aria-label"), group.querySelector("h4").textContent]), [["group", "목적", "목적"], ["group", "분야", "분야"]]);
  assert.deepEqual(groups.map(group => texts(group.querySelectorAll(".kind-tile"))), [["전공 역량", "진로 탐색", "심리 안정", "봉사"], ["자동차·모빌리티", "로보틱스"]]);
  for (const each of board.querySelectorAll(".kind-tile")) {
    assert.equal(each.type, "button");
    // 그림은 뜻을 되풀이할 뿐이라 낭독기에 들리지 않는다.
    assert.equal(each.children[0].getAttribute("aria-hidden"), "true");
    assert.ok(each.children[0].children.length > 1, each.dataset.kind);
  }
  // 가운뎃점 뒤에서만 줄이 바뀐다.
  assert.deepEqual(tile(board, "car").querySelector(".kind-name").children.map(node => (typeof node === "string" ? node : node.tagName.toLowerCase())), ["자동차·", "wbr", "모빌리티"]);
  // 중국어는 낱말 사이에 빈칸이 없어 与 앞을 줄바꿈 자리로 알려 준다. 영어는 빈칸이 있어 손대지 않는다.
  const labels = { career: "人工智能与软件", mind: "建筑·土木·环境", volunteer: "Cars and mobility" };
  const other = load({ serve: () => ({ kinds: fakeKinds().kinds.map(kind => ({ ...kind, label: labels[kind.key] ?? kind.label })) }) });
  const foreign = show(other, other.kit.kinds());
  await settled();
  const parts = key => tile(foreign, key).querySelector(".kind-name").children.map(node => (typeof node === "string" ? node : `<${node.tagName.toLowerCase()}>`)).join("");
  assert.deepEqual(Object.keys(labels).map(parts), ["人工智能<wbr>与软件", "建筑·<wbr>土木·<wbr>环境", "Cars and mobility"]);
  // 묶음을 적지 않는 예전 서버의 답은 목적 하나로 그린다.
  const old = load({ serve: () => ({ kinds: fakeKinds().kinds.map(({ group, ...kind }) => kind) }) });
  const single = show(old, old.kit.kinds());
  await settled();
  assert.deepEqual(single.querySelectorAll(".kind-group").map(group => [group.getAttribute("aria-label"), group.querySelectorAll(".kind-tile").length]), [["목적", 6]]);
});

test("그림은 모든 갈래에 하나씩 있다", () => {
  const drawn = [...script.matchAll(/^ {4}kind_(\w+): \[/gm)].map(match => match[1]);
  const listed = [.../const KINDS = \[([^\]]*)\]/.exec(script)[1].matchAll(/"(\w+)"/g)].map(match => match[1]);
  assert.deepEqual(drawn, listed);
  // 선 하나하나가 서로 다른 그림이다.
  const lines = [...script.matchAll(/^ {4}kind_\w+: (\[.*\]),$/gm)].map(match => match[1]);
  assert.equal(new Set(lines).size, listed.length);
});

test("맞는 공지는 새것부터 한 목록이고, 두 갈래에 맞는 공지는 한 번만 적고 이름표를 둘 단다", async () => {
  const tools = load({ serve: fakeKinds, saved: { [KIND_KEY]: JSON.stringify(["career", "major", "car", "없는 갈래"]) } });
  const board = show(tools, tools.kit.kinds());
  await settled();
  assert.deepEqual(pressed(board), ["major", "career", "car"]);
  assert.equal(board.querySelectorAll(".related-notices").length, 1);
  assert.deepEqual(found(board), [["가상 모집 공지 5", ["자동차·모빌리티"]], ["가상 모집 공지 4", ["전공 역량", "자동차·모빌리티"]], ["가상 모집 공지 3", ["진로 탐색"]], ["가상 모집 공지 1", ["전공 역량"]]]);
  // 맞는 공지가 모두 있으면 없다는 말은 없다.
  assert.equal(board.querySelector(".kind-none"), null);
  // 결과가 바뀌면 낭독기가 알린다.
  assert.equal(board.querySelector(".kind-results").getAttribute("aria-live"), "polite");
});

test("맞는 공지가 없는 갈래는 이름을 적고, 갈 곳은 겹치지 않게 한 줄로 모은다", async () => {
  const tools = load({ serve: fakeKinds, saved: { [KIND_KEY]: JSON.stringify(["mind", "volunteer", "car", "robot"]) } });
  const board = show(tools, tools.kit.kinds());
  await settled();
  assert.equal(board.querySelector(".kind-none").textContent, "맞는 새 공지 없음: 심리 안정, 봉사, 로보틱스");
  // 같은 학과가 가르치는 두 분야를 골라도 그 학과는 한 번만 나온다. BISKIT은 늘 마지막에 하나다.
  assert.deepEqual(places(board), [["학생상담센터", "https://consult.kumoh.ac.kr/"], ["가상 모빌리티 학과", mobility.url], ["BISKIT에서 찾기", "https://biskit.kumoh.ac.kr/"]]);
  // 담당 부서도 맞는 공지도 없는 갈래만 골라도 갈 곳은 있다.
  for (const key of ["mind", "car", "robot"]) tile(board, key).click();
  assert.deepEqual([board.querySelectorAll(".related-notices").length, places(board).map(([name]) => name)], [0, ["BISKIT에서 찾기"]]);
  tile(board, "volunteer").click();
  assert.equal(board.querySelector(".kind-results").children.length, 0);
});

test("두 화면에 함께 떠 있는 갈래 판은 한쪽에서 고르면 같이 바뀐다", async () => {
  const tools = load({ serve: fakeKinds });
  const [screen, panel] = [show(tools, tools.kit.kinds()), show(tools, tools.kit.kinds({ title: false }))];
  await settled();
  tile(panel, "career").click();
  for (const board of [screen, panel]) assert.deepEqual([pressed(board), found(board)], [["career"], [["가상 모집 공지 3", ["진로 탐색"]]]]);
  assert.equal(tools.requests.length, 1);
  // 오른쪽 판에는 위에 이미 제목이 있어 제목을 되풀이하지 않는다.
  assert.deepEqual([screen, panel].map(board => board.querySelectorAll("h3").length), [1, 0]);
});

test("갈래를 받지 못하면 다시 시도할 수 있고, 저장소를 못 쓰는 브라우저에서도 이 화면에서는 고를 수 있다", async () => {
  let ready = false;
  const tools = load({ serve: () => (ready ? fakeKinds() : null) });
  tools.context.localStorage.getItem = () => { throw new Error("막힌 저장소"); };
  tools.context.localStorage.setItem = () => { throw new Error("막힌 저장소"); };
  const board = show(tools, tools.kit.kinds());
  await settled();
  assert.equal(board.querySelector(".kind-wait").textContent, "비교과 갈래를 불러오지 못했어요.");
  ready = true;
  board.querySelector(".retry").click();
  await settled();
  tile(board, "volunteer").click();
  assert.deepEqual([pressed(board), board.querySelector(".kind-none").textContent], [["volunteer"], "맞는 새 공지 없음: 봉사"]);
});

test("화면 언어가 한국어가 아니면 갈래도 그 언어로 받고, 받은 공지는 5분이 지나면 다시 받는다", async () => {
  const tools = load({ serve: fakeKinds });
  tools.context.lang = "en";
  const clock = tools.context.clock = { now: 1_000_000 };
  runInContext("Date.now = () => clock.now", tools.context);
  for (const [wait, count] of [[0, 1], [299_000, 1], [1_000, 2]]) {
    clock.now += wait;
    show(tools, tools.kit.kinds());
    await settled();
    assert.equal(tools.requests.length, count, `${wait}`);
  }
  assert.ok(tools.requests.every(each => each.path === "/api/v1/activity-kinds?lang=en"));
});

// --- 채팅 답의 버튼 ------------------------------------------------------------------------------

test("채팅 답 아래에는 채우러 갈 학교 사이트와 내 학적 정보를 여는 버튼이 놓인다", () => {
  const tools = load(), opened = [];
  const row = topic => tools.kit.links(tools.Records.clean({ topic, actions: fakeRecord().actions }), view => opened.push(view));
  for (const [topic, view] of [["graduation", "needs"], ["credits", "needs"], ["required_courses", "needs"], ["extracurricular", "kinds"], ["grades", "grades"], ["warning", "record"]]) {
    const button = show(tools, row(topic)).querySelector("button");
    assert.equal(button.textContent, "내 학적 정보 보기");
    button.click();
    assert.equal(opened.at(-1), view, topic);
  }
  // 로그아웃한 뒤 다시 그린 대화에는 판을 여는 버튼이 없고, 갈 곳도 없으면 줄을 만들지 않는다.
  assert.equal(tools.kit.links({ topic: "graduation", actions: fakeRecord().actions }).querySelector("button"), null);
  assert.equal(tools.kit.links({ topic: "graduation", actions: [] }), null);
});

// --- chat.js와 함께 ----------------------------------------------------------------------------

// 문서의 머리말과 카드에서 필요한 것만 읽어 chat.js를 그대로 실행한다. 문서에 있는 요소는 처음 찾을 때 만든다.
function chatPage({ record = fakeRecord(), diagnosis = {}, width = 1200, panel = false, fail = false } = {}) {
  const page = fakePage(), found = new Map(), requests = [], storage = new Map();
  const cards = ["graduation", "biskit"].map(feature => { const node = page.make("button", { className: "card" }); node.dataset.feature = feature; return node; });
  const element = selector => {
    if (!found.has(selector)) { const node = page.make(selector === "#transcript" ? "section" : "div"); found.set(selector, node); page.body.append(node); }
    return found.get(selector);
  };
  page.document.querySelector = selector => (/^#[\w-]+$/.test(selector) && selector !== "#profile-button" ? element(selector) : null);
  page.document.querySelectorAll = selector => (selector === "[data-feature]" ? cards : []);
  page.document.createTextNode = value => String(value);
  element("#transcript").rect = { left: 0, top: 0, width, height: 800 };
  element("#empty").append(...cards);
  element("#transcript").append(element("#empty"));
  const localStorage = { getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, String(value)), removeItem: key => storage.delete(key) };
  const store = { record, wait: null };
  const context = createContext({
    ...page.globals, AbortController, AbortSignal, localStorage,
    fetch: async (path, options = {}) => {
      requests.push({ path, options });
      if (store.wait && path.startsWith("/api/v1/graduation-demo")) await store.wait(options);
      const bare = path.split("?")[0];
      const value = bare === "/api/v1/student-record" ? store.record : bare === "/api/v1/activity-kinds" ? fakeKinds()
        : bare === "/api/v1/graduation-demo" ? (fail ? null : {
          profile: { id: "demo-d08", label: "가상 학생 T08", department: "가상 전공", admission_year: 2099, admission_type: "가상 입학", track: "가상 과정", is_fictional: true },
          items: [{ id: "total_credits", label: "총학점", status: "met", current: 130, required: 130, shortfall: null, reason: null, basis: { applied_rule: "가상 기준", source_title: null, source_url: null, checked_on: null } }],
          ...diagnosis,
        }) : { students: [] };
      return { ok: value !== null, status: value === null ? 500 : 200, json: async () => value };
    },
  });
  Object.assign(context.window, { localStorage, navigator: { language: "ko" }, scrollTo() {} });
  if (panel) context.StudentPanel = { opened: [], open(view) { this.opened.push(view); } };
  runInContext(notices, context);
  runInContext(script, context);
  runInContext(chat, context, { filename: "chat.js" });
  const run = code => runInContext(code, context);
  run('selectStudent({ id: "demo-d08", label: "가상 학생 T08", scenario: "가상 상황", is_fictional: true }, { restored: true })');
  return { page, context, run, requests, store, storage, cards, transcript: element("#transcript"), empty: element("#empty"), status: element("#status"), language: lang => run(`applyLang(${JSON.stringify(lang)})`) };
}
const classes = node => node.children.map(child => child.className || child.tagName);
async function open(app, index = 0) { app.cards[index].focus(); app.cards[index].click(); await settled(); await settled(); }

test("졸업 화면은 학사경고와 부족한 요건을 맨 위에 두고, 다섯 칸 표는 자리가 넉넉할 때만 펼쳐 둔다", async () => {
  for (const [width, spread] of [[1200, true], [900, true], [899, false], [360, false]]) {
    const app = chatPage({ width });
    await open(app);
    const reply = app.transcript.querySelector(".reply");
    assert.deepEqual(classes(reply), ["record-warning current", "record-needs", "graduation-table", "notice"], `${width}px`);
    const table = reply.querySelector("details");
    assert.equal(table.open, spread, `${width}px`);
    assert.equal(table.querySelector("summary").textContent, "항목별 판정과 근거");
    assert.equal(table.querySelectorAll("table").length, 1);
  }
});

test("비교과 화면에는 비교과 점수와 관심 갈래만 보이고 졸업 표는 없다", async () => {
  const app = chatPage();
  await open(app, 1);
  const screen = app.transcript.querySelector(".feature-screen");
  assert.equal(screen.querySelector(".panel-title").textContent, "비교과 추천");
  assert.deepEqual(classes(screen.querySelector(".reply")), ["record-mileage", "kind-board"]);
  assert.equal(screen.querySelectorAll("table").length, 0);
});

test("기록을 받지 못하면 두 화면 모두 예전처럼 표를 그대로 보인다", async () => {
  for (const index of [0, 1]) {
    const app = chatPage({ record: null });
    await open(app, index);
    assert.deepEqual(classes(app.transcript.querySelector(".reply")), ["table-scroll", "notice"]);
  }
});

test("뒤로 버튼과 Esc는 화면을 닫고, 누른 카드로 초점을 돌려준다", async () => {
  for (const leave of [app => app.transcript.querySelector(".screen-back").click(), app => app.page.send(app.page.document.activeElement, "keydown", { key: "Escape" })]) {
    const app = chatPage();
    await open(app, 1);
    // 열면 초점은 화면의 제목으로 간다. 뒤로 버튼은 제목보다 앞에 있다.
    assert.equal(app.page.document.activeElement, app.transcript.querySelector(".panel-title"));
    assert.deepEqual(classes(app.transcript.querySelector(".panel-head")), ["screen-back", "panel-title"]);
    assert.equal(app.transcript.querySelector(".screen-back").textContent, "뒤로");
    leave(app);
    assert.deepEqual(app.transcript.children, [app.empty]);
    assert.equal(app.page.document.activeElement, app.cards[1]);
  }
});

test("받는 중에 뒤로 가면 요청을 끊고, 늦은 결과로 화면을 다시 그리지 않으며 다시 누를 수 있다", async () => {
  const app = chatPage();
  let cut = null;
  app.store.wait = options => new Promise((_, reject) => { cut = options.signal; options.signal.addEventListener("abort", () => reject(new Error("끊음"))); });
  app.cards[0].click();
  await settled();
  assert.equal(app.status.textContent, "졸업 요건 진단 결과를 불러오는 중…");
  app.transcript.querySelector(".screen-back").click();
  await settled(); await settled();
  assert.equal(cut.aborted, true);
  assert.deepEqual(app.transcript.children, [app.empty]);
  assert.equal(app.status.textContent, "");
  app.store.wait = null;
  await open(app);
  assert.equal(app.transcript.querySelectorAll(".record-needs").length, 1);
});

test("화면 언어를 바꾸면 기록과 결과를 그 언어로 다시 받아 같은 화면 안에 다시 그린다", async () => {
  const app = chatPage();
  await open(app);
  const screen = app.transcript.querySelector(".feature-screen");
  app.language("en");
  assert.equal(screen.querySelector(".screen-back").textContent, "Back");
  assert.equal(screen.querySelector(".panel-title").textContent, "Graduation check");
  await settled(); await settled();
  assert.equal(app.transcript.querySelector(".feature-screen"), screen);
  assert.ok(app.requests.some(each => each.path === "/api/v1/student-record?student_id=demo-d08&lang=en"));
  assert.equal(screen.querySelector(".record-needs h3").textContent, "Still needed to graduate 3");
});

test("내 기록으로 한 답은 버튼을 달고 저장하며, 저장한 대화를 다시 열어도 같은 버튼이 나온다", async () => {
  const app = chatPage({ panel: true });
  const saved = app.run(`cleanChatMessage(${JSON.stringify({ role: "answer", text: "가상 답", time: 1, sources: [], record: { student_id: "demo-d08", topic: "extracurricular", headline: "가상", shortages: [{}], actions: fakeRecord().actions } })})`);
  // 저장하는 것은 주제와 버튼뿐이다. 학생 번호와 부족한 양은 남기지 않는다.
  assert.deepEqual(Object.keys(plain(saved.record)), ["topic", "actions"]);
  app.context.saved = saved;
  app.context.spot = show({ page: app.page }, app.page.make("div"));
  app.run("appendStoredMessage(spot, saved)");
  // 학교 사이트 버튼은 새 탭에서 열린다는 것을 낭독기에도 알린다.
  const away = " (학교 사이트, 새 탭에서 열림)";
  assert.deepEqual(texts(app.context.spot.querySelector(".record-links").children), [`가상 전공 공지 보기${away}`, `BISKIT에서 비교과 찾기${away}`, `학생상담센터 열기${away}`, "내 학적 정보 보기"]);
  app.context.spot.querySelector(".record-links button").click();
  assert.deepEqual([...app.context.StudentPanel.opened], ["kinds"]);
});

test("질문을 보낼 때는 로그인했을 때만 학생을 함께 알린다", () => {
  assert.equal(chat.split("use_academic_data").length, 2);
  assert.match(chat, /use_academic_data: Boolean\(selectedStudent\), \.\.\.\(selectedStudent \? \{ student_id: selectedStudent\.id \} : \{\}\)/);
});

test("묶음은 chat.js보다 먼저 불리고, 문서의 글을 HTML로 넣는 길을 쓰지 않는다", () => {
  const at = name => html.indexOf(`/chat-assets/${name}`);
  assert.ok(at("related-notices.js") > 0 && at("related-notices.js") < at("student-record.js") && at("student-record.js") < at("chat.js"));
  assert.doesNotMatch(script, /innerHTML|outerHTML|insertAdjacentHTML|document\.write/);
});
