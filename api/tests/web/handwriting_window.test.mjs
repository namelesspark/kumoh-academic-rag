// 손글씨 창(handwriting.js·handwriting.css, 2027-01-01). 브라우저 없이 작은 가짜 화면으로 창의 동작을 본다.
// 글씨를 실제로 얼마나 잘 읽는지는 서버의 AI 모델이 정하므로 여기서 볼 수 없다. 여기서는 가상의 답을 돌려준다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const html = read("index.html"), chat = read("assets/chat.js"), hindi = read("assets/lang-hi.js"), source = read("assets/handwriting.js"), css = read("assets/handwriting.css");
const settle = async () => { for (let turn = 0; turn < 30; turn++) await Promise.resolve(); };

// 창이 쓰는 기능만 있는 가짜 화면. 시계는 wait(밀리초)로만 간다.
function page({ lang = "ko", view = "home", width = 1280, height = 800, rowTop = 220, coarse = false, answer = async () => ({ text: "가상 질문" }), value = "", pending = false, followed = null, sized = false } = {}) {
  let clock = 0, focused = null, timers = [], nextTimer = 1;
  const listeners = { document: [], window: [], view: [] }, observers = [], grown = [], pens = [], posts = [], lines = [], inserted = [], submitted = [], studentChanged = [], langChanged = [], renewed = [];
  class El {
    constructor(tag) {
      Object.assign(this, { tag, children: [], attributes: new Map(), listeners: new Map(), dataset: {}, className: "", id: "", hidden: false, disabled: false, parent: null, words: "", rect: null, props: new Map() });
      this.style = { setProperty: (name, next) => this.props.set(name, String(next)), getPropertyValue: name => this.props.get(name) ?? "" };
    }
    get firstChild() { return this.children[0] ?? null; }
    get firstElementChild() { return this.children.find(child => child instanceof El) ?? null; }
    get nextSibling() { const all = this.parent?.children ?? []; return all[all.indexOf(this) + 1] ?? null; }
    get textContent() { return this.words + this.children.map(child => (child instanceof El ? child.textContent : child)).join(""); }
    set textContent(next) { this.children = []; this.words = String(next); }
    take(node) { if (!(node instanceof El)) return; if (node.parent) node.parent.children = node.parent.children.filter(child => child !== node); node.parent = this; }
    append(...nodes) { for (const node of nodes) { this.take(node); this.children.push(node); } }
    insertBefore(node, next) { this.take(node); const at = this.children.indexOf(next); this.children.splice(at < 0 ? this.children.length : at, 0, node); }
    replaceChildren(...nodes) { this.children = []; this.words = ""; this.append(...nodes); }
    remove() { if (this.parent) this.parent.children = this.parent.children.filter(child => child !== this); this.parent = null; }
    setAttribute(name, next) { const was = this.getAttribute(name); this.attributes.set(name, String(next)); this.changed(name, was); }
    getAttribute(name) { return this.attributes.get(name) ?? null; }
    removeAttribute(name) { const was = this.getAttribute(name); this.attributes.delete(name); this.changed(name, was); }
    toggleAttribute(name, on) { if (on) this.attributes.set(name, ""); else this.attributes.delete(name); }
    changed(name, was = null) { for (const each of observers) if (each.node === this && each.filter.includes(name)) each.callback([{ attributeName: name, oldValue: was }]); }
    addEventListener(type, listener, capture) { this.listeners.set(type, [...(this.listeners.get(type) ?? []), { listener, capture: capture === true }]); }
    contains(node) { for (let now = node; now; now = now.parent) if (now === this) return true; return false; }
    closest(tag) { for (let now = this; now; now = now.parent) if (now.tag === tag) return now; return null; }
    querySelector(selector) { return find(this, selector); }
    focus() { if (!this.disabled) focused = this; }
    blur() { if (focused === this) focused = null; }
    setPointerCapture() {}
    click(detail = 1) { if (!this.disabled) fire(this, "click", { detail }); }
    get clientWidth() { return this.view?.[0] ?? this.getBoundingClientRect().width; }
    set clientHeight(next) { this.view = [this.view?.[0], next]; }
    get clientHeight() { return this.view?.[1] ?? this.getBoundingClientRect().height; }
    get offsetHeight() { return this.getBoundingClientRect().height; }
    getBoundingClientRect() { const [left, top, w, h] = this.rect?.() ?? [0, 0, 0, 0]; return { left, top, width: w, height: h, right: left + w, bottom: top + h }; }
  }
  const find = (node, selector) => {
    for (const child of node.children) if (child instanceof El) {
      if (selector[0] === "#" ? child.id === selector.slice(1) : child.className.split(" ").includes(selector.slice(1))) return child;
      const inside = find(child, selector);
      if (inside) return inside;
    }
    return null;
  };
  function fire(target, type, values = {}) {
    const event = { type, target, defaultPrevented: false, preventDefault() { event.defaultPrevented = true; }, isPrimary: true, button: 0, pointerId: 1, pointerType: "mouse", ...values };
    const path = [];
    for (let node = target; node instanceof El; node = node.parent) path.push(node);
    for (const node of [...path].reverse()) for (const each of node.listeners.get(type) ?? []) if (each.capture) each.listener(event);
    for (const node of path) for (const each of node.listeners.get(type) ?? []) if (!each.capture) each.listener(event);
    for (const each of listeners.document) if (each.type === type) each.listener(event);
    return event;
  }
  const make = (tag, id = "", className = "") => Object.assign(new El(tag), { id, className });
  const body = make("body"), screen = make("div", "main-screen"), transcript = make("div", "transcript"), form = make("form", "composer"), row = make("div", "", "composer-row"), meta = make("div", "", "composer-meta"), guide = make("button", "guide-button");
  const picks = make("button", "question-picks-button"), photo = make("button", "photo-attach"), mode = make("button", "ai-mode-button"), send = make("button", "send"), photoFile = { files: [] };
  const input = Object.assign(make("textarea", "question"), { value, selectionStart: value.length, selectionEnd: value.length });
  input.setRangeText = (text, from, to) => { inserted.push(text); input.value = input.value.slice(0, from) + text + input.value.slice(to); input.selectionStart = input.selectionEnd = from + text.length; };
  row.append(picks, photo, input, mode, send);
  form.append(row, meta);
  screen.append(guide, transcript, form);
  body.append(screen);
  body.attributes.set("data-view", view);
  Object.assign(transcript, { scrollHeight: 1000, clientHeight: 400, scrollTop: 600 });
  const rowWidth = Math.min(736, width - 24), rowLeft = (width - rowWidth) / 2, scrolled = { y: 0 }, tall = { row: 62, meta: 0 };
  // 첫 화면의 줄은 아래로 자라고, 채팅 화면의 줄은 화면 아래에 붙어 있어 위로 자란다.
  const rowAt = () => rowTop - scrolled.y - (view === "chat" ? tall.row - 62 + tall.meta : 0);
  row.rect = () => [rowLeft, rowAt(), rowWidth, tall.row];

  meta.rect = () => [rowLeft, rowAt() + tall.row, rowWidth, tall.meta];
  picks.rect = () => [rowLeft + 9, rowTop + 9, 101, 44];
  const window = {
    innerWidth: width, innerHeight: height, PointerEvent: class {}, matchMedia: () => ({ matches: coarse }),
    addEventListener: (type, listener) => listeners.window.push({ type, listener }),
    scrollBy: (x, y) => { if (view === "home") scrolled.y += y; },
    visualViewport: { offsetLeft: 0, offsetTop: 0, width, height, scale: 1, addEventListener: (type, listener) => listeners.view.push({ type, listener }) },
  };
  const document = {
    body, createElement: tag => {
      const node = new El(tag);
      if (tag === "canvas") Object.assign(node, {
        getContext: () => {
          const pen = { did: [], fillRect(...box) { pen.did.push(["fill", pen.fillStyle, ...box]); }, setTransform(...by) { pen.did.push(["move", ...by]); }, stroke(path) { lines.push(path.d); pen.did.push(["line", pen.lineWidth, pen.lineCap, pen.strokeStyle ?? "black"]); } };
          pens.push(pen);
          return pen;
        },
        toBlob: done => done({ picture: true, width: node.width, height: node.height }),
      });
      return node;
    },
    createElementNS: (space, tag) => new El(tag),
    get activeElement() { return focused; },
    querySelector: selector => (selector === "body" ? body : find(body, selector)),
    addEventListener: (type, listener) => listeners.document.push({ type, listener }),
  };
  const context = {
    document, window, input, transcript, photoFile, uiLang: lang, activeConversation: { pending }, followedScrollTop: followed, selectedStudent: { id: "가상 1" },
    t: text => (context.uiLang === "ko" ? text : `${context.uiLang}:${text}`),
    updateSend: () => { send.disabled = !input.value.trim(); },
    onStudentChange: listener => studentChanged.push(listener), onLangChange: listener => langChanged.push(listener), onNewConversation: listener => renewed.push(listener),
    ResizeObserver: class { constructor(callback) { this.callback = callback; } observe(node) { grown.push({ node, callback: this.callback }); } },
    MutationObserver: class { constructor(callback) { this.callback = callback; } observe(node, { attributeFilter }) { observers.push({ node, filter: attributeFilter, callback: this.callback }); } },
    AbortController, Path2D: class { constructor(d) { this.d = d; } },
    FormData: class { constructor() { this.fields = {}; } append(name, next, file) { this.fields[name] = file ? { ...next, file } : next; } },
    setTimeout: (run, ms) => { timers.push({ id: nextTimer, at: clock + ms, run }); return nextTimer++; },
    clearTimeout: id => { timers = timers.filter(each => each.id !== id); },
    fetch: (url, options) => {
      posts.push({ url, ...options });
      return new Promise((resolve, reject) => {
        options.signal.addEventListener("abort", () => reject(new Error("aborted")));
        answer({ count: posts.length }).then(got => resolve({ ok: !got.status, status: got.status ?? 200, json: async () => got }), reject);
      });
    },
  };
  context.updateSend();
  runInNewContext(source, context, { filename: "handwriting.js" });
  const button = find(body, "#handwriting-button"), pad = find(body, "#handwriting");
  const part = name => find(pad, `#handwriting-${name}`), paper = part("paper");
  find(pad, ".hand-head").rect = () => (pad.hidden ? null : [0, 0, 0, 46]);
  find(pad, ".hand-foot").rect = () => (pad.hidden ? null : [0, 0, 0, 60]);
  const px = name => parseFloat(pad.props.get(name) ?? "0");
  if (sized) paper.rect = paper.children[0].rect = () => (pad.hidden ? null : [0, 0, px("--hand-width") - 20, px("--hand-paper")]);
  pad.rect = () => (pad.hidden ? null : [px("--hand-x"), px("--hand-y"), px("--hand-width"), px("--hand-paper") + 109]);
  const stroke = (points = [[40, 40], [60, 60], [90, 50]], values = {}) => {
    const down = fire(paper, "pointerdown", { clientX: points[0][0], clientY: points[0][1], ...values });
    for (const [x, y] of points.slice(1)) fire(paper, "pointermove", { clientX: x, clientY: y, ...values });
    fire(paper, "pointerup", values);
    return down;
  };
  return {
    context, window, body, screen, row, form, guide, pens, picks, photo, input, send, photoFile, transcript, button, pad, paper, part, fire, stroke, posts, lines, inserted, submitted,
    head: find(pad, ".hand-head"), strokes: () => find(pad, ".hand-paper").children[0].children.length, note: () => part("read").textContent,
    open: detail => button.click(detail), isOpen: () => { assert.equal(button.getAttribute("aria-expanded"), String(!pad.hidden)); return !pad.hidden; },
    wait: async ms => { clock += ms; for (const each of timers.filter(one => one.at <= clock)) { timers = timers.filter(one => one !== each); each.run(); } await settle(); },
    windowEvent: type => { for (const each of listeners.window) if (each.type === type) each.listener({ type }); },
    renew: () => { for (const listener of renewed) listener(); }, grow: (name, size) => { tall[name] = size; for (const each of grown) if (each.node === { row, meta }[name] || each.node === form) each.callback([]); },
    zoom: values => { Object.assign(window.visualViewport, values); for (const each of listeners.view) if (each.type === "resize") each.listener({ type: "resize" }); },
    login: (id = "가상 2") => { context.selectedStudent = { id }; for (const listener of studentChanged) listener({}); }, language: next => { context.uiLang = next; for (const listener of langChanged) listener(next); },
    scroll: y => { scrolled.y = y; for (const each of listeners.document) if (each.type === "scroll") each.listener({ type: "scroll" }); },
    get focused() { return focused; }, box: () => pad.getBoundingClientRect(),
  };
}

test("손글씨 파일은 chat.js 뒤에서 한 번씩 불리고, 버튼은 사진 버튼과 질문 칸 사이에, 창은 body 아래에 숨은 채 만들어진다", () => {
  const places = ["chat.js", "composer.css", "handwriting.css", "question-picks.js", "handwriting.js"].map(name => html.indexOf(`/chat-assets/${name}"`));
  assert.ok(places.every((at, i) => at > 0 && (i === 0 || at > places[i - 1])), String(places));
  for (const name of ["handwriting.css", "handwriting.js"]) assert.equal(html.split(`/chat-assets/${name}`).length, 2, name);
  const { row, pad, body, button, part, posts } = page();
  assert.deepEqual(row.children.map(node => node.id), ["question-picks-button", "photo-attach", "handwriting-button", "question", "ai-mode-button", "send"]);
  assert.deepEqual([pad.parent, pad.hidden, pad.getAttribute("role"), pad.getAttribute("aria-labelledby")], [body, true, "dialog", "handwriting-title"]);
  assert.deepEqual([button.type, button.getAttribute("aria-label"), button.getAttribute("aria-expanded"), button.getAttribute("aria-controls")], ["button", "손글씨로 쓰기", "false", "handwriting"]);
  // 그림만 있는 버튼에도 이름이 있다.
  assert.deepEqual(["undo", "clear", "close"].map(name => [part(name).type, part(name).getAttribute("aria-label")]), [["button", "한 획 지우기"], ["button", "모두 지우기"], ["button", "닫기"]]);
  assert.equal(posts.length, 0);
});

for (const pointerType of ["mouse", "touch", "pen"]) test(`${pointerType}로 쓰고 1.2초 쉬면 그림 한 장을 보내 읽고, 넣기를 눌러야 질문 칸에 적히며 보내지는 않는다`, async () => {
  const app = page();
  app.open();
  assert.equal(app.stroke(undefined, { pointerType }).defaultPrevented, true);
  await app.wait(1199);
  assert.equal(app.posts.length, 0, "아직 쓰는 중일 수 있다");
  await app.wait(1);
  assert.equal(app.posts.length, 1);
  const [post] = app.posts;
  assert.deepEqual([post.url, post.method, post.body.fields.lang, post.body.fields.image.file], ["/api/v1/handwriting", "POST", "ko", "handwriting.png"]);
  assert.ok(post.body.fields.image.width > 0 && post.body.fields.image.height > 0);
  assert.equal(app.lines.length, 1);
  assert.deepEqual([app.note(), app.input.value, app.part("put").getAttribute("data-ready")], ["가상 질문", "", ""]);
  app.part("put").click();
  assert.deepEqual([app.input.value, app.send.disabled, app.strokes(), app.note(), app.focused], ["가상 질문", false, 0, "", app.input]);
  assert.equal(app.isOpen(), true, "이어서 더 쓸 수 있게 창은 남는다");
  await app.wait(5000);
  assert.equal(app.posts.length, 1, "빈 종이는 읽지 않는다");
});

test("읽은 글은 커서 자리에 띄어 적는다. 줄을 바꿔 쓴 글은 한 줄이 되고, 중국어는 띄어 쓰지 않는다", async () => {
  for (const [lang, value, want] of [["ko", "휴학은", "휴학은 언제 까지"], ["ko", "휴학은 ", "휴학은 언제 까지"], ["ko", "", "언제 까지"], ["zh", "休学", "休学언제까지"]]) {
    const app = page({ lang, value, answer: async () => ({ text: " 언제\n까지 " }) });
    app.open();
    app.stroke();
    await app.wait(1200);
    app.part("put").click();
    assert.equal(app.input.value, want, lang);
    assert.equal(app.posts[0].body.fields.lang, lang);
  }
  // 손가락으로 쓰는 화면에서는 자판이 올라오지 않게 질문 칸에 초점을 주지 않는다.
  const phone = page({ coarse: true, width: 390, height: 844 });
  phone.input.focus();
  phone.open();
  assert.equal(phone.focused, null);
  phone.stroke();
  await phone.wait(1200);
  phone.part("put").click();
  assert.deepEqual([phone.input.value, phone.focused === phone.input], ["가상 질문", false]);
});

test("읽는 동안 더 쓰면 앞의 답을 버리고 다시 읽는다. 읽기 전에 누른 넣기는 읽는 대로 적는다", async () => {
  const waiting = [];
  const app = page({ answer: () => new Promise(resolve => waiting.push(resolve)) });
  app.open();
  app.stroke();
  await app.wait(1200);
  assert.deepEqual([app.note(), app.part("read").getAttribute("data-waiting")], ["읽는 중…", ""]);
  app.stroke();
  assert.equal(app.posts[0].signal.aborted, true);
  waiting[0]({ text: "낡은 답" });
  await app.wait(1200);
  assert.deepEqual([app.posts.length, app.lines.length, app.note()], [2, 3, "읽는 중…"]);
  app.part("put").click();
  assert.deepEqual([app.input.value, app.part("put").getAttribute("aria-busy")], ["", "true"]);
  waiting[1]({ text: "새 답" });
  await settle();
  assert.deepEqual([app.input.value, app.strokes(), app.part("put").getAttribute("aria-busy")], ["새 답", 0, "false"]);
  // 쉬는 시간을 기다리지 않고 바로 넣기를 눌러도 읽어서 적는다.
  const fast = page();
  fast.open();
  fast.stroke();
  fast.part("put").click();
  await settle();
  assert.deepEqual([fast.posts.length, fast.input.value], [1, "가상 질문"]);
});

test("알아보지 못했거나 서버가 쉬면 짧게 알리고 글씨는 남긴다. 다시 누르면 다시 읽는다", async () => {
  for (const [answer, words] of [[async () => ({ status: 422 }), "글씨를 알아보지 못했어요"], [async () => ({ status: 503 }), "지금은 글씨를 읽을 수 없어요"], [async () => { throw new Error("offline"); }, "지금은 글씨를 읽을 수 없어요"],
    [async () => ({ text: 3 }), "지금은 글씨를 읽을 수 없어요"], [() => new Promise(() => {}), "지금은 글씨를 읽을 수 없어요"]]) {
    const app = page({ answer, value: "쓰던 글" });
    app.open();
    app.stroke();
    await app.wait(1200);
    await app.wait(20_000);
    assert.deepEqual([app.note(), app.strokes(), app.input.value, app.part("put").disabled], [words, 1, "쓰던 글", false]);
    app.part("put").click();
    await settle();
    assert.equal(app.posts.length, 2);
  }
});

test("오른쪽 버튼, 두 번째 손가락, 펜을 쓰는 동안 닿은 손바닥은 획이 아니다", () => {
  const app = page();
  app.open();
  app.stroke(undefined, { button: 2 });
  app.stroke(undefined, { pointerType: "touch", isPrimary: false, pointerId: 9 });
  assert.equal(app.strokes(), 0);
  app.stroke(undefined, { pointerType: "touch" });
  app.stroke(undefined, { pointerType: "pen" });
  app.stroke(undefined, { pointerType: "touch" });
  assert.equal(app.strokes(), 2);
  // 손바닥이 펜보다 먼저 닿아 있었으면 손바닥 자국을 버리고 펜 글씨를 받는다.
  const palm = page();
  palm.open();
  palm.fire(palm.paper, "pointerdown", { pointerType: "touch", pointerId: 5, clientX: 300, clientY: 100 });
  palm.stroke([[10, 10], [30, 30]], { pointerType: "pen", pointerId: 6 });
  palm.fire(palm.paper, "pointerup", { pointerType: "touch", pointerId: 5 });
  palm.stroke([[40, 10], [60, 30]], { pointerType: "pen", pointerId: 6 });
  assert.equal(palm.strokes(), 2);
  assert.match(palm.paper.children[0].children[0].getAttribute("d"), /^M10 10/);
});

test("신호가 끊긴 획도 끝난 것으로 보고 읽는다", async () => {
  for (const type of ["pointercancel", "lostpointercapture"]) {
    const app = page();
    app.open();
    app.fire(app.paper, "pointerdown", { clientX: 10, clientY: 10 });
    app.fire(app.paper, type);
    await app.wait(1200);
    assert.deepEqual([app.posts.length, app.note()], [1, "가상 질문"], type);
  }
});

test("보내는 그림은 글씨 둘레만 잘라 흰 바탕에 검은 선으로 그리고, 긴 변은 1,024px을 넘지 않는다", async () => {
  for (const [points, width, height, scale] of [[[[100, 50], [160, 90]], 200, 160, 2], [[[10, 40], [1034, 60]], 1024, 58, 1024 / 1064]]) {
    const app = page();
    app.open();
    app.stroke(points);
    await app.wait(1200);
    const { image } = app.posts[0].body.fields, [pen] = app.pens;
    assert.deepEqual([image.width, image.height], [width, height]);
    assert.deepEqual(pen.did, [["fill", "white", 0, 0, width, height], ["move", scale, 0, 0, scale, -(points[0][0] - 20) * scale, -(points[0][1] - 20) * scale], ["line", 3.4, "round", "black"]]);
  }
});

test("마우스로 쓴 뒤 Enter를 누르면 넣기다. 손가락으로 쓰는 화면에서는 초점을 옮기지 않는다", async () => {
  const app = page();
  app.open();
  assert.equal(app.fire(app.pad, "keydown", { key: "Enter" }).defaultPrevented, false, "빈 종이");
  app.stroke();
  assert.equal(app.focused, app.pad);
  await app.wait(1200);
  app.fire(app.part("clear"), "keydown", { key: "Enter" });
  assert.equal(app.input.value, "", "버튼 위의 Enter는 그 버튼의 것이다");
  app.fire(app.pad, "keydown", { key: "Enter" });
  assert.deepEqual([app.input.value, app.focused], ["가상 질문", app.input]);
  const phone = page({ coarse: true });
  phone.open();
  phone.stroke(undefined, { pointerType: "touch" });
  assert.equal(phone.focused, null);
});

test("한 획 지우기와 모두 지우기는 글씨가 있을 때만 열리고, 지우면 다시 읽는다", async () => {
  const app = page(), locks = () => ["undo", "clear", "put"].map(name => app.part(name).disabled);
  app.open();
  assert.deepEqual(locks(), [true, true, true]);
  app.stroke();
  app.stroke();
  assert.deepEqual(locks(), [false, false, false]);
  await app.wait(1200);
  app.part("undo").click();
  assert.deepEqual([app.strokes(), app.note(), app.part("put").getAttribute("data-ready")], [1, "", null]);
  await app.wait(1200);
  assert.equal(app.posts.length, 2);
  app.part("clear").focus();
  app.part("clear").click();
  assert.deepEqual([app.strokes(), locks(), app.focused], [0, [true, true, true], app.pad]);
  await app.wait(1200);
  assert.equal(app.posts.length, 2);
});

test("창은 입력 줄을 가리지 않고 화면 안에 선다. 첫 화면에서는 줄 아래, 채팅 화면에서는 줄 위다", () => {
  for (const [name, options, side] of [["첫 화면", {}, "아래"], ["채팅", { view: "chat", rowTop: 700 }, "위"], ["휴대전화 채팅", { view: "chat", width: 390, height: 844, rowTop: 609, coarse: true }, "위"],
    ["작은 휴대전화", { width: 320, height: 568, rowTop: 170, coarse: true }, "아래"], ["낮은 화면", { view: "chat", width: 844, height: 390, rowTop: 300 }, "위"]]) {
    const app = page(options);
    app.open();
    const box = app.box(), row = app.row.getBoundingClientRect(), { innerWidth, innerHeight } = app.window;
    assert.equal(box.left, Math.round(row.left), name);
    assert.ok(box.left >= 8 && box.right <= innerWidth - 8 && box.top >= 8 && box.bottom <= innerHeight - 8, `${name} ${JSON.stringify(box)}`);
    assert.ok(side === "아래" ? box.top >= row.bottom + 8 : box.bottom <= row.top - 8, `${name} ${JSON.stringify([box, row])}`);
    assert.ok(box.width <= 480 && box.width <= row.width, name);
    // 채팅 화면에서는 창이 가린 만큼 대화 끝을 비우고, 끝을 보고 있었으면 끝으로 올린다. 닫으면 되돌린다.
    assert.equal(app.transcript.props.get("--hand-cover") ?? "0px", side === "위" ? `${box.height + 8}px` : "0px", name);
    if (side === "위") assert.equal(app.transcript.scrollTop, 1000);
    app.open();
    assert.equal(app.transcript.props.get("--hand-cover") ?? "0px", "0px");
  }
  const busy = page({ view: "chat", rowTop: 700, pending: true });
  busy.open();
  assert.equal(busy.transcript.scrollTop, 600, "답이 만들어지는 중이면 보던 자리를 건드리지 않는다");
});

test("입력 줄이 커지거나 줄 아래에 사진 알림이 생기면 창이 비켜선다", () => {
  for (const options of [{}, { width: 390, height: 844, rowTop: 187, coarse: true }, { view: "chat", rowTop: 700 }]) {
    const app = page(options);
    app.open();
    for (const [name, size] of [["row", 112], ["meta", 44]]) {
      app.grow(name, size);
      const box = app.box(), row = app.row.getBoundingClientRect();
      if (options.view === "chat") assert.equal(box.bottom, row.top - 8, name);
      else assert.equal(box.top, row.bottom + (name === "meta" ? 44 : 0) + 8, name);
    }
  }
  // 작은 휴대전화에서 질문이 세 줄이 되어 아래에 자리가 모자라면 화면을 굴려 비켜선다.
  const small = page({ width: 320, height: 568, rowTop: 170, coarse: true });
  small.open();
  small.grow("row", 161);
  small.grow("meta", 44);
  assert.equal(small.box().top, small.row.getBoundingClientRect().bottom + 52);
  assert.ok(small.box().bottom <= 560 && small.row.getBoundingClientRect().top >= 0);
  assert.equal(small.pad.props.get("--hand-paper"), "172px", "종이를 줄이지 않고 화면을 굴린다");
});

test("질문 칸에 글을 치느라 자판이 올라와 자리가 없으면 창만 닫고 글씨는 남긴다. 자리가 있으면 그대로 둔다", () => {
  const app = page({ view: "chat", width: 390, height: 844, rowTop: 720, coarse: true });
  app.open();
  app.stroke();
  app.input.focus();
  app.zoom({ height: 800 });
  assert.equal(app.isOpen(), true);
  // 자판이 올라오면 입력 줄도 위로 밀려 올라간다. 남은 칸은 330px이다.
  app.row.rect = () => [12, 170, 366, 111];
  app.zoom({ height: 330 });
  assert.deepEqual([app.isOpen(), app.strokes(), app.focused], [false, 1, app.input]);
});

test("옆으로 돌린 휴대전화의 첫 화면에서는 모자란 만큼 화면을 굴려 줄 아래에 연다", () => {
  for (const rowTop of [120, 160]) {
    const app = page({ width: 844, height: 390, rowTop, coarse: true });
    app.open();
    const box = app.box(), row = app.row.getBoundingClientRect();
    assert.ok(box.top >= row.bottom + 8 && box.bottom <= 382 && row.top >= 0, JSON.stringify([box, row]));
  }
  // 채팅 화면에서는 종이를 줄여 줄 위에 연다. 가장 낮은 종이도 들어가지 않으면 넓은 쪽인 아래를 쓴다(844×390에서 잰 줄의 자리).
  for (const [rowTop, height, up] of [[200, 430, true], [137, 390, false]]) {
    const chatting = page({ view: "chat", width: 844, height, rowTop, coarse: true });
    chatting.open();
    const box = chatting.box(), row = chatting.row.getBoundingClientRect();
    assert.ok(box.top >= 8 && box.bottom <= height - 8 && (up ? box.bottom <= row.top - 8 : box.top >= row.bottom + 8), JSON.stringify([box, row]));
  }
});

test("두 손가락으로 확대해도 창 너비는 그대로다. 좁아지면 닫기 버튼이 잘린다", () => {
  const app = page({ width: 390, height: 844, rowTop: 187, coarse: true });
  app.open();
  const from = app.box();
  app.zoom({ width: 195, height: 422, offsetLeft: 60, offsetTop: 90, scale: 2 });
  assert.deepEqual(app.box(), from);
});

test("종이가 작아지면 쓴 글씨를 줄여 모두 보이고, 그 위에 쓴 글씨도 같은 자리에 남는다. 보내는 그림은 달라지지 않는다", async () => {
  const app = page({ view: "chat", width: 390, height: 844, rowTop: 609, coarse: true, sized: true }), seen = () => app.paper.children[0].getAttribute("viewBox").split(" ").map(Number);
  app.open();
  app.stroke([[30, 160], [60, 165]]);
  assert.deepEqual(seen(), [0, 0, 346, 172]);
  app.row.rect = () => [12, 200, 366, 62];
  app.zoom({ height: 300 });
  const [, , wide, tall] = seen();
  assert.ok(tall >= 172 && wide > 346, String(seen()));
  app.stroke([[100, 48], [120, 48]], { pointerId: 2 });
  await app.wait(1200);
  // 다 지우고 작은 종이에 새로 쓴 글씨는 줄이지 않는다.
  const next = page({ view: "chat", width: 390, height: 844, rowTop: 609, coarse: true, sized: true });
  next.open();
  next.stroke();
  next.part("clear").click();
  next.row.rect = () => [12, 200, 366, 62];
  next.zoom({ height: 300 });
  next.stroke();
  next.zoom({ height: 300 });
  assert.equal(next.paper.children[0].getAttribute("viewBox"), `0 0 346 ${parseFloat(next.pad.props.get("--hand-paper"))}`);
  assert.match(app.lines[0], /^M30 160/);
  assert.match(app.lines[1], new RegExp(`^M${Math.round(100 * tall / parseFloat(app.pad.props.get("--hand-paper")) * 10) / 10} `));
});

test("화면 배율 때문에 종이 너비에 소수점이 있어도, 획을 그을 때마다 앞의 글씨가 줄어들지 않는다", () => {
  const app = page({ sized: true });
  app.open();
  app.paper.rect = app.paper.children[0].rect = () => [0, 0, 458.667, 171.667];
  app.paper.view = [459, 172];
  for (let i = 0; i < 50; i++) app.stroke();
  assert.equal(app.paper.children[0].getAttribute("viewBox"), "0 0 458.667 171.667");
});

test("답을 따라가던 대화는 창이 닫혀 비운 자리가 없어져도 계속 따라간다. 학생이 굴려 둔 자리는 건드리지 않는다", () => {
  for (const [followed, want] of [[600, 300], [100, 100], [null, null]]) {
    const app = page({ view: "chat", rowTop: 700, pending: true, followed });
    app.open();
    // 브라우저는 비운 자리가 없어지면 굴린 자리를 당겨 올린다.
    const set = app.transcript.style.setProperty;
    app.transcript.style.setProperty = (name, next) => { set(name, next); app.transcript.scrollTop = 300; };
    app.open();
    assert.equal(app.context.followedScrollTop, want);
  }
});

test("화면을 굴리면 창은 입력 줄을 따라가고, 줄이 화면 밖으로 나가면 함께 나간다. 끌어서 옮긴 창은 그 자리에 있다", () => {
  const app = page();
  app.open();
  const from = app.box().top;
  app.scroll(100);
  assert.equal(app.box().top, from - 100);
  app.scroll(700);
  assert.equal(app.box().top, from - 700);
  assert.ok(app.box().bottom < 0, "지도를 가리지 않는다");
  app.scroll(0);
  assert.equal(app.box().top, from);
  app.fire(app.head, "pointerdown", { clientX: app.box().left + 100, clientY: from + 10 });
  app.fire(app.head, "pointermove", { clientX: app.box().left + 100, clientY: from + 60 });
  app.fire(app.head, "pointerup");
  app.scroll(700);
  assert.equal(app.box().top, from + 50);
});

test("머리를 끌면 창이 옮겨 가고 화면 밖으로 나가지 않는다. 화면 크기가 바뀌면 다시 자리를 잡는다", () => {
  const app = page();
  app.open();
  const from = app.box();
  app.fire(app.head, "pointerdown", { clientX: from.left + 100, clientY: from.top + 10 });
  app.fire(app.head, "pointermove", { clientX: from.left + 260, clientY: from.top + 90 });
  assert.deepEqual([app.box().left, app.box().top, app.pad.getAttribute("data-moving")], [from.left + 160, from.top + 80, ""]);
  app.fire(app.head, "pointermove", { clientX: 5000, clientY: 5000 });
  assert.deepEqual([app.box().right, app.box().bottom], [1272, 792]);
  app.fire(app.head, "pointerup");
  app.fire(app.head, "pointermove", { clientX: 10, clientY: 10 });
  assert.deepEqual([app.box().right, app.pad.getAttribute("data-moving")], [1272, null]);
  app.window.visualViewport.width = 900;
  app.windowEvent("resize");
  assert.equal(app.box().right, 892);
  // 버튼을 누른 것은 끌기가 아니다. 다시 열면 처음 자리다.
  app.fire(app.part("close"), "pointerdown", { clientX: 1, clientY: 1 });
  assert.equal(app.pad.getAttribute("data-moving"), null);
  app.open();
  app.window.visualViewport.width = 1280;
  app.open();
  assert.deepEqual([app.box().left, app.box().top], [from.left, from.top]);
});

test("닫기 버튼·손글씨 버튼·Esc·화면 바뀜·다른 창은 창만 닫고 글씨를 남긴다", async () => {
  const ways = {
    "닫기": app => app.part("close").click(), "손글씨 버튼": app => app.button.click(), "Esc": app => assert.equal(app.fire(app.body, "keydown", { key: "Escape" }).defaultPrevented, true),
    "화면 바뀜": app => app.body.setAttribute("data-view", "chat"), "서랍": app => app.body.setAttribute("data-conversation-drawer", "open"), "질문 추천": app => app.picks.click(),
    "사용법": app => app.guide.click(), "학적 정보 판": app => app.body.setAttribute("data-student-panel", "open"), "기능 카드": app => app.body.setAttribute("data-feature-direction", "open"),
  };
  for (const [name, close] of Object.entries(ways)) {
    const app = page();
    app.open();
    app.stroke();
    close(app);
    assert.deepEqual([app.isOpen(), app.strokes()], [false, 1], name);
    await app.wait(3000);
    assert.equal(app.posts.length, 0, `${name}: 닫힌 창은 읽지 않는다`);
  }
  // 넓은 화면에서는 학적 정보 판 옆에 창을 띄워 둘 수 있다. 판을 닫아도 창은 그대로다.
  const beside = page();
  beside.body.setAttribute("data-student-panel", "open");
  beside.open();
  beside.body.removeAttribute("data-student-panel");
  assert.equal(beside.isOpen(), true);
  // 획을 긋는 도중에 닫아도 닫힌 창이 그림을 보내지 않는다.
  const half = page();
  half.open();
  half.fire(half.paper, "pointerdown", { clientX: 5, clientY: 5 });
  half.fire(half.body, "keydown", { key: "Escape" });
  half.fire(half.paper, "pointerup");
  await half.wait(3000);
  assert.deepEqual([half.isOpen(), half.posts.length, half.strokes()], [false, 0, 1]);
  // 읽는 중에 닫으면 늦게 온 답을 적지 않는다. 「넣기」를 미리 눌러 두었어도 같다.
  let late = null;
  const slow = page({ answer: () => new Promise(resolve => { late = resolve; }) });
  slow.open();
  slow.stroke();
  slow.part("put").click();
  await settle();
  slow.part("close").click();
  assert.equal(slow.posts[0].signal.aborted, true);
  late({ text: "늦은 답" });
  await settle();
  assert.deepEqual([slow.input.value, slow.strokes()], ["", 1]);
  // 메뉴나 확인 창이 먼저 쓴 Esc는 창을 닫지 않는다. 글자판으로 열면 초점이 창으로 가고, 닫으면 버튼으로 돌아온다.
  const app = page();
  app.open(0);
  assert.equal(app.focused, app.pad);
  app.fire(app.body, "keydown", { key: "Escape", defaultPrevented: true });
  assert.equal(app.isOpen(), true);
  app.fire(app.pad, "keydown", { key: "Escape" });
  assert.deepEqual([app.isOpen(), app.focused], [false, app.button]);
  // 다시 열면 남은 글씨를 이어서 읽는다.
  app.open();
  app.stroke();
  app.open();
  app.open();
  await app.wait(1200);
  assert.deepEqual([app.posts.length, app.note()], [1, "가상 질문"]);
});

test("질문을 보냈거나 새 대화를 열었거나 학생이 바뀌면 글씨까지 지운다. 보내지지 않은 질문이면 그대로 둔다", () => {
  const sent = app => { app.form.addEventListener("submit", () => {}); app.fire(app.form, "submit"); };
  const accepted = page({ value: "가상 질문" });
  // chat.js는 창의 처리기보다 먼저 붙어 받아들인 질문을 칸에서 비운다.
  accepted.form.listeners.get("submit").splice(1, 0, { capture: false, listener: () => { accepted.input.value = ""; } });
  for (const [name, app, act] of [["보냄", accepted, sent], ["새 대화", page(), app => app.renew()], ["학생 바뀜", page(), app => app.login()], ["로그아웃", page(), app => { app.screen.hidden = true; app.screen.changed("hidden"); }]]) {
    app.open();
    app.stroke();
    act(app);
    assert.deepEqual([app.isOpen(), app.strokes()], [false, 0], name);
  }
  for (const app of [page({ value: "가상 질문" }), page()]) {
    app.open();
    app.stroke();
    sent(app);
    assert.deepEqual([app.isOpen(), app.strokes()], [true, 1]);
  }
  // 받지 못하는 사진은 chat.js가 칸에 남긴다. 질문 칸은 처음부터 비어 있었다.
  const refused = page();
  refused.photoFile.files = [{}];
  refused.open();
  refused.stroke();
  sent(refused);
  assert.deepEqual([refused.isOpen(), refused.strokes()], [true, 1]);
  // 화면 언어를 바꾸면 chat.js가 같은 학생의 이름표를 새로 받고 학생 처리기를 부른다.
  const same = page({ lang: "ko" });
  same.open();
  same.stroke();
  same.language("en");
  same.login("가상 1");
  assert.deepEqual([same.isOpen(), same.strokes()], [true, 1]);
});

test("chat.js는 새 대화를 여는 두 길(목록·테크모·보관이 쓰는 함수, 머리글의 「새 대화」)에서 손글씨 창에 알린다", () => {
  const call = "for (const listener of newConversationListeners) listener();";
  const start = chat.split("function startNewConversation() {")[1].split("\n}\n")[0];
  const reset = chat.slice(chat.indexOf('reset.addEventListener("click"'));
  assert.ok(start.includes(call) && reset.slice(0, reset.indexOf("\n});")).includes(call));
  assert.equal(chat.split(call).length, 3);
});

test("창의 글은 네 언어 사전에 모두 있고 언어를 바꾸면 바로 바뀐다", () => {
  const words = ["손글씨", "손글씨로 쓰기", "한 획 지우기", "모두 지우기", "넣기", "읽는 중…", "글씨를 알아보지 못했어요", "지금은 글씨를 읽을 수 없어요"];
  const dictionary = chat.slice(0, chat.indexOf("let uiLang"));
  for (const word of words) {
    assert.ok(source.includes(`"${word}"`), word);
    assert.equal(dictionary.split(`\n    "${word}": "`).length, 3, `${word}: 영어와 중국어`);
    assert.equal(hindi.split(`\n  "${word}": "`).length, 2, `${word}: 힌디어`);
  }
  const app = page();
  app.open();
  app.language("en");
  assert.deepEqual([app.part("title").textContent, app.part("put").textContent, app.button.getAttribute("aria-label")], ["en:손글씨", "en:넣기", "en:손글씨로 쓰기"]);
});

test("창은 화면을 어둡게 덮거나 막지 않고, 끄는 자리와 종이에서만 화면 밀기를 멈춘다", () => {
  const rules = [...css.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => [selector.trim().replace(/\s+/g, " "), body]);
  assert.deepEqual(rules.filter(([, body]) => /position:\s*fixed/.test(body)).map(([selector]) => selector), [".hand"]);
  assert.match(rules.find(([selector]) => selector === ".hand")[1], /width: var\(--hand-width, 480px\)/);
  assert.deepEqual(rules.filter(([, body]) => /touch-action:\s*none/.test(body)).map(([selector]) => selector).sort(), [".hand-head", ".hand-paper"]);
  assert.doesNotMatch(css + source, /backdrop|showModal|aria-modal|\.inert\b|innerHTML/);
  // 색은 화면의 색 이름표만 쓴다. 테마를 바꾸면 저절로 따라온다.
  for (const [selector, body] of rules) assert.doesNotMatch(body, /#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix)\(|:\s*(?:white|black|red|blue|gray|grey|navy)\b/i, selector);
  // 대화 끝을 비우는 자리는 굴리는 내용 안에 있다. 안쪽 여백으로 주면 낮은 화면에서 입력 줄이 밀려난다.
  assert.match(rules.find(([selector]) => selector.includes(".transcript"))[0], /::after$/);
  assert.doesNotMatch(css, /padding[^;]*--hand-cover/);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)/);
  // 글씨 그림과 읽은 글을 브라우저에도 남기지 않는다.
  assert.doesNotMatch(source, /localStorage|sessionStorage|indexedDB|console\./);
});
