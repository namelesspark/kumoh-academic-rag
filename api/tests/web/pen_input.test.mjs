// 펜으로 입력(2026-12-22). 저장소 소유자는 따로 여는 필기 패드가 아니라, 갤럭시 탭·iPad 같은 태블릿에서 질문 칸에 펜으로 바로 쓰면
// 글자가 되는 입력을 원했다. 그 변환은 기기(iPad Scribble, 안드로이드·갤럭시의 펜 입력)가 하고, 페이지는 막지만 않으면 된다.
// 이 테스트는 브라우저 없이 파일과 가짜 화면으로, 질문 칸이 진짜 textarea 그대로이고 그 위를 덮거나 펜 누름을 막는 것이 없는지 본다.
// 실제 태블릿에서 펜 글씨가 글자로 바뀌는지는 여기서 확인할 수 없다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const html = read("index.html");
const script = read("assets/chat.js");
const quick = read("assets/quick-actions.js");
const sheets = { "chat.css": read("assets/chat.css"), "quick-actions.css": read("assets/quick-actions.css"), "campus-map.css": read("assets/campus-map.css"), "student.css": read("assets/student.css") };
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

test("입력 줄은 클립 버튼·질문 칸·답변 모드·보내기 넷이고, 질문 칸은 펜 글씨를 막는 속성이 없는 진짜 textarea다", () => {
  const row = /<div class="composer-row">([\s\S]*?)<\/div>\s*<input type="file"/.exec(html)?.[1] ?? "";
  // 줄의 바로 아래 요소 차례. 펜 버튼(#handwriting-button)은 2026-12-22에 필기 패드와 함께 없앴다.
  const ids = [...row.replace(/<svg\b[\s\S]*?<\/svg>/g, "").replace(/<span\b[\s\S]*?<\/span>/g, "").matchAll(/<(button|textarea)\b[^>]*\bid="([^"]+)"/g)]
    .map(([, tag, id]) => `${tag}#${id}`);
  assert.deepEqual(ids, ["button#photo-attach", "textarea#question", "button#ai-mode-button", "button#send"]);
  // 질문 칸 태그는 한 글자도 더하지 않는다. readonly·disabled·inputmode="none"·contenteditable·aria-hidden이 없어 운영체제가 펜 글씨를 넣을 수 있다.
  assert.equal(html.split('<textarea id="question"').length, 2);
  assert.equal(/<textarea id="question"[^>]*>/.exec(html)[0], textarea);
  assert.ok(row.includes(`${textarea}</textarea>`));
  // 손글씨 패드의 흔적(펜 버튼, 패드 대화 상자, 캔버스)은 문서 어디에도 없다. 없앤 내력을 적은 HTML 주석은 빼고 본다.
  assert.doesNotMatch(html.replace(/<!--[\s\S]*?-->/g, ""), /handwriting|손글씨|필기/);
  assert.equal(html.includes("contenteditable"), false);
});

test("chat.js는 질문 칸에 입력·Enter 처리기만 달고, 질문 칸을 잠그거나 펜·터치 신호를 가로채는 코드가 없다", () => {
  const listeners = [...script.matchAll(/\binput\.addEventListener\("([^"]+)"/g)].map(match => match[1]);
  assert.deepEqual(listeners, ["input", "keydown"]);
  assert.doesNotMatch(script, /\binput\.(?:on(?:pointer|touch|mouse)\w*|style\.(?:touchAction|pointerEvents|userSelect)|readOnly\s*=|inert\s*=|contentEditable)/);
  assert.doesNotMatch(script, /\binput\.setAttribute\("(?:readonly|inputmode|contenteditable|aria-hidden)"/);
  // 손글씨 주소와 패드 코드는 남아 있지 않다. 서버 주소(/api/v1/handwriting)는 서버에 그대로 있지만 웹 화면은 부르지 않는다.
  assert.doesNotMatch(script, /handwriting|Handwriting|손글씨|필기|toBlob|getContext\("2d"\)/);
  // 포인터·터치·마우스 처리기는 질문 칸과 그 조상이 아닌 요소에만 단다. 문서·창 단위 처리기는 아래 테스트에서 본다.
  const receivers = [...script.matchAll(/(\w+)\??\.addEventListener\??\.?\(\s*"(?:pointer|touch|mouse)\w*"/g)].map(match => match[1]);
  assert.deepEqual([...new Set(receivers)].sort(), ["document", "drawerEdge", "item", "open", "pet", "thumb", "window"]);
  for (const name of ["input", "composer", "row", "form"]) assert.equal(receivers.includes(name), false, name);
  assert.doesNotMatch(script, /addEventListener\??\.?\(\s*"(?:touchstart|touchmove|touchend|gesturestart|selectstart|beforeinput)"/);
});

test("문서·창 단위의 포인터 처리기는 펜 누름의 기본 동작을 막지 않아 질문 칸 위의 펜 글씨가 그대로 간다", () => {
  // 바깥 누르기로 서랍·대화 메뉴·답변 모드 메뉴·+ 메뉴·프로필의 둥근 메뉴를 닫는 처리기와 배경 물결 처리기가 있다. 모두 닫기만 하고 막지 않는다.
  const found = [];
  for (const [name, source] of [["chat.js", script], ["quick-actions.js", quick], ["student-ring.js", read("assets/student-ring.js")]]) {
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
    "quick-actions.js doc pointerdown",
    "student-ring.js doc pointerdown",
  ]);
});

test("CSS는 질문 칸과 그 조상에 touch-action·선택 막기·누름 통과를 주지 않고, 입력 상자 위의 장식 층은 누름을 통과시킨다", () => {
  // touch-action은 끌어 옮기는 테크모, 스크롤 표시 막대, 캠퍼스 지도 캔버스 세 곳에만 있다. 필기 캔버스의 규칙은 패드와 함께 없앴다.
  const touch = allRules.filter(([, body]) => /(?:^|[;\s])touch-action\s*:/.test(body))
    .map(([selector, body]) => [selector, /touch-action\s*:\s*([^;]+)/.exec(body)[1].trim()]);
  assert.deepEqual(touch.sort(), [[".campus-map-canvas", "pan-y"], [".page-scroll-thumb", "none"], [".pet", "none"]]);
  // 글자 선택을 막는 규칙은 대화 목록 항목과, 테크모를 끄는 동안의 body 두 곳뿐이다. 펜으로 쓰는 평소에는 걸리지 않는다.
  const unselectable = allRules.filter(([, body]) => /user-select\s*:\s*none/.test(body)).map(([selector]) => selector);
  assert.deepEqual(unselectable.sort(), ['.conversation-open', 'body[data-techmo-dragging="true"]'].sort());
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
  // 필기 패드의 규칙(.handwriting-*)은 어느 CSS에도 없다.
  for (const [name, css] of Object.entries(sheets)) assert.doesNotMatch(css, /handwriting/, name);
});

// quick-actions.js를 돌리는 작은 가짜 화면. 입력 줄(클립 버튼·질문 칸·답변 모드·보내기)과 첫 화면 카드 셋만 둔다.
// 신호는 문서의 캡처 처리기가 먼저 받고, 누른 곳에서 위로 올라간다.
function plusMenu() {
  const documentListeners = [];
  let focused = null;
  class El {
    constructor(tag) {
      Object.assign(this, { tag, children: [], attributes: new Map(), listeners: new Map(), dataset: {}, className: "", id: "", type: "",
        tabIndex: 0, hidden: false, disabled: false, parent: null, textContent: "", isConnected: true, clicks: 0 });
      this.styleProps = new Map();
      this.style = { setProperty: (name, value) => this.styleProps.set(name, String(value)) };
    }
    get firstChild() { return this.children[0] ?? null; }
    take(node) { if (node.parent) node.parent.children = node.parent.children.filter(child => child !== node); node.parent = this; }
    append(...nodes) { for (const node of nodes) { this.take(node); this.children.push(node); } }
    insertBefore(node, reference) { this.take(node); const at = this.children.indexOf(reference); this.children.splice(at < 0 ? this.children.length : at, 0, node); }
    setAttribute(name, value) { this.attributes.set(name, String(value)); }
    getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
    removeAttribute(name) { this.attributes.delete(name); }
    addEventListener(type, listener) { this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]); }
    contains(node) { for (let current = node; current; current = current.parent) if (current === this) return true; return false; }
    focus() { if (!this.disabled && !this.hidden) focused = this; }
    click() { if (this.disabled) return; this.clicks++; send(this, "click"); }
    getBoundingClientRect() { return { left: 300, top: 700, width: 44, height: 44, right: 344, bottom: 744 }; }
  }
  function send(target, type, values = {}) {
    const event = { type, target, defaultPrevented: false, stopped: false,
      preventDefault() { event.defaultPrevented = true; }, stopPropagation() { event.stopped = true; }, ...values };
    for (const each of documentListeners) if (each.type === type && each.capture && !event.stopped) each.listener(event);
    for (let node = target; node instanceof El && !event.stopped; node = node.parent) for (const listener of node.listeners.get(type) ?? []) listener(event);
    return event;
  }
  const make = (tag, id = "") => Object.assign(new El(tag), { id });
  const body = make("body"), root = make("html"), screen = make("div", "main-screen"), composer = make("form", "composer");
  const row = make("div");
  row.className = "composer-row";
  const photo = make("button", "photo-attach"), question = make("textarea", "question");
  row.append(photo, question, make("button", "ai-mode-button"), make("button", "send"));
  composer.append(row);
  const cards = ["graduation", "biskit", "calendar"].map(feature => Object.assign(make("button"), { dataset: { feature } }));
  screen.append(composer, ...cards);
  body.append(screen);
  body.setAttribute("data-view", "home");
  const nodes = { ".composer-row": row, "#photo-attach": photo, "#main-screen": screen, "#composer": composer,
    ...Object.fromEntries(cards.map(card => [`[data-feature="${card.dataset.feature}"]`, card])) };
  const document = {
    body, documentElement: root,
    get activeElement() { return focused; },
    querySelector: selector => nodes[selector] ?? null,
    createElement: tag => new El(tag),
    createElementNS: (ns, tag) => new El(tag),
    addEventListener: (type, listener, capture) => documentListeners.push({ type, listener, capture: capture === true }),
  };
  const window = { innerWidth: 1280, innerHeight: 800, location: { hash: "" }, requestAnimationFrame: () => 0, addEventListener() {} };
  class Watcher { observe() {} }
  runInNewContext(quick, { document, window, MutationObserver: Watcher, Date, setTimeout, clearTimeout }, { filename: "quick-actions.js" });
  const toggle = row.children[0];
  const menu = body.children.find(node => node.id === "quick-menu");
  return { body, row, photo, question, toggle, menu, send, get focused() { return focused; } };
}

test("+ 메뉴는 질문 칸 밖(body 아래)에 있고, 닫히면 숨어 질문 칸 위에 아무것도 남기지 않으며, 열린 채 펜을 대도 누름을 막지 않는다", () => {
  const page = plusMenu();
  // + 버튼은 줄 맨 앞에 들어가고 질문 칸은 줄의 바로 아래 자식으로 남는다. 메뉴는 body 바로 아래의 화면 고정 층이다.
  assert.deepEqual(page.row.children.map(node => node.id || node.className), ["attach-button quick-toggle", "photo-attach", "question", "ai-mode-button", "send"]);
  assert.equal(page.menu.parent, page.body);
  assert.equal(page.menu.contains(page.question) || page.row.contains(page.menu), false);
  assert.equal(page.menu.hidden, true);
  // 메뉴 항목은 사진 첨부와 학사 기능 셋이다. 손글씨 항목은 없다.
  assert.deepEqual(page.menu.children.map(node => node.dataset.quickAction ?? node.getAttribute("role")), ["photo", "separator", "graduation", "biskit", "calendar"]);
  for (let round = 0; round < 2; round++) {
    page.toggle.click();
    assert.equal(page.menu.hidden, false);
    // 열린 채 질문 칸에 펜을 댄다. 메뉴만 닫히고, 누름은 막지도 멈추지도 않아 브라우저가 질문 칸에 초점과 펜 글씨를 넘긴다.
    const pen = page.send(page.question, "pointerdown", { pointerType: "pen", pointerId: 2, pressure: 0.4 });
    assert.deepEqual([pen.defaultPrevented, pen.stopped], [false, false]);
    assert.equal(page.menu.hidden, true);
    assert.equal(page.toggle.getAttribute("aria-expanded"), "false");
    // 닫힌 메뉴에서는 펜 누름이 아무것도 바꾸지 않는다.
    const again = page.send(page.question, "pointerdown", { pointerType: "pen", pointerId: 2 });
    assert.deepEqual([again.defaultPrevented, again.stopped, page.menu.hidden], [false, false, true]);
  }
  // Esc·+ 버튼으로 닫아도 같다. 닫힌 메뉴는 hidden이다.
  page.toggle.click();
  page.toggle.click();
  assert.equal(page.menu.hidden, true);
  // 여닫는 동안 질문 칸에는 속성·처리기·스타일이 하나도 붙지 않았다.
  assert.deepEqual([page.question.attributes.size, page.question.listeners.size, page.question.styleProps.size, page.question.children.length,
    page.question.hidden, page.question.disabled], [0, 0, 0, 0, false, false]);
  // + 메뉴의 CSS는 닫힌 메뉴를 hidden으로 지우고, 클립 버튼만 줄에서 감춘다.
  const quickRules = rulesOf(sheets["quick-actions.css"]);
  assert.deepEqual(quickRules.filter(([selector]) => selector === ".quick-menu[hidden]").map(([, body]) => body.trim()), ["display: none;"]);
  const hiding = quickRules.filter(([selector, body]) => selector.includes("composer-row") && /display:\s*none/.test(body)).map(([selector]) => selector);
  assert.deepEqual(hiding, [".composer-row[data-quick-actions] > #photo-attach"]);
});

test("사용법 안내의 질문 입력 단계가 펜 글씨를 알리고, 영어·중국어 사전에도 그 설명이 있다", () => {
  const step = /\{ target: \["\.composer-row"\], title: "질문 입력", text: "([^"]+)" \}/.exec(script)?.[1] ?? "";
  assert.ok(step.endsWith(` ${penSentence}`), step);
  // 손글씨 단계와 펜 버튼을 가리키는 단계는 없다.
  assert.doesNotMatch(script, /title: "손글씨로 입력"|"#handwriting-button"/);
  const translated = [...script.matchAll(new RegExp(`"${step.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}": "([^"]+)"`, "g"))].map(match => match[1]);
  assert.equal(translated.length, 2);
  const [en, zh] = translated;
  assert.match(en, /tablet that supports pen input, you can also write in the box with the pen and it turns into text\.$/);
  assert.match(zh, /平板上，也可以直接用笔在输入框里书写，系统会把它转成文字。$/);
});
