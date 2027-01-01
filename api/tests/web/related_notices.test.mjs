// 관련 공지 묶음(related-notices.js) 검사. 공지 제목·부서·주소는 모두 이 검사를 위해 지어낸 것이다.
// 대화 흐름 안에서의 동작(이어 묻기, 저장, 수정, 정지)은 chat_versions.test.mjs가 본다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const asset = name => readFileSync(new URL(`../../app/chat_web/assets/${name}`, import.meta.url), "utf8");
const script = asset("related-notices.js"), chat = asset("chat.js"), css = asset("chat.css");
const index = readFileSync(new URL("../../app/chat_web/index.html", import.meta.url), "utf8");
const hindi = asset("lang-hi.js");  // 힌디어 사전. 화면은 chat.js보다 먼저 받는다.
const ADDRESS = "/api/v1/notices/related";

const notice = (number, changes = {}) => ({
  id: `academic-${number}`, title: `가상 공지 ${number}`,
  url: `https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?mode=view&articleNo=${number}`,
  board: "학사안내", writer: "가상 학사팀", posted_on: "2099-01-04", ...changes,
});
const kept = (number, changes = {}) => { const { id, ...rest } = notice(number, changes); return rest; };
const plain = value => JSON.parse(JSON.stringify(value));

// 묶음을 새 화면에 싣는다. 받은 요청을 적어 두고, respond가 돌려주는 값을 서버 답으로 쓴다.
function load(respond = () => ({ ok: true, json: async () => ({ status: "ok", notices: [] }) }), extra = {}) {
  const requests = [];
  const context = {
    URL, AbortSignal, AbortController,
    fetch: async (path, options) => { requests.push({ path, options }); return respond(path, options); },
    ...extra,
  };
  runInNewContext(script, context);
  return { notices: context.RelatedNotices, requests };
}

class El {
  constructor(tag) { this.tag = tag; this.children = []; this.attributes = {}; this.className = ""; this.text = ""; this.heard = {}; this.ownerDocument = doc; }
  get classList() {
    const names = () => this.className.split(" ").filter(Boolean);
    return { contains: name => names().includes(name), add: name => { this.className = [...names(), name].join(" "); } };
  }
  addEventListener(type, run) { (this.heard[type] ??= []).push(run); }
  fire(type, event = {}) { for (const run of this.heard[type] ?? []) run({ type, ...event }); }
  get textContent() { return this.text + this.children.map(child => child.textContent).join(""); }
  set textContent(value) { this.text = String(value); }
  append(...nodes) { this.children.push(...nodes); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  all(tag) { return this.children.flatMap(child => [...(child.tag === tag ? [child] : []), ...child.all(tag)]); }
}
const doc = { createElement: tag => new El(tag) };

test("학교 공지 주소이고 모양이 맞는 항목만, 정해 둔 다섯 값으로 셋까지 남긴다", () => {
  const { notices } = load();
  assert.deepEqual(plain(notices.clean([notice(1), notice(2), notice(3), notice(4)])), [kept(1), kept(2), kept(3)]);
  assert.deepEqual(plain(notices.clean([notice(1, { title: "  가상 앞뒤 공백  ", extra: "가상 덤", body: "가상 본문" })])),
    [kept(1, { title: "가상 앞뒤 공백" })]);
  // 게시판과 부서가 없어도 제목·주소·날짜가 맞으면 남기고, 빈 글자로 둔다.
  assert.deepEqual(plain(notices.clean([notice(1, { board: undefined, writer: 7 })])), [kept(1, { board: "", writer: "" })]);
  assert.equal(notices.clean([notice(1, { title: "가".repeat(500) })])[0].title.length, 200);
  for (const value of [undefined, null, "가상", 7, {}, { 0: notice(1), length: 1 }]) assert.deepEqual(plain(notices.clean(value)), []);
});

test("학교 사이트가 아니거나 다르게 읽힐 수 있는 주소, 날짜·제목이 틀린 항목은 버린다", () => {
  const { notices } = load();
  const bad = [
    null, "가상", 7, [],
    notice(1, { title: "" }), notice(1, { title: "   " }), notice(1, { title: 7 }),
    notice(1, { posted_on: "2099-1-4" }), notice(1, { posted_on: "어제" }), notice(1, { posted_on: 20990104 }),
    ...[
      "http://www.kumoh.ac.kr/ko/a.do", "https://kumoh.ac.kr/ko/a.do", "https://www.kumoh.ac.kr.example.invalid/a.do",
      "https://www.kumoh.ac.kr@example.invalid/a.do", "https://www.kumoh.ac.kr:8443/a.do", "https://example.invalid/https://www.kumoh.ac.kr/",
      "https://www.kumoh.ac.kr/ko/a.do 가상", "https://www.kumoh.ac.kr/ko/a\n.do", "https://www.kumoh.ac.kr/\\example.invalid",
      "HTTPS://WWW.KUMOH.AC.KR/ko/a.do", "javascript:alert(1)", "//www.kumoh.ac.kr/ko/a.do", "", null, undefined, 7,
    ].map(url => notice(1, { url })),
  ];
  for (const item of bad) assert.deepEqual(plain(notices.clean([item])), [], JSON.stringify(item));
  assert.deepEqual(plain(notices.clean([...bad, notice(9)])), [kept(9)]);
});

test("질문은 본문(JSON)에만 싣고 받은 목록은 같은 검사를 거친다", async () => {
  const page = load(() => ({ ok: true, json: async () => ({ status: "ok", fetched_at: "2099-01-01T03:00:00Z",
    notices: [notice(1), notice(2, { url: "https://example.invalid/a" })] }) }));
  assert.deepEqual(plain(await page.notices.find("  가상 휴학 질문  ")), [kept(1)]);
  assert.equal(page.requests.length, 1);
  const [{ path, options }] = page.requests;
  assert.equal(path, ADDRESS);
  assert.equal(path.includes("?"), false);
  assert.equal(options.method, "POST");
  assert.deepEqual(plain(options.headers), { "Content-Type": "application/json" });
  assert.deepEqual(JSON.parse(options.body), { question: "가상 휴학 질문" });
  // 이전 목록(stale)도 보여 준다. 목록이 없다는 답(unavailable)과 모르는 상태는 비운다.
  for (const [status, count] of [["ok", 1], ["stale", 1], ["unavailable", 0], ["fresh", 0], [undefined, 0]]) {
    const other = load(() => ({ ok: true, json: async () => ({ status, notices: [notice(1)] }) }));
    assert.equal((await other.notices.find("가상 질문")).length, count, String(status));
  }
});

test("긴 질문은 앞의 500자만 보내고, 빈 질문과 학번처럼 보이는 숫자가 든 질문은 보내지 않는다", async () => {
  const page = load();
  await page.notices.find("가".repeat(700));
  assert.equal(JSON.parse(page.requests[0].options.body).question.length, 500);
  for (const question of ["", "   ", null, undefined, 7, "가상 20990002 질문", "학번 2099000212 휴학"]) {
    assert.deepEqual(plain(await page.notices.find(question)), [], String(question));
  }
  assert.equal(page.requests.length, 1);
  // 일곱 자리 이하나 열한 자리 이상의 숫자, 연도는 보낸다(대화 저장과 같은 기준).
  await page.notices.find("가상 2099학년도 1학기 휴학");
  assert.equal(page.requests.length, 2);
});

test("요청이 실패하거나 답의 모양이 다르면 빈 목록으로 끝나고 오류를 던지지 않는다", async () => {
  const responses = [
    () => { throw new TypeError("가상 연결 실패"); },
    () => Promise.reject(new DOMException("가상 시간 초과", "TimeoutError")),
    () => ({ ok: false, status: 500, json: async () => ({ status: "ok", notices: [notice(1)] }) }),
    () => ({ ok: true, json: async () => { throw new SyntaxError("가상 깨진 본문"); } }),
    () => ({ ok: true, json: async () => null }),
    () => ({ ok: true, json: async () => [notice(1)] }),
    () => ({ ok: true, json: async () => ({ status: "ok" }) }),
    () => ({ ok: true, json: async () => ({ status: "ok", notices: "가상" }) }),
    () => ({}),
  ];
  for (const [position, respond] of responses.entries()) {
    assert.deepEqual(plain(await load(respond).notices.find("가상 질문")), [], String(position));
  }
  // 요청 함수가 없는 화면에서도 던지지 않는다.
  assert.deepEqual(plain(await load(undefined, { fetch: undefined }).notices.find("가상 질문")), []);
});

test("정지 신호와 4초 시간 제한을 함께 걸고, 묶는 함수가 없으면 있는 쪽 하나만 건다", async () => {
  const page = load();
  const stop = new AbortController();
  await page.notices.find("가상 질문", stop.signal);
  const { signal } = page.requests[0].options;
  assert.equal(signal.aborted, false);
  stop.abort();
  assert.equal(signal.aborted, true);

  const waits = [];
  const timed = { aborted: false };
  const old = load(undefined, { AbortSignal: { timeout: ms => { waits.push(ms); return timed; } } });
  await old.notices.find("가상 질문");
  await old.notices.find("가상 질문", stop.signal);
  assert.deepEqual(waits, [4000, 4000]);
  assert.equal(old.requests[0].options.signal, timed);
  assert.equal(old.requests[1].options.signal, stop.signal);
  const bare = load(undefined, { AbortSignal: undefined });
  await bare.notices.find("가상 질문");
  assert.equal(bare.requests[0].options.signal, undefined);
});

test("공지 칸은 제목 링크와 게시판·부서·날짜를 요소로만 만들고, 링크는 새 탭에서 연다", () => {
  const { notices } = load();
  const block = notices.block([notice(1, { title: "가상 <b>굵은</b> 공지" }), notice(2)], doc);
  assert.equal(block.tag, "section");
  assert.equal(block.className, "related-notices");
  assert.deepEqual(block.children.map(child => child.tag), ["h3", "ul"]);
  assert.equal(block.children[0].textContent, "관련 공지");
  const items = block.all("li");
  assert.equal(items.length, 2);
  const [link, facts] = items[0].children;
  assert.equal(link.tag, "a");
  assert.equal(link.className, "source-link notice-link");
  assert.deepEqual([link.attributes.href, link.target, link.rel], [notice(1).url, "_blank", "noopener noreferrer"]);
  // 제목에 태그가 섞여 있어도 글자로만 보인다. 낭독기에는 학교 공지이고 새 탭에서 열린다는 말이 덧붙는다.
  assert.deepEqual(link.children.map(child => [child.tag, child.className, child.textContent]),
    [["span", "", "가상 <b>굵은</b> 공지"], ["span", "sr-only", " (학교 공지, 새 탭에서 열림)"]]);
  assert.equal(link.children[0].attributes.lang, undefined);
  assert.equal(facts.className, "notice-facts");
  assert.deepEqual(facts.children.map(child => [child.tag, child.textContent]), [["span", "학사안내"], ["span", "가상 학사팀"], ["time", "2099-01-04"]]);
  assert.equal(facts.children[2].attributes.datetime, "2099-01-04");
  assert.doesNotMatch(script, /innerHTML|insertAdjacentHTML|outerHTML|document\.write|\beval\(/);
});

test("받은 목록을 그대로 넘겨도 쓸 수 없는 항목은 그리지 않고, 게시판·부서가 비면 날짜만 보인다", () => {
  const { notices } = load();
  const block = notices.block([notice(1, { url: "https://example.invalid/a" }), notice(2, { board: "", writer: "" })], doc);
  const items = block.all("li");
  assert.equal(items.length, 1);
  assert.deepEqual(items[0].children[1].children.map(child => child.tag), ["time"]);
});

test("한 번 연 공지는 보라색 표시가 붙고, 같은 공지를 적은 다른 칸과 다시 연 화면에서도 그렇다", () => {
  // 저장소 소유자 요청(2027-01-01): 이미 확인한 공지는 보라색으로.
  const kept = new Map(), localStorage = { getItem: key => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
  const { notices, requests } = load(undefined, { localStorage });
  const first = notices.block([notice(1), notice(2)], doc), second = notices.block([notice(1)], doc);
  const links = block => block.all("a"), purple = block => links(block).map(link => link.classList.contains("notice-seen"));
  assert.deepEqual([purple(first), purple(second)], [[false, false], [false]]);
  links(first)[0].fire("click");
  assert.deepEqual([purple(first), purple(second)], [[true, false], [true]]);
  // 색만으로 알리지 않는다. 낭독기에는 말로 덧붙이고, 여러 번 열어도 한 번만 붙는다.
  links(first)[0].fire("click");
  assert.equal(links(first)[0].textContent, "가상 공지 1 (학교 공지, 새 탭에서 열림) 열어 본 공지");
  // 가운데 단추로 새 탭에 연 것도 연 것이다. 오른쪽 단추는 메뉴만 연다.
  links(first)[1].fire("auxclick", { button: 2 }); assert.deepEqual(purple(first), [true, false]);
  links(first)[1].fire("auxclick", { button: 1 }); assert.deepEqual(purple(first), [true, true]);
  // 이 브라우저에 주소만 적고 서버로는 아무것도 보내지 않는다.
  assert.deepEqual([...kept], [["kumoh-notice-seen:v1", JSON.stringify([notice(2).url, notice(1).url])]]);
  assert.equal(requests.length, 0);
  const again = load(undefined, { localStorage }).notices, third = again.block([notice(3), notice(2), notice(1)], doc);
  assert.deepEqual(purple(third), [false, true, true]);
  // 탭을 둘 열어 두고 번갈아 열어도 서로 지우지 않는다.
  links(third)[0].fire("click"); links(notices.block([notice(4)], doc))[0].fire("click");
  assert.deepEqual(JSON.parse(kept.get("kumoh-notice-seen:v1")).sort(), [1, 2, 3, 4].map(number => notice(number).url).sort());
});

test("탭을 둘 열어 두면 다른 탭에서 연 공지도 바로 보라색이 되고, 300개가 차 있어도 방금 연 것은 지워지지 않는다", () => {
  const SEEN = "kumoh-notice-seen:v1";
  for (const filled of [0, 298, 299, 300]) {
    const kept = new Map([[SEEN, JSON.stringify(Array.from({ length: filled }, (_, index) => notice(1000 + index).url))]]);
    const localStorage = { getItem: key => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
    const tab = () => { const heard = []; return { heard, ...load(undefined, { localStorage, addEventListener: (type, run) => { if (type === "storage") heard.push(run); } }) }; };
    const mine = tab(), other = tab(), purple = link => link.classList.contains("notice-seen");
    const link = (where, number) => where.notices.block([notice(number)], doc).all("a")[0];
    const shown = link(mine, 2);
    link(other, 2).fire("click");
    for (const run of mine.heard) { run({ key: "kumoh-theme" }); assert.equal(purple(shown), false); run({ key: SEEN }); }
    assert.equal(purple(shown), true, `${filled}개: 벌써 그려 둔 줄`);
    assert.equal(purple(link(mine, 2)), true, `${filled}개: 새로 그린 줄`);
    // 알림을 받지 못한 탭이 다른 공지를 열어도, 방금 다른 탭에서 연 것은 남는다.
    link(other, 4).fire("click"); link(mine, 3).fire("click");
    const saved = JSON.parse(kept.get(SEEN));
    assert.deepEqual([2, 3, 4].map(number => saved.includes(notice(number).url)), [true, true, true], `${filled}개`);
    assert.equal(saved.length, Math.min(300, filled + 3));
  }
});

test("덧붙인 「열어 본 공지」에는 화면의 언어를 적는다. 한국어 제목의 링크 안에서도 그 언어로 읽힌다", () => {
  const { notices } = load(), link = new El("a"), page = { ...doc, documentElement: { getAttribute: name => name === "lang" ? "hi" : null } };
  link.ownerDocument = page; link.setAttribute("lang", "ko");
  notices.track(link, notice(1).url, () => "देखा हुआ नोटिस"); link.fire("click");
  assert.deepEqual([link.children.at(-1).textContent, link.children.at(-1).attributes.lang, link.attributes.lang], [" देखा हुआ नोटिस", "hi", "ko"]);
});

test("열어 본 공지는 300개까지만 적고, 적힌 것이 망가졌거나 적을 수 없어도 멈추지 않는다", () => {
  const kept = new Map(), localStorage = { getItem: key => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
  const { notices } = load(undefined, { localStorage });
  for (let number = 1; number <= 320; number++) notices.block([notice(number)], doc).all("a")[0].fire("click");
  const saved = JSON.parse(kept.get("kumoh-notice-seen:v1"));
  assert.deepEqual([saved.length, saved[0], saved.at(-1)], [300, notice(320).url, notice(21).url]);
  for (const broken of ["{", "null", "7", JSON.stringify([7, null, "https://example.invalid/", notice(1).url])]) {
    kept.set("kumoh-notice-seen:v1", broken);
    const link = load(undefined, { localStorage }).notices.block([notice(1)], doc).all("a")[0];
    assert.equal(link.classList.contains("notice-seen"), broken.startsWith("[7"), broken);
  }
  const closed = { get localStorage() { throw new Error("가상 막힘"); } }, blocked = load(undefined, {});
  Object.defineProperty(blocked, "closed", { value: closed });
  const link = blocked.notices.block([notice(5)], doc).all("a")[0];
  link.fire("click"); assert.equal(link.classList.contains("notice-seen"), true, "저장소가 없어도 이 화면에서는 이어진다");
  // 학교 공지가 아닌 주소는 적지 않는다.
  const other = new El("a"); blocked.notices.track(other, "https://example.invalid/a"); assert.deepEqual(other.heard, {});
});

test("열어 본 공지의 색은 두 테마에서 바탕과 4.5:1 이상이고, 지도의 제목과 답 아래의 제목이 같은 색을 쓴다", () => {
  const light = color => { const [r, g, b] = [1, 3, 5].map(at => parseInt(color.slice(at, at + 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const ratio = (a, b) => { const [high, low] = [light(a), light(b)].sort((x, y) => y - x); return (high + 0.05) / (low + 0.05); };
  const inks = [...css.matchAll(/--seen-ink: (#[0-9A-F]{6});/g)].map(match => match[1]);
  assert.equal(inks.length, 3); assert.equal(inks[1], inks[2], "고른 다크와 기기의 다크가 같다");
  for (const paper of ["#FFFFFF", "#F5F8FC", "#E6EFF7"]) assert.ok(ratio(inks[0], paper) >= 4.5, paper);
  for (const paper of ["#0B1626", "#13233A", "#1A2B44"]) assert.ok(ratio(inks[1], paper) >= 4.5, paper);
  assert.match(css, /a\.notice-seen\.notice-seen \{ color: var\(--seen-ink\); \}/);
  assert.equal(/notice-seen/.test(asset("campus-map.css")), false, "지도는 따로 색을 정하지 않는다");
});

test("다른 언어 화면에서는 문구와 게시판 이름만 옮기고, 학교가 쓴 제목과 부서에는 한국어 표시를 붙인다", () => {
  const { notices } = load();
  const words = { "관련 공지": "Related notices", "학교 공지": "School notice", "학사안내": "Academic notices",
    " ({context}, 새 탭에서 열림)": " ({context}, opens in a new tab)" };
  const block = notices.block([notice(1)], doc, { say: source => words[source] ?? source, lang: "en" });
  assert.equal(block.children[0].textContent, "Related notices");
  const [link, facts] = block.all("li")[0].children;
  assert.deepEqual(link.children.map(child => [child.textContent, child.attributes.lang]),
    [["가상 공지 1", "ko"], [" (School notice, opens in a new tab)", undefined]]);
  assert.deepEqual(facts.children.map(child => [child.textContent, child.attributes.lang]),
    [["Academic notices", undefined], ["가상 학사팀", "ko"], ["2099-01-04", undefined]]);
});

test("화면 문구와 세 게시판 이름은 영어·중국어·힌디어 사전에 있다", () => {
  const context = { window: {} };
  runInNewContext(`${hindi}\n${chat.slice(0, chat.indexOf("function trimConversations("))}\nglobalThis.words = uiText;`, context);
  for (const lang of ["en", "zh", "hi"]) {
    for (const source of ["관련 공지", "열어 본 공지", "학교 공지", "학사안내", "행사안내", "일반소식", " ({context}, 새 탭에서 열림)"]) {
      assert.ok(Object.hasOwn(context.words[lang], source), `${lang} ${source}`);
      assert.notEqual(context.words[lang][source], source);
    }
  }
});

test("화면은 이 묶음을 chat.js보다 먼저 받고, chat.js는 묶음이 없어도 멈추지 않게 부른다", () => {
  const tag = '<script src="/chat-assets/related-notices.js" defer></script>';
  assert.equal(index.split(tag).length, 2);
  assert.ok(index.indexOf(tag) < index.indexOf('<script src="/chat-assets/chat.js" defer></script>'));
  // 묶음을 찾을 때는 늘 「있으면」으로 부른다. 곧바로 부르는 곳은 공지를 이미 받은 뒤에만 쓰는 noticeBlock 하나다.
  const uses = chat.match(/globalThis\.RelatedNotices\??\.\w+/g);
  assert.deepEqual(uses.sort(), ["globalThis.RelatedNotices.block", "globalThis.RelatedNotices?.clean", "globalThis.RelatedNotices?.clean",
    "globalThis.RelatedNotices?.find"]);
  // 공지 요청은 이 묶음만 보낸다. chat.js는 그 주소를 모른다.
  assert.equal(chat.includes(ADDRESS), false);
  assert.equal(script.split(`"${ADDRESS}"`).length, 2);
});

test("공지 칸은 근거 상자와 같은 오목한 면이되 왼쪽 띠가 없고, 제목 링크의 누름 영역은 44px 이상이다", () => {
  const rule = selector => {
    const found = css.match(new RegExp(`(?:^|\\n)${selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")} \\{([^}]*)\\}`));
    assert.ok(found, selector);
    return found[1];
  };
  const box = rule(".related-notices");
  assert.match(box, /background: var\(--relief-surface\);/);
  assert.match(box, /box-shadow: var\(--deboss\);/);
  assert.match(box, /border: 1px solid var\(--content-line\);/);
  assert.match(box, /max-width: 670px;/);
  assert.doesNotMatch(box, /border-inline-start/);
  const link = rule(".related-notices .notice-link");
  assert.match(link, /min-height: 44px;/);
  assert.match(link, /word-break: keep-all;/);
  assert.match(link, /overflow-wrap: anywhere;/);
  assert.match(rule(".related-notices ul"), /list-style: none;/);
  assert.match(rule(".related-notices .notice-facts"), /color: var\(--muted\);/);
});

test("보류한 답이 공지를 가리키는 글은 네 언어 모두 서버 보류 문구의 첫 문장으로 시작하고, 공지 칸을 그 칸의 이름으로 부른다", () => {
  const stub = readFileSync(new URL("../../app/services/chat_stub.py", import.meta.url), "utf8");
  const context = { window: {} };
  runInNewContext(`${hindi}\n${chat.slice(0, chat.indexOf("function trimConversations("))}\nglobalThis.words = uiText;`, context);
  const source = chat.match(/\nconst HELD_WITH_NOTICES = "([^"\n]+)";\n/)[1];
  const refusal = {
    ko: stub.match(/\nUNANSWERABLE_TEXT = \(\n    "([^"\n]+)"\n\)/)[1],
    en: stub.match(/\n        "en": "([^"\n]+)",\n/)[1],
    zh: stub.match(/\n        "zh": "([^"\n]+)",\n/)[1],
    hi: stub.match(/\n        "hi": "([^"\n]+)",\n/)[1],
  };
  const { en, zh, hi } = context.words;
  const shown = { ko: source, en: en[source], zh: zh[source], hi: hi[source] };
  const heading = { ko: "관련 공지", en: en["관련 공지"], zh: zh["관련 공지"], hi: hi["관련 공지"] };
  for (const lang of ["ko", "en", "zh", "hi"]) {
    const first = refusal[lang].slice(0, refusal[lang].search(/[.。।]/) + 1);
    assert.ok(first.length > 10 && first.length < refusal[lang].length, lang);
    assert.equal(typeof shown[lang], "string", lang);
    assert.ok(shown[lang].startsWith(first), `${lang}: 첫 문장`);
    assert.notEqual(shown[lang], refusal[lang], lang);
    assert.ok(shown[lang].toLowerCase().includes(heading[lang].toLowerCase()), `${lang}: 칸 이름`);
    assert.equal(/[\n*_#`|<>]/.test(shown[lang]), false, `${lang}: 서식 기호 없음`);
  }
  // 사전에는 언어마다 한 줄씩만 있고, 화면이 이 글을 고르는 곳은 heldText 하나다.
  assert.equal(chat.split(`"${source}": "`).length - 1, 2);
  assert.equal(chat.split("t(HELD_WITH_NOTICES)").length - 1, 1);
  assert.match(chat, /\nfunction heldText\(text, notices\) \{\n  return notices\?\.length \? t\(HELD_WITH_NOTICES\) : text;\n\}\n/);
});
