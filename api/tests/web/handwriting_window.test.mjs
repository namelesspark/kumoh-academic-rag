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
function page({ lang = "ko", view = "home", width = 1280, height = 800, rowTop = 220, coarse = false, answer = async () => ({ text: "가상 질문" }), value = "", pending = false } = {}) {
  let clock = 0, focused = null, timers = [], nextTimer = 1;
  const listeners = { document: [], window: [] }, observers = [], posts = [], lines = [], inserted = [], submitted = [], studentChanged = [], langChanged = [];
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
    setAttribute(name, next) { this.attributes.set(name, String(next)); this.changed(name); }
    getAttribute(name) { return this.attributes.get(name) ?? null; }
    removeAttribute(name) { this.attributes.delete(name); }
    toggleAttribute(name, on) { if (on) this.attributes.set(name, ""); else this.attributes.delete(name); }
    changed(name) { for (const each of observers) if (each.node === this && each.filter.includes(name)) each.callback([]); }
    addEventListener(type, listener, capture) { this.listeners.set(type, [...(this.listeners.get(type) ?? []), { listener, capture: capture === true }]); }
    contains(node) { for (let now = node; now; now = now.parent) if (now === this) return true; return false; }
    closest(tag) { for (let now = this; now; now = now.parent) if (now.tag === tag) return now; return null; }
    querySelector(selector) { return find(this, selector); }
    focus() { if (!this.disabled) focused = this; }
    blur() { if (focused === this) focused = null; }
    setPointerCapture() {}
    click(detail = 1) { if (!this.disabled) fire(this, "click", { detail }); }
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
  const body = make("body"), screen = make("div", "main-screen"), transcript = make("div", "transcript"), form = make("form", "composer"), row = make("div", "", "composer-row"), renew = make("button", "new-conversation");
  const picks = make("button", "question-picks-button"), photo = make("button", "photo-attach"), mode = make("button", "ai-mode-button"), send = make("button", "send"), photoFile = { files: [] };
  const input = Object.assign(make("textarea", "question"), { value, selectionStart: value.length, selectionEnd: value.length });
  input.setRangeText = (text, from, to) => { inserted.push(text); input.value = input.value.slice(0, from) + text + input.value.slice(to); input.selectionStart = input.selectionEnd = from + text.length; };
  row.append(picks, photo, input, mode, send);
  form.append(row);
  screen.append(renew, transcript, form);
  body.append(screen);
  body.attributes.set("data-view", view);
  Object.assign(transcript, { scrollHeight: 1000, clientHeight: 400, scrollTop: 600 });
  const rowWidth = Math.min(736, width - 24), rowLeft = (width - rowWidth) / 2, scrolled = { y: 0 };
  row.rect = () => [rowLeft, rowTop - scrolled.y, rowWidth, 62];
  picks.rect = () => [rowLeft + 9, rowTop + 9, 101, 44];
  const window = {
    innerWidth: width, innerHeight: height, PointerEvent: class {}, matchMedia: () => ({ matches: coarse }),
    addEventListener: (type, listener) => listeners.window.push({ type, listener }),
  };
  const document = {
    body, createElement: tag => {
      const node = new El(tag);
      if (tag === "canvas") Object.assign(node, {
        getContext: () => ({ fillRect() {}, setTransform() {}, stroke(path) { lines.push(path.d); } }),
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
    document, window, input, transcript, photoFile, uiLang: lang, activeConversation: { pending },
    t: text => (context.uiLang === "ko" ? text : `${context.uiLang}:${text}`),
    updateSend: () => { send.disabled = !input.value.trim(); },
    onStudentChange: listener => studentChanged.push(listener), onLangChange: listener => langChanged.push(listener),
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
  pad.rect = () => (pad.hidden ? null : [px("--hand-x"), px("--hand-y"), px("--hand-width"), px("--hand-paper") + 109]);
  const stroke = (points = [[40, 40], [60, 60], [90, 50]], values = {}) => {
    const down = fire(paper, "pointerdown", { clientX: points[0][0], clientY: points[0][1], ...values });
    for (const [x, y] of points.slice(1)) fire(paper, "pointermove", { clientX: x, clientY: y, ...values });
    fire(paper, "pointerup", values);
    return down;
  };
  return {
    context, window, body, screen, row, form, renew, picks, photo, input, send, photoFile, transcript, button, pad, paper, part, fire, stroke, posts, lines, inserted, submitted,
    head: find(pad, ".hand-head"), strokes: () => find(pad, ".hand-paper").children[0].children.length, note: () => part("read").textContent,
    open: detail => button.click(detail), isOpen: () => { assert.equal(button.getAttribute("aria-expanded"), String(!pad.hidden)); return !pad.hidden; },
    wait: async ms => { clock += ms; for (const each of timers.filter(one => one.at <= clock)) { timers = timers.filter(one => one !== each); each.run(); } await settle(); },
    windowEvent: type => { for (const each of listeners.window) if (each.type === type) each.listener({ type }); },
    login: () => { for (const listener of studentChanged) listener({}); }, language: next => { context.uiLang = next; for (const listener of langChanged) listener(next); },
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
    assert.equal(app.transcript.props.get("--hand-cover"), side === "위" ? `${box.height + 8}px` : "0px", name);
    if (side === "위") assert.equal(app.transcript.scrollTop, 1000);
    app.open();
    assert.equal(app.transcript.props.get("--hand-cover"), "0px");
  }
  const busy = page({ view: "chat", rowTop: 700, pending: true });
  busy.open();
  assert.equal(busy.transcript.scrollTop, 600, "답이 만들어지는 중이면 보던 자리를 건드리지 않는다");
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
  app.window.innerWidth = 900;
  app.windowEvent("resize");
  assert.equal(app.box().right, 892);
  // 버튼을 누른 것은 끌기가 아니다. 다시 열면 처음 자리다.
  app.fire(app.part("close"), "pointerdown", { clientX: 1, clientY: 1 });
  assert.equal(app.pad.getAttribute("data-moving"), null);
  app.open();
  app.window.innerWidth = 1280;
  app.open();
  assert.deepEqual([app.box().left, app.box().top], [from.left, from.top]);
});

test("닫기 버튼·손글씨 버튼·Esc·화면 바뀜·다른 창은 창만 닫고 글씨를 남긴다", async () => {
  const ways = {
    "닫기": app => app.part("close").click(), "손글씨 버튼": app => app.button.click(), "Esc": app => assert.equal(app.fire(app.body, "keydown", { key: "Escape" }).defaultPrevented, true),
    "화면 바뀜": app => app.body.setAttribute("data-view", "chat"), "서랍": app => app.body.setAttribute("data-conversation-drawer", "open"), "질문 추천": app => app.picks.click(),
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
  for (const [name, app, act] of [["보냄", accepted, sent], ["새 대화", page(), app => app.renew.click()], ["학생 바뀜", page(), app => app.login()], ["로그아웃", page(), app => { app.screen.hidden = true; app.screen.changed("hidden"); }]]) {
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
  assert.doesNotMatch(css.replace(/\/\*[\s\S]*?\*\//g, ""), /#[0-9a-f]{3,8}\b(?![^{]*\{)|rgba?\(/i);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)/);
  // 글씨 그림과 읽은 글을 브라우저에도 남기지 않는다.
  assert.doesNotMatch(source, /localStorage|sessionStorage|indexedDB|console\./);
});
