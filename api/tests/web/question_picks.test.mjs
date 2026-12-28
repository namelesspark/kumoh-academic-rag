// 질문 추천 테스트. 브라우저와 서버를 띄우지 않고 가짜 화면 요소와 가짜 서버 응답으로 question-picks.js를 그대로 실행한다.
// 가짜 화면은 실제 브라우저의 세 가지를 흉내 낸다. 신호는 문서의 캡처 처리기가 먼저 받고 누른 곳에서 위로 올라간다.
// 숨었거나 잠긴 요소는 초점을 받지 않는다. 속성 변화 감시는 지켜보기로 한 것만 모아 두었다가 flush()를 부를 때 알린다.
// 어떤 질문을 누구에게 권하는지는 서버가 정하고 api/tests/test_question_picks.py가 확인한다.
// 네 언어와 좁은 화면에서 목록이 실제로 놓이는 모습은 브라우저에서 따로 확인한다. 학생과 기록은 모두 가상이다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8");
const source = read("assets/question-picks.js");
const styles = read("assets/composer.css");
const html = read("index.html");
const chat = read("assets/chat.js");
const hindi = read("assets/lang-hi.js");
const code = source.replace(/^\s*\/\/.*$/gm, "");
const strip = text => text.replace(/\/\*[\s\S]*?\*\//g, "");
const css = strip(styles);
const baseCss = strip(read("assets/chat.css"));

// 가상 학생 D08이 받는 질문의 모양. 급한 것부터 온다. 화면은 앞의 넷만 보인다.
const picks = [
  { id: "warning", question: "학사경고 받았는데 어떻게 해야 해?", reason: "학사경고 2회 연속", source: "record" },
  { id: "retake", question: "내가 재수강해야 하는 과목 있어?", reason: "F로 남은 필수 과목 2개", source: "record" },
  { id: "gpa", question: "내 평점평균 알려줘", reason: "졸업 기준보다 0.13 낮은 평점평균", source: "record" },
  { id: "next_term", question: "나 다음 학기에 뭐 들어야 해?", reason: "2월 15일 수강신청 시작", source: "record" },
  { id: "mileage", question: "나 비교과 마일리지 얼마나 부족해?", reason: "비교과 마일리지 880점 부족", source: "record" },
];
const guestPicks = [
  { id: "requirements", question: "졸업하려면 무엇을 채워야 해?", reason: null, source: "rule" },
  { id: "term_credits", question: "한 학기에 몇 학점까지 들을 수 있어?", reason: null, source: "rule" },
];
const student = { id: "demo-d08", label: "가상 학생 D08" };
const settle = async () => { for (let turn = 0; turn < 12; turn++) await Promise.resolve(); };

function picksPage({ width = 1440, height = 900, view = "chat", lang = "ko", who = student, touch = false, screenHidden = false, missing = [], visual = null,
  rowRect = { left: 352, top: 804, width: 736, height: 62 }, menuHeight = 255, answer = () => ({ picks }), messages = [], draft = "" } = {}) {
  const state = { focused: null }, documentListeners = [], windowListeners = [], visualListeners = [], observers = [], focusCalls = [], asked = [], opened = [], lookups = [];
  const changed = (target, name) => {
    for (const observer of observers) if (observer.watching.some(each => each.target === target && (!each.filter || each.filter.includes(name)))) observer.queue.push({ target, attributeName: name });
  };
  function fire(target, type, values = {}) {
    const event = { type, target, defaultPrevented: false, stopped: false, repeat: false,
      preventDefault() { event.defaultPrevented = true; }, stopPropagation() { event.stopped = true; }, ...values };
    for (const each of documentListeners) if (each.type === type && each.capture && !event.stopped) each.listener(event);
    for (let node = target; node instanceof El && !event.stopped; node = node.parent) for (const listener of node.listeners.get(type) ?? []) listener(event);
    if (!event.stopped) for (const each of documentListeners) if (each.type === type && !each.capture) each.listener(event);
    return event;
  }
  class El {
    #hidden = false;
    constructor(tag, ns = null) {
      Object.assign(this, { tag, ns, children: [], attributes: new Map(), listeners: new Map(), dataset: {}, className: "", id: "", textContent: "", parent: null,
        rect: null, type: "", tabIndex: 0, inert: false, disabled: false });
      const props = new Map();
      this.style = { props, setProperty: (name, value) => props.set(name, String(value)) };
    }
    get hidden() { return this.#hidden; }
    set hidden(value) { this.#hidden = Boolean(value); changed(this, "hidden"); }
    get firstChild() { return this.children[0] ?? null; }
    take(node) { if (node.parent) node.parent.children = node.parent.children.filter(child => child !== node); node.parent = this; }
    append(...nodes) { for (const node of nodes) { this.take(node); this.children.push(node); } }
    insertBefore(node, reference) { this.take(node); const at = this.children.indexOf(reference); if (at < 0) this.children.push(node); else this.children.splice(at, 0, node); }
    // 초점을 가진 요소가 문서에서 빠지면 브라우저는 초점을 body로 떨어뜨린다.
    replaceChildren(...nodes) {
      for (const child of this.children) child.parent = null;
      this.children = [];
      if (state.focused && !body.contains(state.focused)) state.focused = body;
      this.append(...nodes);
    }
    setAttribute(name, value) { this.attributes.set(name, String(value)); changed(this, name); }
    getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
    removeAttribute(name) { if (this.attributes.delete(name)) changed(this, name); }
    addEventListener(type, listener) { this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]); }
    contains(node) { for (let current = node; current; current = current.parent) if (current === this) return true; return false; }
    closest(selector) { for (let node = this; node; node = node.parent) if (`#${node.id}` === selector) return node; return null; }
    get shown() { for (let node = this; node; node = node.parent) if (node.hidden) return false; return true; }
    focus(options) {
      focusCalls.push({ target: this, options: options === undefined ? undefined : { ...options } });
      if (!this.disabled && this.shown && body.contains(this)) state.focused = this;
    }
    click() { if (!this.disabled) fire(this, "click"); }
    getBoundingClientRect() {
      const rect = (typeof this.rect === "function" ? this.rect() : this.rect) ?? { left: 0, top: 0, width: 0, height: 0 };
      return { ...rect, right: rect.left + rect.width, bottom: rect.top + rect.height };
    }
    all() { return this.children.flatMap(child => [child, ...child.all()]); }
  }
  const make = (tag, values = {}) => Object.assign(new El(tag), values);
  const body = make("body"), screen = make("div", { id: "main-screen" }), composer = make("form", { id: "composer" }), row = make("div", { className: "composer-row" });
  const photo = make("button", { id: "photo-attach" }), input = make("textarea", { id: "question", value: draft }), mode = make("button", { id: "ai-mode-button" }), send = make("button", { id: "send" });
  const caret = [];
  input.setSelectionRange = (from, to) => caret.push([from, to]);
  row.append(photo, input, mode, send);
  composer.append(row);
  screen.append(composer);
  body.append(screen);
  screen.hidden = screenHidden;
  body.setAttribute("data-view", view);
  row.rect = () => ({ ...rowRect });
  const document = {
    body,
    get activeElement() { return state.focused ?? body; },
    querySelector: selector => { lookups.push(selector); return missing.includes(selector) ? null : { ".composer-row": row, "#main-screen": screen }[selector] ?? null; },
    createElement: tag => new El(tag),
    createElementNS: (ns, tag) => new El(tag, ns),
    addEventListener: (type, listener, capture) => documentListeners.push({ type, listener, capture: capture === true || capture?.capture === true }),
  };
  const window = {
    innerWidth: width, innerHeight: height,
    matchMedia: query => ({ matches: query === "(pointer: coarse)" && touch }),
    addEventListener: (type, listener) => windowListeners.push({ type, listener }),
    visualViewport: visual ? { ...visual, addEventListener: (type, listener) => visualListeners.push({ type, listener }) } : undefined,
  };
  class Watcher {
    constructor(callback) { Object.assign(this, { callback, watching: [], queue: [] }); observers.push(this); }
    observe(target, options = {}) { this.watching.push({ target, filter: options.attributeFilter ?? null }); }
  }
  let updates = 0;
  const studentChanged = [], langChanged = [];
  const context = {
    document, window, MutationObserver: Watcher,
    AbortSignal: { timeout: ms => ({ ms }) },
    // chat.js가 만들어 둔 이름들. 보내기 버튼은 chat.js와 같이 칸에 글이 있을 때만 열린다.
    input, send, uiLang: lang, selectedStudent: who, requestedChatView: view === "chat", activeConversation: { messages },
    t: text => (context.uiLang === "ko" ? text : `${context.uiLang}:${text}`),
    withLang: (path, code) => (code === "ko" ? path : `${path}${path.includes("?") ? "&" : "?"}lang=${code}`),
    updateSend: () => { updates++; send.disabled = !input.value.trim() || context.busy === true; },
    openStudents: () => opened.push(true),
    onStudentChange: listener => studentChanged.push(listener), onLangChange: listener => langChanged.push(listener),
    fetch: async (url, options) => {
      asked.push({ url, options });
      const value = await answer({ url, count: asked.length });
      if (value instanceof Error) throw value;
      return value?.status ? { ok: false, status: value.status, json: async () => ({}) } : { ok: true, json: async () => value };
    },
  };
  context.updateSend();
  updates = 0;
  runInNewContext(source, context, { filename: "question-picks.js" });
  const button = row.children.find(node => node.id === "question-picks-button") ?? null;
  const menu = body.children.find(node => node.id === "question-picks") ?? null;
  // 버튼은 줄의 왼쪽 안에 9px 들어가 선다. 목록 상자의 폭은 composer.css의 식대로 센다. 숨긴 목록은 크기가 없다.
  if (button) button.rect = () => ({ left: rowRect.left + 9, top: rowRect.top + 9, width: 101, height: 44 });
  if (menu) menu.rect = () => (menu.hidden ? null : { left: 0, top: 0, height: menuHeight,
    width: Math.min(440, parseFloat(menu.style.props.get("--question-picks-width") ?? "440"), window.innerWidth - 16) });
  const items = () => menu.children.filter(node => node.className === "question-pick");
  const focusedNow = () => { if (state.focused && !state.focused.shown) state.focused = body; return state.focused ?? body; };
  const page = {
    state, context, document, window, body, screen, composer, row, photo, input, mode, send, button, menu, caret, focusCalls, asked, opened, lookups, rowRect, fire, items,
    listeners: { document: documentListeners, window: windowListeners, visual: visualListeners },
    updates: () => updates,
    ids: () => items().map(node => node.dataset.pick),
    item: id => items().find(node => node.dataset.pick === id),
    part: (item, name) => item.children.find(node => node.className === `question-pick-${name}`)?.textContent ?? null,
    note: () => menu.children.find(node => node.className === "question-picks-note")?.textContent ?? null,
    isOpen: () => { const expanded = button.getAttribute("aria-expanded") === "true"; assert.equal(menu.hidden, !expanded, "aria-expanded와 목록의 숨김이 어긋난다"); return expanded; },
    // 버튼을 눌러 목록이 다 그려질 때까지 기다린다. 마우스로 누르면 버튼이 초점을 받는다.
    open: async () => { button.click(); await settle(); },
    pick: async id => { page.item(id).click(); await settle(); },
    // 학생이 칸에 직접 쓴다.
    type: value => { input.value = value; context.updateSend(); },
    key: (key, values = {}) => fire(focusedNow(), "keydown", { key, ...values }),
    press: target => fire(target, "pointerdown"),
    spot: () => ({ x: menu.style.props.get("--question-picks-x"), y: menu.style.props.get("--question-picks-y"), side: menu.getAttribute("data-side") }),
    scroll: target => { for (const each of documentListeners) if (each.type === "scroll" && each.capture) each.listener({ type: "scroll", target }); },
    windowEvent: type => { for (const each of windowListeners) if (each.type === type) each.listener({ type }); },
    visualEvent: type => { for (const each of visualListeners) if (each.type === type) each.listener({ type }); },
    flush: () => { for (const observer of observers) if (observer.queue.length) observer.callback(observer.queue.splice(0), observer); focusedNow(); },
    login: async next => { context.selectedStudent = next; for (const listener of studentChanged) listener(next); await settle(); },
    language: async next => { context.uiLang = next; for (const listener of langChanged) listener(next); await settle(); },
  };
  return page;
}

// 주석을 뺀 CSS를 맨 바깥 규칙으로 나눈다. @media·@supports는 안쪽 규칙을 body에 그대로 담는다.
function topRules(text) {
  const rules = [];
  let depth = 0, start = 0, selector = "";
  for (let index = 0; index < text.length; index++) {
    if (text[index] === "{") {
      if (depth === 0) { selector = text.slice(start, index).trim(); start = index + 1; }
      depth++;
    } else if (text[index] === "}") {
      depth--;
      if (depth === 0) { rules.push({ selector, body: text.slice(start, index) }); start = index + 1; }
    }
  }
  return rules;
}
const everyRule = text => topRules(text).flatMap(each => (each.selector.startsWith("@") ? everyRule(each.body) : [each]));
const declarations = body => body.split(";").map(part => part.trim()).filter(Boolean).map(part => {
  const at = part.indexOf(":");
  return [part.slice(0, at).trim(), part.slice(at + 1).trim()];
});
const ruleOf = (text, selector) => Object.fromEntries(declarations(topRules(text).find(each => each.selector === selector)?.body ?? ""));

test("index.html은 chat.js 뒤에서 입력 줄 스타일과 질문 추천 스크립트를 한 번씩 부르고, 버튼과 목록은 적어 두지 않는다", () => {
  const head = /<head>[\s\S]*?<\/head>/.exec(html)?.[0] ?? "";
  const found = ["/chat-assets/chat.css", "/chat-assets/chat.js", "/chat-assets/composer.css", "/chat-assets/question-picks.js"].map(name => head.indexOf(name));
  assert.ok(found.every(index => index > 0) && found.every((index, i) => i === 0 || index > found[i - 1]), String(found));
  assert.match(head, /<link rel="stylesheet" href="\/chat-assets\/composer\.css">/);
  assert.match(head, /<script src="\/chat-assets\/question-picks\.js" defer><\/script>/);
  for (const name of ["composer.css", "question-picks.js"]) assert.equal(html.split(`/chat-assets/${name}`).length, 2, name);
  assert.doesNotMatch(html, /id="question-picks|class="picks-button/);
  // 더하기처럼 생긴 버튼에 졸업 요건 진단이 들어 있던 + 메뉴는 어디에도 남지 않는다(저장소 소유자 지적, 2026-12-28).
  assert.doesNotMatch(html + chat + hindi + styles + code, /quick-toggle|quick-menu|quick-actions|첨부·바로가기/);
});

test("입력 줄이나 본문 화면이 없는 문서에서는 아무것도 만들지 않고 서버에도 묻지 않는다", () => {
  for (const missing of [".composer-row", "#main-screen"]) {
    const page = picksPage({ missing: [missing] });
    assert.deepEqual([page.button, page.menu, page.asked.length, page.listeners.document.length, page.listeners.window.length], [null, null, 0, 0, 0], missing);
  }
});

test("「질문 추천」은 입력 줄 맨 앞에 서고, 그림만 두지 않고 이름을 늘 보이며, 사진 버튼은 줄에 그대로 있다", () => {
  const page = picksPage();
  assert.deepEqual(page.row.children.map(node => node.id), ["question-picks-button", "photo-attach", "question", "ai-mode-button", "send"]);
  assert.deepEqual([page.button.tag, page.button.type, page.button.className], ["button", "button", "picks-button"]);
  assert.deepEqual(["aria-haspopup", "aria-expanded", "aria-controls"].map(name => page.button.getAttribute(name)), ["menu", "false", "question-picks"]);
  const [drawing, name] = page.button.children;
  assert.deepEqual([drawing.tag, drawing.getAttribute("aria-hidden"), drawing.children.map(each => each.tag)], ["svg", "true", ["path", "path"]]);
  assert.deepEqual([name.className, name.textContent, page.button.getAttribute("aria-label")], ["picks-button-name", "질문 추천", null]);
  // 사진 버튼을 감추는 규칙은 어느 폭에도 없다.
  assert.ok(!everyRule(css).some(each => /#photo-attach|attach-button/.test(each.selector) && declarations(each.body).some(([property]) => ["display", "visibility"].includes(property))));
  // 목록은 body 바로 아래에 숨어 있다. 입력 줄을 감싸거나 덮지 않는다.
  assert.deepEqual([page.menu.parent, page.menu.hidden, page.menu.getAttribute("role"), page.menu.getAttribute("aria-label")], [page.body, true, "menu", "질문 추천"]);
});

test("본문 화면이 보이면 미리 받아 두어 누르는 순간 목록이 나오고, 같은 학생과 언어로는 다시 묻지 않는다", async () => {
  const page = picksPage({ screenHidden: true, who: null, answer: ({ url }) => ({ picks: url.includes("student_id") ? picks : guestPicks }) });
  await settle();
  assert.equal(page.asked.length, 0, "로그인 화면에서는 묻지 않는다");
  page.screen.hidden = false;
  page.flush();
  await settle();
  assert.deepEqual(page.asked.map(each => each.url), ["/api/v1/question-picks"]);
  assert.deepEqual([page.asked[0].options.headers.Accept, page.asked[0].options.signal.ms, page.asked[0].options.method], ["application/json", 6000, undefined]);
  // 받아 둔 것이 있으면 기다리는 글 없이 바로 그린다.
  page.button.click();
  assert.deepEqual([page.isOpen(), page.note(), page.ids()], [true, null, ["requirements", "term_credits", "login"]]);
  await page.open();
  await page.open();
  assert.equal(page.asked.length, 1);
  // 학생이 들어오면 그 학생의 것을 새로 받는다. 학생을 가리키는 값은 서버가 준 이름뿐이고 숫자나 질문 글은 주소에 넣지 않는다.
  await page.login({ id: "demo d/08" });
  await page.language("en");
  assert.deepEqual(page.asked.slice(1).map(each => each.url), ["/api/v1/question-picks?student_id=demo%20d%2F08", "/api/v1/question-picks?student_id=demo%20d%2F08&lang=en"]);
  await page.language("ko");
  assert.equal(page.asked.length, 3, "한 번 받은 언어로 돌아오면 다시 묻지 않는다");
});

test("받은 차례대로 앞의 넷을 까닭과 함께 보이고, 까닭은 고른 질문에 섞이지 않는다", async () => {
  const page = picksPage();
  await page.open();
  assert.deepEqual(page.ids(), ["warning", "retake", "gpa", "next_term"]);
  for (const [index, item] of page.items().entries()) {
    assert.deepEqual([page.part(item, "why"), page.part(item, "text")], [picks[index].reason, picks[index].question]);
    assert.deepEqual([item.tag, item.type, item.getAttribute("role"), item.tabIndex], ["button", "button", "menuitem", -1]);
    assert.equal(item.children.at(-1).getAttribute("aria-hidden"), "true");
  }
  await page.pick("gpa");
  assert.equal(page.input.value, picks[2].question);
  for (const each of picks) assert.ok(!page.input.value.includes(each.reason));
});

test("고르면 질문 칸에 적고 닫을 뿐 보내지 않으며, 이어서 고칠 수 있게 초점을 글 끝에 둔다", async () => {
  const page = picksPage();
  let sent = 0;
  for (const type of ["submit", "click"]) page.composer.addEventListener(type, event => { if (type === "submit" || event.target === page.send) sent++; });
  await page.open();
  await page.pick("warning");
  const { question } = picks[0];
  assert.deepEqual([page.input.value, page.isOpen(), page.state.focused, page.caret.at(-1), page.updates(), page.send.disabled],
    [question, false, page.input, [question.length, question.length], 1, false]);
  assert.deepEqual([sent, page.asked.length], [0, 1], "서버로 나가는 것은 처음에 목록을 받는 요청뿐이다");
  // 손가락으로 쓰는 화면에서는 자판이 올라와 적힌 글을 가리지 않게 보내기 버튼에 초점을 둔다.
  const phone = picksPage({ touch: true, width: 390, height: 844 });
  await phone.open();
  await phone.pick("warning");
  assert.deepEqual([phone.input.value, phone.state.focused, phone.caret.length], [question, phone.send, 0]);
  // 앞 답을 기다리는 중이라 보내기가 잠겨 있으면 칸에 둔다.
  const busy = picksPage({ touch: true });
  busy.context.busy = true;
  await busy.open();
  await busy.pick("warning");
  assert.deepEqual([busy.send.disabled, busy.state.focused], [true, busy.input]);
});

test("쓰던 글이 있을 때 고르면 그 글을 버리지 않고 목록에 「쓰던 질문」으로 남겨 되돌릴 수 있다", async () => {
  const page = picksPage({ draft: "  내가 쓰던 글  " });
  await page.open();
  assert.ok(!page.ids().includes("kept"), "아직 바꾸지 않은 글은 목록에 나오지 않는다");
  await page.pick("retake");
  await page.open();
  assert.deepEqual(page.ids(), ["warning", "retake", "gpa", "next_term", "kept"]);
  assert.deepEqual([page.part(page.item("kept"), "text"), page.part(page.item("kept"), "why")], ["내가 쓰던 글", "쓰던 질문"]);
  // 추천을 다른 추천으로 바꿔도 남는 것은 학생의 글이다. 추천 글은 쓰던 글로 치지 않는다.
  await page.pick("gpa");
  await page.open();
  assert.equal(page.part(page.item("kept"), "text"), "내가 쓰던 글");
  await page.pick("kept");
  assert.equal(page.input.value, "  내가 쓰던 글  ", "띄어쓰기까지 그대로 돌아온다");
  await page.open();
  assert.ok(!page.ids().includes("kept"));
  // 추천을 고쳐 쓴 글은 학생의 글이다.
  await page.pick("gpa");
  page.type("내 평점평균 알려줘, 전공만");
  await page.open();
  await page.pick("warning");
  await page.open();
  assert.equal(page.part(page.item("kept"), "text"), "내 평점평균 알려줘, 전공만");
});

test("이 대화에서 이미 물은 질문은 빼고 다음 것을 올리며, 첫 화면에서는 빼지 않고, 모두 물었으면 처음부터 보인다", async () => {
  const messages = [{ role: "question", text: `${picks[0].question} ` }, { role: "answer", text: picks[1].question }, { role: "question", text: picks[2].question }];
  const page = picksPage({ messages });
  await page.open();
  assert.deepEqual(page.ids(), ["retake", "next_term", "mileage"], "답에 같은 글이 있어도 물은 것이 아니다");
  const home = picksPage({ messages, view: "home" });
  await home.open();
  assert.deepEqual(home.ids(), ["warning", "retake", "gpa", "next_term"]);
  const all = picksPage({ messages: picks.map(each => ({ role: "question", text: each.question })) });
  await all.open();
  assert.deepEqual(all.ids(), ["warning", "retake", "gpa", "next_term"]);
});

test("로그인하지 않았으면 누구에게나 맞는 질문과 함께 로그인 버튼이 나오고, 누르면 학생 고르는 창이 열린다", async () => {
  const page = picksPage({ who: null, answer: () => ({ picks: guestPicks }) });
  await page.open();
  assert.deepEqual(page.menu.children.map(node => node.className), ["question-pick", "question-pick", "question-picks-rule", "question-pick"]);
  assert.equal(page.menu.children[2].getAttribute("role"), "separator");
  assert.deepEqual([page.part(page.item("login"), "text"), page.part(page.item("requirements"), "why")], ["로그인하고 내 기록으로 추천받기", null]);
  await page.pick("login");
  assert.deepEqual([page.opened.length, page.isOpen(), page.input.value], [1, false, ""]);
  // 로그인한 학생에게는 나오지 않는다.
  const member = picksPage();
  await member.open();
  assert.ok(!member.ids().includes("login"));
});

test("학생이 바뀌면 앞사람의 기록으로 적어 준 질문과 앞사람이 쓰던 글을 남기지 않고, 직접 쓴 글은 건드리지 않는다", async () => {
  const page = picksPage({ draft: "앞사람이 쓰던 글" });
  await page.open();
  await page.pick("warning");
  await page.login(null);
  assert.deepEqual([page.input.value, page.send.disabled], ["", true]);
  await page.open();
  assert.ok(!page.ids().includes("kept"));
  // 열린 채 바뀌면 닫는다.
  assert.equal(page.isOpen(), true);
  await page.login(student);
  assert.equal(page.isOpen(), false);
  // 적어 준 글을 고쳐 썼으면 학생의 글이다. 지우지 않는다.
  await page.open();
  await page.pick("gpa");
  page.type("내 평점평균 알려줘, 전공만");
  await page.login(null);
  assert.equal(page.input.value, "내 평점평균 알려줘, 전공만");
});

test("답이 늦으면 고르고 있다고 알렸다가 오는 대로 바꾸고, 그사이 닫았으면 늦게 온 답으로 다시 열거나 그리지 않는다", async () => {
  let release;
  const page = picksPage({ answer: () => new Promise(done => { release = () => done({ picks }); }) });
  await page.open();
  assert.deepEqual([page.isOpen(), page.note(), page.ids(), page.state.focused], [true, "질문을 고르고 있어요…", [], page.button]);
  assert.equal(page.menu.children[0].getAttribute("role"), "status");
  release();
  await settle();
  assert.deepEqual([page.note(), page.ids().length, page.state.focused], [null, 4, page.item("warning")]);
  const shut = picksPage({ answer: () => new Promise(done => { release = () => done({ picks }); }) });
  await shut.open();
  shut.key("Escape");
  release();
  await settle();
  assert.deepEqual([shut.isOpen(), shut.ids(), shut.state.focused], [false, [], shut.button]);
  // 기다리는 사이 학생이 다른 칸으로 옮겨 갔으면 초점을 빼앗지 않는다.
  const away = picksPage({ answer: () => new Promise(done => { release = () => done({ picks }); }) });
  await away.open();
  away.mode.focus();
  release();
  await settle();
  assert.deepEqual([away.ids().length, away.state.focused], [4, away.mode]);
});

test("받지 못했거나 모양이 틀린 답이면 까닭을 꾸미지 않고 가져오지 못했다고 알리며, 다시 시도하면 새로 받는다", async () => {
  const broken = [{ status: 500 }, { status: 404 }, new Error("끊김"), {}, { picks: "글" }, { picks: [] }, { picks: [{ id: "x", question: 3 }, null, { id: "y", question: "  " }] }, null];
  for (const value of broken) {
    let good = false;
    const page = picksPage({ answer: () => (good ? { picks } : value) });
    await page.open();
    assert.deepEqual([page.note(), page.ids()], ["추천 질문을 가져오지 못했어요", ["retry"]], JSON.stringify(value));
    assert.equal(page.part(page.item("retry"), "text"), "다시 시도");
    const before = page.asked.length;
    good = true;
    await page.pick("retry");
    assert.deepEqual([page.asked.length, page.isOpen(), page.ids().length, page.input.value], [before + 1, true, 4, ""]);
  }
  // 틀린 것이 섞여 있으면 바른 것만 보인다. 까닭이 글이 아니면 까닭 없이 보인다.
  const mixed = picksPage({ answer: () => ({ picks: [null, { id: "a", question: "물어볼 것", reason: 7 }, { question: "이름 없는 것", reason: " 까닭 " }] }) });
  await mixed.open();
  assert.deepEqual(mixed.items().map(item => [item.dataset.pick, mixed.part(item, "text"), mixed.part(item, "why")]), [["a", "물어볼 것", null], ["", "이름 없는 것", "까닭"]]);
});

test("목록의 왼쪽 선은 입력 줄에 맞추고, 줄 아래에 자리가 있으면 아래로, 없으면 위로 8px 떼어 연다", async () => {
  const chatView = picksPage();
  await chatView.open();
  assert.deepEqual(chatView.spot(), { x: "352px", y: `${804 - 255 - 8}px`, side: "above" });
  const home = picksPage({ view: "home", rowRect: { left: 180, top: 253, width: 1080, height: 62 } });
  await home.open();
  assert.deepEqual(home.spot(), { x: "180px", y: `${253 + 62 + 8}px`, side: "below" });
  // 짧은 목록은 줄 위에도 들어가지만 첫 화면에서는 아래로 연다. 위로 열면 제목과 머리글을 덮는다.
  const short = picksPage({ view: "home", rowRect: { left: 180, top: 253, width: 1080, height: 62 }, menuHeight: 194 });
  await short.open();
  assert.deepEqual(short.spot(), { x: "180px", y: `${253 + 62 + 8}px`, side: "below" });
  // 좁은 화면에서는 줄보다 넓어지지 않아 두 선이 줄과 맞는다.
  const phone = picksPage({ width: 390, height: 844, rowRect: { left: 20, top: 609, width: 350, height: 105 } });
  await phone.open();
  assert.equal(phone.menu.style.props.get("--question-picks-width"), "350px");
  assert.deepEqual(phone.spot(), { x: "20px", y: `${609 - 255 - 8}px`, side: "above" });
});

test("위아래 모두 모자라면 더 넓은 쪽으로 열고, 어느 때나 보이는 칸의 가장자리에서 8px 안에 둔다", async () => {
  const low = picksPage({ height: 400, rowRect: { left: 20, top: 200, width: 350, height: 60 }, width: 390, menuHeight: 300 });
  await low.open();
  assert.deepEqual(low.spot(), { x: "20px", y: "8px", side: "above" });
  const high = picksPage({ height: 400, rowRect: { left: 20, top: 100, width: 350, height: 60 }, width: 390, menuHeight: 300 });
  await high.open();
  assert.deepEqual(high.spot(), { x: "20px", y: `${400 - 300 - 8}px`, side: "below" });
  // 화면을 키워 보이는 칸이 창보다 작으면 그 칸 안에 둔다. 보이는 칸이 움직이면 다시 놓는다.
  const zoomed = picksPage({ visual: { offsetLeft: 300, offsetTop: 500, width: 720, height: 450 } });
  await zoomed.open();
  assert.deepEqual(zoomed.spot(), { x: "352px", y: "541px", side: "above" });
  zoomed.window.visualViewport.offsetLeft = 400;
  zoomed.visualEvent("scroll");
  assert.equal(zoomed.spot().x, "408px");
});

test("Esc와 Tab, 바깥 누름, 화면 이동은 목록만 닫고, 누른 자리의 일과 Tab의 차례는 막지 않는다", async () => {
  const page = picksPage();
  // Esc는 문서의 다른 Esc 처리기까지 올라가지 않는다. 초점은 버튼으로 돌아온다.
  await page.open();
  let event = page.key("Escape");
  assert.deepEqual([page.isOpen(), event.defaultPrevented, event.stopped, page.state.focused], [false, true, true, page.button]);
  await page.open();
  page.button.focus();
  event = page.key("Escape");
  assert.deepEqual([page.isOpen(), event.stopped], [false, true]);
  assert.equal(page.key("Escape").defaultPrevented, false, "닫힌 뒤의 Esc는 다른 곳이 쓴다");
  // Tab은 막지 않는다. 초점을 버튼에 돌려놓으면 브라우저가 거기서 다음 칸으로 옮긴다.
  await page.open();
  event = page.key("Tab");
  assert.deepEqual([page.isOpen(), event.defaultPrevented, page.state.focused], [false, false, page.button]);
  // 바깥을 누르면 닫는다. 목록 안과 버튼을 누른 것은 바깥이 아니다.
  await page.open();
  page.press(page.item("gpa"));
  page.press(page.button);
  assert.equal(page.isOpen(), true);
  assert.equal(page.press(page.input).defaultPrevented, false);
  assert.equal(page.isOpen(), false);
  for (const type of ["popstate", "hashchange"]) {
    await page.open();
    page.windowEvent(type);
    assert.equal(page.isOpen(), false, type);
  }
  // 첫 화면과 채팅이 바뀌거나, 대화 목록 서랍이 열리거나, 로그인 화면으로 나가면 닫는다.
  for (const change of [() => page.body.setAttribute("data-view", "home"), () => page.body.setAttribute("data-conversation-drawer", "open"), () => { page.screen.hidden = true; }]) {
    await page.open();
    assert.equal(page.isOpen(), true);
    change();
    page.flush();
    assert.equal(page.isOpen(), false, String(change));
    page.body.setAttribute("data-conversation-drawer", "closed");
    page.screen.hidden = false;
    page.flush();
  }
});

test("대화 목록 서랍이 본문을 막은 동안에는 열리지 않는다", async () => {
  const page = picksPage();
  page.body.setAttribute("data-conversation-drawer", "open");
  await page.open();
  assert.equal(page.isOpen(), false);
  page.body.setAttribute("data-conversation-drawer", "closed");
  page.composer.inert = true;
  await page.open();
  assert.equal(page.isOpen(), false);
  page.composer.inert = false;
  await page.open();
  assert.equal(page.isOpen(), true);
});

test("문서가 굴러 버튼이 옮겨 가면 닫고, 버튼이 제자리면 자리만 다시 잡으며, 목록 안을 굴리는 것은 상관하지 않는다", async () => {
  const page = picksPage();
  await page.open();
  page.scroll(page.menu);
  page.rowRect.top -= 1;
  page.scroll(page.document);
  assert.deepEqual([page.isOpen(), page.spot().y], [true, `${803 - 255 - 8}px`]);
  // 조금씩 밀려도 연 자리에서 1px 넘게 벗어나면 닫는다.
  page.rowRect.top -= 1;
  page.scroll(page.document);
  assert.equal(page.isOpen(), false);
  await page.open();
  page.window.innerHeight = 700;
  page.windowEvent("resize");
  assert.equal(page.isOpen(), true);
  page.rowRect.left += 40;
  page.windowEvent("resize");
  assert.equal(page.isOpen(), false);
});

test("화살표로 항목을 돌고 Home·End로 처음과 끝에 가며, 버튼에서는 아래·위 화살표가 목록을 연다", async () => {
  const page = picksPage();
  page.button.focus();
  page.key("ArrowUp");
  await settle();
  assert.deepEqual([page.isOpen(), page.state.focused], [true, page.item("next_term")]);
  for (const [key, id] of [["ArrowDown", "warning"], ["ArrowDown", "retake"], ["End", "next_term"], ["ArrowUp", "gpa"], ["Home", "warning"], ["ArrowUp", "next_term"]]) {
    assert.equal(page.key(key).defaultPrevented, true);
    assert.equal(page.state.focused.dataset.pick, id, key);
  }
  page.button.focus();
  page.key("ArrowDown");
  assert.equal(page.state.focused, page.item("warning"));
  // 누르고 있어 되풀이되는 Enter는 막는다. 막지 않으면 방금 연 목록의 첫 질문이 저절로 골라진다.
  for (const target of [page.item("warning"), page.button]) {
    target.focus();
    assert.deepEqual([page.key("Enter", { repeat: true }).defaultPrevented, page.key("Enter").defaultPrevented], [true, false]);
  }
});

test("초점을 옮기는 모든 길에서 화면을 굴리지 않는다", async () => {
  const page = picksPage();
  await page.open();
  page.key("ArrowDown");
  page.key("Escape");
  await page.open();
  await page.pick("warning");
  await page.open();
  page.item("retake").focus({ preventScroll: true });
  await page.login(null);
  assert.ok(page.focusCalls.length >= 8);
  for (const { target, options } of page.focusCalls) assert.deepEqual(options, { preventScroll: true }, target.id || target.className);
});

test("언어를 바꾸면 버튼과 목록의 이름을 그 언어로 다시 쓰고, 쓰는 말은 세 외국어 사전에 모두 있다", async () => {
  const page = picksPage();
  await page.open();
  await page.language("hi");
  assert.deepEqual([page.isOpen(), page.button.children[1].textContent, page.menu.getAttribute("aria-label")], [false, "hi:질문 추천", "hi:질문 추천"]);
  const words = [...new Set([...code.matchAll(/\bt\("([^"]+)"\)|\? "([^"]+)" : "([^"]+)"\)\)/g)].flatMap(match => match.slice(1).filter(Boolean)))];
  assert.deepEqual(words.sort(), ["다시 시도", "로그인하고 내 기록으로 추천받기", "쓰던 질문", "질문 추천", "질문을 고르고 있어요…", "추천 질문을 가져오지 못했어요"].sort());
  for (const word of words) {
    assert.equal(chat.split(`"${word}": "`).length, 3, `${word}: 영어와 중국어`);
    assert.equal(hindi.split(`"${word}": "`).length, 2, `${word}: 힌디어`);
  }
  // chat.js의 고정 문구 번역은 이 둘을 건너뛴다. 두 곳의 글자는 이 스크립트만 쓴다.
  assert.match(chat, /const staticSkip = \[[^;]*"#question-picks-button", "#question-picks"[^;]*\]\.join\(", "\);/);
});

test("스크립트는 질문 칸에 처리기나 덮개를 붙이지 않고, 기록을 저장하거나 다른 곳으로 보내지 않으며, 이모지를 쓰지 않는다", async () => {
  assert.doesNotMatch(code, /innerHTML|insertAdjacentHTML|\.src\s*=|XMLHttpRequest|import\(|setInterval|touchAction|localStorage|sessionStorage|cookie|requestSubmit|\.submit\(|method:/);
  assert.equal(code.split("fetch(").length, 2);
  assert.deepEqual([...code.matchAll(/https?:\/\/[^\s"'`]+/g)].map(match => match[0]), ["http://www.w3.org/2000/svg"]);
  assert.doesNotMatch(source + styles, /✨|[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/u);
  // 태블릿의 펜 글씨가 그대로 들어가도록 칸은 그대로 둔다. 바꾸는 것은 적힌 글뿐이다.
  const page = picksPage();
  await page.open();
  await page.pick("warning");
  await page.open();
  page.press(page.input);
  assert.deepEqual([page.input.parent, page.input.listeners.size, page.input.attributes.size, page.input.style.props.size, page.input.children.length, page.input.hidden, page.input.inert],
    [page.row, 0, 0, 0, 0, false, false]);
  assert.deepEqual([...new Set(page.lookups)].sort(), ["#main-screen", ".composer-row"]);
  assert.deepEqual(page.listeners.document.map(each => [each.type, each.capture]), [["pointerdown", true], ["scroll", true]]);
  assert.deepEqual(page.listeners.window.map(each => each.type).sort(), ["hashchange", "popstate", "resize"]);
});

test("입력 줄의 CSS는 chat.css에 이미 있는 색 이름표만 쓰고 새 색·그림 파일을 쓰지 않는다", () => {
  const colour = /^(?:var\(--[a-z-]+\)|transparent|currentColor|none)$/;
  for (const { selector, body } of everyRule(css)) {
    for (const [property, value] of declarations(body)) {
      const where = `${selector} { ${property}: ${value} }`;
      assert.doesNotMatch(value, /#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix)\(/i, where);
      assert.doesNotMatch(value, /url\(|image-set\(|gradient\(/i, where);
      if (["color", "background", "background-color", "border-color", "stroke", "fill"].includes(property)) assert.match(value, colour, where);
      if (["border", "outline"].includes(property)) assert.match(value, /^[\d.]+px solid (?:var\(--[a-z-]+\)|transparent)$/, where);
      if (property === "box-shadow") assert.equal(value.replace(/var\(--[a-z-]+\)/g, "").replace(/-?[\d.]+(?:px)?/g, "").replace(/[\s,]/g, ""), "", where);
    }
  }
  assert.doesNotMatch(styles, /url\(\s*[^)\s]/);
  // 자리 값만 스크립트가 주고, 나머지 이름표는 모두 chat.css에 있다. 자리 값에는 없을 때 쓸 값을 적어 둔다.
  const placed = { "--question-picks-x": source, "--question-picks-y": source, "--question-picks-width": source, "--choice-menu-indicator-y": chat, "--choice-menu-indicator-h": chat };
  const used = [...new Set([...css.matchAll(/var\((--[a-z0-9-]+)/g)].map(match => match[1]))];
  for (const name of Object.keys(placed)) assert.ok(used.includes(name), name);
  for (const name of used) {
    if (placed[name]) {
      assert.ok(placed[name].includes(`setProperty("${name}"`), `${name}을 주는 스크립트가 없다`);
      assert.match(css, new RegExp(`var\\(${name}, \\d+px\\)`), `${name}의 기본값이 없다`);
    } else assert.match(baseCss, new RegExp(`[\\s;{]${name}\\s*:`), `${name}은 chat.css에 없는 이름표다`);
  }
  assert.doesNotMatch(css, /[\s;{]--[a-z0-9-]+\s*:/);
});

test("목록은 답변 모드 메뉴와 같은 면과 층을 쓰고, 버튼은 답변 모드 버튼과 한 벌이며, 누르는 자리는 44px보다 작지 않다", () => {
  const mine = ruleOf(css, ".question-picks"), theirs = ruleOf(baseCss, ".choice-menu");
  assert.equal(theirs.position, "fixed");
  for (const property of ["position", "z-index", "display", "gap", "overflow-y", "padding", "border", "border-radius", "background", "color", "box-shadow"]) {
    assert.ok(theirs[property], property);
    assert.equal(mine[property], theirs[property], property);
  }
  assert.deepEqual([mine.left, mine.top, mine.width, mine["max-height"]], ["var(--question-picks-x, 8px)", "var(--question-picks-y, 8px)",
    "min(440px, var(--question-picks-width, 440px), calc(100vw - 16px))", "calc(100dvh - 16px)"]);
  assert.deepEqual(ruleOf(css, ".question-picks[hidden]"), { display: "none" });
  const item = ruleOf(css, ".question-pick");
  assert.ok(parseFloat(item["min-height"]) >= 44);
  assert.deepEqual([item.width, item.background, item.color, ruleOf(css, ".question-pick:focus-visible").outline], ["100%", "transparent", "var(--ink)", "2px solid var(--focus-ring)"]);
  assert.equal(ruleOf(css, ".question-pick-text")["overflow-wrap"], "anywhere");
  // 이름이 보이는 두 버튼은 같은 테두리·모서리·높이를 쓴다. 사진 버튼도 같은 테두리를 두른다.
  const pill = Object.assign({}, ...topRules(baseCss).filter(each => each.selector === ".mode-pill").map(each => Object.fromEntries(declarations(each.body))));
  const button = ruleOf(css, ".picks-button");
  for (const property of ["min-height", "border", "border-radius", "color", "font-weight", "white-space"]) assert.equal(button[property], pill[property], property);
  assert.equal(button["min-height"], "44px");
  assert.equal(ruleOf(css, ".composer-row > .attach-button").border, button.border);
  // 사진을 고른 동안에는 눌린 모양으로 남는다.
  assert.equal(ruleOf(css, ".composer:has(#photo-clear:not([hidden])) #photo-attach")["box-shadow"], "var(--deboss)");
});

test("질문 칸은 긴 글에서 세 줄까지 자라고, 좁은 화면에서는 윗줄을 혼자 쓰며 버튼은 아랫줄에 선다", () => {
  const rules = topRules(css);
  const grow = topRules(rules.find(each => each.selector === "@supports (field-sizing: content)").body);
  assert.deepEqual(Object.fromEntries(declarations(grow[1].body)), { height: "auto", "max-height": "94px", "field-sizing": "content", resize: "none" });
  assert.match(grow[1].selector, /body\[data-view="chat"\] \.composer textarea/);
  assert.deepEqual([grow[0].selector, grow[0].body.trim()], [".composer-row", "align-items: end;"]);
  const narrow = Object.fromEntries(topRules(rules.find(each => each.selector === "@media (max-width: 680px)").body).map(each => [each.selector, Object.fromEntries(declarations(each.body))]));
  assert.deepEqual(narrow, {
    ".composer-row": { "flex-wrap": "wrap", "reading-flow": "flex-visual" },
    ".composer-row > textarea": { order: "-1", flex: "1 0 100%" },
    ".composer-row > .mode-pill": { "margin-left": "auto" },
  });
});

test("움직임은 300ms 안의 transition뿐이고 동작 줄이기에서 모두 끄며, 선택 표시와 보내기 그림 규칙은 그대로 있다", () => {
  const rules = topRules(css);
  const calm = rules.find(each => each.selector === "@media (prefers-reduced-motion: reduce)");
  const stopped = topRules(calm.body).flatMap(each => {
    assert.deepEqual(declarations(each.body), [["transition", "none !important"]], each.selector);
    return each.selector.split(",").map(part => part.trim());
  });
  const moving = rules.filter(each => each !== calm).flatMap(each => (each.selector.startsWith("@") ? topRules(each.body) : [each]))
    .filter(each => declarations(each.body).some(([property, value]) => property.startsWith("transition") && value !== "none"));
  assert.deepEqual(moving.map(each => each.selector).sort(),
    [".choice-menu-indicator", '.choice-menu-indicator[data-phase="settle"]', '.choice-menu-indicator[data-phase="settle"]', ".question-picks"]);
  for (const each of moving) for (const part of each.selector.split(",").map(part => part.trim())) assert.ok(stopped.includes(part), `${part}의 움직임을 끄는 규칙이 없다`);
  for (const [, duration] of css.matchAll(/(\d+)ms/g)) assert.ok(Number(duration) <= 300, duration);
  assert.doesNotMatch(css, /\banimation\b|@keyframes|infinite|touch-action|#question\b|filter\s*:/i);
  // 목록은 투명도와 6px 이동만 바뀐다. 화면을 다시 재게 하는 크기는 움직이지 않는다.
  assert.equal(ruleOf(css, ".question-picks").transition, "opacity 140ms ease-out, translate 140ms ease-out");
  assert.deepEqual(ruleOf(rules.find(each => each.selector === "@starting-style").body, ".question-picks"), { opacity: "0", translate: "0 6px" });
  // 스프링 곡선 linear()는 @supports 안에서만 쓰고, 기본 곡선은 cubic-bezier다.
  const supports = rules.find(each => each.selector === "@supports (transition-timing-function: linear(0, 1))");
  assert.match(supports.body, /transition-timing-function: linear\(0, /);
  assert.equal(css.replace(supports.body, "").replace("linear(0, 1)", "").includes("linear("), false);
  assert.match(ruleOf(css, '.choice-menu-indicator[data-phase="settle"]').transition, /^transform 190ms cubic-bezier\(/);
  // 답변 모드 메뉴의 선택 표시와 보내기 그림 규칙.
  const indicator = ruleOf(css, ".choice-menu-indicator");
  assert.deepEqual([indicator.transform, indicator.height, indicator.transition],
    ["translateY(var(--choice-menu-indicator-y, 0px))", "var(--choice-menu-indicator-h, 0px)", "transform 90ms ease-out, height 90ms ease-out"]);
  assert.deepEqual(ruleOf(css, "#send .send-glyph"), { display: "block", width: "22px", height: "22px" });
  assert.equal(ruleOf(css, "#send:has(> .send-glyph)")["min-width"], "44px");
  // 경로 모양 변화는 CSS d 속성으로 하지 않는다(iOS Safari 미지원).
  assert.doesNotMatch(css, /(?:^|[\s;{])d\s*:/);
});
