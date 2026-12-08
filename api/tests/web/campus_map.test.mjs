// 캠퍼스 지도. 첫 화면의 기능 카드 아래에 캠퍼스를 3D로 그리고, 캠퍼스 안내의 장소를 그 건물 위 말풍선으로 보여 준다
// (저장소 소유자 요청, 2026-12-05). 말풍선에는 서버가 건물에 붙여 준 장소만 뜬다. 지어낸 공지는 없다.
// 여기서는 화면 구조와 문구, 그리고 campus-map.js가 지키기로 한 동작을 가짜 화면으로 확인한다.
// 장소와 출처 주소는 모두 가상이다. 지도 자료는 저장소의 campus-map-data.json 그대로다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const asset = name => readFileSync(new URL(`../../app/chat_web/assets/${name}`, import.meta.url), "utf8");
const html = readFileSync(new URL("../../app/chat_web/index.html", import.meta.url), "utf8");
const chat = asset("chat.js"), script = asset("campus-map.js"), css = asset("campus-map.css");
const mapData = JSON.parse(asset("campus-map-data.json"));
const language = chat.slice(0, chat.indexOf("// 교내 주요 사이트 퀵링크"));
const section = html.match(/<section class="campus-map" id="campus-map"[\s\S]*?<p class="campus-map-credit"[\s\S]*?<\/p>\s*<\/section>/)?.[0] ?? "";
const tables = runInNewContext(`${language}\n({ en: uiText.en, zh: uiText.zh })`, { document: {}, window: {} });

const source = (title, path, checked = "2026-11-12") => ({ title, url: `https://campus.example.invalid/${path}`, checked_on: checked });
const place = (id, name, location, extra = {}) => ({ id, category: "facility", name, purpose: `${name} 가상 설명`, location, sources: [source(`${name} 가상 안내`, id)], ...extra });
const fictionalPins = () => ({
  pins: [
    { building: "학생회관", places: [place("hall", "가상 회관", "가상 위치 1"), place("meal", "가상 식당", "학생회관 지하", { hours: "가상 운영 시간" })] },
    { building: "도서관", places: [place("copy", "가상 복사실", "도서관 1층")] },
    { building: "지도에 없는 가상 건물", places: [place("ghost", "가상 유령 장소", "어디에도 없음")] },
  ],
  unpinned: [place("lost", "가상 미배치 장소", "건물 이름 없음")],
});

// 가짜 화면. campus-map.js가 쓰는 만큼만 흉내 낸다.
function page({ webgl = true, reduced = false, lang = "ko", theme = "light", routes = {}, size = [800, 400], observers = true } = {}) {
  const frames = [], fetched = [], gl = { draws: 0, uploads: 0 };
  const state = { reduced, size, hidden: false, cancelled: 0 };
  class Element {
    constructor(tag = "div", id = "") { this.tagName = tag; this.id = id; this.attrs = new Map(); this.listeners = new Map(); this.children = []; this.hidden = false;
      const props = new Map();
      this.style = { props, setProperty: (name, value) => props.set(name, String(value)) }; this.isConnected = true; this.text = ""; this.classes = new Set(); }
    get className() { return [...this.classes].join(" "); }
    set className(value) { this.classes = new Set(String(value).split(/\s+/).filter(Boolean)); }
    get classList() {
      const classes = this.classes;
      return { add: name => classes.add(name), remove: name => classes.delete(name), contains: name => classes.has(name), toggle: (name, on) => { if (on ?? !classes.has(name)) classes.add(name); else classes.delete(name); } };
    }
    get textContent() { return this.text + this.children.map(child => child.textContent).join(""); }
    set textContent(value) { this.text = String(value); this.children = []; }
    setAttribute(name, value) { this.attrs.set(name, String(value)); }
    getAttribute(name) { return this.attrs.get(name) ?? null; }
    removeAttribute(name) { this.attrs.delete(name); }
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren(...nodes) { this.text = ""; this.children = nodes; }
    addEventListener(type, listener, options) { (this.listeners.get(type) ?? this.listeners.set(type, []).get(type)).push({ listener, options }); }
    fire(type, event = {}) { const full = { type, target: this, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, stopPropagation() {}, ...event }; for (const { listener } of this.listeners.get(type) ?? []) listener(full); return full; }
    click() { return this.fire("click"); }
    focus() { document.activeElement = this; }
    scrollIntoView() {}
    setPointerCapture() {}
    get offsetWidth() { return this.classes.has("campus-map-bubble") || this.classes.has("campus-map-name") ? 110 : 0; }
    get offsetHeight() { return this.classes.has("campus-map-bubble") || this.classes.has("campus-map-name") ? 36 : 0; }
    getBoundingClientRect() {
      if (this.id === "campus-map-controls") return { left: state.size[0] - 56, top: state.size[1] - 160, width: 44, height: 148 };
      if (this.id === "campus-map-canvas" || this.id === "campus-map-stage") return { left: 0, top: 0, width: this.isConnected ? state.size[0] : 0, height: this.isConnected ? state.size[1] : 0 };
      return { left: 0, top: 0, width: 0, height: 0 };
    }
    getContext(kind) {
      if (kind === "2d") return new Proxy({}, { get: (target, name) => (name in target ? target[name] : () => {}), set: (target, name, value) => { target[name] = value; return true; } });
      if (this.id !== "campus-map-canvas" || !webgl) return null;
      const answers = { getShaderParameter: () => true, getProgramParameter: () => true, getParameter: () => 4096, getExtension: () => null, getAttribLocation: () => 0, getUniformLocation: () => ({}),
        createShader: () => ({}), createProgram: () => ({}), createBuffer: () => ({}), createTexture: () => ({}), drawArrays: () => { gl.draws++; }, bufferData: () => { gl.uploads++; } };
      return new Proxy({}, { get: (target, name) => (typeof name === "string" && /^[A-Z][A-Z0-9_]*$/.test(name) ? 1 : answers[name] ?? (() => {})) });
    }
    // 테스트가 쓰는 찾기: 클래스 이름으로 후손을 모은다.
    all(className) { return this.children.flatMap(child => [...(child.classes.has(className) ? [child] : []), ...child.all(className)]); }
  }
  const ids = [...section.matchAll(/\bid="(campus-map[^"]*)"/g)].map(match => match[1]);
  const nodes = new Map(ids.map(id => [id, new Element(id === "campus-map-canvas" ? "canvas" : "div", id)]));
  const root = nodes.get("campus-map");
  root.hidden = true;
  root.setAttribute("data-map-src", "/chat-assets/campus-map-data.json?v=fictional");
  for (const id of ["campus-map-notice", "campus-map-retry", "campus-map-sheet", "campus-map-list"]) nodes.get(id).hidden = true;
  const html_ = new Element("html");
  html_.setAttribute("lang", "ko"); html_.setAttribute("data-theme", theme);
  const document = {
    documentElement: html_, activeElement: null, hidden: false, listeners: new Map(),
    querySelector: selector => nodes.get(selector.replace(/^#/, "")) ?? null,
    createElement: tag => new Element(tag),
    addEventListener(type, listener) { this.listeners.set(type, listener); },
  };
  const watchers = { mutation: [], resize: [], intersection: [] };
  const observer = kind => class { constructor(callback, options) { this.callback = callback; this.options = options; watchers[kind].push(this); } observe(target, options) { this.target = target; this.options ??= options; } };
  const media = new Map();
  const window = {
    devicePixelRatio: 1, listeners: new Map(),
    matchMedia: query => media.get(query) ?? media.set(query, { get matches() { return /reduced-motion/.test(query) && state.reduced; }, listeners: [], addEventListener(type, listener) { this.listeners.push(listener); } }).get(query),
    requestAnimationFrame: callback => { frames.push(callback); return frames.length; },
    cancelAnimationFrame: () => { state.cancelled++; frames.length = 0; },
    fetch: async url => {
      fetched.push(url);
      const answer = (url.startsWith("/api/") ? routes.places : routes.map) ?? (url.startsWith("/api/") ? fictionalPins() : mapData);
      if (answer instanceof Error) throw answer;
      return typeof answer === "number" ? { ok: false, status: answer, json: async () => ({}) } : { ok: true, status: 200, json: async () => answer };
    },
    addEventListener(type, listener) { this.listeners.set(type, listener); },
  };
  const context = { document, window, URL, ...(observers ? { MutationObserver: observer("mutation"), ResizeObserver: observer("resize"), IntersectionObserver: observer("intersection") } : {}) };
  runInNewContext(`${language}\nuiLang = ${JSON.stringify(lang)};\nglobalThis.changeLanguage = value => { uiLang = value; for (const listener of langListeners) listener(); };\n${script}`, context);
  const settle = async () => { for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve)); };
  let clock = 0;
  return {
    nodes, root, document, window, frames, fetched, gl, state, watchers, media, settle, language: context.changeLanguage, html: html_,
    node: id => nodes.get(`campus-map${id ? `-${id}` : ""}`),
    // 지도가 화면 가까이 왔다고 알린다(IntersectionObserver).
    async see(showing = true) { for (const watcher of watchers.intersection) watcher.callback([{ isIntersecting: showing }]); await settle(); },
    // 예약된 그리기를 seconds 초 뒤의 시각으로 한 번 돌린다.
    frame(seconds = 0.016) { clock += seconds * 1000; const run = frames.splice(0); for (const callback of run) callback(clock); return run.length; },
    bubbles() { return nodes.get("campus-map-labels").all("campus-map-bubble"); },
    bubble(name) { return nodes.get("campus-map-labels").all("campus-map-bubble").find(button => button.all("campus-map-bubble-name")[0]?.textContent === name); },
  };
}
// 말풍선이 놓인 자리. campus-map.js는 자리를 --map-x, --map-y 변수로만 넘긴다.
const where = node => `${node.style.props.get("--map-x")},${node.style.props.get("--map-y")}`;
async function mapPage(options) {
  const app = page(options);
  await app.see();
  app.frame();
  return app;
}

test("지도 묶음은 첫 화면의 기능 카드 바로 아래에 숨긴 채 놓이고 자료 주소와 초점 순서를 갖춘다", () => {
  const landing = html.match(/<div id="empty"[\s\S]*?(?=<noscript>)/)?.[0] ?? "";
  assert.ok(section, "지도 묶음");
  assert.ok(landing.includes(section), "지도 묶음은 #empty 안에 있어 채팅 화면에서는 함께 빠진다");
  // 기능 카드 묶음(.features)이 닫힌 바로 뒤, 주석 하나를 사이에 두고 온다.
  assert.match(landing, /<\/section>\s*<\/section>\s*<!--[\s\S]*?-->\s*<section class="campus-map" id="campus-map"/);
  assert.ok(landing.indexOf('id="feature-cards"') < landing.indexOf('id="campus-map"'));
  const open = section.match(/^<section\b[^>]*>/)[0];
  assert.match(open, /\bhidden>$/);
  assert.match(open, /aria-labelledby="campus-map-title"/);
  assert.match(open, /data-map-src="\/chat-assets\/campus-map-data\.json"/);
  assert.match(section, /<h3 class="campus-map-title" id="campus-map-title">캠퍼스 지도<\/h3>/);
  // 장소 안내만 붙일 수 있으므로 제목과 문구 어디에도 "공지"라고 쓰지 않는다. 예시 표시도 없다.
  assert.doesNotMatch(section.replace(/<!--[\s\S]*?-->/g, ""), /공지|예시|sample/i);
  const canvas = section.match(/<canvas\b[^>]*>/)[0];
  for (const part of ['tabindex="0"', 'role="img"', 'aria-label="금오공대 캠퍼스 3D 지도"', 'aria-describedby="campus-map-help"']) assert.ok(canvas.includes(part), part);
  assert.match(section, /<p class="sr-only" id="campus-map-help">[^<]*방향키[^<]*0 키[^<]*<\/p>/);
  // 초점 순서: 지도, 건물 말풍선이 들어갈 자리, 확대·축소·처음 보기, 장소 안내, 지도 자료 출처.
  const order = ["campus-map-canvas", "campus-map-labels", "campus-map-zoom-in", "campus-map-zoom-out", "campus-map-reset", "campus-map-retry", "campus-map-sheet", "campus-map-list", "campus-map-credit"];
  assert.deepEqual(order.map(id => section.indexOf(`id="${id}"`)).filter(at => at < 0), []);
  assert.deepEqual([...order].sort((a, b) => section.indexOf(`id="${a}"`) - section.indexOf(`id="${b}"`)), order);
  for (const id of ["campus-map-zoom-in", "campus-map-zoom-out", "campus-map-reset"]) {
    assert.match(section, new RegExp(`<button type="button" id="${id}" aria-label="지도 [^"]+"><svg\\b[^>]*aria-hidden="true"`));
  }
  assert.match(section, /<div class="campus-map-notice" id="campus-map-notice" hidden>\s*<p class="campus-map-status" id="campus-map-status" role="status" data-map-live><\/p>/);
  assert.match(section, /<section class="campus-map-sheet" id="campus-map-sheet" aria-labelledby="campus-map-sheet-title" hidden>/);
  assert.match(section, /<h4 class="campus-map-sheet-title" id="campus-map-sheet-title" tabindex="-1" data-map-live><\/h4>/);
  assert.match(section, /<div class="campus-map-list" id="campus-map-list" data-map-live hidden><\/div>/);
  // 인라인 스타일과 스크립트는 없다(CSP).
  assert.doesNotMatch(section, /\sstyle=|<script|\son[a-z]+=/);
});

test("지도 자료 출처(OpenStreetMap, SRTM)는 지도 묶음 안에 늘 보이는 글로 있다", () => {
  const credit = section.match(/<p class="campus-map-credit" id="campus-map-credit">[\s\S]*?<\/p>/)?.[0] ?? "";
  assert.match(credit, /<a href="https:\/\/www\.openstreetmap\.org\/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors<span class="sr-only"> \(새 창\)<\/span><\/a>/);
  assert.match(credit, /\(ODbL\) · 표고 SRTM 30 m \(opentopodata\) · 건물 높이와 지붕 모양은 가정값/);
  assert.doesNotMatch(credit, /hidden|sr-only">[^<]*OpenStreetMap/);
  // 지도 자료 파일이 밝힌 출처와 같은 곳을 가리킨다.
  assert.match(mapData.attribution, /© OpenStreetMap contributors \(ODbL\)/);
  assert.match(mapData.attribution, /SRTM 30 m/);
  // 지도가 보이는 동안에는 출처 줄을 숨기지 않는다. 글 목록만 보일 때(지도 윤곽을 그리지 않을 때)만 숨긴다.
  const hides = [...css.replace(/[/][*][^]*?[*][/]/g, "").matchAll(/([^{}]*)\{[^{}]*display:\s*none[^{}]*\}/g)].map(match => match[1].trim()).filter(selector => selector.includes("campus-map-credit"));
  assert.deepEqual(hides, ['.campus-map:is([data-mode="list"], [data-mode="failed"]) .campus-map-credit']);
});

test("지도 스타일과 스크립트는 새 파일에 있고 chat.js 다음에 불린다", () => {
  const head = html.slice(0, html.indexOf("</head>"));
  assert.equal([...head.matchAll(/<link rel="stylesheet" href="\/chat-assets\/campus-map\.css">/g)].length, 1);
  assert.equal([...head.matchAll(/<script src="\/chat-assets\/campus-map\.js" defer><\/script>/g)].length, 1);
  assert.ok(head.indexOf("/chat-assets/chat.js") < head.indexOf("/chat-assets/campus-map.js"), "t()와 onLangChange를 쓰므로 chat.js 뒤");
  assert.ok(head.indexOf("/chat-assets/chat.css") < head.indexOf("/chat-assets/campus-map.css"));
  // 색은 chat.css의 변수로만 쓴다. 색 값을 직접 적지 않는다(캔버스 안의 색만 campus-map.js에 있다).
  const rules = css.replace(/\/\*[\s\S]*?\*\//g, "");
  assert.doesNotMatch(rules, /#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(/);
  assert.doesNotMatch(rules, /background(?:-color)?:\s*(?:white|#fff)/i);
  // 변수는 chat.css에 있거나(--map-은 이 파일에 있거나) 대체 값을 적어야 한다. var(--이름, 대체)의 이름이 없으면 대체 쪽을 같은 규칙으로 본다.
  // 음양각 면 토큰(#264)은 chat.css에 있을 수도 없을 수도 있다. 있으면 그것을, 없으면 지금의 반투명 면 변수를 쓰므로 어느 쪽에서도 빈 값이 없다.
  const chat = asset("chat.css");
  const known = name => new RegExp(`${name}:`).test(name.startsWith("--map-") ? rules : chat);
  const dangling = value => {
    const missing = [];
    for (let start = value.indexOf("var("); start !== -1; ) {
      let depth = 0, end = start + 3;
      for (; end < value.length; end += 1) {
        if (value[end] === "(") depth += 1;
        else if (value[end] === ")" && (depth -= 1) === 0) break;
      }
      const inner = value.slice(start + 4, end), comma = inner.indexOf(",");
      const name = (comma === -1 ? inner : inner.slice(0, comma)).trim();
      if (!known(name)) missing.push(...(comma === -1 ? [name] : dangling(inner.slice(comma + 1))));
      start = value.indexOf("var(", end);
    }
    return missing;
  };
  assert.deepEqual(dangling(rules), [], "대체 값 없이 쓴 변수는 모두 있어야 한다");
  assert.deepEqual(dangling("var(--no-such-map-token)"), ["--no-such-map-token"]);
  assert.deepEqual(dangling("var(--no-such-a, var(--no-such-b))"), ["--no-such-b"]);
  assert.deepEqual(dangling("var(--no-such-a, 0 4px 12px var(--ink)) var(--map-x, 0)"), []);
  // 음양각 면 토큰과 반투명 면 변수는 짝으로 쓴다. 한쪽만 남은 값이 없게, 반투명 면 변수는 늘 음양각 면 토큰의 대체 자리에만 온다.
  for (const name of ["--main-bubble", "--main-backing", "--main-inset", "--glass-dense", "--glass-feature-edge", "--shadow-input"]) {
    const uses = [...rules.matchAll(new RegExp(`var\\(${name}\\)`, "g"))].length;
    assert.ok(uses > 0, `${name}을 대체 값으로 쓴다`);
    assert.equal([...rules.matchAll(new RegExp(`var\\(--(?:relief-surface|plate|plate-edge),[^;{}]*var\\(${name}\\)`, "g"))].length, uses, `${name}은 음양각 면 토큰의 대체 자리에만 온다`);
  }
  // 세로로 미는 손가락은 페이지 스크롤로 남긴다.
  assert.match(rules, /\.campus-map-canvas\s*\{[^}]*touch-action:\s*pan-y/);
  // 스타일은 자리 변수(--map-)로만 넘긴다. 문서의 다른 스크립트와 같은 규칙이다.
  assert.equal(/\.style\b(?!\.setProperty\(`--map-)/.test(script), false);
  for (const name of ["x", "y", "w", "h"]) assert.match(rules, new RegExp(`var\\(--map-${name}, 0\\)`));
  // 외부 라이브러리와 네트워크 주소를 쓰지 않는다.
  assert.equal(/\bimport\s*[({"']|\brequire\(|https?:\/\/[a-z0-9]/i.test(script), false);
});

test("지도에 보이는 화면 문구는 영어와 중국어 사전에 모두 있다", () => {
  const visible = section.replace(/<!--[\s\S]*?-->/g, "");
  const texts = [...visible.matchAll(/>([^<>]*[가-힣][^<>]*)</g)].map(match => match[1].trim());
  const labels = [...visible.matchAll(/aria-label="([^"]+)"/g)].map(match => match[1]);
  const said = [...script.matchAll(/\b(?:say|showStatus)\(\s*"((?:[^"\\]|\\.)+)"/g)].map(match => match[1]);
  const fields = [...script.match(/const placeFields = (\[\[[\s\S]*?\]\]);/)[1].matchAll(/, "([^"]+)"\]/g)].map(match => match[1]);
  assert.equal(fields.length, 7);
  const keys = new Set([...texts, ...labels, ...said, ...fields]);
  assert.ok(keys.size >= 25, `열쇠 ${keys.size}개`);
  for (const key of keys) {
    for (const lang of ["en", "zh"]) {
      assert.ok(Object.hasOwn(tables[lang], key), `${lang} 사전에 없음: ${key}`);
      assert.doesNotMatch(tables[lang][key], /[가-힣]/, `${lang} 번역에 한글이 남음: ${key}`);
      assert.deepEqual((tables[lang][key].match(/\{\w+\}/g) ?? []).sort(), (key.match(/\{\w+\}/g) ?? []).sort(), `채울 자리: ${key}`);
    }
  }
  // campus-map.js가 쓰는 글은 chat.js의 고정 문구 번역이 건드리지 않는다.
  const skip = chat.slice(chat.indexOf("const staticSkip = ["));
  assert.ok(skip.slice(0, skip.indexOf('].join(", ")')).includes('"[data-map-live]"'));
  for (const id of ["campus-map-labels", "campus-map-status", "campus-map-sheet-title", "campus-map-sheet-body", "campus-map-list"]) {
    assert.match(section, new RegExp(`id="${id}"[^>]*\\bdata-map-live\\b`), id);
  }
});

test("지도가 화면 가까이 오기 전에는 아무것도 받지 않고 그리기 준비도 하지 않는다", async () => {
  const app = page();
  await app.settle();
  assert.equal(app.root.hidden, false, "스크립트가 돌면 묶음이 보인다");
  assert.equal(app.root.getAttribute("data-mode"), "idle");
  assert.deepEqual(app.fetched, []);
  assert.equal(app.frames.length, 0);
  assert.equal(app.gl.uploads, 0);
  assert.equal(app.watchers.intersection.length, 1);
  assert.equal(app.watchers.intersection[0].target, app.root);
  assert.match(app.watchers.intersection[0].options.rootMargin, /^\d+px 0px$/);
  // 아직 멀다는 신호에는 움직이지 않는다.
  await app.see(false);
  assert.deepEqual(app.fetched, []);
  await app.see(true);
  assert.deepEqual(app.fetched, ["/chat-assets/campus-map-data.json?v=fictional", "/api/v1/campus-map"]);
  assert.equal(app.root.getAttribute("data-mode"), "map");
  assert.ok(app.gl.uploads > 0);
  // 다시 보여도 또 받지 않는다.
  await app.see(false); await app.see(true);
  assert.equal(app.fetched.length, 2);
});

test("말풍선은 서버가 준 건물 가운데 지도에 있는 건물에만 버튼으로 뜬다", async () => {
  const app = await mapPage();
  const bubbles = app.bubbles();
  assert.deepEqual(bubbles.map(button => button.all("campus-map-bubble-name")[0].textContent), ["학생회관", "도서관"]);
  for (const button of bubbles) {
    assert.equal(button.tagName, "button");
    assert.equal(button.type, "button");
    assert.equal(button.getAttribute("aria-expanded"), "false");
    assert.equal(button.getAttribute("aria-controls"), "campus-map-sheet");
    assert.ok(!button.classes.has("off"), "첫 보기에서 말풍선이 보인다");
    assert.match(where(button), /^-?[\d.]+px,-?[\d.]+px$/);
  }
  assert.equal(app.bubble("학생회관").getAttribute("aria-label"), "학생회관, 장소 안내 2곳");
  assert.equal(app.bubble("학생회관").all("campus-map-bubble-count")[0].textContent, "안내 2곳");
  assert.equal(app.bubble("도서관").all("campus-map-bubble-n")[0].textContent, "1");
  // 건물에 붙지 못한 장소(unpinned)와 지도에 없는 건물의 장소는 어디에도 그리지 않는다.
  const everything = app.node("labels").textContent + app.node("sheet-body").textContent + app.node("list").textContent;
  assert.doesNotMatch(everything, /가상 유령 장소|가상 미배치 장소|지도에 없는 가상 건물/);
  // 그 밖의 건물 이름표는 글자일 뿐이고 낭독기에는 숨긴다.
  const names = app.node("labels").all("campus-map-name");
  assert.ok(names.length > 5);
  assert.ok(names.every(name => name.tagName === "span" && name.getAttribute("aria-hidden") === "true"));
  assert.equal(app.node("notice").hidden, true);
});

test("말풍선을 누르면 지도 아래에 그 건물의 장소와 출처가 열리고 Esc로 닫으면 말풍선으로 초점이 돌아온다", async () => {
  const app = await mapPage();
  const bubble = app.bubble("학생회관"), sheet = app.node("sheet"), title = app.node("sheet-title");
  bubble.click();
  assert.equal(sheet.hidden, false);
  assert.equal(title.textContent, "학생회관");
  assert.equal(app.document.activeElement, title, "제목이 초점을 받아 건물 이름부터 읽힌다");
  assert.equal(bubble.getAttribute("aria-expanded"), "true");
  assert.equal(app.bubble("도서관").getAttribute("aria-expanded"), "false");
  const cards = app.node("sheet-body").all("campus-map-place");
  assert.deepEqual(cards.map(card => card.all("campus-map-place-name")[0].textContent), ["가상 회관", "가상 식당"]);
  assert.deepEqual(cards.map(card => card.all("campus-map-place-name")[0].tagName), ["h5", "h5"]);
  assert.match(cards[1].textContent, /가상 식당 가상 설명위치 · 학생회관 지하운영 시간 · 가상 운영 시간/);
  // 출처: 제목이 링크이고 확인일이 붙는다(캠퍼스 안내 패널과 같은 모양).
  for (const card of cards) {
    const links = card.all("source-link");
    assert.equal(links.length, 1);
    assert.match(links[0].getAttribute("href"), /^https:\/\/campus\.example\.invalid\//);
    assert.equal(links[0].getAttribute("target"), "_blank");
    assert.equal(links[0].getAttribute("rel"), "noopener noreferrer");
    assert.match(card.all("sources")[0].textContent, / \(출처, 새 탭에서 열림\) · 확인일 2026년 11월 12일$/);
  }
  assert.match(app.node("sheet-body").textContent, /공식 페이지에서 다시 확인해 주세요\.$/);
  // 다른 말풍선을 누르면 내용이 바뀐다.
  app.bubble("도서관").click();
  assert.equal(title.textContent, "도서관");
  assert.equal(bubble.getAttribute("aria-expanded"), "false");
  assert.equal(app.bubble("도서관").getAttribute("aria-expanded"), "true");
  // Esc
  const escape = app.root.fire("keydown", { key: "Escape" });
  assert.equal(escape.defaultPrevented, true);
  assert.equal(sheet.hidden, true);
  assert.equal(app.bubble("도서관").getAttribute("aria-expanded"), "false");
  assert.equal(app.document.activeElement, app.bubble("도서관"));
  assert.equal(app.node("sheet-body").children.length, 0);
  // 닫혀 있을 때의 Esc는 건드리지 않는다(다른 창이 쓴다).
  assert.equal(app.root.fire("keydown", { key: "Escape" }).defaultPrevented, false);
  // 같은 말풍선을 다시 누르면 닫히고, 닫기 버튼도 초점을 돌려준다.
  bubble.click(); bubble.click();
  assert.equal(sheet.hidden, true);
  bubble.click(); app.node("sheet-close").click();
  assert.equal(sheet.hidden, true);
  assert.equal(app.document.activeElement, bubble);
});

test("안전하지 않은 주소나 확인일이 없는 출처는 링크로 만들지 않는다", async () => {
  const unsafe = ["http://campus.example.invalid/a", "javascript:alert(1)", "https://user@campus.example.invalid/", "https://campus.example.invalid/a b", "//campus.example.invalid/a", ""];
  const sources = [...unsafe.map((url, index) => ({ title: `가상 위험 출처 ${index}`, url, checked_on: "2026-11-12" })),
    { title: "가상 날짜 없는 출처", url: "https://campus.example.invalid/ok", checked_on: "2026-13-40" }, { title: "가상 정상 출처", url: "https://campus.example.invalid/ok", checked_on: "2026-11-12" }];
  const app = await mapPage({ routes: { places: { pins: [{ building: "도서관", places: [{ ...place("x", "가상 장소", "도서관 1층"), sources }] }], unpinned: [] } } });
  app.bubble("도서관").click();
  const box = app.node("sheet-body").all("sources")[0];
  assert.equal(box.children.length, sources.length);
  assert.deepEqual(box.all("source-link").map(link => link.getAttribute("href")), ["https://campus.example.invalid/ok"]);
  assert.match(box.textContent, /가상 위험 출처 0 · 확인일 2026년 11월 12일/);
  assert.match(box.textContent, /가상 날짜 없는 출처가상 정상 출처/);
});

test("WebGL을 쓸 수 없으면 지도 자리를 숨기고 같은 장소를 글 목록으로 보여 준다", async () => {
  const app = page({ webgl: false });
  await app.see();
  assert.equal(app.root.getAttribute("data-mode"), "list");
  assert.equal(app.node("stage").hidden, true);
  assert.equal(app.node("list").hidden, false);
  assert.equal(app.node("status").textContent, "이 기기에서는 3D 지도를 그릴 수 없어 목록으로 보여 드려요.");
  assert.equal(app.node("notice").hidden, false);
  assert.equal(app.node("retry").hidden, true);
  const groups = app.node("list").all("campus-map-group");
  // 지도를 그리지 못해도 서버가 건물에 붙여 준 장소는 그대로 적는다.
  assert.deepEqual(groups.map(group => group.all("campus-map-group-name")[0].textContent), ["학생회관", "도서관", "지도에 없는 가상 건물"]);
  assert.deepEqual(groups.map(group => group.all("campus-map-group-name")[0].tagName), ["h4", "h4", "h4"]);
  assert.deepEqual(app.node("list").all("campus-map-place-name").map(name => name.textContent), ["가상 회관", "가상 식당", "가상 복사실", "가상 유령 장소"]);
  assert.equal(app.node("list").all("source-link").length, 4);
  assert.doesNotMatch(app.node("list").textContent, /가상 미배치 장소/);
  assert.equal(app.frames.length, 0, "그리기를 예약하지 않는다");
  assert.equal(app.gl.draws, 0);
});

test("휠은 지도에 초점이 있거나 Ctrl을 누른 때만 확대로 쓰고 그 밖에는 페이지 스크롤로 남긴다", async () => {
  const app = await mapPage({ reduced: true });
  const canvas = app.node("canvas");
  assert.equal(JSON.stringify(canvas.listeners.get("wheel").map(entry => entry.options)), '[{"passive":false}]');
  assert.equal(canvas.fire("wheel", { deltaY: 120 }).defaultPrevented, false);
  assert.equal(app.frames.length, 0, "카메라가 움직이지 않아 그리기도 없다");
  assert.equal(canvas.fire("wheel", { deltaY: 120, ctrlKey: true }).defaultPrevented, true);
  assert.equal(app.frame(), 1);
  assert.equal(canvas.fire("wheel", { deltaY: 120, metaKey: true }).defaultPrevented, true);
  app.frame();
  app.document.activeElement = canvas;
  assert.equal(canvas.fire("wheel", { deltaY: -120 }).defaultPrevented, true);
  app.document.activeElement = app.node("zoom-in");
  assert.equal(canvas.fire("wheel", { deltaY: -120 }).defaultPrevented, false);
});

test("방향키와 더하기·빼기·0 키는 지도에 초점이 있을 때만 받는다", async () => {
  const app = await mapPage();
  const canvas = app.node("canvas");
  // 키 듣기는 캔버스와 지도 묶음(Esc)에만 건다. 문서나 창 전체에는 걸지 않는다.
  assert.equal(app.document.listeners.has("keydown"), false);
  assert.equal(app.window.listeners.has("keydown"), false);
  assert.deepEqual([...app.nodes.values()].filter(node => node.listeners.has("keydown")).map(node => node.id), ["campus-map", "campus-map-canvas"]);
  for (const key of ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "+", "=", "-", "0"]) {
    const before = app.gl.draws;
    assert.equal(canvas.fire("keydown", { key }).defaultPrevented, true, key);
    app.frame();
    assert.ok(app.gl.draws > before, `${key} 뒤에 다시 그린다`);
  }
  for (const event of [{ key: "a" }, { key: "Tab" }, { key: " " }, { key: "0", ctrlKey: true }, { key: "-", metaKey: true }, { key: "ArrowLeft", altKey: true }]) {
    assert.equal(canvas.fire("keydown", event).defaultPrevented, false, JSON.stringify(event));
  }
  // 지도 묶음의 Esc 듣기는 다른 키를 건드리지 않는다.
  assert.equal(app.root.fire("keydown", { key: "ArrowLeft" }).defaultPrevented, false);
});

test("처음 도는 움직임은 한 번뿐이고 5초 안에 끝나며 동작 줄이기 설정에서는 하지 않는다", async () => {
  const moving = await mapPage();
  const first = where(moving.bubble("학생회관"));
  let frames = 0;
  while (moving.frame(0.1) && frames < 100) frames++;
  assert.ok(frames >= 20 && frames <= 50, `움직인 시간 ${frames / 10}초`);
  assert.notEqual(where(moving.bubble("학생회관")), first);
  assert.equal(moving.frames.length, 0, "움직임이 끝나면 그리기를 예약하지 않는다");
  // 손을 대면 바로 멈춘다.
  const touched = await mapPage();
  touched.node("zoom-in").click();
  touched.frame(0.1);
  assert.equal(touched.frames.length, 0);

  const still = await mapPage({ reduced: true });
  assert.equal(still.frames.length, 0, "첫 장을 그린 뒤 더 그리지 않는다");
  const fixed = where(still.bubble("학생회관"));
  // 말풍선을 열 때도 움직임 없이 바로 옮긴다.
  still.bubble("학생회관").click();
  assert.equal(still.frame(), 1);
  assert.equal(still.frames.length, 0);
  assert.notEqual(where(still.bubble("학생회관")), fixed);
  // 움직이는 중에 동작 줄이기를 켜면 바로 제자리에 선다.
  const switched = await mapPage();
  switched.state.reduced = true;
  for (const listener of switched.media.get("(prefers-reduced-motion: reduce)").listeners) listener({ matches: true });
  switched.frame(0.1);
  assert.equal(switched.frames.length, 0);
});

test("지도가 화면 밖에 있거나 탭이 가려지면 그리지 않고, 돌아오면 이어서 그린다", async () => {
  const app = await mapPage();
  assert.equal(app.frames.length, 1, "처음 도는 움직임이 이어지는 중");
  await app.see(false);
  assert.equal(app.frames.length, 0);
  assert.ok(app.state.cancelled > 0);
  const draws = app.gl.draws;
  app.node("zoom-in").click();
  assert.equal(app.frames.length, 0, "화면 밖에서는 예약하지 않는다");
  await app.see(true);
  assert.equal(app.frames.length, 1);
  app.frame();
  assert.ok(app.gl.draws > draws);
  // 탭이 가려진 동안
  app.document.hidden = true;
  app.document.listeners.get("visibilitychange")();
  assert.equal(app.frames.length, 0);
  app.node("zoom-out").click();
  assert.equal(app.frames.length, 0);
  app.document.hidden = false;
  app.document.listeners.get("visibilitychange")();
  assert.equal(app.frames.length, 1);
});

test("받지 못한 쪽에 따라 지도만, 글 목록만, 또는 한 줄 알림과 다시 시도 버튼을 보인다", async () => {
  // 장소를 못 받음: 지도는 그리고, 알림 줄에서 다시 받는다.
  const routes = { places: 503 };
  const app = page({ routes });
  await app.see();
  assert.equal(app.root.getAttribute("data-mode"), "map");
  assert.equal(app.bubbles().length, 0);
  assert.equal(app.node("status").textContent, "장소 안내를 불러오지 못했어요.");
  assert.equal(app.node("retry").hidden, false);
  delete routes.places;
  app.node("retry").click();
  await app.settle();
  assert.deepEqual(app.fetched, ["/chat-assets/campus-map-data.json?v=fictional", "/api/v1/campus-map", "/api/v1/campus-map"], "받은 지도 자료는 다시 받지 않는다");
  assert.equal(app.bubbles().length, 2);
  assert.equal(app.node("notice").hidden, true);

  // 지도 자료를 못 받음: 장소를 글 목록으로 적는다.
  const listed = page({ routes: { map: new Error("fictional network failure") } });
  await listed.see();
  assert.equal(listed.root.getAttribute("data-mode"), "list");
  assert.equal(listed.node("list").all("campus-map-place").length, 4);

  // 모양이 다른 응답은 받지 못한 것으로 다룬다.
  for (const places of [{}, { pins: [{ building: "도서관", places: [] }] }, { pins: [{ building: "도서관", places: [{ id: "x", name: "가상", purpose: "", location: "도서관", sources: [] }] }] }]) {
    const broken = page({ routes: { places } });
    await broken.see();
    assert.equal(broken.node("status").textContent, "장소 안내를 불러오지 못했어요.", JSON.stringify(places));
  }

  // 둘 다 못 받음: 빈 상자 대신 한 줄과 다시 시도.
  const both = { map: 500, places: 500 };
  const failed = page({ routes: both });
  await failed.see();
  assert.equal(failed.root.getAttribute("data-mode"), "failed");
  assert.equal(failed.node("status").textContent, "지도를 불러오지 못했어요.");
  assert.equal(failed.node("retry").hidden, false);
  assert.match(css, /\.campus-map:is\(\[data-mode="list"\], \[data-mode="failed"\]\) \.campus-map-stage \{ display: none; \}/);
  delete both.map; delete both.places;
  failed.node("retry").click();
  await failed.settle();
  assert.equal(failed.root.getAttribute("data-mode"), "map");
  assert.equal(failed.bubbles().length, 2);
});

test("화면 언어를 바꾸면 지도 문구만 바뀌고 건물·장소 이름은 한국어로 남는다", async () => {
  const app = await mapPage();
  app.bubble("학생회관").click();
  app.html.setAttribute("lang", "en");
  app.language("en");
  app.frame();
  const bubble = app.bubble("학생회관");
  // 사전에 같은 낱말이 있어도(「도서관」은 바닥 카드 이름으로 번역이 있다) 건물 이름은 사전을 거치지 않는다.
  assert.equal(tables.en["도서관"], "Library");
  assert.ok(app.bubble("도서관"), "말풍선의 건물 이름은 한국어 그대로");
  assert.equal(bubble.getAttribute("aria-label"), "학생회관, places listed: 2");
  assert.equal(bubble.all("campus-map-bubble-count")[0].textContent, "2 listed");
  assert.equal(bubble.all("campus-map-bubble-name")[0].getAttribute("lang"), "ko");
  assert.equal(bubble.getAttribute("aria-expanded"), "true", "열려 있던 장소 안내는 새 말풍선에 이어진다");
  assert.equal(app.node("sheet").hidden, false);
  assert.equal(app.node("sheet-title").textContent, "학생회관");
  assert.equal(app.node("sheet-title").getAttribute("lang"), "ko");
  const card = app.node("sheet-body").all("campus-map-place")[1];
  assert.match(card.textContent, /^가상 식당가상 식당 가상 설명Location · 학생회관 지하Hours · 가상 운영 시간/);
  assert.match(card.all("sources")[0].textContent, / \(Source, opens in a new tab\) · Checked on November 12 2026$/);
  assert.equal(card.all("campus-map-place-name")[0].getAttribute("lang"), "ko");
  // Esc로 닫으면 새로 만든 말풍선으로 초점이 간다.
  app.root.fire("keydown", { key: "Escape" });
  assert.equal(app.document.activeElement, bubble);
  app.html.setAttribute("lang", "zh-Hans");
  app.language("zh");
  assert.equal(app.bubble("도서관").getAttribute("aria-label"), "도서관，地点指南 1 处");
  app.html.setAttribute("lang", "ko");
  app.language("ko");
  assert.equal(app.bubble("도서관").getAttribute("aria-label"), "도서관, 장소 안내 1곳");
  assert.equal(app.bubble("도서관").all("campus-map-bubble-name")[0].getAttribute("lang"), null);

  // 글 목록과 알림 줄도 언어를 따라간다.
  const list = page({ webgl: false, lang: "en" });
  list.html.setAttribute("lang", "en");
  await list.see();
  assert.equal(list.node("status").textContent, "This device cannot draw the 3D map, so the places are shown as a list.");
  list.html.setAttribute("lang", "ko");
  list.language("ko");
  assert.equal(list.node("status").textContent, "이 기기에서는 3D 지도를 그릴 수 없어 목록으로 보여 드려요.");
  assert.match(list.node("list").textContent, /위치 · 학생회관 지하/);
});

test("색 테마가 바뀌면 지도를 그 테마 색으로 다시 그린다", async () => {
  const app = await mapPage({ reduced: true });
  assert.equal(JSON.stringify(app.watchers.mutation[0].options), '{"attributes":true,"attributeFilter":["data-theme"]}');
  assert.equal(app.watchers.mutation[0].target, app.html);
  const uploads = app.gl.uploads;
  app.watchers.mutation[0].callback([]);
  assert.equal(app.gl.uploads, uploads, "테마가 그대로면 다시 올리지 않는다");
  app.html.setAttribute("data-theme", "dark");
  app.watchers.mutation[0].callback([]);
  assert.ok(app.gl.uploads > uploads);
  assert.equal(app.frame(), 1);
  // 두 테마 모두 캔버스 바탕이 순백이 아니다.
  const clears = [...script.matchAll(/clear: "(#[0-9A-F]{6})"/g)].map(match => match[1]);
  assert.equal(clears.length, 2);
  assert.ok(!clears.includes("#FFFFFF"));
});

test("채팅 화면에 가 있어 지도 자리의 크기가 없으면 기다렸다가 첫 화면으로 돌아왔을 때 시작한다", async () => {
  const app = page();
  app.node("canvas").isConnected = false;
  await app.see();
  assert.equal(app.fetched.length, 2);
  assert.equal(app.root.getAttribute("data-mode"), "loading");
  assert.equal(app.gl.uploads, 0);
  app.node("canvas").isConnected = true;
  for (const watcher of app.watchers.resize) watcher.callback([]);
  assert.equal(app.root.getAttribute("data-mode"), "map");
  assert.equal(app.bubbles().length, 2);
  assert.equal(app.fetched.length, 2, "다시 받지 않는다");
  // 지도를 본 뒤 채팅 화면으로 가면 그리기를 멈춘다.
  app.frame();
  app.node("canvas").isConnected = false;
  app.node("zoom-in").click();
  app.frame();
  const draws = app.gl.draws;
  app.node("zoom-in").click();
  assert.equal(app.frames.length, 0);
  assert.equal(app.gl.draws, draws);
});

test("말풍선은 서로 겹치지 않게 놓이고, 자리가 없으면 숫자만 든 핀으로 남아 누를 수 있다", async () => {
  // 저장소의 실제 장소 배치와 같은 여섯 건물. 좁은 지도에서도 모든 건물이 버튼으로 남는다.
  const six = ["테크노관", "디지털관", "글로벌관", "학생회관", "산학협력관", "도서관"];
  const routes = { places: { pins: six.map((building, index) => ({ building, places: [place(`p${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } };
  for (const size of [[1034, 480], [674, 471], [336, 340]]) {
    const app = await mapPage({ routes, size, reduced: true });
    const shown = app.bubbles().filter(button => !button.classes.has("off"));
    assert.equal(shown.length, 6, `${size[0]}px: 여섯 건물 모두 보인다`);
    const boxes = shown.map(button => {
      const [x, y] = where(button).split(",").map(Number.parseFloat), pin = button.classes.has("compact");
      return { name: button.getAttribute("aria-label"), pin, x, y, w: pin ? 32 : 110, h: pin ? 32 : 36 };
    });
    for (const box of boxes) {
      assert.ok(box.x >= 4 && box.y >= 4 && box.x + box.w <= size[0] - 4 && box.y + box.h <= size[1] - 2, `${size[0]}px: ${box.name} 말풍선이 지도 자리 안에 있다`);
    }
    // 이름이 든 말풍선은 다른 말풍선이나 핀과 겹치지 않는다(핀끼리는 건물이 붙어 있으면 겹칠 수 있다).
    for (const a of boxes) for (const b of boxes) {
      if (a === b || (a.pin && b.pin)) continue;
      assert.ok(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y, `${size[0]}px: ${a.name} / ${b.name}`);
    }
    // 핀은 건물 위의 점 자리에 바로 선다(가장자리에서 안으로 밀린 핀은 뺀다). 위로 띄우면 뒤 건물의 점과 줄기가 앞 핀의 숫자를 가린다.
    for (const button of shown.filter(button => button.classes.has("compact"))) {
      const [x, y] = where(button).split(",").map(Number.parseFloat);
      if (x <= 4 || x >= size[0] - 36 || y <= 4 || y >= size[1] - 34) continue;
      assert.equal(where(button.all("campus-map-bubble-point")[0]), "11.0px,11.0px", `${size[0]}px: ${button.getAttribute("aria-label")}`);
    }
    assert.equal(app.node("labels").classes.has("short"), size[0] < 560);
    if (size[0] > 1000) assert.ok(boxes.filter(box => !box.pin).length >= 5, "넓은 지도에서는 거의 모든 건물에 이름이 보인다");
  }
  // 핀에서는 숫자만 보인다. 점과 줄기는 그리지 않는다.
  assert.ok(css.includes(".campus-map-labels .campus-map-bubble.compact > :not(.campus-map-bubble-n) { display: none; }"));
});

test("IntersectionObserver가 없는 브라우저에서는 바로 불러온다", async () => {
  const app = page({ observers: false });
  await app.settle();
  assert.equal(app.fetched.length, 2);
  assert.equal(app.root.getAttribute("data-mode"), "map");
  assert.ok(app.window.listeners.has("resize"));
});

test("로그인 화면과 첫 화면을 오갈 때 페이지는 맨 위에서 시작한다", () => {
  // 지도가 들어가 첫 화면이 길어졌다. 로그인 화면에서 내려간 만큼 첫 화면이 내려간 채로 열리면 안 된다.
  const body = chat.slice(chat.indexOf("function showScreen(main) {"), chat.indexOf("function closeStudents()"));
  const scrolls = [];
  const screens = { loginScreen: { hidden: false }, mainScreen: { hidden: true } };
  const context = { ...screens, document: { body: { setAttribute() {} } }, window: { scrollTo: (...where) => scrolls.push(where.join()) }, restoreTechmoPosition() {}, techmoBubble() {} };
  runInNewContext(`${body}\nglobalThis.showScreen = showScreen;`, context);
  context.showScreen(false);
  assert.deepEqual(scrolls, [], "처음부터 로그인 화면이면 옮기지 않는다");
  context.showScreen(true);
  assert.deepEqual(scrolls, ["0,0"]);
  assert.deepEqual([screens.loginScreen.hidden, screens.mainScreen.hidden], [true, false]);
  context.showScreen(true);
  assert.deepEqual(scrolls, ["0,0"], "같은 화면을 다시 보일 때는 읽던 자리를 지킨다");
  context.showScreen(false);
  assert.deepEqual(scrolls, ["0,0", "0,0"]);
  // scrollTo가 없는 환경에서도 멈추지 않는다.
  const bare = { loginScreen: { hidden: false }, mainScreen: { hidden: true }, document: {}, window: {}, restoreTechmoPosition() {}, techmoBubble() {} };
  runInNewContext(`${body}\nshowScreen(true);`, bare);
  assert.equal(bare.mainScreen.hidden, false);
});
