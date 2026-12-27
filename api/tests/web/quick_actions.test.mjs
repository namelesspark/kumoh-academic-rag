// + 메뉴 테스트(#137). 브라우저와 서버를 띄우지 않고 가짜 화면 요소·가짜 화면 갱신으로 quick-actions.js를 그대로 실행한다.
// 메뉴가 대신 누르는 버튼과 카드도 모두 가짜다. 가짜 화면은 실제 브라우저의 세 가지를 흉내 낸다.
// 신호는 문서의 캡처 처리기가 먼저 받고 누른 곳에서 위로 올라간다. 숨었거나 잠긴 요소는 초점을 받지 않는다.
// 속성 변화 감시는 지켜보기로 한 요소·속성의 변화만 모아 두었다가 flush()를 부를 때 알린다.
// 초점을 가진 요소가 숨으면 브라우저처럼 초점이 body로 떨어지고, focus()에 넘긴 선택 값(preventScroll)은 적어 둔다.
// 360·390px와 넓은 화면, 밝은·어두운 테마에서 메뉴가 실제로 놓이는 모습은 브라우저에서 따로 확인한다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8");
const source = read("assets/quick-actions.js");
const styles = read("assets/quick-actions.css");
const html = read("index.html");
const chat = read("assets/chat.js");
const hindi = read("assets/lang-hi.js");
const code = source.replace(/^\s*\/\/.*$/gm, "");
const strip = text => text.replace(/\/\*[\s\S]*?\*\//g, "");
const css = strip(styles);
const baseCss = strip(read("assets/chat.css"));

// 메뉴 항목의 차례. 첫 항목은 입력 줄의 클립 버튼을, 뒤의 셋은 첫 화면의 카드를 대신 누른다.
// 손글씨 항목은 2026-12-22에 펜 버튼·필기 패드와 함께 없앴다. 태블릿 펜 글씨는 질문 칸에서 기기가 바로 글자로 바꾼다.
const order = ["photo", "graduation", "biskit", "calendar"];
const features = ["graduation", "biskit", "calendar"];
const cardSelector = feature => `[data-feature="${feature}"]`;

function menuPage({ width = 1280, height = 800, view = "home", lang = "ko", missing = [], locked = [], animationFrame = true,
  toggleRect = { left: 300, top: 700, width: 44, height: 44 }, visual = null } = {}) {
  const state = { focused: null };
  // 스크립트가 보는 시계. 홈 화면을 기다리는 한도(1.5초)를 시험할 때 직접 돌린다.
  const clock = { now: 1_000_000 };
  const frames = new Map(), timers = new Map();
  const documentListeners = [], windowListeners = [], visualListeners = [], observers = [], lookups = [], focusCalls = [];
  const gone = new Set(missing);
  let nextId = 0;
  // 지켜보는 요소·속성의 변화만 그 감시의 대기 줄에 넣는다.
  const changed = (target, name) => {
    for (const observer of observers) {
      if (observer.watching.some(each => each.target === target && (!each.filter || each.filter.includes(name)))) {
        observer.queue.push({ target, attributeName: name });
      }
    }
  };
  function send(target, type, values = {}) {
    const event = { type, target, defaultPrevented: false, stopped: false, repeat: false,
      preventDefault() { event.defaultPrevented = true; }, stopPropagation() { event.stopped = true; }, ...values };
    for (const each of documentListeners) if (each.type === type && each.capture && !event.stopped) each.listener(event);
    for (let node = target; node instanceof El && !event.stopped; node = node.parent) {
      for (const listener of node.listeners.get(type) ?? []) listener(event);
    }
    if (!event.stopped) for (const each of documentListeners) if (each.type === type && !each.capture) each.listener(event);
    return event;
  }
  class El {
    #hidden = false;
    #disabled = false;
    constructor(tag, ns = null) {
      Object.assign(this, { tag, ns, children: [], attributes: new Map(), listeners: new Map(), dataset: {}, className: "", id: "",
        textContent: "", parent: null, clicks: 0, presses: 0, isConnected: true, rect: null, type: "", tabIndex: 0, inert: false });
      const props = new Map();
      this.style = { props, setProperty: (name, value) => props.set(name, String(value)) };
    }
    get hidden() { return this.#hidden; }
    set hidden(value) { this.#hidden = Boolean(value); changed(this, "hidden"); }
    get disabled() { return this.#disabled; }
    set disabled(value) { this.#disabled = Boolean(value); changed(this, "disabled"); }
    get firstChild() { return this.children[0] ?? null; }
    take(node) { if (node.parent) node.parent.children = node.parent.children.filter(child => child !== node); node.parent = this; }
    append(...nodes) { for (const node of nodes) { this.take(node); this.children.push(node); } }
    insertBefore(node, reference) {
      this.take(node);
      const index = this.children.indexOf(reference);
      if (index < 0) this.children.push(node); else this.children.splice(index, 0, node);
    }
    setAttribute(name, value) { this.attributes.set(name, String(value)); changed(this, name); }
    getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
    removeAttribute(name) { if (this.attributes.delete(name)) changed(this, name); }
    addEventListener(type, listener) { this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]); }
    contains(node) { for (let current = node; current; current = current.parent) if (current === this) return true; return false; }
    // 자기나 위쪽 요소가 숨어 있으면 화면에 없다.
    get shown() { for (let node = this; node; node = node.parent) if (node.hidden) return false; return true; }
    // 누가 어떤 선택 값으로 초점을 옮기려 했는지 적어 둔다. 선택 값은 스크립트 쪽 객체라 이쪽 객체로 옮겨 담는다.
    focus(options) {
      focusCalls.push({ target: this, options: options === undefined ? undefined : { ...options } });
      if (this.disabled || !this.shown) return;
      state.focused = this;
    }
    // presses는 누르려 한 횟수, clicks는 실제로 눌린 횟수다. 잠긴 버튼은 click()을 불러도 눌리지 않는다.
    click() { this.presses++; if (this.disabled) return; this.clicks++; send(this, "click"); }
    getBoundingClientRect() {
      const rect = (typeof this.rect === "function" ? this.rect() : this.rect) ?? { left: 0, top: 0, width: 0, height: 0 };
      return { ...rect, right: rect.left + rect.width, bottom: rect.top + rect.height };
    }
    all() { return this.children.flatMap(child => [child, ...child.all()]); }
  }
  const make = (tag, values = {}) => Object.assign(new El(tag), values);
  // 실제 문서의 뼈대. body > #main-screen > 홈 버튼, #composer > .composer-row, 카드가 든 대화 칸.
  const body = make("body"), root = make("html");
  root.setAttribute("lang", lang);
  const screen = make("div", { id: "main-screen" });
  const home = make("button", { id: "home-button" });
  const composer = make("form", { id: "composer" });
  const row = make("div", { className: "composer-row" });
  const photo = make("button", { id: "photo-attach" });
  const question = make("textarea", { id: "question" });
  row.append(photo, question, make("button", { id: "ai-mode-button" }), make("button", { id: "send" }));
  composer.append(row);
  const transcript = make("div", { id: "transcript" });
  const cards = Object.fromEntries(features.map(feature => {
    const card = make("button", { className: "card" });
    card.dataset.feature = feature;
    return [feature, card];
  }));
  transcript.append(...Object.values(cards));
  screen.append(home, composer, transcript);
  body.append(screen);
  for (const id of locked) ({ "#photo-attach": photo })[id].disabled = true;
  // chat.js가 화면을 적용할 때 하는 일. 채팅 화면에서는 홈 버튼이 보이고 카드는 문서 밖으로 빠진다.
  const show = next => {
    body.setAttribute("data-view", next);
    home.hidden = next !== "chat";
    for (const card of Object.values(cards)) card.isConnected = next !== "chat";
  };
  show(view);
  const nodes = { ".composer-row": row, "#photo-attach": photo, "#home-button": home,
    "#main-screen": screen, "#composer": composer, ...Object.fromEntries(features.map(feature => [cardSelector(feature), cards[feature]])) };
  const document = {
    body, documentElement: root,
    get activeElement() { return state.focused; },
    querySelector: selector => { lookups.push(selector); return gone.has(selector) ? null : nodes[selector] ?? null; },
    createElement: tag => new El(tag),
    createElementNS: (ns, tag) => new El(tag, ns),
    addEventListener: (type, listener, capture) => documentListeners.push({ type, listener, capture: capture === true || capture?.capture === true }),
  };
  const window = {
    innerWidth: width, innerHeight: height,
    // chat.js는 채팅 화면을 요청할 때 주소에 #chat을 붙인다.
    location: { hash: view === "chat" ? "#chat" : "" },
    requestAnimationFrame: animationFrame ? callback => { frames.set(++nextId, callback); return nextId; } : undefined,
    addEventListener: (type, listener) => windowListeners.push({ type, listener }),
    // 확대(핀치 줌)했을 때 실제로 보이는 칸. 주면 그 칸의 크기·위치와 신호를 쓴다.
    visualViewport: visual ? { ...visual, addEventListener: (type, listener) => visualListeners.push({ type, listener }) } : undefined,
  };
  // chat.js의 홈 버튼. 누르는 순간 주소에서 #chat을 떼고 전환 방향을 back으로 적는다. 홈 화면은 그 뒤에 적용된다(show).
  home.addEventListener("click", () => { window.location.hash = ""; body.setAttribute("data-chat-direction", "back"); });
  class Watcher {
    constructor(callback) { Object.assign(this, { callback, watching: [], queue: [] }); observers.push(this); }
    observe(target, options = {}) { this.watching.push({ target, filter: options.attributeFilter ?? null }); }
  }
  runInNewContext(source, {
    document, window, Date: { now: () => clock.now }, MutationObserver: Watcher,
    setTimeout: (callback, delay) => { timers.set(++nextId, { callback, delay }); return nextId; },
    clearTimeout: id => timers.delete(id),
  }, { filename: "quick-actions.js" });
  const toggle = row.children.find(node => node.className.split(" ").includes("quick-toggle")) ?? null;
  const menu = body.all().find(node => node.id === "quick-menu") ?? null;
  const items = menu?.children.filter(node => node.className === "quick-menu-item") ?? [];
  const rule = menu?.children.find(node => node.className === "quick-menu-rule") ?? null;
  if (toggle) toggle.rect = { ...toggleRect };
  // 메뉴 상자. quick-actions.css의 크기대로 센다(폭 232px, 안쪽 여백 6px·테두리 1px, 항목 44px, 구분선 1px에 위아래 4px, 사이 2px).
  // 네 항목과 구분선이 모두 보이면 높이는 14 + 44 × 4 + 9 + 2 × 4 = 207px이다.
  // 숨긴 메뉴는 실제 화면처럼 크기가 없다. 그래서 메뉴를 보인 뒤에 재야 자리가 맞는다.
  if (menu) {
    menu.rect = () => {
      if (menu.hidden) return { left: 0, top: 0, width: 0, height: 0 };
      const rows = menu.children.filter(child => !child.hidden).map(child => (child === rule ? 9 : 44));
      return { left: 0, top: 0, width: Math.min(232, window.innerWidth - 16),
        height: 14 + rows.reduce((sum, each) => sum + each, 0) + 2 * Math.max(0, rows.length - 1) };
    };
  }
  const runAll = (queue, run) => {
    const ids = [...queue.keys()];
    for (const id of ids) { const entry = queue.get(id); queue.delete(id); run(entry); }
    return ids.length;
  };
  // 브라우저는 화면을 다시 그릴 때, 초점을 가진 요소가 숨어 있으면 초점을 body로 떨어뜨린다. 그 뒤의 키는 body에서 시작한다.
  const focusedNow = () => {
    if (state.focused && !state.focused.shown) state.focused = body;
    return state.focused ?? body;
  };
  return {
    state, clock, document, window, body, root, screen, composer, row, photo, question, home, transcript, cards, toggle, menu, items, rule,
    missing: gone, lookups, focusCalls, timers, pendingFrames: frames, show, send,
    listeners: { document: documentListeners, window: windowListeners, visual: visualListeners },
    item: id => items.find(item => item.dataset.quickAction === id),
    names: () => items.map(item => item.children.find(child => child.className === "quick-menu-name").textContent),
    // 메뉴가 열려 있는지. aria-expanded와 메뉴의 숨김은 늘 함께 바뀌어야 한다.
    opened: () => {
      const expanded = toggle.getAttribute("aria-expanded") === "true";
      assert.equal(menu.hidden, !expanded, "aria-expanded와 메뉴의 숨김이 어긋난다");
      return expanded;
    },
    // 스크립트가 적어 둔 메뉴 자리.
    spot: () => ({ x: menu.style.props.get("--quick-menu-x"), y: menu.style.props.get("--quick-menu-y"), side: menu.getAttribute("data-side") }),
    // 키는 초점이 있는 요소에서 시작해 위로 올라간다.
    key: (key, values = {}) => send(focusedNow(), "keydown", { key, ...values }),
    // Enter를 누르고 있는 경우. 처음 한 번 뒤로는 되풀이 신호가 오고, 막지 않은 Enter는 초점이 있는 버튼을 누른다(브라우저 기본 동작).
    hold: (repeats = 3) => {
      for (let count = 0; count <= repeats; count++) {
        const target = focusedNow();
        const event = send(target, "keydown", { key: "Enter", repeat: count > 0 });
        if (!event.defaultPrevented && target.tag === "button") target.click();
      }
    },
    press: target => send(target, "pointerdown"),
    // 문서나 안쪽 칸이 구른 신호. 위로 올라가지 않고 문서의 캡처 처리기만 받는다.
    scroll: target => { for (const each of documentListeners) if (each.type === "scroll" && each.capture) each.listener({ type: "scroll", target }); },
    windowEvent: type => { for (const each of windowListeners) if (each.type === type) each.listener({ type }); },
    visualEvent: type => { for (const each of visualListeners) if (each.type === type) each.listener({ type }); },
    // 모아 둔 속성 변화를 알린다. 알린 감시의 수를 돌려준다. 실제 화면에서는 알림이 먼저 가고, 그 뒤 화면을 다시 그릴 때
    // 숨은 요소의 초점이 body로 떨어진다. 같은 차례를 따른다.
    flush: () => {
      let told = 0;
      for (const observer of observers) {
        if (!observer.queue.length) continue;
        observer.callback(observer.queue.splice(0), observer);
        told++;
      }
      focusedNow();
      return told;
    },
    frames: () => runAll(frames, callback => callback(16)),
    tick: () => runAll(timers, timer => timer.callback()),
  };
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

test("index.html은 chat.js 뒤에 + 메뉴 파일 두 개를 부르는 태그만 넣고 메뉴 마크업과 문구는 넣지 않는다", () => {
  const head = /<head>[\s\S]*?<\/head>/.exec(html)?.[0] ?? "";
  const found = ["/chat-assets/chat.css", "/chat-assets/chat.js", "/chat-assets/quick-actions.css", "/chat-assets/quick-actions.js"].map(name => head.indexOf(name));
  assert.ok(found.every(index => index > 0) && found.every((index, i) => i === 0 || index > found[i - 1]), String(found));
  assert.match(head, /<link rel="stylesheet" href="\/chat-assets\/quick-actions\.css">/);
  assert.match(head, /<script src="\/chat-assets\/quick-actions\.js" defer><\/script>/);
  // 한 번씩만 부른다.
  assert.equal(html.split("/chat-assets/quick-actions.js").length, 2);
  assert.equal(html.split("/chat-assets/quick-actions.css").length, 2);
  // + 버튼과 메뉴는 스크립트가 만든다. 문서에는 옛 링도 새 메뉴도 적혀 있지 않다.
  assert.doesNotMatch(html, /quick-toggle|quick-menu|quick-ring|quick-item|data-quick-action/);
  assert.equal(html.includes("첨부·바로가기"), false);
});

test("입력 줄(.composer-row)이 없는 화면에서는 아무것도 만들지 않고 처리기도 달지 않는다", () => {
  const page = menuPage({ missing: [".composer-row"] });
  assert.equal(page.toggle, null);
  assert.equal(page.menu, null);
  assert.deepEqual(page.body.children, [page.screen]);
  assert.equal(page.row.children.length, 4);
  assert.equal(page.row.getAttribute("data-quick-actions"), null);
  assert.deepEqual(page.listeners, { document: [], window: [], visual: [] });
});

test("+ 버튼은 입력 줄 맨 앞에 넣는 44px 버튼(.attach-button)이고 aria 속성으로 메뉴와 이어진다", () => {
  const page = menuPage();
  assert.equal(page.row.children[0], page.toggle);
  assert.equal(page.toggle.tag, "button");
  assert.equal(page.toggle.type, "button");
  assert.equal(page.toggle.className, "attach-button quick-toggle");
  assert.equal(page.toggle.getAttribute("aria-haspopup"), "menu");
  assert.equal(page.toggle.getAttribute("aria-expanded"), "false");
  assert.equal(page.toggle.getAttribute("aria-controls"), page.menu.id);
  assert.equal(page.menu.id, "quick-menu");
  assert.equal(page.toggle.getAttribute("aria-label"), "첨부·바로가기");
  // 그림은 + 모양 선 하나이고 읽기 도구에는 숨긴다. 이름은 aria-label이 맡는다.
  const [icon] = page.toggle.children;
  assert.equal(page.toggle.children.length, 1);
  assert.deepEqual([icon.tag, icon.ns, icon.getAttribute("aria-hidden"), icon.getAttribute("focusable"), icon.getAttribute("viewBox")],
    ["svg", "http://www.w3.org/2000/svg", "true", "false", "0 0 24 24"]);
  assert.deepEqual(icon.children.map(shape => shape.getAttribute("d")), ["M12 5v14M5 12h14"]);
  // 줄에 있던 것들은 차례 그대로 남고, 줄에는 + 메뉴가 켜졌다는 표시가 붙는다.
  assert.deepEqual(page.row.children.slice(1).map(node => node.id), ["photo-attach", "question", "ai-mode-button", "send"]);
  assert.equal(page.row.getAttribute("data-quick-actions"), "");
});

test("메뉴는 body 바로 아래에 숨긴 채 만들고, 항목은 사진·구분선·졸업·비교과·학사 일정 차례로 아이콘과 이름을 함께 적는다", () => {
  const page = menuPage();
  assert.equal(page.menu.parent, page.body);
  assert.equal(page.body.children.at(-1), page.menu);
  assert.equal(page.menu.tag, "div");
  assert.equal(page.menu.className, "quick-menu");
  assert.equal(page.menu.getAttribute("role"), "menu");
  assert.equal(page.menu.getAttribute("aria-label"), "첨부·바로가기");
  assert.equal(page.menu.hidden, true);
  assert.deepEqual(page.menu.children.map(node => node.dataset.quickAction ?? node.getAttribute("role")),
    ["photo", "separator", "graduation", "biskit", "calendar"]);
  assert.deepEqual(page.items.map(item => item.dataset.quickAction), order);
  assert.equal(page.rule.tag, "div");
  for (const item of page.items) {
    const id = item.dataset.quickAction;
    assert.deepEqual([item.tag, item.type, item.getAttribute("role"), item.tabIndex], ["button", "button", "menuitem", -1], id);
    // 아이콘 하나와 눈에 보이는 이름 하나. 아이콘은 읽기 도구에 숨기고 이름은 글자로 둔다(aria-label로 가리지 않는다).
    const [icon, name] = item.children;
    assert.equal(item.children.length, 2, id);
    assert.deepEqual([icon.tag, icon.ns, icon.getAttribute("aria-hidden"), icon.getAttribute("focusable"), icon.getAttribute("viewBox")],
      ["svg", "http://www.w3.org/2000/svg", "true", "false", "0 0 24 24"], id);
    assert.ok(icon.children.length > 0 && icon.children.every(shape => ["path", "circle"].includes(shape.tag) && shape.ns === icon.ns), id);
    assert.deepEqual([name.tag, name.className], ["span", "quick-menu-name"], id);
    assert.equal(item.getAttribute("aria-label"), null, id);
  }
  assert.deepEqual(page.names(), ["사진 첨부", "졸업 요건 진단", "비교과 추천", "학사 일정"]);
  // 없앤 손글씨 항목은 메뉴에도 스크립트에도 없다.
  assert.equal(page.item("handwriting"), undefined);
  assert.doesNotMatch(source, /handwriting|손글씨|Handwriting|手写/);
  // 옛 링의 방울·goo 필터·닫기 표시는 남아 있지 않다.
  const built = [page.menu, ...page.menu.all(), ...page.toggle.all()];
  assert.equal(built.some(node => /quick-ring|quick-item/.test(`${node.className} ${node.getAttribute("class") ?? ""} ${node.id}`)), false);
  assert.equal(built.some(node => ["filter", "feGaussianBlur", "feColorMatrix"].includes(node.tag) || node.getAttribute("filter")), false);
});

test("졸업 요건 진단·비교과 추천 항목의 아이콘은 화면의 카드와 같은 그림이다", () => {
  const page = menuPage();
  const drawn = id => page.item(id).children[0].children.map(shape => (shape.tag === "path"
    ? `path ${shape.getAttribute("d")}` : `circle ${["cx", "cy", "r"].map(name => shape.getAttribute(name)).join(" ")}`)).sort();
  const written = fragment => [
    ...[...fragment.matchAll(/<path[^>]*\sd="([^"]+)"/g)].map(match => `path ${match[1]}`),
    ...[...fragment.matchAll(/<circle[^>]*\scx="([^"]+)" cy="([^"]+)" r="([^"]+)"/g)].map(match => `circle ${match[1]} ${match[2]} ${match[3]}`),
  ].sort();
  const card = feature => new RegExp(`<button[^>]*data-feature="${feature}"[^>]*>[\\s\\S]*?</button>`).exec(html)[0];
  assert.deepEqual(drawn("graduation"), written(card("graduation")));
  assert.deepEqual(drawn("biskit"), written(card("biskit")));
  // 펜 버튼은 2026-12-22에 문서에서 빠졌다. 그 그림을 빌려 쓰던 항목도 없다.
  assert.doesNotMatch(html, /id="handwriting-button"/);
});

test("+를 누르면 메뉴가 열려 첫 항목이 초점을 받고, 다시 누르면 닫히며 초점이 +로 돌아온다", () => {
  const page = menuPage();
  assert.equal(page.opened(), false);
  page.toggle.click();
  assert.equal(page.opened(), true);
  // 숨은 메뉴의 항목은 초점을 받지 못한다. 메뉴를 보인 뒤에 초점을 줘야 첫 항목에 닿는다.
  assert.equal(page.state.focused, page.item("photo"));
  page.toggle.click();
  assert.equal(page.opened(), false);
  assert.equal(page.state.focused, page.toggle);
  // 닫은 뒤에도 항목과 대상 버튼은 그대로다. 다시 열 수 있다.
  assert.deepEqual([page.photo.presses, ...Object.values(page.cards).map(card => card.presses)], [0, 0, 0, 0]);
  page.toggle.click();
  assert.equal(page.opened(), true);
  assert.equal(page.state.focused, page.item("photo"));
});

test("+ 위에 메뉴가 들어갈 자리가 있으면 위로 열고, 없으면 아래로 열며 +와 8px 떨어뜨린다", () => {
  // 1280×800, 메뉴는 232×207. 채팅 화면처럼 +가 아래쪽(위 700)에 있으면 위로 연다. 메뉴 아랫변이 +의 8px 위다.
  const low = menuPage({ toggleRect: { left: 300, top: 700, width: 44, height: 44 } });
  low.toggle.click();
  assert.deepEqual(low.spot(), { x: "300px", y: "485px", side: "above" });
  assert.equal(485 + 207, 700 - 8);
  // 첫 화면처럼 +가 위쪽(위 60, 아래 104)에 있으면 아래로 연다. 메뉴 윗변이 +의 8px 아래다.
  const high = menuPage({ toggleRect: { left: 300, top: 60, width: 44, height: 44 } });
  high.toggle.click();
  assert.deepEqual(high.spot(), { x: "300px", y: "112px", side: "below" });
  // 경계. 위쪽 자리(+ 윗변 − 간격 8 − 가장자리 8)가 메뉴 높이와 꼭 같으면 위로, 1px 모자라면 아래로 연다.
  const exact = menuPage({ toggleRect: { left: 300, top: 223, width: 44, height: 44 } });
  exact.toggle.click();
  assert.deepEqual(exact.spot(), { x: "300px", y: "8px", side: "above" });
  const short = menuPage({ toggleRect: { left: 300, top: 222, width: 44, height: 44 } });
  short.toggle.click();
  assert.deepEqual(short.spot(), { x: "300px", y: "274px", side: "below" });
});

test("위아래 모두 모자라면 더 넓은 쪽으로 열고 메뉴를 화면 가장자리 8px 안에 둔다", () => {
  // 높이 300px 화면. 메뉴(207px)는 어느 쪽에도 다 들어가지 않는다.
  for (const [top, side, y] of [
    [180, "above", "8px"],   // 위 164px, 아래 60px
    [40, "below", "85px"],   // 위 24px, 아래 200px
    [128, "above", "8px"],   // 위아래 112px로 같으면 위
  ]) {
    const page = menuPage({ height: 300, toggleRect: { left: 300, top, width: 44, height: 44 } });
    page.toggle.click();
    assert.equal(page.opened(), true, String(top));
    assert.deepEqual(page.spot(), { x: "300px", y, side }, String(top));
    const edge = Number.parseFloat(page.spot().y);
    assert.ok(edge >= 8 && edge + 207 <= 300 - 8, `${top}: 메뉴가 화면 밖으로 나간다`);
  }
});

test("메뉴의 왼쪽 선은 + 버튼에 맞추고, 화면을 넘으면 가장자리 8px 안으로 민다", () => {
  for (const [width, left, x] of [
    [1280, 300, "300px"],
    [1280, 21.4, "21px"],   // 소수 좌표는 반올림해 적는다
    [360, 300, "120px"],    // 오른쪽을 넘는다. 360 − 232 − 8
    [390, 2, "8px"],        // 왼쪽 가장자리에 붙어 있다
    [200, 100, "8px"],      // 화면이 메뉴보다 좁다. 메뉴 폭은 CSS가 184px로 줄인다
  ]) {
    const page = menuPage({ width, toggleRect: { left, top: 700, width: 44, height: 44 } });
    page.toggle.click();
    assert.equal(page.spot().x, x, `${width}/${left}`);
    const edge = Number.parseFloat(x), box = page.menu.getBoundingClientRect();
    assert.ok(edge >= 8 && edge + box.width <= width - 8, `${width}/${left}: 메뉴가 화면 밖으로 나간다`);
  }
});

test("화면을 확대해 보이는 칸이 창보다 작으면 그 칸 안에 메뉴를 놓고, 보이는 칸이 움직이거나 크기가 바뀌면 다시 놓는다", () => {
  // 1280×800 창을 확대해 보이는 칸이 300×400이고 왼쪽에서 50px, 위에서 150px 들어가 있다. +는 (52, 450)에 있다.
  const visual = { width: 300, height: 400, offsetLeft: 50, offsetTop: 150 };
  const page = menuPage({ toggleRect: { left: 52, top: 450, width: 44, height: 44 }, visual });
  page.toggle.click();
  // 위쪽 자리는 450 − 150 − 16 = 284px라 위로 연다. 왼쪽 선은 보이는 칸의 8px 안(58)으로 민다.
  assert.deepEqual(page.spot(), { x: "58px", y: "235px", side: "above" });
  // 확대한 채 화면을 끌어 보이는 칸이 140px 내려간다(+는 창에서 제자리). 위 144px·아래 180px라 아래로 열고 칸 안에 맞춘다.
  page.window.visualViewport.offsetTop = 290;
  page.visualEvent("scroll");
  assert.equal(page.opened(), true);
  assert.deepEqual(page.spot(), { x: "58px", y: "475px", side: "below" });
  // 보이는 칸이 30px 길어지면(키보드가 내려가는 등) 아래 자리가 생겨 +의 8px 아래에 놓는다.
  page.window.visualViewport.height = 430;
  page.visualEvent("resize");
  assert.equal(page.opened(), true);
  assert.deepEqual(page.spot(), { x: "58px", y: "502px", side: "below" });
  // 보이는 칸의 크기를 알 수 없으면(0) 창 크기를 쓴다.
  const blank = menuPage({ visual: { width: 0, height: 0, offsetLeft: 0, offsetTop: 0 } });
  blank.toggle.click();
  assert.deepEqual(blank.spot(), { x: "300px", y: "485px", side: "above" });
});

test("+ 버튼이 제자리면 창 크기 변화·안쪽 칸 굴림에 닫지 않고 자리만 다시 잡으며, +가 옮겨 가면 닫는다", () => {
  const page = menuPage();
  page.toggle.click();
  assert.equal(page.spot().x, "300px");
  // 창이 좁아졌지만 +는 제자리다. 새 폭에 맞춰 자리를 다시 잡는다.
  page.window.innerWidth = 400;
  page.windowEvent("resize");
  assert.equal(page.opened(), true);
  assert.equal(page.spot().x, "160px");
  // 답이 이어 나오는 대화 칸만 굴렀다. +는 그대로이므로 열어 둔다. 1px 안쪽의 흔들림도 옮겨 간 것으로 보지 않는다.
  page.scroll(page.transcript);
  page.toggle.rect.top = 700.6;
  page.scroll(page.transcript);
  assert.equal(page.opened(), true);
  assert.equal(page.state.focused, page.item("photo"));
  // 메뉴 안에서 굴린 것은 +가 옮겨 갔는지 보지도 않는다.
  page.toggle.rect.top = 600;
  page.scroll(page.menu);
  page.scroll(page.item("calendar"));
  assert.equal(page.opened(), true);
  // 문서가 굴러 +가 옮겨 갔으면 화면에 고정된 메뉴는 닫는다. 숨는 메뉴에 초점을 남기지 않는다.
  page.scroll(page.document);
  assert.equal(page.opened(), false);
  assert.equal(page.state.focused, page.toggle);
  // 창 크기가 바뀌며 +가 옮겨 간 경우도 닫는다.
  page.toggle.click();
  page.toggle.rect.left = 320;
  page.windowEvent("resize");
  assert.equal(page.opened(), false);
  // 닫힌 메뉴는 창 크기가 바뀌어도 자리를 다시 적지 않는다.
  const before = page.spot();
  page.window.innerWidth = 1280;
  page.toggle.rect.left = 500;
  page.windowEvent("resize");
  page.scroll(page.document);
  assert.deepEqual(page.spot(), before);
  assert.equal(page.opened(), false);
});

test("+ 버튼이 조금씩 밀려도 연 자리에서 1px 넘게 벗어나면 닫고, 자리를 다시 잡아도 연 순간의 기준은 바뀌지 않는다", () => {
  // 신호가 올 때마다 +가 조금씩 밀리는 경우(천천히 구르는 문서 등). 직전 자리와는 늘 1px 안쪽이어도 연 자리에서 1px을 넘는 순간 닫는다.
  for (const [name, signal] of [
    ["문서 굴림", page => page.scroll(page.document)],
    ["창 크기 변화", page => page.windowEvent("resize")],
    ["보이는 칸 굴림", page => page.visualEvent("scroll")],
    ["보이는 칸 크기 변화", page => page.visualEvent("resize")],
  ]) {
    for (const side of ["top", "left"]) {
      const page = menuPage({ visual: { width: 1280, height: 800, offsetLeft: 0, offsetTop: 0 } });
      page.toggle.click();
      const start = page.toggle.rect[side], opened = page.spot();
      // 0.6px. 1px 안쪽이라 열어 두고, 옮겨 간 +에 맞춰 자리를 다시 잡는다(반올림한 메뉴 자리가 1px 옮겨 간다).
      page.toggle.rect[side] = start + 0.6;
      signal(page);
      assert.equal(page.opened(), true, `${name}/${side}: 0.6px`);
      assert.notDeepEqual(page.spot(), opened, `${name}/${side}: 자리를 다시 잡지 않았다`);
      // 꼭 1px. 「1px 넘게」가 아니므로 아직 열어 둔다.
      page.toggle.rect[side] = start + 1;
      signal(page);
      assert.equal(page.opened(), true, `${name}/${side}: 1px`);
      // 1.4px. 직전 자리에서는 0.4px 움직였을 뿐이지만 연 자리에서는 1px을 넘었다.
      page.toggle.rect[side] = start + 1.4;
      signal(page);
      assert.equal(page.opened(), false, `${name}/${side}: 1.4px`);
    }
  }
  // 연 자리를 사이에 두고 0.8px씩 오가는 흔들림은 닫지 않는다. 직전 자리와는 1.6px 차이지만 연 자리에서는 늘 1px 안이다.
  const wobble = menuPage();
  wobble.toggle.click();
  for (const top of [700.8, 699.2, 700.8, 699.2]) {
    wobble.toggle.rect.top = top;
    wobble.scroll(wobble.document);
    assert.equal(wobble.opened(), true, String(top));
  }
  // 닫았다가 다시 열면 그때의 + 자리가 새 기준이 된다.
  const again = menuPage();
  again.toggle.click();
  again.toggle.rect.top = 701.4;
  again.scroll(again.document);
  assert.equal(again.opened(), false);
  again.toggle.click();
  again.scroll(again.document);
  again.toggle.rect.top = 702.2;
  again.scroll(again.document);
  assert.equal(again.opened(), true, "새 기준(701.4)에서 0.8px");
  again.toggle.rect.top = 702.5;
  again.scroll(again.document);
  assert.equal(again.opened(), false, "새 기준(701.4)에서 1.1px");
});

test("Esc는 문서의 Esc 처리기(서랍·다른 메뉴)로 올리지 않고 메뉴만 닫은 뒤 + 버튼에 초점을 돌린다", () => {
  const page = menuPage();
  // chat.js처럼 문서에 걸린 Esc 처리기.
  let reached = 0;
  page.document.addEventListener("keydown", event => { if (event.key === "Escape") reached++; });
  page.toggle.click();
  page.key("ArrowDown");
  const inMenu = page.key("Escape");
  assert.deepEqual([inMenu.target, inMenu.stopped, inMenu.defaultPrevented], [page.item("graduation"), true, true]);
  assert.equal(page.opened(), false);
  assert.equal(page.state.focused, page.toggle);
  // 메뉴가 열린 채 초점이 + 버튼에 있을 때(마우스로 연 뒤 +로 돌아간 경우)도 같다.
  page.toggle.click();
  page.toggle.focus();
  const onToggle = page.key("Escape");
  assert.deepEqual([onToggle.stopped, onToggle.defaultPrevented], [true, true]);
  assert.equal(page.opened(), false);
  assert.equal(reached, 0);
  // 닫힌 뒤의 Esc는 막지 않아 서랍 같은 다른 처리기가 그대로 받는다.
  const passed = page.key("Escape");
  assert.deepEqual([passed.target, passed.stopped, passed.defaultPrevented], [page.toggle, false, false]);
  assert.equal(reached, 1);
});

test("Tab은 막지 않고 초점을 + 버튼에 먼저 돌려 놓은 뒤 메뉴를 닫아, 브라우저가 +에서 다음 칸으로 옮기게 한다", () => {
  for (const shiftKey of [false, true]) {
    const page = menuPage();
    page.toggle.click();
    page.key("End");
    const tab = page.key("Tab", { shiftKey });
    assert.deepEqual([tab.defaultPrevented, tab.stopped], [false, false], String(shiftKey));
    assert.equal(page.opened(), false, String(shiftKey));
    assert.equal(page.state.focused, page.toggle, String(shiftKey));
    // 대상 버튼은 눌리지 않는다.
    assert.equal(page.cards.calendar.presses, 0, String(shiftKey));
  }
});

test("바깥을 누르면 메뉴만 닫고 그 자리의 기본 동작은 막지 않으며, 메뉴 안이나 + 버튼을 누른 것은 바깥으로 보지 않는다", () => {
  const page = menuPage();
  page.toggle.click();
  // 항목 안의 아이콘, 메뉴의 빈 여백, + 버튼 안의 아이콘.
  for (const inside of [page.item("biskit").children[0], page.menu, page.toggle.children[0]]) {
    const event = page.press(inside);
    assert.equal(page.opened(), true);
    assert.equal(event.defaultPrevented, false);
  }
  // 대화 칸을 누른다. 그 칸의 처리기가 신호를 멈춰도(stopPropagation) 문서의 캡처 처리기가 먼저 받아 닫는다.
  page.transcript.addEventListener("pointerdown", event => event.stopPropagation());
  const outside = page.press(page.transcript);
  assert.equal(page.opened(), false);
  assert.deepEqual([outside.defaultPrevented, outside.stopped], [false, true]);
  // 숨는 메뉴 안에 초점을 남기지 않는다. 누른 자리로 초점을 옮기는 일은 브라우저가 이어서 한다.
  assert.equal(page.state.focused, page.toggle);
  // 초점이 이미 메뉴 밖(질문 칸)에 있으면 건드리지 않는다.
  page.toggle.click();
  page.question.focus();
  const again = page.press(page.body);
  assert.equal(page.opened(), false);
  assert.equal(again.defaultPrevented, false);
  assert.equal(page.state.focused, page.question);
  // 닫힌 메뉴에서는 바깥 누름이 아무 일도 하지 않는다.
  page.press(page.question);
  assert.equal(page.opened(), false);
  assert.equal(page.state.focused, page.question);
});

test("뒤로 가기·주소 조각 변화·홈↔채팅 전환·본문 화면 숨김이 있으면 열린 메뉴를 닫고, 화면이 그대로면 열어 둔다", () => {
  for (const type of ["popstate", "hashchange"]) {
    const page = menuPage({ view: "chat" });
    page.toggle.click();
    page.windowEvent(type);
    assert.equal(page.opened(), false, type);
    assert.equal(page.state.focused, page.toggle, type);
  }
  // 알림을 눌러 대화를 여는 것처럼 뒤로 가기 없이 화면만 바뀌는 경우. body의 data-view를 지켜본다.
  const page = menuPage({ view: "home" });
  page.toggle.click();
  // 같은 값이 다시 적히거나 지켜보지 않는 속성이 바뀐 것은 화면이 바뀐 것이 아니다.
  page.body.setAttribute("data-view", "home");
  page.body.setAttribute("data-theme", "dark");
  page.flush();
  assert.equal(page.opened(), true);
  page.show("chat");
  page.flush();
  assert.equal(page.opened(), false);
  // 기준은 메뉴를 연 화면이다. 채팅 화면에서 다시 열면 채팅 화면인 동안 열려 있고, 홈으로 바뀌면 닫는다.
  page.toggle.click();
  page.body.setAttribute("data-view", "chat");
  page.flush();
  assert.equal(page.opened(), true);
  page.show("home");
  page.flush();
  assert.equal(page.opened(), false);
  // 로그아웃처럼 data-view는 그대로인 채 본문 화면(#main-screen)만 숨는 경우. 포인터 누름이 없어도 닫는다.
  const logout = menuPage();
  logout.toggle.click();
  logout.screen.hidden = true;
  assert.equal(logout.flush(), 1);
  assert.equal(logout.opened(), false);
  assert.equal(logout.body.getAttribute("data-view"), "home");
});

test("대화 목록 서랍이 열리면(화면 낭독기로 연 경우 포함) 열린 메뉴를 닫고, 서랍이 열린 동안은 메뉴를 열지 않는다", () => {
  const page = menuPage({ view: "chat" });
  page.toggle.click();
  assert.equal(page.opened(), true);
  // 포인터 누름 없이 서랍이 열린다. chat.js는 body에 표시를 달고 질문 폼을 inert로 만든다.
  page.body.setAttribute("data-conversation-drawer", "open");
  page.composer.inert = true;
  page.flush();
  assert.equal(page.opened(), false);
  // 서랍이 열린 동안은 +를 눌러도, 화살표로도 열리지 않는다. 표시와 inert 가운데 하나만 남아 있어도 같다.
  const blocked = () => {
    page.toggle.click();
    page.send(page.toggle, "keydown", { key: "ArrowDown" });
    page.send(page.toggle, "keydown", { key: "ArrowUp" });
    return page.opened();
  };
  assert.equal(blocked(), false);
  page.body.removeAttribute("data-conversation-drawer");
  assert.equal(blocked(), false, "질문 폼이 inert인 동안");
  page.composer.inert = false;
  page.body.setAttribute("data-conversation-drawer", "open");
  assert.equal(blocked(), false, "서랍 표시가 있는 동안");
  // 서랍을 닫으면 다시 열 수 있다.
  page.body.removeAttribute("data-conversation-drawer");
  page.flush();
  page.toggle.click();
  assert.equal(page.opened(), true);
});

test("초점을 + 버튼으로 옮기는 모든 길에서 화면을 굴리지 않게(preventScroll) 옮긴다", () => {
  // 문서가 굴러 +가 옮겨 가서 닫을 때, 초점을 옮기며 화면을 +가 보이는 곳으로 되돌리면 학생이 굴린 자리를 잃는다.
  // 닫는 길마다, 그리고 메뉴를 연 채 초점만 +로 옮기는 두 경우에도 focus()에 preventScroll: true를 넘기는지 본다.
  const hideAll = page => { for (const node of [page.photo, ...Object.values(page.cards)]) node.hidden = true; };
  for (const [name, act, { setup = null, stays = false } = {}] of [
    ["+ 다시 누르기", page => page.toggle.click()],
    ["메뉴 안의 Esc", page => page.key("Escape")],
    ["+ 위의 Esc", page => page.key("Escape"), { setup: page => page.toggle.focus() }],
    ["Tab", page => page.key("Tab")],
    ["항목 고르기", page => page.item("photo").click()],
    ["바깥 누르기", page => page.press(page.transcript)],
    ["뒤로 가기", page => page.windowEvent("popstate")],
    ["주소 조각 변화", page => page.windowEvent("hashchange")],
    ["홈↔채팅 전환", page => { page.show("chat"); page.flush(); }],
    ["대화 목록 서랍 열림", page => { page.body.setAttribute("data-conversation-drawer", "open"); page.flush(); }],
    ["본문 화면 숨김", page => { page.screen.hidden = true; page.flush(); }],
    ["문서가 굴러 +가 옮겨 감", page => { page.toggle.rect.top = 400; page.scroll(page.document); }],
    ["창 크기가 바뀌어 +가 옮겨 감", page => { page.toggle.rect.left = 500; page.windowEvent("resize"); }],
    ["보이는 항목이 모두 사라짐", page => { hideAll(page); page.flush(); }],
    ["초점이 있던 항목이 잠김", page => { page.photo.disabled = true; page.flush(); }, { stays: true }],
    ["초점이 있던 항목이 숨음", page => { page.photo.hidden = true; page.flush(); }, { stays: true }],
  ]) {
    const page = menuPage();
    page.toggle.click();
    setup?.(page);
    // 여기까지의 초점 이동(첫 항목에 주기, 시험 준비)은 세지 않는다.
    page.focusCalls.length = 0;
    act(page);
    assert.equal(page.opened(), stays, name);
    const moved = page.focusCalls.filter(call => call.target === page.toggle);
    assert.ok(moved.length > 0, `${name}: 초점을 +로 옮기지 않았다`);
    for (const call of moved) assert.deepEqual(call.options, { preventScroll: true }, name);
  }
});

test("대상 버튼이 없거나 숨어 있으면 항목을 숨기고, 잠겨 있으면 항목도 잠가 초점과 화살표가 건너뛰며, 열 때마다 다시 본다", () => {
  // 클립 버튼은 문서에 없고, 비교과 카드는 aria-disabled로 잠겼고, 학사 일정 카드는 숨었다.
  const page = menuPage({ missing: ["#photo-attach"] });
  page.cards.biskit.setAttribute("aria-disabled", "true");
  page.cards.calendar.hidden = true;
  const table = () => page.items.map(item => [item.dataset.quickAction, item.hidden, item.disabled, item.getAttribute("aria-disabled")]);
  page.toggle.click();
  assert.deepEqual(table(), [
    ["photo", true, false, null],
    ["graduation", false, false, null],
    ["biskit", false, true, "true"],
    ["calendar", true, false, null],
  ]);
  // 첫 초점은 누를 수 있는 첫 항목에 가고, 화살표·Home·End도 잠기거나 숨은 항목에는 서지 않는다.
  assert.equal(page.state.focused, page.item("graduation"));
  for (const key of ["ArrowDown", "ArrowUp", "Home", "End"]) {
    page.key(key);
    assert.equal(page.state.focused, page.item("graduation"), key);
  }
  // 잠긴 항목에 click 신호가 들어와도 대상을 누르지 않고 메뉴도 그대로 둔다.
  page.send(page.item("biskit"), "click");
  assert.equal(page.cards.biskit.presses, 0);
  assert.equal(page.opened(), true);
  // 닫았다가 다시 열면 그사이 바뀐 대상을 다시 본다. 클립 버튼이 문서에 돌아왔지만 잠겨 있으면 항목도 잠근다.
  page.toggle.click();
  page.missing.delete("#photo-attach");
  page.photo.disabled = true;
  page.toggle.click();
  assert.deepEqual(table()[0], ["photo", false, true, "true"]);
  assert.equal(page.state.focused, page.item("graduation"));
  page.send(page.item("photo"), "click");
  assert.equal(page.photo.presses, 0);
  // 모두 풀린 뒤 다시 열면 네 항목이 모두 보이고 첫 항목이 초점을 받는다.
  page.toggle.click();
  page.photo.disabled = false;
  page.cards.biskit.removeAttribute("aria-disabled");
  page.cards.calendar.hidden = false;
  page.toggle.click();
  assert.deepEqual(table(), order.map(id => [id, false, false, null]));
  assert.equal(page.state.focused, page.item("photo"));
});

test("구분선은 첨부 묶음과 학사 기능 묶음 사이에 있고, 두 묶음에 모두 보이는 항목이 있을 때만 보인다", () => {
  const all = features.map(cardSelector);
  for (const [name, options, hidden, count] of [
    ["네 항목이 모두 있다", {}, false, 4],
    ["첨부 묶음의 클립 버튼이 없다", { missing: ["#photo-attach"] }, true, 3],
    ["학사 기능 셋이 모두 없다", { missing: all }, true, 1],
    ["묶음마다 하나씩 남았다", { missing: all.slice(0, 2) }, false, 2],
    ["클립 버튼이 잠겼다(잠긴 항목도 보이는 항목이다)", { locked: ["#photo-attach"] }, false, 4],
  ]) {
    const page = menuPage(options);
    assert.equal(page.rule.getAttribute("role"), "separator", name);
    // 첨부 묶음은 사진 첨부 한 항목이다. 구분선은 그 바로 뒤에 하나만 있다.
    assert.equal(page.menu.children.indexOf(page.rule), 1, name);
    assert.equal(page.menu.children.filter(node => node.getAttribute("role") === "separator").length, 1, name);
    page.toggle.click();
    assert.equal(page.opened(), true, name);
    assert.equal(page.items.filter(item => !item.hidden).length, count, name);
    assert.equal(page.rule.hidden, hidden, name);
  }
});

test("보이는 항목이 하나도 없으면 메뉴를 열지 않고, 모두 잠겨 있으면 열되 초점을 항목에 주지 않는다", () => {
  const none = menuPage({ missing: ["#photo-attach", ...features.map(cardSelector)] });
  none.toggle.focus();
  none.toggle.click();
  assert.equal(none.opened(), false);
  const arrow = none.key("ArrowDown");
  assert.equal(arrow.defaultPrevented, true);
  assert.equal(none.opened(), false);
  assert.equal(none.state.focused, none.toggle);
  // 답을 기다리는 동안처럼 네 대상이 모두 잠긴 경우. 무엇이 있는지 볼 수 있게 열고, 초점은 + 버튼에 남긴다.
  const busy = menuPage({ locked: ["#photo-attach"] });
  for (const card of Object.values(busy.cards)) card.disabled = true;
  busy.toggle.focus();
  busy.toggle.click();
  assert.equal(busy.opened(), true);
  assert.equal(busy.items.every(item => item.disabled && !item.hidden), true);
  assert.equal(busy.state.focused, busy.toggle);
  // 갈 곳이 없는 화살표는 초점을 옮기지 않고 메뉴도 그대로 둔다.
  for (const key of ["ArrowDown", "ArrowUp"]) assert.equal(busy.key(key).defaultPrevented, true, key);
  busy.send(busy.menu, "keydown", { key: "End" });
  assert.equal(busy.state.focused, busy.toggle);
  assert.equal(busy.opened(), true);
  busy.key("Escape");
  assert.equal(busy.opened(), false);
});

test("메뉴를 연 채 대상의 잠금·숨김이 바뀌면 항목이 바로 따라가고, 초점이 있던 항목이 잠기면 초점을 +로 옮긴다", () => {
  const page = menuPage({ locked: ["#photo-attach"] });
  page.toggle.click();
  assert.equal(page.item("photo").disabled, true);
  assert.equal(page.state.focused, page.item("graduation"));
  // 답이 끝나 chat.js가 사진 버튼 잠금을 푼다. 속성 변화 감시가 알린다.
  page.photo.disabled = false;
  assert.equal(page.flush(), 1);
  assert.deepEqual([page.item("photo").disabled, page.item("photo").getAttribute("aria-disabled")], [false, null]);
  page.item("photo").click();
  assert.equal(page.photo.clicks, 1);
  // aria-disabled로 잠기는 대상도 따라간다.
  page.toggle.click();
  page.cards.graduation.setAttribute("aria-disabled", "true");
  page.flush();
  assert.deepEqual([page.item("graduation").disabled, page.item("graduation").getAttribute("aria-disabled")], [true, "true"]);
  // 초점이 있던 항목이 잠기면 잠긴 버튼에 초점을 남기지 않고 +로 옮긴다. 메뉴는 열어 둔다.
  // 졸업 요건 진단이 잠겨 있으므로 사진 첨부에서 아래 화살표는 비교과 추천으로 간다.
  page.key("ArrowDown");
  assert.equal(page.state.focused, page.item("biskit"));
  page.cards.biskit.disabled = true;
  page.flush();
  assert.equal(page.item("biskit").disabled, true);
  assert.equal(page.state.focused, page.toggle);
  assert.equal(page.opened(), true);
  // 대상이 숨으면 항목도 숨고, 46px(항목 44 + 사이 2) 짧아진 메뉴를 + 위에 다시 붙인다.
  assert.equal(page.spot().y, "485px");
  page.cards.calendar.hidden = true;
  page.flush();
  assert.equal(page.item("calendar").hidden, true);
  assert.deepEqual(page.spot(), { x: "300px", y: "531px", side: "above" });
  // 보이는 항목이 하나도 남지 않으면 닫고 초점을 +에 둔다.
  for (const node of [page.photo, page.cards.graduation, page.cards.biskit]) node.hidden = true;
  page.flush();
  assert.equal(page.opened(), false);
  assert.equal(page.state.focused, page.toggle);
  // 닫힌 동안의 변화는 메뉴를 열지 않는다. 다음에 열 때 본다.
  page.photo.hidden = false;
  page.flush();
  assert.equal(page.opened(), false);
  page.toggle.click();
  assert.deepEqual(page.items.filter(item => !item.hidden).map(item => item.dataset.quickAction), ["photo"]);
});

test("메뉴를 연 채 초점이 있던 항목의 대상이 숨으면 초점을 +로 옮겨, 초점이 문서(body)로 떨어지지 않고 키보드로 계속 다룰 수 있다", () => {
  for (const [name, id, pick] of [
    ["첫 화면의 카드", "calendar", page => page.cards.calendar],
    ["입력 줄의 버튼", "photo", page => page.photo],
  ]) {
    const page = menuPage();
    let reached = 0;
    page.document.addEventListener("keydown", event => { if (event.key === "Escape") reached++; });
    page.toggle.click();
    page.key(id === "calendar" ? "End" : "Home");
    assert.equal(page.state.focused, page.item(id), name);
    // 대상이 숨어 항목도 숨는다. 브라우저는 숨은 요소의 초점을 body로 떨어뜨리므로(가짜 화면도 알림 뒤에 그렇게 한다),
    // 그 전에 스크립트가 +로 옮겨 두어야 한다. 메뉴는 열어 둔다.
    pick(page).hidden = true;
    page.flush();
    assert.equal(page.item(id).hidden, true, name);
    assert.equal(page.state.focused, page.toggle, name);
    assert.equal(page.opened(), true, name);
    // 화살표와 Esc가 계속 메뉴에 닿는다. 초점이 body에 있었다면 화살표는 아무 일도 하지 않고 Esc는 문서의 처리기로 간다.
    page.key("ArrowDown");
    assert.equal(page.state.focused, page.items.find(item => !item.hidden && !item.disabled), name);
    assert.equal(page.key("Escape").stopped, true, name);
    assert.equal(page.opened(), false, name);
    assert.equal(page.state.focused, page.toggle, name);
    assert.equal(reached, 0, name);
  }
  // 초점이 없는 항목이 숨을 때는 초점을 건드리지 않는다.
  const page = menuPage();
  page.toggle.click();
  page.focusCalls.length = 0;
  page.cards.calendar.hidden = true;
  page.flush();
  assert.equal(page.item("calendar").hidden, true);
  assert.equal(page.state.focused, page.item("photo"));
  assert.deepEqual(page.focusCalls, []);
});

test("열어 둔 사이 대상이 숨거나 잠기거나 문서에서 떨어져 나가면, 변화 알림이 오기 전에 골라도 누르지 않는다", () => {
  for (const [name, id, pick, change] of [
    ["클립 버튼이 숨음", "photo", page => page.photo, node => { node.hidden = true; }],
    ["사진 버튼이 잠김", "photo", page => page.photo, node => { node.disabled = true; }],
    ["사진 버튼이 aria-disabled", "photo", page => page.photo, node => node.setAttribute("aria-disabled", "true")],
    ["카드가 숨음", "calendar", page => page.cards.calendar, node => { node.hidden = true; }],
    ["카드가 잠김", "graduation", page => page.cards.graduation, node => { node.disabled = true; }],
    ["카드가 aria-disabled", "biskit", page => page.cards.biskit, node => node.setAttribute("aria-disabled", "true")],
    ["카드가 문서에서 떨어져 나감", "calendar", page => page.cards.calendar, node => { node.isConnected = false; }],
  ]) {
    const page = menuPage();
    page.toggle.click();
    // 속성 변화 알림(flush)을 보내지 않은 채 바꾼다. 항목은 아직 누를 수 있게 보인다.
    change(pick(page));
    assert.equal(page.item(id).disabled || page.item(id).hidden, false, name);
    page.item(id).click();
    assert.equal(pick(page).presses, 0, name);
    // 메뉴는 닫고 초점은 +에 둔다.
    assert.equal(page.opened(), false, name);
    assert.equal(page.state.focused, page.toggle, name);
    assert.equal(page.pendingFrames.size, 0, name);
  }
});

test("사진 항목은 첫 화면과 채팅 화면 모두에서 입력 줄의 클립 버튼을 그 자리에서 한 번 누르고 홈으로 가지 않는다", () => {
  for (const view of ["home", "chat"]) {
    const page = menuPage({ view });
    // 클립 버튼이 눌리는 순간의 모습. 메뉴는 이미 닫혔고 초점은 +에 있어, 사진 창을 닫으면 초점이 + 버튼에 남는다.
    const seen = [];
    page.photo.addEventListener("click", () => seen.push([page.state.focused, page.menu.hidden, page.toggle.getAttribute("aria-expanded")]));
    page.toggle.click();
    page.item("photo").click();
    assert.deepEqual(seen, [[page.toggle, true, "false"]], view);
    assert.equal(page.photo.clicks, 1, view);
    // 홈 버튼을 누르지 않고 화면 갱신도 기다리지 않는다. 화면도 그대로다.
    assert.deepEqual([page.home.presses, page.pendingFrames.size, page.timers.size], [0, 0, 0], view);
    assert.equal(page.body.getAttribute("data-view"), view, view);
    assert.deepEqual(Object.values(page.cards).map(card => card.presses), [0, 0, 0], view);
    // 닫힌 메뉴의 항목에 늦은 click이 들어와도 다시 누르지 않는다.
    page.send(page.item("photo"), "click");
    assert.equal(page.photo.presses, 1, view);
  }
});

test("첫 화면에서는 학사 카드를 바로 누르고, 채팅 화면에서는 홈 버튼을 누른 뒤 홈 화면이 적용되어 카드가 다시 붙으면 누른다", () => {
  for (const feature of features) {
    const page = menuPage({ view: "home" });
    page.toggle.click();
    page.item(feature).click();
    assert.deepEqual(features.map(each => page.cards[each].clicks), features.map(each => Number(each === feature)), feature);
    assert.deepEqual([page.home.presses, page.pendingFrames.size, page.photo.presses], [0, 0, 0], feature);
    assert.equal(page.opened(), false, feature);
    assert.equal(page.state.focused, page.toggle, feature);
  }
  const page = menuPage({ view: "chat" });
  // 채팅 화면에서는 카드가 문서 밖에 있어 다시 찾을 수 없다. 스크립트가 처음에 찾아 둔 카드를 쓴다.
  for (const feature of features) page.missing.add(cardSelector(feature));
  page.toggle.click();
  assert.deepEqual(page.items.map(item => item.hidden), [false, false, false, false]);
  page.item("graduation").click();
  assert.equal(page.opened(), false);
  assert.deepEqual([page.home.clicks, page.cards.graduation.presses], [1, 0]);
  // 아직 채팅 화면이다. 화면 갱신마다 다시 본다.
  assert.equal(page.frames(), 1);
  assert.equal(page.frames(), 1);
  assert.equal(page.cards.graduation.presses, 0);
  // 홈 화면이 적용됐지만 카드는 아직 문서에 붙지 않았다. 돌아가는 전환 방향 기록(back)은 채팅 요청이 아니다.
  page.body.setAttribute("data-view", "home");
  assert.equal(page.body.getAttribute("data-chat-direction"), "back");
  page.frames();
  assert.equal(page.cards.graduation.presses, 0);
  page.cards.graduation.isConnected = true;
  page.frames();
  assert.equal(page.cards.graduation.clicks, 1);
  // 한 번만 누르고 기다리기를 끝낸다. 다른 대상은 건드리지 않는다.
  assert.equal(page.pendingFrames.size, 0);
  assert.equal(page.frames(), 0);
  assert.deepEqual([page.home.clicks, page.cards.graduation.clicks, page.cards.biskit.presses, page.cards.calendar.presses, page.photo.presses],
    [1, 1, 0, 0, 0]);
  // 카드가 문서에 붙어 있는지 알려 주지 않는 환경(isConnected 없음)에서도 홈 화면이 적용될 때까지는 기다린다.
  const plain = menuPage({ view: "chat" });
  plain.cards.calendar.isConnected = undefined;
  plain.toggle.click();
  plain.item("calendar").click();
  plain.frames();
  assert.equal(plain.cards.calendar.presses, 0);
  plain.body.setAttribute("data-view", "home");
  plain.frames();
  assert.equal(plain.cards.calendar.clicks, 1);
});

test("홈으로 가는 사이 뒤로 가기·다른 곳 누르기·로그인 화면 전환·메뉴 다시 열기·새 대화 요청이 있거나 카드가 잠기면 누르지 않는다", () => {
  for (const [name, interrupt] of [
    ["뒤로 가기", page => page.windowEvent("popstate")],
    ["주소 조각 변화", page => page.windowEvent("hashchange")],
    ["다른 곳 누르기", page => page.press(page.transcript)],
    ["로그인 화면으로 바뀜", page => { page.screen.hidden = true; }],
    ["+를 눌러 메뉴 다시 열기", page => page.toggle.click()],
    ["화살표로 메뉴 다시 열기", page => page.send(page.toggle, "keydown", { key: "ArrowDown" })],
    ["새 대화 요청(전환 방향 기록)", page => page.body.setAttribute("data-chat-direction", "forward")],
    ["새 대화 요청(#chat 주소)", page => { page.window.location.hash = "#chat"; }],
    ["카드가 잠김", page => { page.cards.biskit.disabled = true; }],
    ["카드가 숨음", page => { page.cards.biskit.hidden = true; }],
    ["카드가 aria-disabled", page => page.cards.biskit.setAttribute("aria-disabled", "true")],
  ]) {
    const page = menuPage({ view: "chat" });
    page.toggle.click();
    page.item("biskit").click();
    assert.equal(page.home.clicks, 1, name);
    assert.equal(page.pendingFrames.size, 1, name);
    interrupt(page);
    // 그 뒤 홈 화면이 적용되어도 카드를 누르지 않고, 더 기다리지도 않는다.
    page.show("home");
    page.frames();
    page.frames();
    assert.equal(page.cards.biskit.presses, 0, name);
    assert.equal(page.pendingFrames.size, 0, name);
  }
  // + 버튼을 누르기만 한 것(pointerdown)은 다른 곳을 누른 것이 아니다.
  const page = menuPage({ view: "chat" });
  page.toggle.click();
  page.item("biskit").click();
  page.press(page.toggle.children[0]);
  page.show("home");
  page.frames();
  assert.equal(page.cards.biskit.clicks, 1);
});

test("홈 버튼을 누를 수 없거나 1.5초 안에 홈 화면이 오지 않으면 기다리지 않고, 늦게 온 홈 화면에서 카드를 누르지 않는다", () => {
  for (const [name, block] of [
    ["홈 버튼이 없음", page => page.missing.add("#home-button")],
    ["홈 버튼이 숨음", page => { page.home.hidden = true; }],
    ["홈 버튼이 잠김", page => { page.home.disabled = true; }],
  ]) {
    const page = menuPage({ view: "chat" });
    block(page);
    page.toggle.click();
    page.item("calendar").click();
    assert.equal(page.opened(), false, name);
    assert.deepEqual([page.home.presses, page.pendingFrames.size], [0, 0], name);
    page.show("home");
    page.frames();
    assert.equal(page.cards.calendar.presses, 0, name);
  }
  // 1.5초까지는 화면 갱신마다 기다리고, 넘으면 그만둔다.
  const late = menuPage({ view: "chat" });
  late.toggle.click();
  late.item("calendar").click();
  late.clock.now += 1500;
  late.frames();
  assert.equal(late.pendingFrames.size, 1);
  late.clock.now += 1;
  late.frames();
  assert.equal(late.pendingFrames.size, 0);
  late.show("home");
  late.frames();
  assert.equal(late.cards.calendar.presses, 0);
  // 한도 안에 홈 화면이 오면 누른다.
  const intime = menuPage({ view: "chat" });
  intime.toggle.click();
  intime.item("calendar").click();
  intime.clock.now += 1500;
  intime.show("home");
  intime.frames();
  assert.equal(intime.cards.calendar.clicks, 1);
});

test("화면 갱신 API(requestAnimationFrame)가 없으면 16ms 타이머로 홈 화면을 기다린다", () => {
  const page = menuPage({ view: "chat", animationFrame: false });
  const delays = () => [...page.timers.values()].map(timer => timer.delay);
  page.toggle.click();
  // 메뉴를 여닫는 데는 타이머를 쓰지 않는다.
  assert.deepEqual(delays(), []);
  page.item("graduation").click();
  assert.deepEqual(delays(), [16]);
  page.tick();
  assert.deepEqual(delays(), [16]);
  assert.equal(page.cards.graduation.presses, 0);
  page.show("home");
  page.tick();
  assert.equal(page.cards.graduation.clicks, 1);
  assert.deepEqual(delays(), []);
});

test("+ 버튼의 아래·위 화살표는 메뉴를 열어 첫·끝 항목에 초점을 주고, 열려 있으면 초점만 옮긴다", () => {
  const page = menuPage();
  page.toggle.focus();
  const down = page.key("ArrowDown");
  assert.equal(down.defaultPrevented, true);
  assert.equal(page.opened(), true);
  assert.equal(page.state.focused, page.item("photo"));
  page.key("Escape");
  const up = page.key("ArrowUp");
  assert.equal(up.defaultPrevented, true);
  assert.equal(page.opened(), true);
  assert.equal(page.state.focused, page.item("calendar"));
  // 메뉴가 열린 채 초점이 +에 있으면 닫지 않고 첫·끝 항목으로 옮긴다.
  for (const [key, id] of [["ArrowDown", "photo"], ["ArrowUp", "calendar"]]) {
    page.toggle.focus();
    assert.equal(page.key(key).defaultPrevented, true, key);
    assert.equal(page.opened(), true, key);
    assert.equal(page.state.focused, page.item(id), key);
  }
  // 끝 항목이 잠겨 있으면 누를 수 있는 마지막 항목에 준다.
  const locked = menuPage();
  locked.cards.calendar.disabled = true;
  locked.toggle.focus();
  locked.key("ArrowUp");
  assert.equal(locked.state.focused, locked.item("biskit"));
  // 다른 키는 막지 않는다.
  locked.toggle.focus();
  for (const key of ["a", "Tab", "ArrowLeft"]) assert.equal(locked.key(key).defaultPrevented, false, key);
});

test("메뉴 안에서는 아래·위 화살표로 누를 수 있는 항목을 차례로 돌고 Home·End로 처음·끝에 간다", () => {
  const page = menuPage();
  page.toggle.click();
  const walk = keys => keys.map(key => {
    const event = page.key(key);
    assert.equal(event.defaultPrevented, true, key);
    return page.state.focused.dataset.quickAction;
  });
  // 끝에서 아래로 가면 처음으로, 처음에서 위로 가면 끝으로 넘어간다.
  assert.deepEqual(walk(["ArrowDown", "ArrowDown", "ArrowDown", "ArrowDown"]), ["graduation", "biskit", "calendar", "photo"]);
  assert.deepEqual(walk(["ArrowUp", "ArrowUp", "Home", "End", "Home"]), ["calendar", "biskit", "photo", "calendar", "photo"]);
  // 잠긴 항목(졸업 요건 진단)은 건너뛴다.
  page.cards.graduation.disabled = true;
  page.flush();
  assert.deepEqual(walk(["ArrowDown", "ArrowDown", "ArrowDown", "ArrowUp", "ArrowUp"]),
    ["biskit", "calendar", "photo", "calendar", "biskit"]);
  // 글자 키는 막지 않고 초점도 그대로다.
  const letter = page.key("a");
  assert.equal(letter.defaultPrevented, false);
  assert.equal(page.state.focused, page.item("biskit"));
  assert.equal(page.opened(), true);
});

test("Enter를 누르고 있어 되풀이되는 키는 막아, 고른 항목을 두 번 실행하거나 닫힌 메뉴를 다시 열어 실행을 취소하지 않는다", () => {
  // +에서 Enter를 누르고 있으면 메뉴가 열리고, 이어지는 되풀이 Enter는 초점을 받은 첫 항목을 누르지 않는다.
  const page = menuPage();
  page.toggle.focus();
  page.hold(3);
  assert.equal(page.opened(), true);
  assert.equal(page.state.focused, page.item("photo"));
  assert.equal(page.photo.presses, 0);
  // 항목에서 Enter를 누르고 있으면 한 번만 실행한다. 초점이 +로 돌아온 뒤의 되풀이 Enter는 메뉴를 다시 열지 않는다.
  page.hold(3);
  assert.equal(page.photo.clicks, 1);
  assert.equal(page.opened(), false);
  assert.equal(page.state.focused, page.toggle);
  // 채팅 화면에서 학사 기능을 Enter로 고른 경우. 메뉴가 다시 열리면 홈으로 가던 실행이 취소된다.
  const chatView = menuPage({ view: "chat" });
  chatView.toggle.click();
  chatView.key("End");
  chatView.hold(3);
  assert.equal(chatView.home.clicks, 1);
  assert.equal(chatView.opened(), false);
  chatView.show("home");
  chatView.frames();
  assert.equal(chatView.cards.calendar.clicks, 1);
  // 되풀이되는 Space도 막고, 새로 누른 Enter·Space는 막지 않는다(버튼이 스스로 click을 낸다).
  const keys = menuPage();
  for (const key of ["Enter", " "]) {
    assert.equal(keys.send(keys.toggle, "keydown", { key, repeat: true }).defaultPrevented, true, key);
    assert.equal(keys.send(keys.toggle, "keydown", { key }).defaultPrevented, false, key);
  }
  keys.toggle.click();
  for (const key of ["Enter", " "]) {
    assert.equal(keys.key(key, { repeat: true }).defaultPrevented, true, key);
    assert.equal(keys.key(key).defaultPrevented, false, key);
  }
  assert.equal(keys.opened(), true);
  assert.equal(keys.photo.presses, 0);
});

test("문구는 스크립트의 세 언어 사전에서 고르고 <html lang>이 바뀌면 다시 쓴다", () => {
  const expected = {
    ko: ["첨부·바로가기", "사진 첨부", "졸업 요건 진단", "비교과 추천", "학사 일정"],
    en: ["Attach and shortcuts", "Attach photo", "Graduation check", "Extracurricular picks", "Academic calendar"],
    zh: ["附件与快捷方式", "附加照片", "毕业检查", "非学科活动推荐", "学年日程"],
    hi: ["अटैचमेंट और शॉर्टकट", "फ़ोटो जोड़ें", "ग्रेजुएशन जाँच", "पाठ्येतर सुझाव", "शैक्षणिक कैलेंडर"],
  };
  const written = page => [page.toggle.getAttribute("aria-label"), page.menu.getAttribute("aria-label"), ...page.names()];
  const page = menuPage({ lang: "en-US" });
  assert.deepEqual(written(page), [expected.en[0], ...expected.en]);
  // 열려 있는 메뉴의 글자도 바로 바뀐다. 모르는 언어와 빈 값은 한국어로 쓴다.
  page.toggle.click();
  for (const [lang, key] of [["zh-Hans", "zh"], ["ko", "ko"], ["EN", "en"], ["ja", "ko"], ["hi", "hi"], ["hil", "ko"], ["zh", "zh"], ["", "ko"]]) {
    page.root.setAttribute("lang", lang);
    assert.equal(page.flush(), 1, lang);
    assert.deepEqual(written(page), [expected[key][0], ...expected[key]], lang);
  }
  assert.equal(page.opened(), true);
  // 네 사전은 같은 열쇠를 갖고 빈 문구가 없다.
  const tables = runInNewContext(`(${/const text = (\{[\s\S]*?\n {2}\});/.exec(source)[1]})`, {});
  assert.deepEqual(Object.keys(tables), ["ko", "en", "zh", "hi"]);
  for (const [lang, table] of Object.entries(tables)) {
    assert.deepEqual(Object.keys(table), ["toggle", ...order], lang);
    assert.deepEqual(Object.values(table), expected[lang], lang);
  }
  // 학사 기능의 이름은 첫 화면 카드의 제목과 같고, 영어·중국어 이름도 chat.js가, 힌디어 이름도 lang-hi.js가 그 카드에 쓰는 번역과 같다.
  for (const feature of features) {
    const title = new RegExp(`data-feature="${feature}"[^>]*>[\\s\\S]*?<span class="card-title">([^<]+)</span>`).exec(html)[1];
    assert.equal(tables.ko[feature], title, feature);
    // 카드의 번역에는 좁은 칸에서 줄을 바꿀 자리(보이지 않는 붙임표 \\u00ad)가 들어 있을 수 있다. 읽히는 글은 같다.
    for (const lang of ["en", "zh"]) assert.ok(chat.replaceAll("\\u00ad", "").includes(`"${title}": "${tables[lang][feature]}"`), `${feature}/${lang}`);
    assert.ok(hindi.includes(`"${title}": "${tables.hi[feature]}"`), `${feature}/hi`);
  }
  // chat.js의 고정 문구 번역은 + 버튼과 메뉴를 건너뛴다. 두 곳의 글자는 이 스크립트만 쓴다.
  assert.match(chat, /const staticSkip = \[[^;]*"\.quick-menu", "\.quick-toggle"[^;]*\]\.join\(", "\);/);
});

test("CSS는 chat.css에 이미 있는 색 이름표만 쓰고 새 색·그림 파일·url()을 쓰지 않는다", () => {
  const colour = /^(?:var\(--[a-z-]+\)|transparent|currentColor|none)$/;
  for (const { selector, body } of everyRule(css)) {
    for (const [property, value] of declarations(body)) {
      const where = `${selector} { ${property}: ${value} }`;
      assert.doesNotMatch(value, /#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix)\(/i, where);
      assert.doesNotMatch(value, /url\(|image-set\(|gradient\(/i, where);
      // 색을 받는 속성은 이름표나 색이 없는 값만 쓴다.
      if (["color", "background", "background-color", "border-color", "stroke", "fill"].includes(property)) assert.match(value, colour, where);
      if (["border", "outline"].includes(property)) assert.match(value, /^\dpx solid (?:var\(--[a-z-]+\)|transparent)$/, where);
      if (property === "box-shadow") assert.equal(value.replace(/var\(--[a-z-]+\)/g, "").replace(/-?[\d.]+(?:px)?/g, "").replace(/[\s,]/g, ""), "", where);
    }
  }
  assert.doesNotMatch(styles, /url\(\s*[^)\s]/);
  // 쓰는 이름표는 모두 chat.css에 정의돼 있다. 자리 값 네 개만 스크립트가 주고, CSS는 그 값이 없을 때 쓸 기본값을 적어 둔다.
  const placed = { "--quick-menu-x": source, "--quick-menu-y": source, "--choice-menu-indicator-y": chat, "--choice-menu-indicator-h": chat };
  const used = [...new Set([...css.matchAll(/var\((--[a-z0-9-]+)/g)].map(match => match[1]))];
  assert.ok(used.length >= 10, String(used));
  for (const name of used) {
    if (placed[name]) {
      assert.ok(placed[name].includes(`setProperty("${name}"`), `${name}을 주는 스크립트가 없다`);
      assert.match(css, new RegExp(`var\\(${name}, \\d+px\\)`), `${name}의 기본값이 없다`);
    } else assert.match(baseCss, new RegExp(`[\\s;{]${name}\\s*:`), `${name}은 chat.css에 없는 이름표다`);
  }
  // 이름표를 새로 만들지도 않는다.
  assert.doesNotMatch(css, /[\s;{]--[a-z0-9-]+\s*:/);
});

test("클립 버튼을 줄에서 감추는 규칙은 미디어 쿼리 밖에 있어 모든 폭에 적용되고, + 메뉴가 켜진 줄에만 걸린다", () => {
  const rules = topRules(css);
  const hiding = rules.filter(each => /#photo-attach|#handwriting-button/.test(each.selector));
  assert.equal(hiding.length, 1);
  // 감추는 것은 클립 버튼 하나다. 펜 버튼은 2026-12-22에 문서에서 빠졌고, 질문 칸은 감추지 않는다.
  assert.deepEqual(hiding[0].selector.split(",").map(part => part.trim()), [".composer-row[data-quick-actions] > #photo-attach"]);
  assert.deepEqual(declarations(hiding[0].body), [["display", "none"]]);
  assert.doesNotMatch(css, /handwriting/);
  // @media·@supports 안에는 클립 버튼을 다루는 규칙이 없고, 화면 폭으로 나누는 미디어 쿼리도 없다.
  const blocks = rules.filter(each => each.selector.startsWith("@"));
  assert.deepEqual(blocks.map(each => each.selector), ["@supports (transition-timing-function: linear(0, 1))", "@media (prefers-reduced-motion: reduce)"]);
  for (const block of blocks) assert.doesNotMatch(block.body, /#photo-attach|#handwriting-button|composer-row/, block.selector);
  assert.doesNotMatch(css, /@media[^{]*width/);
  // 스크립트가 줄에 표시(data-quick-actions)를 달아야 규칙이 걸린다. 스크립트가 돌지 않은 줄에서는 클립 버튼이 그대로 보인다.
  const page = menuPage();
  assert.equal(page.row.getAttribute("data-quick-actions"), "");
  assert.equal(menuPage({ missing: [".composer-row"] }).row.getAttribute("data-quick-actions"), null);
  // 클립 버튼은 숨김 속성 없이 문서에 그대로 남아, 메뉴가 대신 누를 수 있다.
  page.toggle.click();
  assert.deepEqual([page.photo.parent, page.photo.hidden], [page.row, false]);
});

test("메뉴는 답변 모드 메뉴(.choice-menu)와 같은 면·테두리·그림자를 쓰는 화면 고정 층이고, 숨긴 메뉴·항목·구분선은 보이지 않는다", () => {
  const mine = ruleOf(css, ".quick-menu"), theirs = ruleOf(baseCss, ".choice-menu");
  assert.equal(theirs.position, "fixed");
  for (const property of ["position", "z-index", "display", "gap", "overflow-y", "padding", "border", "border-radius", "background", "color", "box-shadow"]) {
    assert.ok(theirs[property], property);
    assert.equal(mine[property], theirs[property], property);
  }
  // 자리는 스크립트가 적는 두 값으로 정한다.
  assert.deepEqual([mine.left, mine.top], ["var(--quick-menu-x, 16px)", "var(--quick-menu-y, 16px)"]);
  // 화면보다 커지지 않는다. 높이가 모자라면 메뉴 안에서 굴린다. 가짜 화면의 메뉴 상자도 이 크기로 센다.
  assert.equal(mine.width, "min(232px, calc(100vw - 16px))");
  assert.equal(mine["max-height"], "calc(100dvh - 16px)");
  assert.deepEqual([mine.padding, mine.gap, mine.border.split(" ")[0]], ["6px", "2px", "1px"]);
  // display 값을 준 요소는 hidden 속성만으로 숨지 않는다. 세 곳 모두 [hidden] 규칙을 둔다.
  for (const selector of [".quick-menu", ".quick-menu-item", ".quick-menu-rule"]) {
    assert.deepEqual(declarations(topRules(css).find(each => each.selector === `${selector}[hidden]`)?.body ?? ""), [["display", "none"]], selector);
  }
  // 항목은 44px 조작 영역을 지키고, 초점 테두리와 잠긴 모습이 있다.
  const item = ruleOf(css, ".quick-menu-item");
  assert.deepEqual([item["min-height"], item.width, item.background, item.color], ["44px", "100%", "transparent", "var(--ink)"]);
  assert.equal(ruleOf(css, ".quick-menu-item:focus-visible").outline, "2px solid var(--focus-ring)");
  assert.deepEqual(ruleOf(css, ".quick-menu-item:disabled"), { color: "var(--muted)", cursor: "not-allowed" });
  const rule = ruleOf(css, ".quick-menu-rule");
  assert.deepEqual([rule.height, rule.margin, rule.background], ["1px", "4px 6px", "var(--line)"]);
  // 열린 + 버튼은 테두리·바탕이 바뀌고 그림이 ×로 돈다.
  assert.deepEqual(ruleOf(css, '.quick-toggle[aria-expanded="true"]'), { "border-color": "var(--focus-ink)", background: "var(--tint)" });
  assert.equal(ruleOf(css, '.quick-toggle[aria-expanded="true"] svg').transform, "rotate(45deg)");
  // 옛 링의 규칙은 남아 있지 않다.
  assert.doesNotMatch(css, /quick-ring|quick-item|--qa-|data-layout|data-compact|data-settled/);
});

test("남은 움직임은 300ms 안의 transition뿐이고 동작 줄이기에서 모두 끄며, 선택 표시와 보내기 그림 규칙은 그대로 있다", () => {
  const rules = topRules(css);
  const calm = rules.find(each => each.selector === "@media (prefers-reduced-motion: reduce)");
  const stopped = topRules(calm.body).flatMap(each => {
    assert.deepEqual(declarations(each.body), [["transition", "none !important"]], each.selector);
    return each.selector.split(",").map(part => part.trim());
  });
  // 움직임(transition)을 주는 규칙의 선택자는 빠짐없이 동작 줄이기 묶음에 들어 있다.
  const moving = rules.filter(each => each !== calm).flatMap(each => (each.selector.startsWith("@") ? topRules(each.body) : [each]))
    .filter(each => declarations(each.body).some(([property, value]) => property.startsWith("transition") && value !== "none"));
  assert.deepEqual(moving.map(each => each.selector).sort(),
    [".choice-menu-indicator", '.choice-menu-indicator[data-phase="settle"]', '.choice-menu-indicator[data-phase="settle"]', ".quick-toggle svg"]);
  for (const each of moving) for (const part of each.selector.split(",").map(part => part.trim())) {
    assert.ok(stopped.includes(part), `${part}의 움직임을 끄는 규칙이 없다`);
  }
  // 메뉴 자체는 움직임 없이 바로 열리고 닫힌다. 스크립트도 숨김을 미루는 타이머를 쓰지 않는다.
  for (const selector of [".quick-menu", ".quick-menu-item", ".quick-menu-rule", ".quick-menu-name"]) assert.equal(ruleOf(css, selector).transition, undefined, selector);
  const page = menuPage();
  page.toggle.click();
  page.toggle.click();
  assert.deepEqual([page.timers.size, page.pendingFrames.size], [0, 0]);
  for (const [, duration] of css.matchAll(/(\d+)ms/g)) assert.ok(Number(duration) <= 300, duration);
  assert.doesNotMatch(css, /\banimation\b|@keyframes|infinite|touch-action|textarea|#question|filter\s*:/i);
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

test("스크립트는 질문 칸과 외부 자원을 건드리지 않고 이모지를 쓰지 않는다", () => {
  assert.doesNotMatch(code, /textarea|#question|innerHTML|insertAdjacentHTML|\.src\s*=|fetch\(|XMLHttpRequest|import\(|setInterval|touchAction|localStorage|sessionStorage|cookie/);
  assert.deepEqual([...code.matchAll(/https?:\/\/[^\s"'`]+/g)].map(match => match[0]), ["http://www.w3.org/2000/svg"]);
  assert.doesNotMatch(source + styles, /✨|[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/u);
  // 메뉴를 열고, 돌아다니고, 고르고, 닫는 동안 질문 칸에는 아무것도 붙이거나 덮지 않는다.
  const page = menuPage();
  page.toggle.click();
  page.key("ArrowDown");
  page.key("Escape");
  page.toggle.click();
  page.item("photo").click();
  page.toggle.click();
  page.press(page.question);
  assert.deepEqual([page.question.parent, page.row.children.indexOf(page.question)], [page.row, 2]);
  assert.deepEqual([page.question.listeners.size, page.question.attributes.size, page.question.style.props.size, page.question.children.length,
    page.question.hidden, page.question.disabled, page.question.inert], [0, 0, 0, 0, false, false, false]);
  // 질문 칸을 찾지도 않는다. 첫 화면에서 찾는 것은 입력 줄, 대신 누를 버튼·카드, 본문 화면, 질문 폼(서랍 확인)뿐이다.
  assert.deepEqual([...new Set(page.lookups)].sort(), [".composer-row", "#photo-attach", "#main-screen", "#composer",
    ...features.map(cardSelector)].sort());
  // 채팅 화면에서 학사 기능을 고를 때만 홈 버튼을 더 찾는다.
  const chatView = menuPage({ view: "chat" });
  chatView.toggle.click();
  chatView.item("calendar").click();
  assert.deepEqual([...new Set(chatView.lookups)].filter(selector => !page.lookups.includes(selector)), ["#home-button"]);
  // 메뉴는 body 아래 고정 층이라 질문 칸을 감싸지 않는다. 문서에 처리기를 다는 신호는 바깥 누름과 굴림 둘뿐이다.
  assert.equal(page.menu.contains(page.question) || page.row.contains(page.menu), false);
  assert.deepEqual(page.listeners.document.map(each => [each.type, each.capture]), [["pointerdown", true], ["scroll", true]]);
  assert.deepEqual(page.listeners.window.map(each => each.type).sort(), ["hashchange", "popstate", "resize"]);
});
