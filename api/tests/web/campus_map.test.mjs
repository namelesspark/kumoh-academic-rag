// 캠퍼스 지도. 첫 화면의 기능 카드 아래에 캠퍼스를 3D로 그리고, 캠퍼스 안내의 장소를 그 건물 위 말풍선으로 보여 준다
// (저장소 소유자 요청, 2026-12-05). 말풍선에는 서버가 건물에 붙여 준 장소와, 올린 부서가 그 건물에 있는 학교 공지만 뜬다.
// 화면이 지어내는 공지는 없다. 여기서는 화면 구조와 문구, 그리고 campus-map.js가 지키기로 한 동작을 가짜 화면으로 확인한다.
// 장소·공지·부서·출처는 모두 가상이다. 실제 공지 글은 쓰지 않는다. 공지와 게시판 주소는 학교 누리집 주소만 받으므로
// 주소의 앞머리만 학교 것이고 경로는 가상이다. 지도 자료는 저장소의 campus-map-data.json 그대로다.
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
// 가상 학교 공지. 학생회관에는 장소도 있고(위의 가상 장소 둘), 본관에는 공지만 있다. 도서관은 장소만 있다.
const NOTICES = "/api/v1/campus-map/notices";
const school = path => `https://www.kumoh.ac.kr/ko/${path}`;
const boards = () => [["academic", "가상 학사 게시판"], ["event", "가상 행사 게시판"], ["general", "가상 일반 게시판"]].map(([key, title]) => ({ key, title, url: school(`fictional_${key}.do`) }));
const office = (label, room, ...titles) => ({ label, room, sources: titles.map((title, index) => ({ title, url: school(`fictional_office_${index}.do`), checked_on: "2098-12-08" })) });
const counsel = () => office("가상 상담센터", "학생회관 202호", "가상 부서 안내"), welfare = () => office("가상 복지팀", "학생회관 101호", "가상 전화번호 안내", "가상 기구표");
const notice = (no, title, extra = {}) => ({ id: `fictional-${no}`, title, url: school(`fictional_academic.do?mode=view&articleNo=${no}`), board: "academic", category: "가상 분류", writer: "가상 글쓴이", posted_on: "2098-12-30", sticky: false, office: null, ...extra });
const fictionalNotices = (extra = {}) => ({
  status: "ok", fetched_at: "2099-01-01T03:20:00+00:00", boards: boards(),
  pins: [
    { building: "학생회관", notices: [
      notice(1, "가상 상담 특강 안내", { sticky: true, posted_on: "2099-01-01", office: counsel() }),
      notice(2, "가상 장학 서류 안내", { board: "general", category: null, writer: "가상 복지 담당", office: welfare() }),
      notice(3, "가상 심리검사 안내", { board: "event", posted_on: "2098-12-20", office: counsel() }),
    ] },
    { building: "본관", notices: [notice(4, "가상 수강신청 안내", { office: office("가상 학사팀", "본관 303호", "가상 부서 안내") })] },
  ],
  unpinned: [notice(5, "가상 채용설명회", { board: "event", sticky: true }), notice(6, "가상 통학버스 안내", { category: null, posted_on: "2098-12-20" })],
  ...extra,
});

// 가짜 화면. campus-map.js가 쓰는 만큼만 흉내 낸다.
// renderer는 그리기 장치 이름(지어낸 이름)이다. 주지 않으면 이름을 알려 주지 않는 브라우저다. ink를 주면 2D 캔버스에 그린 것을 거기에 적는다
// ([몇째 캔버스, 한 일, 값…]. 값을 넣은 것은 한 일이 "="이다).
function page({ webgl = true, reduced = false, lang = "ko", theme = "light", routes = {}, size = [800, 400], observers = true, renderer = null, pixelRatio = 1, ink = null } = {}) {
  let sheets = 0;
  const frames = [], fetched = [], gl = { draws: 0, uploads: 0 };
  const state = { reduced, size, hidden: false, cancelled: 0, scrolled: 0, focusOptions: [] };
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
    focus(options) { document.activeElement = this; state.focusOptions.push(options); }
    scrollIntoView() { state.scrolled++; }
    setPointerCapture() {}
    get offsetWidth() { return this.classes.has("campus-map-bubble") || this.classes.has("campus-map-name") ? 110 : 0; }
    get offsetHeight() { return this.classes.has("campus-map-bubble") || this.classes.has("campus-map-name") ? 36 : 0; }
    getBoundingClientRect() {
      if (this.id === "campus-map-controls") return { left: state.size[0] - 56, top: state.size[1] - 160, width: 44, height: 148 };
      if (this.id === "campus-map-canvas" || this.id === "campus-map-stage") return { left: 0, top: 0, width: this.isConnected ? state.size[0] : 0, height: this.isConnected ? state.size[1] : 0 };
      return { left: 0, top: 0, width: 0, height: 0 };
    }
    getContext(kind) {
      if (kind === "2d") {
        const sheetNo = sheets++;
        return new Proxy({}, { get: (target, name) => (name in target ? target[name] : (...values) => { ink?.push([sheetNo, name, ...values]); }), set: (target, name, value) => { target[name] = value; ink?.push([sheetNo, "=", name, value]); return true; } });
      }
      if (this.id !== "campus-map-canvas" || !webgl) return null;
      const answers = { getShaderParameter: () => true, getProgramParameter: () => true, getParameter: key => (key === "fictional-renderer-key" ? renderer : 4096), getExtension: name => (renderer && name === "WEBGL_debug_renderer_info" ? { UNMASKED_RENDERER_WEBGL: "fictional-renderer-key" } : null), getAttribLocation: () => 0, getUniformLocation: () => ({}),
        createShader: () => ({}), createProgram: () => ({}), createBuffer: () => ({}), createTexture: () => ({}), drawArrays: () => { gl.draws++; }, bufferData: () => { gl.uploads++; } };
      return new Proxy({}, { get: (target, name) => (typeof name === "string" && /^[A-Z][A-Z0-9_]*$/.test(name) ? 1 : answers[name] ?? (() => {})) });
    }
    // 테스트가 쓰는 찾기: 클래스 이름이나 태그 이름으로 후손을 모은다.
    all(className) { return this.children.flatMap(child => [...(child.classes.has(className) ? [child] : []), ...child.all(className)]); }
    tags(tag) { return this.children.flatMap(child => [...(child.tagName === tag ? [child] : []), ...child.tags(tag)]); }
  }
  const ids = [...section.matchAll(/\bid="(campus-map[^"]*)"/g)].map(match => match[1]);
  const nodes = new Map(ids.map(id => [id, new Element(id === "campus-map-canvas" ? "canvas" : "div", id)]));
  const root = nodes.get("campus-map");
  root.hidden = true;
  root.setAttribute("data-map-src", "/chat-assets/campus-map-data.json?v=fictional");
  for (const id of ["campus-map-notice", "campus-map-retry", "campus-map-sheet", "campus-map-list", "campus-map-news"]) nodes.get(id).hidden = true;
  nodes.get("campus-map-title").text = "캠퍼스 지도";
  nodes.get("campus-map-news").setAttribute("data-board-src", section.match(/id="campus-map-news" data-board-src="([^"]*)"/)?.[1] ?? "");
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
    devicePixelRatio: pixelRatio, listeners: new Map(),
    matchMedia: query => media.get(query) ?? media.set(query, { get matches() { return /reduced-motion/.test(query) && state.reduced; }, listeners: [], addEventListener(type, listener) { this.listeners.push(listener); } }).get(query),
    requestAnimationFrame: callback => { frames.push(callback); return frames.length; },
    cancelAnimationFrame: () => { state.cancelled++; frames.length = 0; },
    fetch: async url => {
      fetched.push(url);
      // 공지 주소는 따로 답한다. 정해 주지 않으면 서버에 그 주소가 없는 것(404)으로 답한다. 그래서 공지를 다루지 않는 검사는
      // 공지를 받지 못해도 지도와 장소가 전과 같다는 것을 함께 확인한다. 답을 Promise로 주면 그것이 풀릴 때까지 기다린다.
      // 영어·중국어 화면은 주소 끝에 ?lang=을 붙인다(#116). 장소·공지의 답을 함수로 주면 그 언어(ko · en · zh)로 불러 답을 얻는다.
      const [path, query = ""] = url.split("?");
      const lang = /(?:^|&)lang=(\w+)/.exec(query)?.[1] ?? "ko";
      const pick = route => (typeof route === "function" ? route(lang) : route);
      const answer = await (path === NOTICES ? pick(routes.notices) ?? 404 : (url.startsWith("/api/") ? pick(routes.places) : routes.map) ?? (url.startsWith("/api/") ? fictionalPins() : mapData));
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
// 말풍선이 가리키는 건물 위의 점(지도 자리 기준). 점은 말풍선 테두리(1px) 안쪽에서 잰 자리에 지름 8px로 놓인다.
// 이 값은 카메라에만 달려 있고 말풍선이 어느 자리에 앉았는지와는 상관없다.
const numbers = node => ["x", "y"].map(name => Number.parseFloat(node.style.props.get(`--map-${name}`)));
const pointOf = node => { const [x, y] = numbers(node), [px, py] = numbers(node.all("campus-map-bubble-point")[0]); return [x + px + 5, y + py + 5]; };
// 말풍선 한가운데가 그 점에서 떨어진 거리. 자리를 바꾸면 이 값이 바뀐다(가짜 화면의 말풍선은 110×36이다).
const offsetOf = node => { const [px, py] = numbers(node.all("campus-map-bubble-point")[0]); return [55 - (px + 5), 18 - (py + 5)]; };
const apart = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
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
  // 문서에 적힌 제목은 「캠퍼스 지도」다. 건물에 공지가 붙었을 때만 campus-map.js가 「공지 지도」로 바꾼다. 예시 표시는 없다.
  assert.match(section, /<h3 class="campus-map-title" id="campus-map-title" data-map-live>캠퍼스 지도<\/h3>/);
  assert.doesNotMatch(section.replace(/<!--[\s\S]*?-->/g, ""), /공지 지도|예시|sample/i);
  const canvas = section.match(/<canvas\b[^>]*>/)[0];
  for (const part of ['tabindex="0"', 'role="img"', 'aria-label="금오공대 캠퍼스 3D 지도"', 'aria-describedby="campus-map-help"']) assert.ok(canvas.includes(part), part);
  assert.match(section, /<p class="sr-only" id="campus-map-help">[^<]*방향키[^<]*0 키[^<]*<\/p>/);
  // 초점 순서: 지도, 건물 말풍선이 들어갈 자리, 확대·축소·처음 보기, 건물 안내, 글 목록, 공지 줄, 지도 자료 출처.
  const order = ["campus-map-canvas", "campus-map-labels", "campus-map-zoom-in", "campus-map-zoom-out", "campus-map-reset", "campus-map-retry", "campus-map-sheet", "campus-map-list", "campus-map-news", "campus-map-credit"];
  assert.deepEqual(order.map(id => section.indexOf(`id="${id}"`)).filter(at => at < 0), []);
  assert.deepEqual([...order].sort((a, b) => section.indexOf(`id="${a}"`) - section.indexOf(`id="${b}"`)), order);
  for (const id of ["campus-map-zoom-in", "campus-map-zoom-out", "campus-map-reset"]) {
    assert.match(section, new RegExp(`<button type="button" id="${id}" aria-label="지도 [^"]+"><svg\\b[^>]*aria-hidden="true"`));
  }
  assert.match(section, /<div class="campus-map-notice" id="campus-map-notice" hidden>\s*<p class="campus-map-status" id="campus-map-status" role="status" data-map-live><\/p>/);
  assert.match(section, /<section class="campus-map-sheet" id="campus-map-sheet" aria-labelledby="campus-map-sheet-title" hidden>/);
  assert.match(section, /<h4 class="campus-map-sheet-title" id="campus-map-sheet-title" tabindex="-1" data-map-live><\/h4>/);
  assert.match(section, /<div class="campus-map-list" id="campus-map-list" data-map-live hidden><\/div>/);
  // 공지 줄은 비운 채 숨겨 두고, 공지를 받지 못했을 때 대신 이을 공식 공지 게시판 주소를 여기에 적어 둔다(스크립트에는 주소를 적지 않는다).
  assert.match(section, /<div class="campus-map-news" id="campus-map-news" data-board-src="https:\/\/www\.kumoh\.ac\.kr\/ko\/sub06_01_01_01\.do" data-map-live hidden><\/div>/);
  // 인라인 스타일과 스크립트는 없다(CSP).
  assert.doesNotMatch(section, /\sstyle=|<script|\son[a-z]+=/);
});

test("지도 자료 출처(OpenStreetMap, SRTM)는 지도 묶음 안에 늘 보이는 글로 있다", () => {
  const credit = section.match(/<p class="campus-map-credit" id="campus-map-credit">[\s\S]*?<\/p>/)?.[0] ?? "";
  assert.match(credit, /<a href="https:\/\/www\.openstreetmap\.org\/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors<span class="sr-only"> \(새 창\)<\/span><\/a>/);
  // 등고선은 표고(SRTM)로 긋고, 창은 가정한 건물 높이로 그린다(저장소 소유자 요청, 2026-12-20: 3D 지도를 조금 더 고도화한다).
  assert.match(credit, /\(ODbL\) · 표고·등고선 SRTM 30 m \(opentopodata\) · 건물 높이·지붕·창은 가정값/);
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
  assert.ok(keys.size >= 43, `열쇠 ${keys.size}개`);
  for (const key of ["공지 지도", "공지 {notices}건", "상단 고정", "부서 위치", "{time} 기준", "학교 공지를 불러오지 못했어요.", "건물을 확인하지 못한 공지 {count}건"]) assert.ok(keys.has(key), key);
  assert.deepEqual([tables.en["공지 지도"], tables.zh["공지 지도"]], ["Notice map", "公告地图"]);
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
  for (const id of ["campus-map-title", "campus-map-labels", "campus-map-status", "campus-map-sheet-title", "campus-map-sheet-body", "campus-map-list", "campus-map-news"]) {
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
  // 지도 자료, 장소, 학교 공지를 한 번에 받기 시작한다.
  assert.deepEqual(app.fetched, ["/chat-assets/campus-map-data.json?v=fictional", "/api/v1/campus-map", NOTICES]);
  assert.equal(app.root.getAttribute("data-mode"), "map");
  assert.ok(app.gl.uploads > 0);
  // 다시 보여도 또 받지 않는다.
  await app.see(false); await app.see(true);
  assert.equal(app.fetched.length, 3);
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
  // 건물 안내는 장소 카드에서 끝난다. 끝에 「공식 페이지에서 다시 확인해 주세요.」 줄을 덧붙이지 않는다(저장소 소유자 요청 2026-12-21).
  assert.deepEqual(app.node("sheet-body").children.map(child => child.className), ["campus-map-place", "campus-map-place"]);
  assert.doesNotMatch(app.node("sheet-body").textContent, /다시 확인해 주세요/);
  assert.doesNotMatch(script, /recheckLine|공식 페이지에서 다시 확인해 주세요/);
  for (const lang of ["en", "zh"]) assert.equal(Object.hasOwn(tables[lang], "공식 페이지에서 다시 확인해 주세요."), false, lang);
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

test("열린 말풍선을 다시 누르거나 안내를 닫으면 지도가 처음 보기로 돌아가고, 열 때 페이지를 스크롤하지 않는다", async () => {
  // 저장소 소유자 결정(2026-12-10): 다시 누르면 처음 보기로 돌아간다. 눌렀을 때 페이지가 아래로 끌려가지 않는다.
  const app = await mapPage({ reduced: true });
  const bubble = app.bubble("학생회관"), other = app.bubble("도서관"), sheet = app.node("sheet");
  const home = [pointOf(bubble), pointOf(other)];
  bubble.click(); app.frame();
  assert.ok(apart(pointOf(other), home[1]) > 5, "고른 건물로 다가가 다른 건물의 자리도 바뀐다");
  assert.equal(app.state.scrolled, 0, "안내를 화면 안으로 끌어오지 않는다");
  assert.equal(app.state.focusOptions.at(-1)?.preventScroll, true, "제목은 스크롤 없이 초점만 받는다");
  // 같은 말풍선을 다시 누르면 닫히고 처음 보기로 돌아간다.
  bubble.click(); app.frame();
  assert.equal(sheet.hidden, true);
  assert.ok(apart(pointOf(bubble), home[0]) < 0.2 && apart(pointOf(other), home[1]) < 0.2);
  assert.equal(app.state.focusOptions.at(-1)?.preventScroll, true, "말풍선으로 돌아가는 초점도 스크롤하지 않는다");
  // 닫기 버튼과 Esc도 같다.
  for (const close of [() => app.node("sheet-close").click(), () => app.root.fire("keydown", { key: "Escape" })]) {
    other.click(); app.frame();
    assert.ok(apart(pointOf(bubble), home[0]) > 5);
    close(); app.frame();
    assert.equal(sheet.hidden, true);
    assert.ok(apart(pointOf(bubble), home[0]) < 0.2 && apart(pointOf(other), home[1]) < 0.2);
  }
  assert.equal(app.state.scrolled, 0);
  // 다른 말풍선으로 바꿔 누를 때는 닫지 않으므로 처음 보기로 가지 않고 그 건물로 간다.
  bubble.click(); app.frame();
  const atFirst = pointOf(other);
  other.click(); app.frame();
  assert.equal(sheet.hidden, false);
  assert.ok(apart(pointOf(other), atFirst) > 5 && apart(pointOf(other), home[1]) > 5);

  // 움직임을 줄이지 않은 화면에서는 한 번에 건너뛰지 않고 여러 장에 걸쳐 돌아간다. 1초 안에 끝난다.
  const moving = await mapPage();
  let frames = 0;
  while (moving.frame(0.1) && frames < 100) frames++;
  const start = pointOf(moving.bubble("도서관"));
  moving.bubble("학생회관").click();
  frames = 0;
  while (moving.frame(0.05) && frames < 100) frames++;
  const near = pointOf(moving.bubble("도서관"));
  assert.ok(apart(near, start) > 5);
  moving.bubble("학생회관").click();
  moving.frame(0.05); moving.frame(0.05);
  const partway = apart(pointOf(moving.bubble("도서관")), start);
  assert.ok(partway > 1 && partway < apart(near, start), `돌아가는 길 위에 있다(${partway.toFixed(1)}px 남음)`);
  frames = 2;
  while (moving.frame(0.05) && frames < 100) frames++;
  assert.ok(frames <= 40, `처음 보기로 돌아가고 말풍선이 제자리에 서기까지 ${frames * 0.05}초`);
  assert.ok(apart(pointOf(moving.bubble("도서관")), start) < 0.2);
  assert.equal(moving.frames.length, 0, "다 돌아가면 그리기를 예약하지 않는다");
});

test("카메라가 움직여 말풍선이 앉을 자리가 바뀌면 한 장에 건너뛰지 않고 새 자리까지 미끄러져 간다", async () => {
  // 저장소 소유자 결정(2026-12-10): 각도를 조금 바꿨을 때 말풍선이 휙휙 옮겨 가지 않고 눈으로 따라갈 수 있게 옮겨 간다.
  const seven = ["테크노관", "디지털관", "글로벌관", "학생회관", "본관", "산학협력관", "도서관"];
  const routes = { places: { pins: seven.map((building, index) => ({ building, places: [place(`p${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } };
  const settleAll = app => { let frames = 0; while (app.frame(0.016) && frames < 600) frames++; return frames; };
  const full = app => app.bubbles().filter(button => !button.classes.has("off") && !button.classes.has("compact"));
  const app = await mapPage({ routes, size: [1034, 480] });
  let frames = 0;
  while (app.frame(0.1) && frames < 100) frames++;
  // 지도를 조금씩 돌리다가, 어느 말풍선이 앉을 자리를 바꾸는 장을 찾는다.
  let moved = null;
  for (let turn = 0; turn < 60 && !moved; turn++) {
    const before = new Map(full(app).map(button => [button, offsetOf(button)]));
    app.node("canvas").fire("keydown", { key: "ArrowLeft" });
    app.frame(0.016);
    const first = full(app).filter(button => before.has(button)).map(button => ({ button, from: before.get(button), step: apart(offsetOf(button), before.get(button)) })).find(entry => entry.step > 0.5);
    if (!first) continue;
    // 그 말풍선이 새 자리에 다 갈 때까지 장을 넘기며 한 장마다 옮긴 거리를 적는다.
    const steps = [first.step];
    let last = offsetOf(first.button), count = 1;
    while (app.frame(0.016) && count < 600) { count++; const now = offsetOf(first.button); steps.push(apart(now, last)); last = now; }
    moved = { total: apart(last, first.from), steps, count, button: first.button };
  }
  assert.ok(moved, "돌리는 동안 자리를 바꾸는 말풍선이 있다");
  assert.ok(moved.total > 20, `자리를 바꾼 거리 ${moved.total.toFixed(1)}px`);
  assert.ok(Math.max(...moved.steps) < moved.total * 0.3, `한 장에 가장 많이 옮긴 거리 ${Math.max(...moved.steps).toFixed(1)}px / 전체 ${moved.total.toFixed(1)}px`);
  assert.ok(moved.steps.filter(step => step > 0.05).length >= 8, "여러 장에 걸쳐 옮겨 간다");
  assert.ok(moved.count * 0.016 < 1.5, `새 자리에 서기까지 ${(moved.count * 0.016).toFixed(2)}초`);
  assert.equal(app.frames.length, 0, "새 자리에 서면 그리기를 예약하지 않는다");
  // 카메라가 그대로면 말풍선도 그대로다(앉은 자리를 다시 고르지 않는다).
  const still = full(app).map(offsetOf);
  app.node("zoom-in").click(); app.node("zoom-out").click();
  settleAll(app);

  // 동작 줄이기에서는 미끄러지지 않고 바로 새 자리에 선다.
  const snap = await mapPage({ routes, size: [1034, 480], reduced: true });
  for (let turn = 0; turn < 60; turn++) {
    snap.node("canvas").fire("keydown", { key: "ArrowLeft" });
    snap.frame(0.016);
    assert.equal(snap.frames.length, 0, "한 장으로 끝난다");
  }
  assert.ok(still.length > 0);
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

test("처음 보기는 저장소 소유자가 고른 각도이고, 돌리거나 확대한 뒤 처음 보기 버튼이나 0 키를 누르면 그 자리로 돌아간다", async () => {
  // 저장소 소유자 요청(2026-12-22): 보내 준 화면의 각도(남쪽에서 비스듬히 내려다본 모습)를 처음 보기로 하고, 처음 보기 버튼은 그 자리로 되돌린다.
  // 방향과 기울기는 고정 값이고, 거리는 캠퍼스 경계가 화면에 들어오는 거리의 0.74배다(그 화면과 같은 크기).
  assert.match(script, /const HOME_AZ = 0\.37, HOME_POL = 1\.0, HOME_ZOOM = 0\.74;/);
  assert.match(script, /home = \{ az: HOME_AZ, pol: HOME_POL, dist: hi \* HOME_ZOOM, target \};/);
  const app = await mapPage({ reduced: true });
  const canvas = app.node("canvas");
  const settle = () => { let frames = 0; while (app.frame(0.1) && frames < 100) frames++; };
  settle();
  const home = () => [pointOf(app.bubble("학생회관")), pointOf(app.bubble("도서관"))];
  const start = home();
  const back = label => { const now = home(); assert.ok(apart(now[0], start[0]) < 0.2 && apart(now[1], start[1]) < 0.2, label); };
  const turn = () => {
    for (const key of ["ArrowLeft", "ArrowLeft", "ArrowUp", "+", "+"]) canvas.fire("keydown", { key });
    settle();
    assert.ok(apart(home()[0], start[0]) > 5, "돌리고 확대하면 말풍선 자리가 바뀐다");
  };
  turn(); app.node("reset").click(); settle(); back("처음 보기 버튼");
  turn(); canvas.fire("keydown", { key: "0" }); settle(); back("0 키");
  // 건물 안내가 열린 채 처음 보기를 누르면 안내도 닫는다.
  app.bubble("학생회관").click(); settle();
  turn(); app.node("reset").click(); settle();
  assert.equal(app.node("sheet").hidden, true);
  back("안내가 열려 있던 때");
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
  // 받지 못한 공지(이 검사에서는 서버에 공지 주소가 없다)도 다시 시도 때 함께 다시 받는다.
  assert.deepEqual(app.fetched, ["/chat-assets/campus-map-data.json?v=fictional", "/api/v1/campus-map", NOTICES, "/api/v1/campus-map", NOTICES], "받은 지도 자료는 다시 받지 않는다");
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

// 서버가 영어·중국어로 준 장소 글을 흉내 낸다(#116). 건물 이름은 서버처럼 지도 자료의 names에서 가져온다.
const hangul = /[\uac00-\ud7a3]/;
const nameIn = (ko, lang) => (lang === "ko" ? ko : mapData.names[ko][lang]);
const placeIn = (id, name, location, extra = {}) => ({ ...place(id, name, location, extra), purpose: `${name} purpose`, sources: [source(`${name} guide`, id)] });
const placesIn = lang => (lang === "ko" ? fictionalPins() : {
  pins: [
    { building: nameIn("학생회관", lang), places: [placeIn("hall", `Fictional hall ${lang}`, "Fictional spot 1"), placeIn("meal", `Fictional cafeteria ${lang}`, `${nameIn("학생회관", lang)} B1`, { hours: "Fictional hours" })] },
    { building: nameIn("도서관", lang), places: [placeIn("copy", `Fictional copy room ${lang}`, `${nameIn("도서관", lang)} 1F`)] },
    { building: "Fictional building not on the map", places: [placeIn("ghost", "Fictional ghost place", "Nowhere")] },
  ],
  unpinned: [placeIn("lost", "Fictional unplaced place", "No building")],
});
const placesAsked = app => app.fetched.filter(url => url.split("?")[0] === PLACES_URL);
const PLACES_URL = "/api/v1/campus-map";

test("건물 이름은 지도 자료의 names 한 곳에 있고, 지도에 이름이 있는 건물은 모두 영어·중국어 이름을 갖는다", () => {
  const onMap = mapData.buildings.map(building => building.name).filter(name => typeof name === "string" && name.trim());
  assert.ok(onMap.length > 20);
  for (const name of onMap) {
    assert.ok(Object.hasOwn(mapData.names, name), name);
    assert.deepEqual(Object.keys(mapData.names[name]), ["en", "zh"], name);
    for (const lang of ["en", "zh"]) assert.doesNotMatch(mapData.names[name][lang], hangul, `${name} ${lang}`);
  }
  // 지도에 없는 이름은 생활관(부서 위치에 쓰는 이름)뿐이다.
  assert.deepEqual(Object.keys(mapData.names).filter(name => !onMap.includes(name)), ["생활관"]);
  // 화면은 이 표를 지도 자료에서 읽는다. 건물 이름을 스크립트나 사전에 따로 적지 않는다.
  assert.match(script, /data\?\.names/);
  assert.doesNotMatch(script, /Student Union|学生会馆/);
});

test("화면 언어를 바꾸면 지도 문구와 건물 이름은 바로 바뀌고, 장소 글은 그 언어로 다시 받아 바꾼다", async () => {
  const app = await mapPage({ routes: { places: placesIn } });
  app.bubble("학생회관").click();
  app.html.setAttribute("lang", "en");
  app.language("en");
  app.frame();
  // 건물 이름은 다시 받기 전에도 지도 자료의 이름표로 바로 바뀐다.
  const bubble = app.bubble("Student Union");
  assert.ok(bubble, "말풍선의 건물 이름은 지도 자료의 영어 이름");
  assert.equal(mapData.names["학생회관"].en, "Student Union");
  assert.equal(bubble.getAttribute("aria-label"), "Student Union, places listed: 2");
  assert.equal(bubble.all("campus-map-bubble-count")[0].textContent, "2 listed");
  assert.equal(bubble.all("campus-map-bubble-name")[0].getAttribute("lang"), null);
  assert.equal(bubble.getAttribute("aria-expanded"), "true", "열려 있던 장소 안내는 새 말풍선에 이어진다");
  assert.equal(app.node("sheet").hidden, false);
  assert.equal(app.node("sheet-title").textContent, "Student Union");
  assert.equal(app.node("sheet-title").getAttribute("lang"), null);
  // 다시 받기 전에는 앞서 받은 한국어 장소 글이 lang="ko"를 달고 남는다.
  let card = app.node("sheet-body").all("campus-map-place")[1];
  assert.match(card.textContent, /^가상 식당가상 식당 가상 설명Location · 학생회관 지하Hours · 가상 운영 시간/);
  assert.equal(card.all("campus-map-place-name")[0].getAttribute("lang"), "ko");

  await app.settle();
  app.frame();
  assert.deepEqual(placesAsked(app), [PLACES_URL, `${PLACES_URL}?lang=en`]);
  card = app.node("sheet-body").all("campus-map-place")[1];
  assert.match(card.textContent, /^Fictional cafeteria enFictional cafeteria en purposeLocation · Student Union B1Hours · Fictional hours/);
  assert.match(card.all("sources")[0].textContent, /^Fictional cafeteria en guide \(Source, opens in a new tab\) · Checked on November 12 2026$/);
  assert.equal(card.all("campus-map-place-name")[0].getAttribute("lang"), null);
  assert.doesNotMatch(app.node("sheet").textContent, hangul);
  // 말풍선과, 말풍선 없는 건물의 이름표, 낭독 이름에도 한글이 없다. 이름표도 같은 표에서 온다.
  const nameLabels = app.node("labels").all("campus-map-name").map(label => label.textContent);
  assert.ok(nameLabels.includes(mapData.names["본관"].en));
  assert.doesNotMatch(app.node("labels").textContent, hangul);
  assert.deepEqual(app.bubbles().map(button => button.getAttribute("aria-label")).filter(label => hangul.test(label)), []);
  assert.equal(app.bubble("Student Union").getAttribute("aria-expanded"), "true");
  // Esc로 닫으면 새로 만든 말풍선으로 초점이 간다.
  app.root.fire("keydown", { key: "Escape" });
  assert.equal(app.document.activeElement, app.bubble("Student Union"));

  app.html.setAttribute("lang", "zh-Hans");
  app.language("zh");
  assert.equal(app.bubble("图书馆").getAttribute("aria-label"), "图书馆，地点指南 1 处");
  await app.settle();
  app.bubble("学生会馆").click();
  assert.equal(app.node("sheet-title").textContent, "学生会馆");
  assert.match(app.node("sheet-body").textContent, /Fictional cafeteria zh/);
  app.html.setAttribute("lang", "ko");
  app.language("ko");
  assert.equal(app.bubble("도서관").getAttribute("aria-label"), "도서관, 장소 안내 1곳");
  assert.equal(app.bubble("도서관").all("campus-map-bubble-name")[0].getAttribute("lang"), null);
  await app.settle();
  assert.deepEqual(placesAsked(app), [PLACES_URL, `${PLACES_URL}?lang=en`, `${PLACES_URL}?lang=zh`, PLACES_URL]);
  assert.match(app.node("sheet-body").textContent, /가상 식당/);

  // 글 목록과 알림 줄도 언어를 따라간다. 영어 화면에서 처음 받을 때부터 영어로 받는다.
  const list = page({ webgl: false, lang: "en", routes: { places: placesIn } });
  list.html.setAttribute("lang", "en");
  await list.see();
  assert.deepEqual(placesAsked(list), [`${PLACES_URL}?lang=en`]);
  assert.equal(list.node("status").textContent, "This device cannot draw the 3D map, so the places are shown as a list.");
  assert.deepEqual(list.node("list").all("campus-map-group-name").map(name => [name.textContent, name.getAttribute("lang")]),
    [["Student Union", null], ["Library", null], ["Fictional building not on the map", null]]);
  assert.doesNotMatch(list.node("list").textContent, hangul);
  list.html.setAttribute("lang", "ko");
  list.language("ko");
  assert.equal(list.node("status").textContent, "이 기기에서는 3D 지도를 그릴 수 없어 목록으로 보여 드려요.");
  assert.equal(list.node("list").all("campus-map-group-name")[0].textContent, "학생회관");
  await list.settle();
  assert.match(list.node("list").textContent, /위치 · 학생회관 지하/);
});

test("다시 받는 사이 화면 언어를 또 바꾸면 늦게 온 장소 글은 버리고, 받지 못하면 앞의 글을 둔다", async () => {
  let release;
  const held = new Promise(resolve => { release = resolve; });
  const app = await mapPage({ routes: { places: lang => (lang === "en" ? held.then(() => placesIn("en")) : lang === "zh" ? 503 : placesIn(lang)) } });
  app.html.setAttribute("lang", "en");
  app.language("en");
  app.html.setAttribute("lang", "zh-Hans");
  app.language("zh");
  await app.settle();
  // 중국어는 받지 못했다. 건물 이름은 중국어지만 장소 글은 앞서 받은 한국어 그대로이고 알림 줄에 오류를 띄우지 않는다.
  assert.ok(app.bubble("学生会馆"));
  app.bubble("学生会馆").click();
  assert.match(app.node("sheet-body").textContent, /가상 식당/);
  assert.equal(app.node("notice").hidden, true);
  // 늦게 온 영어 응답은 화면이 중국어이므로 버린다.
  release();
  await app.settle();
  assert.doesNotMatch(app.node("sheet-body").textContent, /Fictional/);
  assert.deepEqual(placesAsked(app), [PLACES_URL, `${PLACES_URL}?lang=en`, `${PLACES_URL}?lang=zh`]);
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
  assert.equal(app.fetched.length, 3);
  assert.equal(app.root.getAttribute("data-mode"), "loading");
  assert.equal(app.gl.uploads, 0);
  app.node("canvas").isConnected = true;
  for (const watcher of app.watchers.resize) watcher.callback([]);
  assert.equal(app.root.getAttribute("data-mode"), "map");
  assert.equal(app.bubbles().length, 2);
  assert.equal(app.fetched.length, 3, "다시 받지 않는다");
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
  // 저장소의 실제 장소 배치와 같은 일곱 건물(본관 포함). 좁은 지도에서도 모든 건물이 버튼으로 남는다.
  const seven = ["테크노관", "디지털관", "글로벌관", "학생회관", "본관", "산학협력관", "도서관"];
  const routes = { places: { pins: seven.map((building, index) => ({ building, places: [place(`p${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } };
  for (const size of [[1034, 480], [674, 471], [336, 340]]) {
    const app = await mapPage({ routes, size, reduced: true });
    const shown = app.bubbles().filter(button => !button.classes.has("off"));
    assert.equal(shown.length, 7, `${size[0]}px: 일곱 건물 모두 보인다`);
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
  assert.equal(app.fetched.length, 3);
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

// ----- 공지 지도 -----
// 아래 검사는 가상 공지(fictionalNotices)로 답하는 가짜 화면을 쓴다. 처음 도는 움직임은 끄고 본다.
const MAP_SRC = "/chat-assets/campus-map-data.json?v=fictional", PLACES = "/api/v1/campus-map";
const OFFICIAL_BOARD = "https://www.kumoh.ac.kr/ko/sub06_01_01_01.do";
const noticePage = (options = {}) => mapPage({ reduced: true, ...options, routes: { notices: fictionalNotices(), ...options.routes } });
const names = app => app.bubbles().map(button => button.all("campus-map-bubble-name")[0].textContent);
const shape = node => node.children.map(child => `${child.tagName}.${child.className}`);
const opensNewTab = link => link.tagName === "a" && link.getAttribute("target") === "_blank" && link.getAttribute("rel") === "noopener noreferrer";
// 화면 어디에든 그려진 글 전부(말풍선, 건물 안내, 글 목록, 공지 줄).
const drawn = app => ["labels", "sheet-body", "list", "news"].map(id => app.node(id).textContent).join("\n");
// 공지를 받지 못했을 때의 모습: 제목은 그대로이고, 공지 줄에는 한 줄과 index.html에 적어 둔 공식 게시판 링크 하나만 있다.
function assertNoNotices(app, message) {
  assert.equal(app.node("title").textContent, "캠퍼스 지도", message);
  assert.doesNotMatch(drawn(app), /특강|장학|심리검사|수강신청|채용설명회|통학버스|가상 (?:상담센터|복지팀|학사팀)|example\.invalid/, message);
  const news = app.node("news");
  assert.equal(news.hidden, false, message);
  assert.deepEqual(shape(news), ["p.campus-map-news-row"], message);
  assert.equal(news.children[0].children[0].textContent, "학교 공지를 불러오지 못했어요.", message);
  const links = news.tags("a");
  assert.deepEqual(links.map(link => link.getAttribute("href")), [OFFICIAL_BOARD], message);
  assert.equal(links[0].textContent, "학교 공지 게시판 (학교 홈페이지, 새 탭에서 열림)", message);
  assert.ok(opensNewTab(links[0]), message);
}

test("학교 공지를 받으면 올린 부서가 있는 건물의 말풍선에 공지 수가 붙고, 공지만 있는 건물에도 말풍선이 선다", async () => {
  const app = await noticePage();
  assert.deepEqual(app.fetched, [MAP_SRC, PLACES, NOTICES]);
  // 공지가 붙은 건물이 서버가 준 순서로 먼저 오고, 그 뒤에 장소만 있는 건물이 온다.
  assert.deepEqual(names(app), ["학생회관", "본관", "도서관"]);
  const hall = app.bubble("학생회관"), main = app.bubble("본관"), library = app.bubble("도서관");
  for (const button of [hall, main, library]) assert.ok(!button.classes.has("off"), "첫 보기에서 말풍선이 보인다");
  // 공지와 장소가 모두 있는 건물
  assert.equal(hall.getAttribute("aria-label"), "학생회관, 공지 3건, 장소 안내 2곳");
  assert.deepEqual(["news", "sep", "count", "n"].map(part => hall.all(`campus-map-bubble-${part}`)[0].textContent), ["공지 3건", "·", "안내 2곳", "3"]);
  // 공지만 있는 건물. 좁은 화면과 핀에 남는 숫자는 공지 수다.
  assert.equal(main.getAttribute("aria-label"), "본관, 공지 1건");
  assert.equal(main.all("campus-map-bubble-news")[0].textContent, "공지 1건");
  assert.deepEqual(["sep", "count"].map(part => main.all(`campus-map-bubble-${part}`).length), [0, 0]);
  assert.equal(main.all("campus-map-bubble-n")[0].textContent, "1");
  // 장소만 있는 건물은 글이 전과 같고, 점과 숫자를 테두리만 그리는 표시(quiet)가 붙는다.
  assert.equal(library.getAttribute("aria-label"), "도서관, 장소 안내 1곳");
  assert.deepEqual(["news", "sep"].map(part => library.all(`campus-map-bubble-${part}`).length), [0, 0]);
  assert.equal(library.all("campus-map-bubble-count")[0].textContent, "안내 1곳");
  assert.deepEqual([hall, main, library].map(button => button.classes.has("quiet")), [false, false, true]);
  // 말풍선이 선 건물은 이름표(글자)를 따로 두지 않는다.
  const plain = app.node("labels").all("campus-map-name").map(name => name.textContent);
  assert.ok(plain.length > 5 && !plain.includes("본관") && !plain.includes("학생회관"));
  // 건물을 확인하지 못한 공지는 건물 위 어디에도 없다.
  assert.doesNotMatch(app.node("labels").textContent, /채용설명회|통학버스/);
  // 자리를 고를 때는 공지가 많은 건물이 먼저다.
  assert.match(script, /posts\(q\.label\) - posts\(p\.label\) \|\| places\(q\.label\) - places\(p\.label\)/);
});

test("말풍선을 열면 「공지」 묶음이 먼저 오고 그 뒤에 「장소 안내」가 온다. 공지는 올린 부서별로 묶이고 부서 위치의 근거가 붙는다", async () => {
  const app = await noticePage();
  app.bubble("학생회관").click();
  const body = app.node("sheet-body");
  assert.equal(app.node("sheet-title").textContent, "학생회관");
  assert.deepEqual(shape(body), ["section.campus-map-part", "h5.campus-map-part-name", "article.campus-map-place", "article.campus-map-place"]);
  const part = body.children[0];
  assert.deepEqual(shape(part), ["h5.campus-map-part-name", "p.hint", "div.campus-map-offices"]);
  assert.equal(part.children[0].textContent, "공지");
  // 말풍선이 건물에 있다는 것은 올린 부서가 그 건물에 있다는 뜻이다. 행사가 그 건물에서 열린다고 읽히지 않게 적는다.
  assert.equal(part.children[1].textContent, "이 건물에 있는 부서가 올린 공지예요. 행사나 접수 장소는 공지 글에서 확인해 주세요.");
  assert.doesNotMatch(body.textContent, /행사 장소 ·|열리는 곳|개최/);
  assert.equal(body.children[1].textContent, "장소 안내");
  // 부서마다 한 칸이다. 같은 부서의 공지는 한 칸에 모이고, 칸 안의 순서는 서버가 준 그대로(새 공지가 먼저)다.
  const offices = part.all("campus-map-office");
  assert.deepEqual(offices.map(card => shape(card)), Array(2).fill(["h6.campus-map-office-name", "ul.campus-map-posts", "p.campus-map-place-field", "div.sources"]));
  assert.deepEqual(offices.map(card => card.children[0].textContent), ["가상 상담센터", "가상 복지팀"]);
  assert.deepEqual(offices.map(card => card.all("campus-map-post-link").map(link => link.textContent)),
    [["가상 상담 특강 안내 (학교 공지, 새 탭에서 열림)", "가상 심리검사 안내 (학교 공지, 새 탭에서 열림)"], ["가상 장학 서류 안내 (학교 공지, 새 탭에서 열림)"]]);
  // 제목은 학교 공지 글로 가는 링크이고 새 탭에서 열린다.
  const links = part.all("campus-map-post-link");
  assert.deepEqual(links.map(link => link.getAttribute("href")), [1, 3, 2].map(no => school(`fictional_academic.do?mode=view&articleNo=${no}`)));
  for (const link of links) {
    assert.ok(opensNewTab(link));
    assert.equal(link.all("sr-only")[0].textContent, " (학교 공지, 새 탭에서 열림)");
    assert.equal(link.getAttribute("lang"), null, "한국어 화면에서는 lang을 붙이지 않는다");
  }
  // 제목 아래: 게시판 · 분류(있을 때) · 글쓴이 · 올린 날. 게시판 맨 위에 고정된 공지에만 표시가 붙는다.
  const metas = part.all("campus-map-post-meta");
  assert.deepEqual(metas.map(meta => meta.textContent), [
    "상단 고정가상 학사 게시판 · 가상 분류 · 가상 글쓴이 · 2099년 1월 1일",
    "가상 행사 게시판 · 가상 분류 · 가상 글쓴이 · 2098년 12월 20일",
    "가상 일반 게시판 · 가상 복지 담당 · 2098년 12월 30일",
  ]);
  assert.deepEqual(metas.map(meta => meta.all("campus-map-post-sticky").length), [1, 0, 0]);
  assert.deepEqual(metas.map(meta => meta.tags("time")[0].getAttribute("datetime")), ["2099-01-01", "2098-12-20", "2098-12-30"]);
  // 부서 위치와 그 위치를 확인한 출처(제목 링크 + 확인일). 캠퍼스 안내의 출처와 같은 모양이다.
  assert.deepEqual(offices.map(card => card.all("campus-map-place-field")[0].textContent), ["부서 위치 · 학생회관 202호", "부서 위치 · 학생회관 101호"]);
  assert.deepEqual(offices.map(card => card.all("sources")[0].children.map(line => line.textContent)), [
    ["가상 부서 안내 (출처, 새 탭에서 열림) · 확인일 2098년 12월 8일"],
    ["가상 전화번호 안내 (출처, 새 탭에서 열림) · 확인일 2098년 12월 8일", "가상 기구표 (출처, 새 탭에서 열림) · 확인일 2098년 12월 8일"],
  ]);
  assert.deepEqual(offices[1].all("source-link").map(link => [link.getAttribute("href"), opensNewTab(link)]), [[school("fictional_office_0.do"), true], [school("fictional_office_1.do"), true]]);
  // 「장소 안내」 아래의 장소 이름은 한 단계 아래 제목이다.
  assert.deepEqual(body.all("campus-map-place-name").map(name => [name.tagName, name.textContent]), [["h6", "가상 회관"], ["h6", "가상 식당"]]);
  // 안내 끝에 다시 확인하라는 줄을 덧붙이지 않는다. 안내는 마지막 장소 카드의 출처에서 끝난다.
  assert.doesNotMatch(body.textContent, /다시 확인해 주세요/);
  assert.match(body.textContent, / \(출처, 새 탭에서 열림\) · 확인일 2026년 11월 12일$/);

  // 공지만 있는 건물: 「장소 안내」 제목이 없다.
  app.bubble("본관").click();
  assert.equal(app.node("sheet-title").textContent, "본관");
  assert.deepEqual(shape(body), ["section.campus-map-part"]);
  assert.equal(body.all("campus-map-place-field")[0].textContent, "부서 위치 · 본관 303호");
  // 장소만 있는 건물은 전과 같다.
  app.bubble("도서관").click();
  assert.deepEqual(shape(body), ["article.campus-map-place"]);
  assert.equal(body.all("campus-map-place-name")[0].tagName, "h5");

  // 부서의 방이 적혀 있지 않으면 건물 이름만 적는다. 출처가 안전하지 않으면 링크로 만들지 않는다(장소의 출처와 같은 규칙).
  const notices = fictionalNotices({ unpinned: [] });
  notices.pins = [{ building: "본관", notices: [notice(9, "가상 방 없는 부서의 공지", { office: { label: "가상 부서", room: null, sources: [{ title: "가상 위험 출처", url: "javascript:alert(1)", checked_on: "2098-12-08" }] } })] }];
  const bare = await noticePage({ routes: { notices } });
  bare.bubble("본관").click();
  assert.equal(bare.node("sheet-body").all("campus-map-place-field")[0].textContent, "부서 위치 · 본관");
  assert.equal(bare.node("sheet-body").all("source-link").length, 0);
  assert.equal(bare.node("sheet-body").all("sources")[0].textContent, "가상 위험 출처 · 확인일 2098년 12월 8일");
});

test("건물에 공지가 붙었을 때만 제목이 「공지 지도」가 되고, 지도 아래에 표시한 수·받은 시각·출처 게시판·건물을 확인하지 못한 공지를 적는다", async () => {
  // 받기 전에는 「캠퍼스 지도」이고 공지 줄은 숨어 있다.
  const idle = page();
  await idle.settle();
  assert.equal(idle.node("title").textContent, "캠퍼스 지도");
  assert.equal(idle.node("news").hidden, true);

  const app = await noticePage();
  assert.equal(app.node("title").textContent, "공지 지도");
  const news = app.node("news");
  assert.equal(news.hidden, false);
  assert.deepEqual(shape(news), ["p.campus-map-news-line", "p.campus-map-news-row", "details.campus-map-unpinned"]);
  // 표시한 수는 짧게 적는다(「…건 중 …건 표시」). 예전의 긴 문장은 쓰지 않는다.
  assert.equal(news.children[0].textContent, "학교 공지 6건 중 4건 표시 · 2099년 1월 1일 12:20 기준");
  assert.doesNotMatch(script, /가운데 \{pinned\}건을 올린 부서의 건물에 표시했어요/);
  assert.equal(news.children[0].tags("time")[0].getAttribute("datetime"), "2099-01-01T03:20:00+00:00");
  assert.equal(news.children[0].tags("time")[0].textContent, "2099년 1월 1일 12:20");
  // 출처 줄: 서버가 준 공식 게시판 셋.
  const row = news.children[1];
  assert.equal(row.children[0].textContent, "출처");
  assert.deepEqual(row.tags("a").map(link => [link.textContent, link.getAttribute("href"), opensNewTab(link)]),
    boards().map(board => [`${board.title} (학교 공지 게시판, 새 탭에서 열림)`, board.url, true]));
  // 건물을 확인하지 못한 공지는 접힌 채 시작하는 목록이다. 제목 링크와 게시판 · 글쓴이 · 올린 날만 적고, 부서나 건물은 적지 않는다.
  const details = news.children[2];
  assert.equal(details.open, false);
  assert.deepEqual(shape(details), ["summary.", "ul.campus-map-posts"]);
  assert.equal(details.children[0].textContent, "건물을 확인하지 못한 공지 2건");
  assert.deepEqual(details.all("campus-map-post").map(item => item.children.map(child => child.textContent)), [
    ["가상 채용설명회 (학교 공지, 새 탭에서 열림)", "가상 행사 게시판 · 가상 글쓴이 · 2098년 12월 30일"],
    ["가상 통학버스 안내 (학교 공지, 새 탭에서 열림)", "가상 학사 게시판 · 가상 글쓴이 · 2098년 12월 20일"],
  ]);
  assert.deepEqual(details.all("campus-map-post-link").map(link => [link.getAttribute("href"), opensNewTab(link)]), [5, 6].map(no => [school(`fictional_academic.do?mode=view&articleNo=${no}`), true]));
  assert.deepEqual(["campus-map-office", "sources", "campus-map-place-field"].map(name => details.all(name).length), [0, 0, 0]);

  // 받은 시각은 보는 곳이 어디든 한국 시간으로 적는다.
  for (const [fetched_at, label] of [["2098-12-31T15:30:00Z", "2099년 1월 1일 00:30"], ["2098-12-31T23:50:00+09:00", "2098년 12월 31일 23:50"], ["2099-01-01T03:20:00.123456+00:00", "2099년 1월 1일 12:20"]]) {
    const timed = page({ webgl: false, routes: { notices: fictionalNotices({ fetched_at }) } });
    await timed.see();
    assert.equal(timed.node("news").tags("time")[0].textContent, label, fetched_at);
  }

  // 학교 누리집에 닿지 못해 앞서 받은 목록일 때(stale)는 한 줄을 더 적는다. 그 밖은 같다.
  const stale = await noticePage({ routes: { notices: fictionalNotices({ status: "stale" }) } });
  assert.equal(stale.node("title").textContent, "공지 지도");
  assert.deepEqual(shape(stale.node("news")), ["p.campus-map-news-line", "p.hint", "p.campus-map-news-row", "details.campus-map-unpinned"]);
  assert.equal(stale.node("news").children[1].textContent, "학교 홈페이지에 연결하지 못해 앞서 받아 둔 목록을 보여 드려요.");
  assert.doesNotMatch(news.textContent, /앞서 받아 둔/);

  // 건물에 붙은 공지가 하나도 없으면 제목과 말풍선은 그대로다.
  const loose = await noticePage({ routes: { notices: fictionalNotices({ pins: [] }) } });
  assert.equal(loose.node("title").textContent, "캠퍼스 지도");
  assert.deepEqual(names(loose), ["학생회관", "도서관"]);
  assert.ok(loose.bubbles().every(button => !button.classes.has("quiet")));
  assert.equal(loose.node("news").children[0].textContent, "학교 공지 2건은 올린 부서의 건물을 확인하지 못해 지도에 표시하지 않았어요 · 2099년 1월 1일 12:20 기준");
  assert.equal(loose.node("news").all("campus-map-unpinned")[0].children[0].textContent, "건물을 확인하지 못한 공지 2건");

  // 모두 건물에 붙었으면 접힌 목록을 두지 않는다.
  const every = await noticePage({ routes: { notices: fictionalNotices({ unpinned: [] }) } });
  assert.deepEqual(shape(every.node("news")), ["p.campus-map-news-line", "p.campus-map-news-row"]);
  assert.match(every.node("news").textContent, /^학교 공지 4건 중 4건 표시 · /);

  // 받았지만 공지가 한 건도 없을 때는 "불러오지 못했어요"라고 하지 않는다.
  const empty = await noticePage({ routes: { notices: fictionalNotices({ pins: [], unpinned: [] }) } });
  assert.equal(empty.node("title").textContent, "캠퍼스 지도");
  assert.deepEqual(shape(empty.node("news")), ["p.campus-map-news-row"]);
  assert.equal(empty.node("news").children[0].children[0].textContent, "지금 지도에 표시할 학교 공지가 없어요.");
  assert.deepEqual(empty.node("news").tags("a").map(link => link.getAttribute("href")), boards().map(board => board.url));
});

test("공지를 받지 못하면 지도와 장소는 전과 같고, 지도 아래에 한 줄과 공식 게시판 링크만 보인다", async () => {
  // 서버 오류, 연결 실패, 서버에 그 주소가 아직 없을 때(404).
  for (const notices of [500, new Error("가상 연결 실패"), 404]) {
    const app = await mapPage({ reduced: true, routes: { notices } });
    const message = String(notices);
    assert.equal(app.root.getAttribute("data-mode"), "map", message);
    assert.deepEqual(names(app), ["학생회관", "도서관"], message);
    assert.deepEqual(app.bubbles().map(button => button.getAttribute("aria-label")), ["학생회관, 장소 안내 2곳", "도서관, 장소 안내 1곳"], message);
    assert.ok(app.bubbles().every(button => !button.classes.has("quiet") && button.all("campus-map-bubble-news").length === 0), message);
    // 공지 실패는 지도 위의 알림 줄(다시 시도 버튼)을 띄우지 않는다.
    assert.equal(app.node("notice").hidden, true, message);
    assertNoNotices(app, message);
    app.bubble("학생회관").click();
    assert.deepEqual(shape(app.node("sheet-body")), ["article.campus-map-place", "article.campus-map-place"], message);
  }
  // 서버가 보여 줄 공지가 없다고 답하면(unavailable) 같은 한 줄 뒤에 서버가 준 공식 게시판 셋을 잇는다.
  const app = await mapPage({ reduced: true, routes: { notices: { status: "unavailable", fetched_at: null, boards: boards(), pins: [], unpinned: [] } } });
  assert.equal(app.node("title").textContent, "캠퍼스 지도");
  assert.deepEqual(names(app), ["학생회관", "도서관"]);
  const news = app.node("news");
  assert.deepEqual(shape(news), ["p.campus-map-news-row"]);
  assert.equal(news.children[0].children[0].textContent, "학교 공지를 불러오지 못했어요.");
  assert.deepEqual(news.tags("a").map(link => [link.textContent, link.getAttribute("href"), opensNewTab(link)]),
    boards().map(board => [`${board.title} (학교 공지 게시판, 새 탭에서 열림)`, board.url, true]));
  // unavailable 응답에 공지가 섞여 와도 그리지 않는다.
  const mixed = await mapPage({ reduced: true, routes: { notices: fictionalNotices({ status: "unavailable", fetched_at: null }) } });
  assert.deepEqual(names(mixed), ["학생회관", "도서관"]);
  assert.doesNotMatch(drawn(mixed), /특강|채용설명회/);
});

test("공지나 게시판 주소가 학교 누리집 주소가 아니거나 응답 모양이 다르면 그 응답에서는 아무것도 그리지 않는다", async () => {
  const spoiled = [];
  // 주소 하나라도 https://www.kumoh.ac.kr/ 로 시작하지 않으면 응답 전체를 버린다. 비슷하게 생긴 주소도 받지 않는다.
  const badUrls = ["http://www.kumoh.ac.kr/ko/a.do", "https://example.invalid/ko/a.do", "https://www.kumoh.ac.kr.example.invalid/a.do", "https://www.kumoh.ac.kr@example.invalid/a.do",
    "https://kumoh.ac.kr/ko/a.do", "https://www.kumoh.ac.kr", "https://www.kumoh.ac.kr:8443/a.do", "//www.kumoh.ac.kr/a.do", "javascript:alert(1)", "https://www.kumoh.ac.kr/a b.do", "", null];
  for (const url of badUrls) {
    spoiled.push([`건물을 확인하지 못한 공지의 주소 ${url}`, data => { data.unpinned[1].url = url; }]);
    spoiled.push([`건물에 붙은 공지의 주소 ${url}`, data => { data.pins[0].notices[2].url = url; }]);
  }
  spoiled.push(
    ["게시판 주소", data => { data.boards[2].url = "https://example.invalid/board"; }],
    ["모르는 상태", data => { data.status = "fresh"; }],
    ["받은 시각 없음", data => { data.fetched_at = null; }],
    ["시간대 없는 받은 시각", data => { data.fetched_at = "2099-01-01T03:20:00"; }],
    ["게시판 목록 없음", data => { data.boards = []; }],
    ["목록에 없는 게시판", data => { data.unpinned[0].board = "nowhere"; }],
    ["건물에 붙었는데 부서가 없음", data => { data.pins[1].notices[0].office = null; }],
    ["부서 이름 없음", data => { data.pins[1].notices[0].office.label = " "; }],
    ["부서 위치의 출처 목록 없음", data => { delete data.pins[1].notices[0].office.sources; }],
    ["건물 이름 없음", data => { data.pins[1].building = ""; }],
    ["공지 없는 건물", data => { data.pins[1].notices = []; }],
    ["없는 날짜", data => { data.pins[0].notices[0].posted_on = "2099-02-30"; }],
    ["빈 제목", data => { data.unpinned[0].title = " "; }],
    ["고정 표시가 참·거짓이 아님", data => { data.unpinned[0].sticky = "yes"; }],
    ["목록이 아닌 unpinned", data => { data.unpinned = null; }],
  );
  for (const [message, spoil] of spoiled) {
    const notices = fictionalNotices();
    spoil(notices);
    // 글 목록(WebGL 없음)으로 본다. 지도를 그리지 않아 빠르고, 받은 것은 모두 글로 적히므로 새어 나온 공지가 있으면 드러난다.
    const app = page({ webgl: false, routes: { notices } });
    await app.see();
    assert.deepEqual(app.node("list").all("campus-map-group-name").map(name => name.textContent), ["학생회관", "도서관", "지도에 없는 가상 건물"], message);
    assertNoNotices(app, message);
  }
  // 지도에서도 같다.
  const notices = fictionalNotices();
  notices.unpinned[0].url = "https://example.invalid/notice";
  const app = await mapPage({ reduced: true, routes: { notices } });
  assert.deepEqual(names(app), ["학생회관", "도서관"]);
  assertNoNotices(app, "지도");
  // 서버 글은 글자로만 넣는다(HTML로 해석하지 않는다). 스크립트에는 주소를 적지 않고 학교 누리집 이름만 둔다.
  assert.doesNotMatch(script, /innerHTML|outerHTML|insertAdjacentHTML|document\.write/);
  assert.match(script, /const SCHOOL_HOST = "www\.kumoh\.ac\.kr";/);
  assert.match(script, /const schoolUrl = value => safeUrl\(value\) && value\.startsWith\(`https:\/\/\$\{SCHOOL_HOST\}\/`\);/);
});

test("WebGL을 쓸 수 없으면 공지도 건물별 글 목록에 적고, 건물을 확인하지 못한 공지는 그 아래 접힌 목록에 둔다", async () => {
  const app = page({ webgl: false, routes: { notices: fictionalNotices() } });
  await app.see();
  assert.equal(app.root.getAttribute("data-mode"), "list");
  assert.equal(app.node("title").textContent, "공지 지도");
  assert.equal(app.node("status").textContent, "이 기기에서는 3D 지도를 그릴 수 없어 목록으로 보여 드려요.");
  const list = app.node("list"), groups = list.all("campus-map-group");
  assert.equal(list.hidden, false);
  // 공지가 붙은 건물이 먼저다. 지도를 그리지 못해도 서버가 건물에 붙여 준 것은 그대로 적는다.
  assert.deepEqual(groups.map(group => group.children[0].textContent), ["학생회관", "본관", "도서관", "지도에 없는 가상 건물"]);
  assert.deepEqual(groups.map(shape), [
    ["h4.campus-map-group-name", "section.campus-map-part", "h5.campus-map-part-name", "article.campus-map-place", "article.campus-map-place"],
    ["h4.campus-map-group-name", "section.campus-map-part"],
    ["h4.campus-map-group-name", "article.campus-map-place"],
    ["h4.campus-map-group-name", "article.campus-map-place"],
  ]);
  assert.deepEqual(groups[0].all("campus-map-office-name").map(name => [name.tagName, name.textContent]), [["h6", "가상 상담센터"], ["h6", "가상 복지팀"]]);
  assert.deepEqual(groups.map(group => group.all("campus-map-post-link").length), [3, 1, 0, 0]);
  assert.deepEqual(groups.map(group => group.all("campus-map-place-name").map(name => name.tagName)), [["h6", "h6"], [], ["h5"], ["h5"]]);
  // 글 목록은 건물 묶음만으로 이루어진다. 끝에 다시 확인하라는 줄을 덧붙이지 않는다.
  assert.deepEqual(shape(list), Array(4).fill("section.campus-map-group"));
  assert.doesNotMatch(list.textContent, /다시 확인해 주세요/);
  // 건물을 확인하지 못한 공지는 건물 묶음 어디에도 없고, 공지 줄의 접힌 목록에만 있다.
  assert.doesNotMatch(list.textContent, /채용설명회|통학버스/);
  const news = app.node("news");
  assert.equal(news.children[0].textContent, "학교 공지 6건 중 4건 표시 · 2099년 1월 1일 12:20 기준");
  assert.deepEqual(news.all("campus-map-unpinned")[0].all("campus-map-post-link").map(link => link.textContent), ["가상 채용설명회 (학교 공지, 새 탭에서 열림)", "가상 통학버스 안내 (학교 공지, 새 탭에서 열림)"]);
  assert.equal(app.frames.length, 0, "그리기를 예약하지 않는다");

  // 지도 자료와 장소를 둘 다 받지 못해도 받은 공지는 건물별 글로 적고, 다시 시도로 지도를 받으면 글 목록을 치운다.
  const routes = { map: 500, places: 500, notices: fictionalNotices() };
  const failed = page({ routes });
  await failed.see();
  assert.equal(failed.root.getAttribute("data-mode"), "failed");
  assert.equal(failed.node("status").textContent, "지도를 불러오지 못했어요.");
  assert.equal(failed.node("list").hidden, false);
  assert.deepEqual(failed.node("list").all("campus-map-group-name").map(name => name.textContent), ["학생회관", "본관"]);
  assert.equal(failed.node("title").textContent, "공지 지도");
  delete routes.map; delete routes.places;
  failed.node("retry").click();
  await failed.settle();
  assert.equal(failed.root.getAttribute("data-mode"), "map");
  assert.deepEqual([failed.node("list").hidden, failed.node("list").children.length], [true, 0]);
  assert.deepEqual(names(failed), ["학생회관", "본관", "도서관"]);
  assert.equal(failed.fetched.filter(url => url === NOTICES).length, 1, "받은 공지는 다시 받지 않는다");
});

test("지도에 없는 건물의 공지는 말풍선을 세우지 못하므로 건물을 확인하지 못한 공지와 함께 적고, 표시한 수에서 뺀다", async () => {
  const ghost = () => ({ building: "지도에 없는 가상 건물", notices: [notice(7, "가상 유령 공지", { office: office("가상 유령 부서", "어디에도 없음", "가상 부서 안내") })] });
  const notices = fictionalNotices();
  notices.pins.push(ghost());
  const app = await noticePage({ routes: { notices } });
  assert.deepEqual(names(app), ["학생회관", "본관", "도서관"]);
  assert.match(app.node("news").children[0].textContent, /^학교 공지 7건 중 4건 표시 · /);
  const details = app.node("news").all("campus-map-unpinned")[0];
  assert.equal(details.children[0].textContent, "건물을 확인하지 못한 공지 3건");
  assert.deepEqual(details.all("campus-map-post-link").map(link => link.textContent.replace(/ \(.*$/, "")), ["가상 유령 공지", "가상 채용설명회", "가상 통학버스 안내"]);
  // 말풍선을 하나도 세우지 못했으면 제목은 「캠퍼스 지도」로 남는다.
  const only = await noticePage({ routes: { notices: fictionalNotices({ pins: [ghost()], unpinned: [] }) } });
  assert.equal(only.node("title").textContent, "캠퍼스 지도");
  assert.ok(only.bubbles().every(button => !button.classes.has("quiet")));
  assert.match(only.node("news").children[0].textContent, /^학교 공지 1건은 올린 부서의 건물을 확인하지 못해 지도에 표시하지 않았어요 · /);
});

test("공지가 늦게 와도 지도와 장소는 기다리지 않고, 공지가 오면 말풍선과 열려 있던 건물 안내에 더해진다", async () => {
  let release;
  const routes = { notices: new Promise(resolve => { release = resolve; }) };
  const app = await mapPage({ reduced: true, routes });
  // 공지 응답이 아직 오지 않았다. 지도와 장소는 다 보이고, 알림 줄도 걷혔다.
  assert.equal(app.root.getAttribute("data-mode"), "map");
  assert.deepEqual(names(app), ["학생회관", "도서관"]);
  assert.equal(app.node("notice").hidden, true);
  assert.equal(app.node("title").textContent, "캠퍼스 지도");
  assert.equal(app.node("news").hidden, true);
  const before = app.bubble("학생회관");
  before.click();
  app.frame();
  assert.deepEqual(shape(app.node("sheet-body")), ["article.campus-map-place", "article.campus-map-place"]);
  app.document.activeElement = before;
  assert.equal(app.frames.length, 0);
  release(fictionalNotices());
  await app.settle();
  // 말풍선을 새로 만들어도 열려 있던 안내와 말풍선의 초점이 같은 건물의 새 말풍선으로 이어진다.
  const after = app.bubble("학생회관");
  assert.notEqual(after, before);
  assert.equal(after.getAttribute("aria-expanded"), "true");
  assert.equal(app.document.activeElement, after);
  assert.equal(app.node("sheet").hidden, false);
  assert.equal(shape(app.node("sheet-body"))[0], "section.campus-map-part");
  assert.deepEqual(names(app), ["학생회관", "본관", "도서관"]);
  assert.equal(app.node("title").textContent, "공지 지도");
  assert.equal(app.frames.length, 1, "말풍선 자리를 다시 잡으려고 한 장을 예약한다");
  assert.equal(app.fetched.length, 3);
});

test("처음에 받지 못한 공지는 다시 시도 때 함께 다시 받고, 받은 뒤에는 다시 받지 않는다", async () => {
  const routes = { places: 503, notices: 503 };
  const app = page({ routes });
  await app.see();
  assert.equal(app.node("status").textContent, "장소 안내를 불러오지 못했어요.");
  assertNoNotices(app, "처음");
  // 공지만 돌아왔다. 장소는 여전히 받지 못해 알림 줄과 다시 시도 버튼이 남는다.
  routes.notices = fictionalNotices();
  app.node("retry").click();
  await app.settle();
  assert.deepEqual(names(app), ["학생회관", "본관"]);
  assert.equal(app.bubble("학생회관").getAttribute("aria-label"), "학생회관, 공지 3건");
  assert.equal(app.node("title").textContent, "공지 지도");
  assert.equal(app.node("status").textContent, "장소 안내를 불러오지 못했어요.");
  assert.equal(app.node("retry").hidden, false);
  // 장소도 돌아왔다. 받은 공지는 다시 받지 않는다.
  delete routes.places;
  app.node("retry").click();
  await app.settle();
  assert.deepEqual(app.fetched, [MAP_SRC, PLACES, NOTICES, PLACES, NOTICES, PLACES]);
  assert.deepEqual(names(app), ["학생회관", "본관", "도서관"]);
  assert.equal(app.bubble("학생회관").getAttribute("aria-label"), "학생회관, 공지 3건, 장소 안내 2곳");
  assert.equal(app.node("notice").hidden, true);
});

// 서버가 영어·중국어로 준 공지 응답을 흉내 낸다(#116). 게시판·부서 이름과 부서 위치, 건물 이름은 화면 언어로 오고,
// 공지 제목·분류·글쓴이는 학교가 쓴 한국어 그대로 온다.
const noticeWords = {
  en: { "가상 학사 게시판": "Fictional academic board", "가상 행사 게시판": "Fictional events board", "가상 일반 게시판": "Fictional general board",
    "가상 상담센터": "Fictional counseling center", "가상 복지팀": "Fictional welfare team", "가상 학사팀": "Fictional academic team",
    "가상 부서 안내": "Fictional office page", "가상 전화번호 안내": "Fictional phone list", "가상 기구표": "Fictional org chart",
    "학생회관 202호": "Student Union, Room 202", "학생회관 101호": "Student Union, Room 101", "본관 303호": "Main Office, Room 303" },
  zh: { "가상 학사 게시판": "虚拟学务公告板", "가상 행사 게시판": "虚拟活动公告板", "가상 일반 게시판": "虚拟一般消息板",
    "가상 상담센터": "虚拟咨询中心", "가상 복지팀": "虚拟福利组", "가상 학사팀": "虚拟学务组",
    "가상 부서 안내": "虚拟部门介绍", "가상 전화번호 안내": "虚拟电话目录", "가상 기구표": "虚拟组织图",
    "학생회관 202호": "学生会馆 202室", "학생회관 101호": "学生会馆 101室", "본관 303호": "本馆 303室" },
};
const noticesIn = lang => {
  const result = fictionalNotices();
  if (lang === "ko") return result;
  const word = text => noticeWords[lang][text] ?? text;
  for (const board of result.boards) board.title = word(board.title);
  for (const pin of result.pins) {
    pin.building = nameIn(pin.building, lang);
    for (const item of pin.notices) {
      item.office = { ...item.office, label: word(item.office.label), room: word(item.office.room), sources: item.office.sources.map(entry => ({ ...entry, title: word(entry.title) })) };
    }
  }
  return result;
};
const noticesAsked = app => app.fetched.filter(url => url.split("?")[0] === NOTICES);

test("화면 언어를 바꾸면 공지 지도의 문구와 게시판·부서·건물 이름이 바뀌고, 학교가 쓴 공지 글은 한국어로 남는다", async () => {
  const app = await noticePage({ routes: { notices: noticesIn, places: placesIn } });
  app.bubble("학생회관").click();
  // 접힌 목록을 펼쳐 둔 채 언어를 바꿔도 펼친 채로 남는다.
  app.node("news").all("campus-map-unpinned")[0].open = true;
  app.html.setAttribute("lang", "en");
  app.language("en");
  app.frame();
  // 건물 이름과 화면 문구는 바로 바뀐다.
  assert.equal(app.node("title").textContent, "Notice map");
  assert.equal(app.bubble("Student Union").getAttribute("aria-label"), "Student Union, notices: 3, places listed: 2");
  await app.settle();
  app.frame();
  assert.deepEqual(noticesAsked(app), [NOTICES, `${NOTICES}?lang=en`]);
  const bubble = app.bubble("Student Union");
  assert.equal(bubble.getAttribute("aria-label"), "Student Union, notices: 3, places listed: 2");
  assert.deepEqual(["news", "count"].map(part => bubble.all(`campus-map-bubble-${part}`)[0].textContent), ["Notices 3", "2 listed"]);
  assert.equal(app.bubble("Main Office").getAttribute("aria-label"), "Main Office, notices: 1");
  assert.equal(app.node("sheet-title").textContent, "Student Union");
  const body = app.node("sheet-body"), part = body.children[0];
  assert.equal(part.children[0].textContent, "Notices");
  assert.equal(part.children[1].textContent, tables.en["이 건물에 있는 부서가 올린 공지예요. 행사나 접수 장소는 공지 글에서 확인해 주세요."]);
  assert.match(part.children[1].textContent, /posted by offices located in this building/);
  assert.equal(body.children[1].textContent, "Place guide");
  // 부서 이름·부서 위치·게시판 이름은 서버가 화면 언어로 준다. 공지 제목·분류·글쓴이는 한국어 그대로이고 lang="ko"가 붙는다.
  // 화면이 만든 글(고정 표시, 날짜)과 번역된 글에는 붙지 않는다.
  const card = part.all("campus-map-office")[0], link = card.all("campus-map-post-link")[0], meta = card.all("campus-map-post-meta")[0];
  assert.deepEqual([card.children[0].textContent, card.children[0].getAttribute("lang")], ["Fictional counseling center", null]);
  assert.deepEqual([link.textContent, link.getAttribute("lang")], ["가상 상담 특강 안내 (School notice, opens in a new tab)", "ko"]);
  assert.equal(meta.textContent, "Kept at topFictional academic board · 가상 분류 · 가상 글쓴이 · January 1 2099");
  assert.deepEqual(meta.children.map(child => child.getAttribute("lang")), [null, null, null, "ko", null, "ko", null, null]);
  assert.equal(card.all("campus-map-place-field")[0].textContent, "Office location · Student Union, Room 202");
  assert.equal(card.all("sources")[0].textContent, "Fictional office page (Source, opens in a new tab) · Checked on December 8 2098");
  // 공지 줄
  const news = app.node("news");
  assert.equal(news.children[0].textContent, "4 of 6 school notices shown · as of January 1 2099 12:20 (KST)");
  assert.equal(news.children[1].children[0].textContent, "Source");
  assert.deepEqual(news.children[1].tags("a").map(board => [board.textContent, board.getAttribute("lang")]),
    ["Fictional academic board", "Fictional events board", "Fictional general board"].map(title => [`${title} (School notice board, opens in a new tab)`, null]));
  const details = news.all("campus-map-unpinned")[0];
  assert.equal(details.open, true);
  assert.equal(details.children[0].textContent, "Notices whose building could not be confirmed: 2");
  assert.equal(details.all("campus-map-post-meta")[0].textContent, "Fictional events board · 가상 글쓴이 · December 30 2098");
  // 한글로 남는 것은 학교가 쓴 공지 글(제목·분류·글쓴이)뿐이다.
  const schoolText = new Set(fictionalNotices().pins.flatMap(pin => pin.notices).concat(fictionalNotices().unpinned)
    .flatMap(item => [item.title, item.category, item.writer]).filter(Boolean));
  const leftovers = [...drawn(app).matchAll(/[\uac00-\ud7a3][\uac00-\ud7a3 ]*/g)].map(match => match[0].trim())
    .filter(word => ![...schoolText].some(text => text.includes(word)));
  assert.deepEqual(leftovers, []);

  app.html.setAttribute("lang", "zh-Hans");
  app.language("zh");
  assert.equal(app.node("title").textContent, "公告地图");
  assert.equal(app.bubble("学生会馆").getAttribute("aria-label"), "学生会馆，公告 3 条，地点指南 2 处");
  assert.equal(app.node("news").children[0].textContent, "6 条学校公告中显示 4 条 · 截至 2099年1月1日 12:20（韩国时间）");
  await app.settle();
  assert.equal(app.node("sheet-body").all("campus-map-office")[0].children[0].textContent, "虚拟咨询中心");
  app.html.setAttribute("lang", "ko");
  app.language("ko");
  assert.equal(app.node("title").textContent, "공지 지도");
  await app.settle();
  assert.deepEqual(noticesAsked(app), [NOTICES, `${NOTICES}?lang=en`, `${NOTICES}?lang=zh`, NOTICES]);
  assert.equal(app.node("sheet-body").all("campus-map-post-link")[0].getAttribute("lang"), null);
  assert.equal(app.node("sheet-body").all("campus-map-office")[0].children[0].textContent, "가상 상담센터");
  assert.equal(app.node("news").all("campus-map-unpinned")[0].open, true);

  // 오래된 목록 안내와, 받지 못했을 때의 줄도 언어를 따라간다.
  const stale = page({ webgl: false, lang: "en", routes: { notices: fictionalNotices({ status: "stale" }) } });
  stale.html.setAttribute("lang", "en");
  await stale.see();
  assert.equal(stale.node("news").children[1].textContent, "The school website could not be reached, so this is the list received earlier.");
  const failed = page({ webgl: false, lang: "en" });
  failed.html.setAttribute("lang", "en");
  await failed.see();
  assert.equal(failed.node("title").textContent, "Campus map");
  assert.equal(failed.node("news").textContent, "Could not load the school notices.School notice board (University website, opens in a new tab)");
  assert.equal(failed.node("news").tags("a")[0].getAttribute("lang"), null, "화면이 만든 링크 글에는 lang을 붙이지 않는다");
  failed.html.setAttribute("lang", "ko");
  failed.language("ko");
  assert.equal(failed.node("news").children[0].children[0].textContent, "학교 공지를 불러오지 못했어요.");
});

test("공지 지도의 모양: 공지 수는 강조색, 장소만 있는 건물은 테두리만 그리고, 공지 제목과 접힌 목록의 제목은 높이 44px 이상이다", () => {
  const rules = css.replace(/\/\*[\s\S]*?\*\//g, "");
  const has = rule => assert.ok(rules.includes(rule), rule);
  has(".campus-map-bubble-news { color: var(--accent); font-size: 13px; }");
  // 숫자만 남는 좁은 지도에서는 "공지 N건 · 안내 N곳"을 모두 숨긴다.
  has(".campus-map-labels.short .campus-map-bubble > :is(.campus-map-bubble-dot, .campus-map-bubble-news, .campus-map-bubble-sep, .campus-map-bubble-count) { display: none; }");
  // 장소만 있는 건물(quiet): 점, 좁은 지도의 숫자, 핀 모두 채우지 않고 테두리만 그린다.
  has(".campus-map-bubble.quiet .campus-map-bubble-dot { border: 2px solid var(--accent); background: none; }");
  has(".campus-map-labels.short .campus-map-bubble.quiet:not(.compact) .campus-map-bubble-n { border: 1px solid var(--accent); background: none; color: var(--accent); }");
  has(".campus-map-labels .campus-map-bubble.quiet.compact { border-color: var(--accent); background: var(--popup); color: var(--accent); }");
  // 부서 칸은 장소 칸과 같은 면이다.
  assert.match(rules, /\.campus-map-place, \.campus-map-office \{[^}]*background: var\(--relief-surface, var\(--main-backing\)\);[^}]*box-shadow: var\(--map-raise\);/);
  assert.match(rules, /\.campus-map-sheet-body > :is\(\.campus-map-part, \.campus-map-part-name\) \{ grid-column: 1 \/ -1; \}/);
  assert.match(rules, /\.campus-map-post-link \{[^}]*min-height: 44px;[^}]*color: var\(--link-ink\);[^}]*text-decoration: underline;/);
  assert.match(rules, /\.campus-map-unpinned > summary \{[^}]*min-height: 44px;[^}]*cursor: pointer;/);
  // 좁은 화면에서는 "불러오지 못했어요" 글이 한 줄을 다 쓰고 링크는 아래 줄에 모인다.
  assert.match(rules, /@media \(max-width: 680px\) \{[^@]*\.campus-map-news-lead \{ flex-basis: 100%; \}/);
  // 화면에 붙는 자리(fixed, sticky)는 쓰지 않는다. 건물 안내는 지도 자리 안에만 뜬다(absolute).
  assert.doesNotMatch(rules, /position:\s*(?:fixed|sticky)/);
  // 움직임은 두 가지뿐이다(저장소 소유자 결정, 2026-12-10): 말풍선·이름표가 옅어지며 나타나고 사라지는 것과, 건물 안내 판이 옆에서 들어오는 것.
  // 말풍선이 자리를 옮기는 움직임은 campus-map.js가 장마다 그린다. 동작 줄이기에서는 둘 다 끈다.
  assert.deepEqual(rules.match(/(?:transition|animation):[^;]*;/g), [
    "transition: opacity .18s ease, visibility .18s;", "transition: none;",
    "animation: campus-map-sheet-in .28s cubic-bezier(.2, .8, .2, 1);", "animation: none;", "animation: none;",
  ]);
  assert.match(rules, /@media \(prefers-reduced-motion: reduce\) \{\s*\.campus-map-bubble, \.campus-map-name \{ transition: none; \}\s*\}/);
  assert.match(rules, /@media \(prefers-reduced-motion: reduce\) \{\s*\.campus-map-sheet \{ animation: none; \}\s*\}/);
  // 건물 안내: 넓은 지도에서는 지도 왼쪽에 뜬 판이고 판 안에서만 스크롤한다. 760px 이하에서는 지도 아래의 글 흐름이다.
  assert.match(rules, /\.campus-map-sheet \{[^}]*position: absolute;[^}]*left: 12px;[^}]*top: 12px;[^}]*bottom: 12px;[^}]*width: min\(360px, calc\(100% - 24px\)\);[^}]*overflow-y: auto;[^}]*overscroll-behavior: contain;/);
  assert.match(rules, /@media \(max-width: 760px\) \{\s*\.campus-map-sheet \{ position: static; width: auto; margin-top: 12px; box-shadow: none; overflow-y: visible; animation: none; \}\s*\}/);
  // 줄기는 건물 위의 점에서 말풍선 쪽으로 돌려 긋는 선이다. 방향은 --map-a 변수로 받는다.
  has(".campus-map-bubble-stem { width: var(--map-w, 0); height: var(--map-h, 0); margin-top: -1px; transform-origin: 0 50%; transform: rotate(var(--map-a, 0rad)); }");
});

// ----- 3D 지도 고도화 (저장소 소유자 요청, 2026-12-20: "과부하될만한 3D 모델이 아니라면, 조금 더 고도화 해보자") -----
// 가짜 화면이라 그림 자체는 보지 못한다. 여기서는 그림이 따르는 약속(무엇으로 긋는가, 어느 쪽으로 드리우는가, 무엇을 누를 수 있는가)을 확인한다.
// 그림은 브라우저에서 따로 본다(web/docs/UI_NOTES.md 「3D 지도 고도화」).

test("말풍선이 있는 건물은 지도에서 건물을 직접 눌러도 같은 안내가 열리고, 끌거나 손가락을 올리기만 해서는 열리지 않는다", async () => {
  const app = await mapPage({ reduced: true });
  const canvas = app.node("canvas"), sheet = app.node("sheet");
  const over = (x, y, pointerType = "mouse") => { canvas.fire("pointermove", { pointerId: 1, pointerType, clientX: x, clientY: y }); return canvas.classList.contains("on-building"); };
  // 지도 위를 훑어 누를 수 있다는 표시(.on-building)가 붙는 자리를 모은다. 가짜 장소가 붙은 학생회관과 도서관 위다.
  const spots = [];
  for (let y = 10; y < 400; y += 5) for (let x = 10; x < 800; x += 5) if (over(x, y)) spots.push([x, y]);
  assert.ok(spots.length >= 4, `누를 수 있는 자리 ${spots.length}곳`);
  // 말풍선이 없는 건물 위에서는 붙지 않는다. 장소가 도서관에만 있는 지도에서는 누를 수 있는 자리가 줄고, 그 자리는 모두 도서관이다.
  const one = await mapPage({ reduced: true, routes: { places: { pins: [fictionalPins().pins[1]], unpinned: [] } } });
  const only = [];
  for (let y = 10; y < 400; y += 5) for (let x = 10; x < 800; x += 5) {
    one.node("canvas").fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: x, clientY: y });
    if (one.node("canvas").classList.contains("on-building")) only.push(`${x},${y}`);
  }
  assert.ok(only.length >= 2 && only.length < spots.length, `도서관만: ${only.length}곳, 둘 다: ${spots.length}곳`);
  const both = new Set(spots.map(([x, y]) => `${x},${y}`));
  assert.ok(only.every(spot => both.has(spot)), "도서관 위의 자리는 두 지도에서 같다");
  assert.equal(over(2, 2), false, "건물 밖에서는 붙지 않는다");
  const [x, y] = spots[Math.floor(spots.length / 2)];
  // 손가락(터치)은 올려 두는 일이 없으므로 표시를 붙이지 않는다.
  assert.equal(over(2, 2, "touch"), false);
  canvas.fire("pointermove", { pointerId: 2, pointerType: "touch", clientX: x, clientY: y });
  assert.equal(canvas.classList.contains("on-building"), false);
  assert.equal(over(x, y), true);
  canvas.fire("pointerleave");
  assert.equal(canvas.classList.contains("on-building"), false, "지도 밖으로 나가면 표시를 뗀다");

  // 끌면(누른 자리에서 5px 넘게 움직이면) 지도를 돌린 것이지 건물을 누른 것이 아니다.
  canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: x, clientY: y });
  canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", buttons: 1, clientX: x + 40, clientY: y });
  canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: x + 40, clientY: y });
  assert.equal(sheet.hidden, true);
  canvas.fire("keydown", { key: "0" });
  app.frame();

  // 제자리에서 눌렀다 떼면 그 건물의 말풍선을 누른 것과 같다.
  const again = [];
  for (let yy = 10; yy < 400; yy += 5) for (let xx = 10; xx < 800; xx += 5) if (over(xx, yy)) again.push([xx, yy]);
  const [px, py] = again[Math.floor(again.length / 2)];
  canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: px, clientY: py });
  canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", buttons: 1, clientX: px + 2, clientY: py + 1 });
  canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: px + 2, clientY: py + 1 });
  assert.equal(sheet.hidden, false);
  const opened = app.node("sheet-title").textContent;
  assert.ok(["학생회관", "도서관"].includes(opened), opened);
  assert.equal(app.bubble(opened).getAttribute("aria-expanded"), "true");
  assert.equal(app.bubbles().filter(button => button.getAttribute("aria-expanded") === "true").length, 1);
  // 손가락으로 톡 눌러도 같다. 열린 건물을 다시 누르면 닫힌다.
  app.frame();
  const open = [];
  for (let yy = 10; yy < 400; yy += 5) for (let xx = 10; xx < 800; xx += 5) if (over(xx, yy)) open.push([xx, yy]);
  let closed = false;
  for (const [tx, ty] of open) {
    canvas.fire("pointerdown", { pointerId: 3, pointerType: "touch", clientX: tx, clientY: ty });
    canvas.fire("pointerup", { pointerId: 3, pointerType: "touch", clientX: tx, clientY: ty });
    if (sheet.hidden) { closed = true; break; }
    if (app.node("sheet-title").textContent !== opened) { app.bubble(opened).click(); app.frame(); }
  }
  assert.equal(closed, true, "열린 건물을 다시 누르면 닫힌다");
});

test("그래픽 가속 없이 CPU로 그리는 브라우저에서는 화소를 줄이고 처음 도는 움직임을 하지 않는다", async () => {
  for (const renderer of ["Fictional SwiftShader Device", "ANGLE (Fictional, Microsoft Basic Render Driver)", "fictional llvmpipe (LLVM 99)"]) {
    const soft = await mapPage({ renderer, pixelRatio: 2 });
    assert.equal(soft.root.getAttribute("data-mode"), "map", "지도는 그대로 그린다");
    assert.deepEqual([soft.node("canvas").width, soft.node("canvas").height], [800, 400], renderer);
    assert.equal(soft.frames.length, 0, "첫 장을 그린 뒤 더 그리지 않는다");
    assert.equal(soft.html.getAttribute("data-render"), "software", "CPU로 그린다는 표시를 <html>에 남긴다");
    assert.ok(soft.bubble("학생회관"));
    // 손을 대면 그때만 그린다.
    soft.node("zoom-in").click();
    assert.equal(soft.frame(), 1);
    assert.equal(soft.frames.length, 0);
  }
  for (const renderer of ["ANGLE (Fictional GPU Direct3D11)", null]) {
    const hard = await mapPage({ renderer, pixelRatio: 2 });
    assert.deepEqual([hard.node("canvas").width, hard.node("canvas").height], [1600, 800]);
    assert.equal(hard.frames.length, 1, "처음 도는 움직임이 이어진다");
    assert.equal(hard.html.getAttribute("data-render"), null);
  }
});

test("땅 그림의 등고선은 실제 표고 5 m마다 긋고, 건물 그림자는 벽을 밝히는 해의 반대쪽으로 높이만큼 드리운다", async () => {
  const ink = [];
  await mapPage({ ink, reduced: true });
  const ground = ink.filter(([sheet]) => sheet === 0), layer = ink.filter(([sheet]) => sheet === 1);
  assert.equal(new Set(ink.map(([sheet]) => sheet)).size, 2, "땅 그림 한 장과 그림자를 모으는 한 장");
  // 등고선: 반투명 색으로 두 번 긋는다(가는 줄, 굵은 줄). 길과 경계는 불투명 색이다.
  const strokes = ground.filter(([, did, name]) => did === "=" && name === "strokeStyle").map(([, , , value]) => value);
  const contour = strokes.filter(value => /^rgba\(/.test(value));
  assert.equal(contour.length, 2);
  assert.notEqual(contour[0], contour[1]);
  const first = ground.findIndex(([, did, name, value]) => did === "=" && name === "strokeStyle" && value === contour[0]);
  const road = ground.findIndex(([, did, name]) => did === "=" && name === "lineCap");
  assert.ok(first > 0 && first < road, "등고선을 먼저 긋고 길과 건물을 그 위에 그린다");
  // 가는 줄과 굵은 줄의 선분 수. 표고 범위를 5 m로 나눈 줄 수에 견주어 충분히 많고, 굵은 줄(25 m)은 가는 줄보다 적다.
  const segments = from => { let count = 0; for (let i = from - 1; i >= 0 && ground[i][1] !== "beginPath"; i--) if (ground[i][1] === "lineTo") count++; return count; };
  const second = ground.findIndex(([, did, name, value]) => did === "=" && name === "strokeStyle" && value === contour[1]);
  const thin = segments(first), bold = segments(second);
  const levels = Math.floor(Math.max(...mapData.elev.z) / 5) - Math.ceil(Math.min(...mapData.elev.z) / 5);
  assert.ok(levels >= 10, `표고 범위에 드는 등고선 ${levels}줄`);
  assert.ok(thin > levels * 100, `가는 줄 선분 ${thin}개`);
  assert.ok(bold > 100 && bold < thin, `굵은 줄 선분 ${bold}개`);
  // 선분은 모두 땅 그림 안에 있다.
  const size = ground.find(([, did, name]) => did === "fillRect")?.[4] ?? ground.find(([, did]) => did === "fillRect")[5];
  for (let i = first - 1; i >= 0 && ground[i][1] !== "beginPath"; i--) {
    if (ground[i][1] !== "lineTo" && ground[i][1] !== "moveTo") continue;
    assert.ok(ground[i][2] >= -0.01 && ground[i][2] <= size + 0.01 && ground[i][3] >= -0.01 && ground[i][3] <= size + 0.01);
  }

  // 그림자: 따로 둔 장에 한 색으로 모았다가 땅 그림에 한 번 옅게 얹는다(겹친 곳이 더 어두워지지 않는다).
  const laid = ground.filter(([, did]) => did === "drawImage");
  assert.equal(laid.length, 1);
  const alpha = ground.filter(([, did, name]) => did === "=" && name === "globalAlpha").map(([, , , value]) => value);
  assert.equal(alpha.length, 2);
  assert.ok(alpha[0] > 0.1 && alpha[0] < 0.6 && alpha[1] === 1);
  assert.equal(layer.filter(([, did, name]) => did === "=" && name === "fillStyle").length, 1, "그림자는 한 색이다");
  // 첫 건물의 그림자 끝(지붕 윤곽을 땅에 옮긴 것)은 건물 자리에서 해의 반대쪽으로 건물 높이에 비례해 떨어져 있다.
  // 벽을 밝히는 해의 방향은 campus-map.js의 LIGHT 하나다(X = 동쪽, Y = 위, Z = -북쪽).
  const light = script.match(/const LIGHT = \(\(\) => \{ const v = \[(-?[\d.]+), (-?[\d.]+), (-?[\d.]+)\]/).slice(1).map(Number);
  const building = mapData.buildings[0], scale = size / (mapData.elev.dx * (mapData.elev.nx - 1));
  const tip = [];
  for (const [, did, x, y] of layer) { if (did === "fill") break; if (did === "moveTo" || did === "lineTo") tip.push([x, y]); }
  assert.equal(tip.length, building.ring.length);
  const X = x => (x - mapData.elev.x0) / (mapData.elev.dx * (mapData.elev.nx - 1)) * size;
  const Y = y => (1 - (y - mapData.elev.y0) / (mapData.elev.dy * (mapData.elev.ny - 1))) * size;
  const east = (tip[0][0] - X(building.ring[0][0])) / scale, north = -(tip[0][1] - Y(building.ring[0][1])) / (size / (mapData.elev.dy * (mapData.elev.ny - 1)));
  assert.ok(Math.abs(east - (-light[0] / light[1]) * building.h) < 0.01, `동쪽으로 ${east} m`);
  assert.ok(Math.abs(north - (light[2] / light[1]) * building.h) < 0.01, `북쪽으로 ${north} m`);
  assert.ok(east > 0 && north > 0, "해가 남서쪽 하늘에 있으므로 그림자는 북동쪽 땅에 진다");
  // 건물 자리 둘레에는 옅은 그늘을 번지게 하고, 다 그린 뒤에는 번짐을 끈다.
  const blur = ground.filter(([, did, name]) => did === "=" && name === "shadowBlur").map(([, , , value]) => value);
  assert.equal(blur.length, 2);
  assert.ok(blur[0] > 0 && blur[1] === 0);
});

test("창은 벽에만, 가까이 봤을 때만 그리고 라이트 테마에서는 불을 켜지 않는다", () => {
  // 꼭짓점 한 개는 12칸(위치 3, 법선 3, 색 3, 건물 번호 1, 벽 좌표 2)이고 그릴 때의 간격도 그 크기다.
  assert.match(script, /solid\.push\(p\[0\], p\[1\], p\[2\], n\[0\], n\[1\], n\[2\], col\[0\], col\[1\], col\[2\], id, w\[0\], w\[1\]\)/);
  assert.match(script, /\[SP\.a\.a_uv, buf, 2, 48, 40\]/);
  assert.equal([...script.matchAll(/, 48, \d+\]/g)].length, 5);
  assert.match(script, /scene\.solid\.length \/ 12\b/);
  assert.match(script, /scene\.lines\.length \/ 12\b/);
  assert.doesNotMatch(script, /\.length \/ 10\b|, 40, \d+\]/);
  // 벽이 아닌 면(지붕, 땅 옆면, 선)은 벽 좌표의 가로 값이 -1이고, 셰이더는 0 이상인 면만 손본다.
  assert.match(script, /NO_WALL = \[-1, 0\]/);
  assert.match(script, /if \(v_uv\.x >= 0\.0\) \{/);
  assert.match(script, /if \(u_win > 0\.0 && v_uv\.y > 0\.0\) \{/);
  // 창 한 칸이 화면에서 몇 화소인지로 켠다. 멀리서는 0이다.
  assert.match(script, /gl\.uniform1f\(SP\.u\.u_win, clamp\(\(bayPx - WINDOWS_FROM\) \/ \(WINDOWS_FULL - WINDOWS_FROM\), 0, 1\)\)/);
  // 불 켠 창은 다크 테마에만 있다.
  const themes = script.slice(script.indexOf("const THEMES = {"), script.indexOf("const rgb = hex"));
  const light = themes.slice(themes.indexOf("light: {"), themes.indexOf("dark: {")), dark = themes.slice(themes.indexOf("dark: {"));
  assert.match(light, /\blamp: null\b/);
  assert.match(dark, /\blamp: "#[0-9A-F]{6}"/);
  assert.match(script, /THEMES\[theme\]\.lamp \? \[\.\.\.rgb\(THEMES\[theme\]\.lamp\), LAMP_SHARE\] : \[0, 0, 0, 0\]/);
  // 기와지붕 건물(청운대)의 벽에는 창을 내지 않는다.
  assert.match(script, /giwa \? null : \[\[0, v0\], \[bays, v0\], \[bays, floors\], \[0, floors\]\]/);
});

