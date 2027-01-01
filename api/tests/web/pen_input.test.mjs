// 펜으로 입력(2026-12-22). 갤럭시 탭·iPad 같은 태블릿에서 질문 칸에 펜으로 바로 쓰면 글자가 되는 입력이다.
// 마우스나 손가락으로 쓰는 손글씨 창(2027-01-01)은 따로 뜨는 창이고 handwriting_window.test.mjs가 본다. 여기서는 그 창이 질문 칸의 펜 글씨를 막지 않는지만 본다.
// 그 변환은 기기(iPad Scribble, 안드로이드·갤럭시의 펜 입력)가 하고, 페이지는 막지만 않으면 된다.
// 이 테스트는 브라우저 없이 파일과 가짜 화면으로, 질문 칸이 진짜 textarea 그대로이고 그 위를 덮거나 펜 누름을 막는 것이 없는지 본다.
// 실제 태블릿에서 펜 글씨가 글자로 바뀌는지는 여기서 확인할 수 없다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const html = read("index.html");
const script = read("assets/chat.js");
const picks = read("assets/question-picks.js");
const pad = read("assets/handwriting.js");
const sheets = { "chat.css": read("assets/chat.css"), "composer.css": read("assets/composer.css"), "campus-map.css": read("assets/campus-map.css"), "student.css": read("assets/student.css"), "handwriting.css": read("assets/handwriting.css") };
const textarea = '<textarea id="question" rows="1" enterkeyhint="send" placeholder="질문하기">';
const penSentence = "펜 입력을 지원하는 태블릿에서는 입력 칸에 펜으로 바로 써도 글자로 바뀌어요.";

// 주석을 뺀 CSS를 [선택자, 본문]으로 나눈다. @media 안 규칙도 그대로 센다.
const rulesOf = css => [...css.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g)]
  .map(([, selector, body]) => [selector.trim().replace(/\s+/g, " "), body]);
const allRules = Object.values(sheets).flatMap(rulesOf);

// from 뒤의 첫 여는 괄호부터 짝이 맞는 닫는 괄호까지. 문자열·정규식 안의 괄호는 처리기 본문에 거의 없으므로 따로 건너뛰지 않는다.
function balanced(text, from, open = "(", close = ")") {
  const start = text.indexOf(open, from);
  let depth = 0;
  for (let index = start; index < text.length; index++) {
    if (text[index] === open) depth++;
    else if (text[index] === close && --depth === 0) return text.slice(start, index + 1);
  }
  throw new Error(`짝이 맞는 ${close}가 없다`);
}

test("문서에 적힌 입력 줄은 사진 버튼·질문 칸·답변 모드·보내기 넷이고, 질문 칸은 펜 글씨를 막는 속성이 없는 진짜 textarea다", () => {
  const row = /<div class="composer-row">([\s\S]*?)<\/div>\s*<input type="file"/.exec(html)?.[1] ?? "";
  // 문서에 적힌 바로 아래 요소 차례. 질문 추천 버튼과 손글씨 버튼은 저마다의 스크립트가 넣는다.
  const ids = [...row.replace(/<svg\b[\s\S]*?<\/svg>/g, "").replace(/<span\b[\s\S]*?<\/span>/g, "").matchAll(/<(button|textarea)\b[^>]*\bid="([^"]+)"/g)]
    .map(([, tag, id]) => `${tag}#${id}`);
  assert.deepEqual(ids, ["button#photo-attach", "textarea#question", "button#ai-mode-button", "button#send"]);
  // 질문 칸 태그는 한 글자도 더하지 않는다. readonly·disabled·inputmode="none"·contenteditable·aria-hidden이 없어 운영체제가 펜 글씨를 넣을 수 있다.
  assert.equal(html.split('<textarea id="question"').length, 2);
  assert.equal(/<textarea id="question"[^>]*>/.exec(html)[0], textarea);
  assert.ok(row.includes(`${textarea}</textarea>`));
  // 손글씨 창은 스크립트가 만든다. 문서에는 파일을 부르는 두 줄만 있다. HTML 주석은 빼고 본다.
  assert.equal([...html.replace(/<!--[\s\S]*?-->/g, "").matchAll(/handwriting|손글씨|필기/g)].length, 2);
  assert.equal(html.includes("contenteditable"), false);
});

test("chat.js는 질문 칸에 입력·Enter 처리기만 달고, 질문 칸을 잠그거나 펜·터치 신호를 가로채는 코드가 없다", () => {
  const listeners = [...script.matchAll(/\binput\.addEventListener\("([^"]+)"/g)].map(match => match[1]);
  assert.deepEqual(listeners, ["input", "keydown"]);
  assert.doesNotMatch(script, /\binput\.(?:on(?:pointer|touch|mouse)\w*|style\.(?:touchAction|pointerEvents|userSelect)|readOnly\s*=|inert\s*=|contentEditable)/);
  assert.doesNotMatch(script, /\binput\.setAttribute\("(?:readonly|inputmode|contenteditable|aria-hidden)"/);
  // 손글씨 창의 코드는 handwriting.js에만 있다. chat.js에는 화면 글의 번역과 사용법 안내 단계뿐이다.
  assert.doesNotMatch(script, /api\/v1\/handwriting|setupHandwriting|필기|toBlob|getContext\("2d"\)/);
  // 손글씨 창도 질문 칸에는 처리기를 달지 않고, 읽은 글을 적을 때만 건드린다.
  assert.doesNotMatch(pad, /\binput\.(?:addEventListener|setAttribute|style|readOnly|disabled|on\w+)/);
  // 포인터·터치·마우스 처리기는 질문 칸과 그 조상이 아닌 요소에만 단다. 문서·창 단위 처리기는 아래 테스트에서 본다.
  const receivers = [...script.matchAll(/(\w+)\??\.addEventListener\??\.?\(\s*"(?:pointer|touch|mouse)\w*"/g)].map(match => match[1]);
  assert.deepEqual([...new Set(receivers)].sort(), ["document", "drawerEdge", "item", "open", "pet", "thumb", "window"]);
  for (const name of ["input", "composer", "row", "form"]) assert.equal(receivers.includes(name), false, name);
  assert.doesNotMatch(script, /addEventListener\??\.?\(\s*"(?:touchstart|touchmove|touchend|gesturestart|selectstart|beforeinput)"/);
});

test("문서·창 단위의 포인터 처리기는 펜 누름의 기본 동작을 막지 않아 질문 칸 위의 펜 글씨가 그대로 간다", () => {
  // 바깥 누르기로 서랍·대화 메뉴·답변 모드 메뉴·질문 추천 목록·프로필의 둥근 메뉴를 닫는 처리기와 배경 물결 처리기가 있다. 모두 닫기만 하고 막지 않는다.
  const found = [];
  for (const [name, source] of [["chat.js", script], ["question-picks.js", picks], ["student-ring.js", read("assets/student-ring.js")], ["handwriting.js", pad]]) {
    for (const match of source.matchAll(/\b(document|window|doc)\.addEventListener\??\.?\(\s*"(pointer\w*)"/g)) {
      const call = balanced(source, match.index + match[0].indexOf("("));
      // 이름만 넘긴 처리기(drawerPointerMoved, pointer)는 그 정의의 본문을 본다.
      const named = /^\(\s*"\w+",\s*(\w+)\s*[,)]/.exec(call)?.[1];
      let body = call;
      if (named) {
        const at = source.search(new RegExp(`(?:function ${named}\\(|const ${named} = )`));
        assert.ok(at >= 0, `${name}: ${named}의 정의가 없다`);
        body = balanced(source, at, "{", "}");
      }
      found.push(`${name} ${match[1]} ${match[2]}${named ? ` ${named}` : ""}`);
      assert.doesNotMatch(body, /preventDefault|stopImmediatePropagation|releasePointerCapture|setPointerCapture/, `${name}: ${call.slice(0, 80)}`);
    }
  }
  assert.deepEqual(found, [
    "chat.js document pointermove drawerPointerMoved",
    "chat.js document pointerdown",
    "chat.js document pointerdown",
    "chat.js document pointerdown",
    "chat.js window pointermove pointer",
    "chat.js window pointerdown pointer",
    "question-picks.js doc pointerdown",
    "student-ring.js doc pointerdown",
  ]);
});

test("CSS는 질문 칸과 그 조상에 touch-action·선택 막기·누름 통과를 주지 않고, 입력 상자 위의 장식 층은 누름을 통과시킨다", () => {
  // touch-action은 끌어 옮기는 테크모, 스크롤 표시 막대, 캠퍼스 지도 캔버스, 손글씨 창의 머리와 종이 다섯 곳에만 있다.
  const touch = allRules.filter(([, body]) => /(?:^|[;\s])touch-action\s*:/.test(body))
    .map(([selector, body]) => [selector, /touch-action\s*:\s*([^;]+)/.exec(body)[1].trim()]);
  assert.deepEqual(touch.sort(), [[".campus-map-canvas", "pan-y"], [".hand-head", "none"], [".hand-paper", "none"], [".page-scroll-thumb", "none"], [".pet", "none"]]);
  // 글자 선택을 막는 규칙은 대화 목록 항목, 테크모를 끄는 동안의 body, 손글씨 창 세 곳뿐이다. 펜으로 쓰는 평소에는 걸리지 않는다.
  const unselectable = allRules.filter(([, body]) => /user-select\s*:\s*none/.test(body)).map(([selector]) => selector);
  assert.deepEqual(unselectable.sort(), ['.conversation-open', '.hand', 'body[data-techmo-dragging="true"]'].sort());
  // 질문 칸을 겨누는 규칙에는 누름·선택·펜 입력을 바꾸는 속성이 없다.
  const aimed = allRules.filter(([selector]) => /textarea|#question/.test(selector));
  assert.ok(aimed.length >= 5);
  for (const [selector, body] of aimed) {
    assert.doesNotMatch(body, /touch-action|pointer-events|user-select|-webkit-user-modify|visibility\s*:\s*hidden|display\s*:\s*none/, selector);
  }
  // 입력 줄을 겨누는 규칙도 마찬가지다(테두리·사선 장식 층은 아래에서 따로 본다).
  for (const [selector, body] of allRules.filter(([selector]) => /composer/.test(selector) && !/::(?:before|after)/.test(selector))) {
    assert.doesNotMatch(body, /touch-action|pointer-events\s*:\s*none|user-select/, selector);
  }
  // 입력 상자의 사선 테두리 두 층(.composer::before·::after)과 깊이 모드의 고리(.composer-row.is-deep::before)는 질문 칸과 같은 자리에
  // 겹쳐 그려진다. 모두 누름을 통과시켜 펜이 질문 칸에 닿는다.
  const decorations = allRules.filter(([selector, body]) => /composer[^,]*::(?:before|after)/.test(selector) && /content\s*:/.test(body));
  assert.deepEqual(decorations.map(([selector]) => selector).sort(), [".composer-row.is-deep::before", ".composer::after", ".composer::before"]);
  for (const [selector, body] of decorations) assert.match(body, /pointer-events:\s*none/, selector);
  // 2026-12-22에 없앤 필기 패드의 규칙(.handwriting-*)은 어느 CSS에도 없다.
  for (const [name, css] of Object.entries(sheets)) assert.doesNotMatch(css, /\.handwriting/, name);
});

// question-picks.js를 돌리는 작은 가짜 화면. 입력 줄(사진 버튼·질문 칸·답변 모드·보내기)만 두고, 서버는 가상 질문 둘을 준다.
// 신호는 문서의 캡처 처리기가 먼저 받고, 누른 곳에서 위로 올라간다.
async function picksRow() {
  const documentListeners = [];
  let focused = null;
  class El {
    constructor(tag) {
      Object.assign(this, { tag, children: [], attributes: new Map(), listeners: new Map(), dataset: {}, className: "", id: "", type: "",
        tabIndex: 0, hidden: false, disabled: false, parent: null, textContent: "" });
      this.styleProps = new Map();
      this.style = { setProperty: (name, value) => this.styleProps.set(name, String(value)) };
    }
    get firstChild() { return this.children[0] ?? null; }
    take(node) { if (node.parent) node.parent.children = node.parent.children.filter(child => child !== node); node.parent = this; }
    append(...nodes) { for (const node of nodes) { this.take(node); this.children.push(node); } }
    insertBefore(node, reference) { this.take(node); const at = this.children.indexOf(reference); this.children.splice(at < 0 ? this.children.length : at, 0, node); }
    replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
    setAttribute(name, value) { this.attributes.set(name, String(value)); }
    getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
    addEventListener(type, listener) { this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]); }
    contains(node) { for (let current = node; current; current = current.parent) if (current === this) return true; return false; }
    focus() { if (!this.disabled && !this.hidden) focused = this; }
    click() { if (!this.disabled) fire(this, "click"); }
    getBoundingClientRect() { return { left: 300, top: 700, width: 44, height: 44, right: 344, bottom: 744 }; }
  }
  function fire(target, type, values = {}) {
    const event = { type, target, defaultPrevented: false, stopped: false,
      preventDefault() { event.defaultPrevented = true; }, stopPropagation() { event.stopped = true; }, ...values };
    for (const each of documentListeners) if (each.type === type && each.capture && !event.stopped) each.listener(event);
    for (let node = target; node instanceof El && !event.stopped; node = node.parent) for (const listener of node.listeners.get(type) ?? []) listener(event);
    return event;
  }
  const make = (tag, id = "") => Object.assign(new El(tag), { id });
  const body = make("body"), screen = make("div", "main-screen"), composer = make("form", "composer"), row = make("div"), question = Object.assign(make("textarea", "question"), { value: "" });
  row.className = "composer-row";
  row.append(make("button", "photo-attach"), question, make("button", "ai-mode-button"), make("button", "send"));
  composer.append(row);
  screen.append(composer);
  body.append(screen);
  body.setAttribute("data-view", "home");
  const document = {
    body,
    get activeElement() { return focused; },
    querySelector: selector => ({ ".composer-row": row, "#main-screen": screen })[selector] ?? null,
    createElement: tag => new El(tag),
    createElementNS: (ns, tag) => new El(tag),
    addEventListener: (type, listener, capture) => documentListeners.push({ type, listener, capture: capture === true }),
  };
  class Watcher { observe() {} }
  runInNewContext(picks, {
    document, window: { innerWidth: 1280, innerHeight: 800, addEventListener() {} }, MutationObserver: Watcher, AbortSignal: { timeout: () => undefined },
    input: question, send: row.children.at(-1), uiLang: "ko", selectedStudent: { id: "demo-d08" }, requestedChatView: false, activeConversation: null,
    t: text => text, withLang: path => path, updateSend() {}, openStudents() {}, onStudentChange() {}, onLangChange() {},
    fetch: async () => ({ ok: true, json: async () => ({ picks: [{ id: "a", question: "가상 질문 하나", reason: "가상 까닭" }, { id: "b", question: "가상 질문 둘", reason: null }] }) }),
  }, { filename: "question-picks.js" });
  for (let turn = 0; turn < 12; turn++) await Promise.resolve();
  const button = row.children[0];
  return { body, row, question, button, menu: body.children.find(node => node.id === "question-picks"), fire, get focused() { return focused; } };
}

test("질문 추천 목록은 질문 칸 밖(body 아래)에 있고, 닫히면 숨어 질문 칸 위에 아무것도 남기지 않으며, 열린 채 펜을 대도 누름을 막지 않는다", async () => {
  const page = await picksRow();
  // 버튼은 줄 맨 앞에 들어가고 질문 칸은 줄의 바로 아래 자식으로 남는다. 목록은 body 바로 아래의 화면 고정 층이다.
  assert.deepEqual(page.row.children.map(node => node.id), ["question-picks-button", "photo-attach", "question", "ai-mode-button", "send"]);
  assert.equal(page.menu.parent, page.body);
  assert.equal(page.menu.contains(page.question) || page.row.contains(page.menu), false);
  assert.equal(page.menu.hidden, true);
  for (let round = 0; round < 2; round++) {
    page.button.click();
    assert.deepEqual([page.menu.hidden, page.menu.children.map(node => node.dataset.pick)], [false, ["a", "b"]]);
    // 열린 채 질문 칸에 펜을 댄다. 목록만 닫히고, 누름은 막지도 멈추지도 않아 브라우저가 질문 칸에 초점과 펜 글씨를 넘긴다.
    const pen = page.fire(page.question, "pointerdown", { pointerType: "pen", pointerId: 2, pressure: 0.4 });
    assert.deepEqual([pen.defaultPrevented, pen.stopped, page.menu.hidden, page.button.getAttribute("aria-expanded")], [false, false, true, "false"]);
    // 닫힌 목록에서는 펜 누름이 아무것도 바꾸지 않는다.
    const again = page.fire(page.question, "pointerdown", { pointerType: "pen", pointerId: 2 });
    assert.deepEqual([again.defaultPrevented, again.stopped, page.menu.hidden], [false, false, true]);
  }
  // 질문을 골라 적은 뒤에도 칸은 그대로다. 바뀌는 것은 적힌 글뿐이고 속성·처리기·스타일은 하나도 붙지 않는다.
  page.button.click();
  page.menu.children[0].click();
  assert.deepEqual([page.question.value, page.menu.hidden, page.focused], ["가상 질문 하나", true, page.question]);
  assert.deepEqual([page.question.attributes.size, page.question.listeners.size, page.question.styleProps.size, page.question.children.length,
    page.question.hidden, page.question.disabled], [0, 0, 0, 0, false, false]);
  // 닫힌 목록은 hidden으로 지워지고, 줄에서 무엇을 감추는 규칙은 없다.
  const rules = rulesOf(sheets["composer.css"]);
  assert.deepEqual(rules.filter(([selector]) => selector === ".question-picks[hidden]").map(([, body]) => body.trim()), ["display: none;"]);
  assert.deepEqual(rules.filter(([selector, body]) => selector.includes("composer-row") && /display:\s*none/.test(body)), []);
});

test("사용법 안내의 질문 입력 단계가 펜 글씨를 알리고, 영어·중국어 사전에도 그 설명이 있다", () => {
  const step = /\{ target: \["\.composer-row"\], title: "질문 입력", text: "([^"]+)" \}/.exec(script)?.[1] ?? "";
  assert.ok(step.endsWith(` ${penSentence}`), step);
  // 질문 칸에 펜으로 바로 쓰는 법은 이 문장만 알린다. 손글씨 창의 단계는 제 버튼만 가리킨다.
  assert.equal(script.split('{ target: ["#handwriting-button"], title: "손글씨로 쓰기"').length, 2);
  const translated = [...script.matchAll(new RegExp(`"${step.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}": "([^"]+)"`, "g"))].map(match => match[1]);
  assert.equal(translated.length, 2);
  const [en, zh] = translated;
  assert.match(en, /tablet that supports pen input, you can also write in the box with the pen and it turns into text\.$/);
  assert.match(zh, /平板上，也可以直接用笔在输入框里书写，系统会把它转成文字。$/);
});
