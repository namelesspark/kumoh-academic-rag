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
function page({ webgl = true, reduced = false, lang = "ko", theme = "light", routes = {}, size = [800, 400], observers = true, renderer = null, pixelRatio = 1, ink = null, rects = {} } = {}) {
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
      // 실제 화면의 자리 값처럼 오른쪽·아래도 준다(건물 안내 판이 지도를 가린 폭을 잴 때 읽는다).
      const box = (left, top, width, height) => ({ left, top, width, height, right: left + width, bottom: top + height });
      if (this.id === "campus-map-controls") return box(state.size[0] - 56, state.size[1] - 160, 44, 148);
      if (this.id === "campus-map-canvas" || this.id === "campus-map-stage") return box(0, 0, this.isConnected ? state.size[0] : 0, this.isConnected ? state.size[1] : 0);
      // 검사가 정해 준 자리(rects: 지도 자리 기준 [왼쪽, 위, 폭, 높이]). 알림 줄이나 건물 안내 판처럼 보일 때만 자리를 차지하는 것에 쓴다.
      const rect = this.hidden ? null : rects[this.id];
      return rect ? box(...rect) : box(0, 0, 0, 0);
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
// 그려진 줄기는 건물 위의 점에서 시작해 말풍선의 가장 가까운 가장자리에서 끝난다(말풍선이 옮겨 가는 동안에는 비스듬하다). 줄기의 자리(--map-x, --map-y)는
// 말풍선 테두리(1px) 안쪽에서 잰 값이고, 길이는 --map-w, 방향은 --map-a(라디안)이다. w × h는 말풍선의 크기다.
function assertStem(button, w, h, label) {
  const stem = button.all("campus-map-bubble-stem")[0], [x, y] = numbers(button), [sx, sy] = numbers(stem), point = pointOf(button);
  const length = Number.parseFloat(stem.style.props.get("--map-w")), angle = Number.parseFloat(stem.style.props.get("--map-a"));
  const from = [x + 1 + sx, y + 1 + sy], to = [from[0] + length * Math.cos(angle), from[1] + length * Math.sin(angle)];
  const nearest = [Math.max(x, Math.min(x + w, point[0])), Math.max(y, Math.min(y + h, point[1]))];
  assert.ok(apart(from, point) < 0.25, `${label}: 줄기가 건물 위의 점에서 ${apart(from, point).toFixed(1)}px 떨어져 시작한다`);
  assert.ok(apart(to, nearest) < 0.6, `${label}: 줄기 끝이 말풍선 가장자리에서 ${apart(to, nearest).toFixed(1)}px 떨어져 있다`);
}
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
  const after = full(app).map(offsetOf);
  assert.ok(after.length === still.length && after.every((offset, index) => apart(offset, still[index]) < 0.3), "확대했다가 같은 만큼 축소한 뒤에도 말풍선은 앉은 자리에 그대로 있다");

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

// ----- 처음 보기의 말풍선 자리 -----
// 저장소 소유자 요청(2026-12-22 「되돌아가기 누르면 원래 자리로 돌아오게끔」, 2026-12-27 「네, 고치기」): 처음 보기로 돌아오면 카메라만이 아니라 말풍선도
// 처음 그대로여야 한다. 아래 검사는 공지가 붙은 건물 셋과 장소가 붙은 건물 일곱(본관은 둘 다)으로 된 지도를 쓴다. 글은 모두 지어낸 것이다.
const liveLike = () => {
  let no = 0;
  const placed = { 본관: 1, 테크노관: 1, 디지털관: 1, 글로벌관: 1, 학생회관: 3, 산학협력관: 1, 도서관: 2 }, posted = { 본관: 12, 관리동: 2, 국제교육관: 1 };
  return {
    places: { pins: Object.entries(placed).map(([building, count]) => ({ building, places: Array.from({ length: count }, (_, index) => place(`p-${building}-${index}`, `가상 장소 ${building} ${index}`, `${building} 가상 위치`)) })), unpinned: [] },
    notices: fictionalNotices({ pins: Object.entries(posted).map(([building, count]) => ({ building, notices: Array.from({ length: count }, () => notice(++no, `가상 공지 ${no}`, { office: office("가상 부서", `${building} 101호`, "가상 부서 안내") })) })), unpinned: [] }),
  };
};
const nameOf = button => button.all("campus-map-bubble-name")[0].textContent;
const shapeOf = button => (button.classes.has("off") ? "숨김" : button.classes.has("compact") ? "핀" : "이름");
// 말풍선마다의 모양(이름 든 말풍선 · 숫자만 든 핀 · 숨김)과 놓인 자리.
const seating = app => app.bubbles().map(button => `${nameOf(button)}: ${shapeOf(button)}${button.classes.has("off") ? "" : ` ${where(button)}`}`);
// 더 그릴 것이 없을 때까지 장을 넘긴다.
const rest = app => { let frames = 0; while (app.frame(1 / 60) && frames < 2000) frames++; return frames; };
// 정해진 순서의 가짜 난수. 검사를 다시 돌려도 같은 조작이 나온다.
const dice = seed => () => { seed = (seed + 0x6D2B79F5) >>> 0; let t = seed; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
// 제자리에 선 화면의 말풍선이 자리 규칙(campus-map.js의 arrange)을 모두 지키는지 본다. 가짜 화면의 말풍선은 110×36, 핀은 32×32, 지도 단추 묶음은 오른쪽 아래 44×148이다.
//  · 보이는 말풍선과 핀은 지도 자리 안에 있고, 지도 단추·알림 줄(blocks에 더 준 자리)과 4px 넘게 떨어져 있다.
//  · 이름 든 말풍선은 다른 말풍선·핀, 남의 건물 위의 점(12×12)과 4px 넘게 떨어져 있고, 남의 줄기에 닿지 않는다(핀끼리, 핀과 남의 점은 겹칠 수 있다).
//  · 줄기(이름 든 말풍선에서 건물 위의 점까지 긋는 2px 선)는 다른 줄기·핀·남의 점·지도 단추·알림 줄에 닿지 않는다.
//  · 먼저 자리를 고른 건물의 줄기에서, 뒤에 고른 건물의 말풍선과 핀은 4px 넘게 떨어져 있다. 순서는 고른 건물, 공지가 많은 건물, 장소가 많은 건물, 가까운 건물인데
//    가까운 순서는 가짜 화면에서 알 수 없어, 앞의 셋으로 순서가 갈리는 둘만 견준다.
//  · 이름 든 말풍선은 자리 표(LIFTS · SHIFTS · REACH)의 자리 가운데 하나에 그대로 앉아 있고, 핀은 건물 위의 점에 서되 지도 가장자리(왼쪽·오른쪽·위 4px, 아래 2px)
//    안쪽으로만 당겨져 있다. 그릴 때 가장자리 안쪽으로 당기는 일(placeLabels)이 제자리에 선 말풍선을 옮기지 않는다는 것도 이것으로 본다.
//  · 그려진 줄기는 건물 위의 점에서 시작해 말풍선의 가장 가까운 가장자리에서 끝난다(assertStem).
const controlsAt = size => [size[0] - 56, size[1] - 160, 44, 148];
// 자리 표에서, 이름 든 말풍선(110×36)의 한가운데가 건물 위의 점에서 떨어질 수 있는 거리를 모두 뽑는다: 건물 위(띄우는 높이 × 옆으로 미는 정도)와 건물 양옆.
const seatOffsets = (() => {
  const [lifts, shifts, [reach]] = script.match(/const LIFTS = \[([^\]]+)\], SHIFTS = \[([^\]]+)\], REACH = (\d+),/).slice(1).map(part => part.split(",").map(Number));
  return [...lifts.flatMap(lift => shifts.map(shift => [shift * 110, -lift - 18])), [-reach - 55, 0], [reach + 55, 0]];
})();
function assertTidy(app, size, label, blocks = []) {
  const boxes = app.bubbles().filter(button => !button.classes.has("off")).map(button => {
    const [x, y] = numbers(button), pin = button.classes.has("compact"), w = pin ? 32 : 110, h = pin ? 32 : 36, [px, py] = pointOf(button);
    // 말풍선이 점 위에 있으면 줄기는 세로, 옆에 있으면 가로다. 핀에는 줄기가 없다.
    const stem = pin ? null : py >= y + h ? [px - 1, y + h, 2, py - (y + h)] : px <= x ? [px, py - 1, x - px, 2] : [x + w, py - 1, px - (x + w), 2];
    const what = `${nameOf(button)}${pin ? " 핀" : " 말풍선"}`, count = part => Number(/\d+/.exec(button.all(`campus-map-bubble-${part}`)[0]?.textContent ?? "")?.[0] ?? 0);
    if (pin) assert.ok(Math.abs(x - Math.max(4, Math.min(size[0] - 36, px - 16))) < 0.2 && Math.abs(y - Math.max(4, Math.min(size[1] - 34, py - 16))) < 0.2, `${label}: ${what}이 건물 위의 점(${px.toFixed(1)}, ${py.toFixed(1)})에 서 있지 않다 (${x}, ${y})`);
    else {
      assert.ok(seatOffsets.some(seat => apart(seat, offsetOf(button)) < 0.2), `${label}: ${what}이 자리 표에 없는 자리에 있다 (점에서 ${offsetOf(button).map(value => value.toFixed(1)).join(", ")})`);
      assertStem(button, w, h, `${label}: ${what}`);
    }
    // rank: 자리를 고르는 순서를 가르는 값(고른 건물인가, 공지 수, 장소 수). 말풍선에 적힌 수에서 읽는다.
    return { name: nameOf(button), pin, x, y, w, h, stem, rect: [x, y, w, h], point: [px - 6, py - 6, 12, 12], what, rank: [button.classes.has("selected") ? 1 : 0, count("news"), count("count")] };
  });
  const ahead = (p, q) => { const at = p.rank.findIndex((value, index) => value !== q.rank[index]); return at >= 0 && p.rank[at] > q.rank[at]; };
  for (const box of boxes) assert.ok(box.x >= 4 && box.y >= 4 && box.x + box.w <= size[0] - 4 && box.y + box.h <= size[1] - 2, `${label}: ${box.name} 말풍선이 지도 자리 안에 있다`);
  // 자리는 0.1px 단위로 적히므로 그만큼(0.3px)은 봐준다: gap만큼 떨어져 있어야 할 둘이 그보다 0.3px 넘게 가까우면 닿은 것이다.
  const near = (r, p, gap) => r[0] < p[0] + p[2] + gap - 0.3 && r[0] + r[2] + gap - 0.3 > p[0] && r[1] < p[1] + p[3] + gap - 0.3 && r[1] + r[3] + gap - 0.3 > p[1];
  for (const a of boxes) {
    for (const block of [controlsAt(size), ...blocks]) {
      assert.ok(!near(a.rect, block, 4), `${label}: ${a.what}이 지도 단추나 알림 줄에 닿는다 (${a.rect.join(", ")})`);
      if (a.stem) assert.ok(!near(a.stem, block, 0), `${label}: ${a.name}의 줄기가 지도 단추나 알림 줄에 닿는다`);
    }
    for (const b of boxes) {
      if (a === b) continue;
      if (!(a.pin && b.pin)) assert.ok(!near(a.rect, b.rect, 4), `${label}: ${a.what}과 ${b.what} 사이가 4px이 안 된다`);
      if (!a.pin) assert.ok(!near(a.rect, b.point, 4), `${label}: ${a.what}이 ${b.name} 건물 위의 점에 닿는다`);
      if (a.stem) assert.ok(!near(a.stem, b.point, 0), `${label}: ${a.name}의 줄기가 ${b.name} 건물 위의 점에 닿는다`);
      if (!b.stem) continue;
      assert.ok(!near(a.rect, b.stem, 0), `${label}: ${a.what}이 ${b.name}의 줄기를 덮는다`);
      if (ahead(b, a)) assert.ok(!near(a.rect, b.stem, 4), `${label}: ${a.what}이 먼저 자리를 고른 ${b.name}의 줄기에서 4px이 안 된다`);
      if (a.stem) assert.ok(!near(a.stem, b.stem, 0), `${label}: ${a.name}와 ${b.name}의 줄기가 닿는다`);
    }
  }
  return boxes;
}
// 보이는 이름표(말풍선이 없는 건물의 이름 글자).
const tags = app => app.node("labels").all("campus-map-name").filter(node => !node.classes.has("off"));

test("돌리거나 확대한 뒤 처음 보기로 돌아오면 말풍선도 처음과 같은 자리에 같은 모양으로 선다", async () => {
  // 전에는 말풍선이 지난 장에 앉았던 자리를 늘 먼저 다시 골라, 돌아온 길에 따라 처음과 다른 자리에 서거나 이름 든 말풍선이 숫자 핀으로(또는 그 반대로) 남았다.
  const keys = ["ArrowLeft", "ArrowLeft", "ArrowRight", "ArrowRight", "ArrowUp", "ArrowDown", "+", "-"];
  for (const size of [[1034, 480], [800, 400], [633, 338], [336, 340]]) for (const reduced of [false, true]) {
    const app = await mapPage({ routes: liveLike(), size, reduced });
    rest(app);
    const canvas = app.node("canvas"), first = seating(app), random = dice(size[0] * 2 + (reduced ? 1 : 0));
    const at = step => `${size.join("×")}${reduced ? ", 동작 줄이기" : ""}: ${step}`;
    let stirred = 0;
    for (let round = 0; round < 9; round++) {
      if (round % 3 === 0) {
        // 마우스로 끌어 돌리고 기울인다.
        let x = 100, y = 100;
        const steps = 3 + Math.floor(random() * 12), dx = (random() < 0.5 ? -1 : 1) * (15 + random() * 30), dy = (random() - 0.5) * 16;
        canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: x, clientY: y });
        for (let step = 0; step < steps; step++) { x += dx; y += dy; canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: x, clientY: y }); app.frame(1 / 60); }
        canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: x, clientY: y });
      } else if (round % 3 === 1) {
        // 방향키와 확대·축소 키를 여러 번 누른다. 장 사이에 여러 번 누르기도 한다.
        const presses = 2 + Math.floor(random() * 12);
        for (let press = 0; press < presses; press++) { canvas.fire("keydown", { key: keys[Math.floor(random() * keys.length)] }); if (random() < 0.5) app.frame(1 / 60); }
      } else {
        // 확대·축소 버튼을 누르고 조금 돌린다.
        const presses = 1 + Math.floor(random() * 3);
        for (let press = 0; press < presses; press++) app.node(random() < 0.7 ? "zoom-in" : "zoom-out").click();
        canvas.fire("keydown", { key: random() < 0.5 ? "ArrowLeft" : "ArrowRight" });
      }
      rest(app);
      // 돌려 놓은 화면에서도 말풍선과 줄기는 겹치지 않는다.
      assertTidy(app, size, at(`${round + 1}번째로 돌린 화면`));
      if (seating(app).join() !== first.join()) stirred++;
      // 처음 보기 버튼과 0 키를 번갈아 쓴다.
      if (round % 2) canvas.fire("keydown", { key: "0" }); else app.node("reset").click();
      rest(app);
      assert.deepEqual(seating(app), first, at(`${round + 1}번째로 돌아온 뒤`));
      assert.equal(app.frames.length, 0, at("다 돌아오면 그리기를 예약하지 않는다"));
    }
    // 누른 키가 서로 지워지면(- 다음 +) 카메라가 처음 보기 그대로이고 말풍선 자리도 그대로다. 아홉 번 가운데 그런 때가 한 번 있는 순서가 있다.
    assert.ok(stirred >= 8, at(`돌리면 말풍선 자리가 바뀐다 (${stirred}/9)`));
    // 건물 안내를 닫아도(닫으면 처음 보기로 돌아간다), 안내가 열린 채 돌리다가 처음 보기를 눌러도 같다.
    const open = () => { app.bubbles().find(button => !button.classes.has("off")).click(); rest(app); assert.equal(app.node("sheet").hidden, false); };
    assert.equal(tags(app).length, 0, at("처음 보기에는 이름표가 없다"));
    open();
    // 건물로 다가간 화면에는 말풍선이 없는 건물의 이름표가 보인다. 닫으면 처음 보기로 돌아가는 첫 장부터 이름표는 없고, 돌아온 뒤에도 없다.
    assert.ok(tags(app).length > 0, at("다가간 화면에는 이름표가 보인다"));
    app.root.fire("keydown", { key: "Escape" });
    app.frame(1 / 60);
    assert.equal(tags(app).length, 0, at("건물 안내를 닫자마자"));
    rest(app);
    assert.deepEqual(seating(app), first, at("건물 안내를 닫은 뒤"));
    assert.equal(tags(app).length, 0, at("건물 안내를 닫고 돌아온 뒤"));
    open(); canvas.fire("keydown", { key: "ArrowLeft" }); rest(app); app.node("reset").click(); rest(app);
    assert.equal(app.node("sheet").hidden, true);
    assert.deepEqual(seating(app), first, at("건물 안내가 열린 채 처음 보기를 누른 뒤"));
    assert.equal(tags(app).length, 0, at("건물 안내가 열린 채 처음 보기를 누른 뒤"));
  }
  // 화소 비율이 높거나(휴대전화, 확대한 브라우저) 지도 크기가 소수점으로 떨어지는 화면에서도 같다.
  for (const [size, pixelRatio] of [[[673.6, 470.4], 1.25], [[335.33, 339.5], 2.625]]) {
    const still = await mapPage({ routes: liveLike(), size, reduced: true, pixelRatio }), at = step => `${size.join("×")}, 화소 비율 ${pixelRatio}: ${step}`;
    const app = await mapPage({ routes: liveLike(), size, pixelRatio });
    rest(app);
    assert.deepEqual(seating(app), seating(still), at("처음 도는 움직임을 거친 화면"));
    for (const key of [...Array(26).fill("ArrowLeft"), "+"]) app.node("canvas").fire("keydown", { key });
    rest(app);
    assert.notDeepEqual(seating(app), seating(still), at("돌려 놓은 화면"));
    app.node("reset").click(); rest(app);
    assert.deepEqual(seating(app), seating(still), at("돌아온 뒤"));
  }
  // 처음 보기로 돌아온 지도를 끌어 옮겼다가(Shift를 누른 채 끌기) 다시 처음 보기를 눌러도 처음 그대로다. 돌아온 카메라가 처음 보기의 '보는 곳' 값을
  // 베끼지 않고 함께 쓰면, 끌어 옮길 때 처음 보기까지 따라 옮겨져 그다음부터는 옮긴 자리로 돌아온다(움직임이 있을 때와 동작 줄이기에서 그 값을 넘기는 곳이 다르다).
  for (const reduced of [false, true]) {
    const app = await mapPage({ routes: liveLike(), size: [1034, 480], reduced }), canvas = app.node("canvas"), at = step => `${reduced ? "동작 줄이기, " : ""}${step}`;
    rest(app);
    const first = seating(app);
    canvas.fire("keydown", { key: "ArrowLeft" }); rest(app);
    app.node("reset").click(); rest(app);
    assert.deepEqual(seating(app), first, at("돌렸다가 돌아온 뒤"));
    canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
    canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 65, clientY: 35, shiftKey: true });
    canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: 65, clientY: 35 });
    rest(app);
    assert.notDeepEqual(seating(app), first, at("끌어 옮긴 화면"));
    app.node("reset").click(); rest(app);
    assert.deepEqual(seating(app), first, at("끌어 옮겼다가 돌아온 뒤"));
  }
});

test("처음 도는 움직임을 거쳤든 바로 제자리에 놓았든, 공지가 언제 왔든 처음 보기의 말풍선 자리는 같다", async () => {
  // 처음 보기의 배치는 그 화면(지도 크기, 말풍선, 가리는 것)만으로 정해진다. 전에는 도는 동안 앉았던 자리가 남아, 같은 화면인데도 움직임을 줄인 화면과 달랐다.
  for (const size of [[1034, 480], [800, 400], [633, 338], [336, 340]]) {
    const at = step => `${size.join("×")}: ${step}`;
    const still = await mapPage({ routes: liveLike(), size, reduced: true });
    assert.equal(still.frames.length, 0);
    const base = seating(still);
    assertTidy(still, size, at("바로 놓은 화면"));
    const moving = await mapPage({ routes: liveLike(), size });
    assert.equal(moving.frames.length, 1, "처음 도는 움직임이 있다");
    // 도는 동안 말풍선은 처음 보기의 자리에 앉은 채 건물을 따라간다: 모양(이름 · 핀)이 처음 보기와 같고, 건물 위의 점에서 떨어진 거리도 그대로다.
    // 전에는 도는 장마다 자리를 다시 골라 이름과 핀 사이를 오갔다. 지도 가장자리에 붙여 둔 말풍선(아래 검사)은 거리를 견주지 않는다.
    const homeShape = new Map(still.bubbles().map(button => [nameOf(button), shapeOf(button)])), homeOffset = new Map(still.bubbles().filter(button => shapeOf(button) === "이름").map(button => [nameOf(button), offsetOf(button)]));
    let turning = 0, followed = 0;
    do {
      for (const button of moving.bubbles().filter(button => !button.classes.has("off"))) {
        const name = nameOf(button), [x, y] = numbers(button);
        assert.equal(shapeOf(button), homeShape.get(name), at(`도는 ${turning}번째 장의 ${name}`));
        if (shapeOf(button) !== "이름" || x < 4.2 || y < 4.2 || x > size[0] - 114.2 || y > size[1] - 38.2) continue;
        assert.ok(apart(offsetOf(button), homeOffset.get(name)) < 0.3, at(`도는 ${turning}번째 장의 ${name}: 처음 보기의 자리에서 ${apart(offsetOf(button), homeOffset.get(name)).toFixed(1)}px`));
        followed++;
      }
      turning++;
    } while (moving.frame(1 / 60) && turning < 2000);
    assert.ok(turning > 100 && followed > turning, at(`도는 동안 ${turning}장, 견준 말풍선 ${followed}개`));
    assert.deepEqual(seating(moving), base, at("처음 도는 움직임을 거친 화면"));
    const soft = await mapPage({ routes: liveLike(), size, renderer: "Fictional SwiftShader Device" });
    assert.deepEqual(seating(soft), base, at("CPU로 그리는 화면"));
    // 공지가 처음 도는 움직임 도중에(90장 뒤) 오거나 다 돈 뒤에 온다. 말풍선은 그때 새로 만든다.
    for (const after of [90, 2000]) {
      let release;
      const routes = liveLike(), answer = routes.notices;
      routes.notices = new Promise(resolve => { release = () => resolve(answer); });
      const late = await mapPage({ routes, size });
      for (let turn = 0; turn < after && late.frame(1 / 60); turn++);
      assert.equal(late.bubbles().length, 7, "공지가 오기 전에는 장소가 붙은 건물만 있다");
      release(); await late.settle(); rest(late);
      assert.equal(late.bubbles().length, 9);
      assert.deepEqual(seating(late), base, at(after === 90 ? "공지가 도는 도중에 온 화면" : "공지가 다 돈 뒤에 온 화면"));
    }
  }
  // 처음 도는 도중에 지도 크기가 바뀌면 새 크기의 처음 보기로 마저 돌고, 새 크기로 바로 연 화면과 같은 배치로 끝난다.
  // 도는 움직임은 처음부터 다시 하지 않고 남은 만큼만 이어진다(창 크기를 끄는 동안 크기 알림이 이어서 오면, 다시 시작하는 움직임은 끝나지 않는다).
  for (const [from, to] of [[[1034, 480], [674, 471]], [[336, 340], [866, 442]]]) {
    const still = await mapPage({ routes: liveLike(), size: to, reduced: true }), at = step => `처음 도는 도중에 ${from.join("×")}에서 ${to.join("×")}로 바뀐 화면: ${step}`;
    const whole = rest(await mapPage({ routes: liveLike(), size: from }));
    const app = await mapPage({ routes: liveLike(), size: from });
    for (let turn = 0; turn < 10; turn++) app.frame(1 / 60);
    app.state.size = to;
    for (const watcher of app.watchers.resize) watcher.callback([]);
    const left = rest(app);
    assert.ok(left > 100 && Math.abs(10 + left - whole) <= 2, at(`도는 움직임은 남은 만큼만 이어진다 (열 장 뒤에 크기가 바뀌고 ${left}장, 크기가 그대로이면 모두 ${whole}장)`));
    assert.deepEqual(seating(app), seating(still), at("끝난 배치"));
    assert.ok(app.bubbles().every((button, index) => apart(pointOf(button), pointOf(still.bubbles()[index])) < 0.01), at("카메라는 새 크기의 처음 보기에 선다"));
  }
});

test("처음 보기로 돌아가는 동안 말풍선은 가는 길의 화면에서 자리를 다시 고르지 않고 처음 보기의 자리로 곧장 미끄러져 간다", async () => {
  // 전에는 돌아가는 장마다 자리를 다시 골라, 말풍선이 이 자리 저 자리로 옮겨 다니거나 이름과 핀 사이를 오가다가 카메라가 선 뒤에야 제자리를 찾아갔다.
  for (const size of [[1034, 480], [633, 338]]) {
    const app = await mapPage({ routes: liveLike(), size });
    rest(app);
    const canvas = app.node("canvas"), first = seating(app);
    for (const key of ["ArrowLeft", "ArrowLeft", "ArrowLeft", "ArrowLeft", "ArrowUp", "+"]) canvas.fire("keydown", { key });
    rest(app);
    app.node("reset").click();
    // 장마다 말풍선의 모양과 자리(건물 위의 점에서 떨어진 거리), 건물 위의 점을 적는다.
    const log = [];
    while (app.frame(1 / 60) && log.length < 600) log.push(new Map(app.bubbles().filter(button => !button.classes.has("off")).map(button => [button, { shape: shapeOf(button), offset: offsetOf(button), point: pointOf(button) }])));
    assert.deepEqual(seating(app), first);
    assert.ok(log.length * (1 / 60) < 1.5, `돌아가는 데 ${(log.length / 60).toFixed(2)}초`);
    // 돌아가는 내내 보인 말풍선만 본다(화면 밖에 있다가 들어오는 말풍선은 들어온 자리에서 나타난다).
    const whole = app.bubbles().filter(button => log.every(frame => frame.has(button)));
    assert.ok(whole.length >= 6, `${size.join("×")}: 내내 보인 말풍선 ${whole.length}개`);
    let moved = 0;
    for (const button of whole) {
      const steps = log.map(frame => frame.get(button)), end = steps.at(-1), label = `${size.join("×")} ${nameOf(button)}`;
      // 돌아가기 시작한 첫 장부터 끝 모양이다(이름과 핀 사이를 오가지 않는다).
      assert.deepEqual([...new Set(steps.map(step => step.shape))], [end.shape], label);
      // 간 길의 길이가 처음과 끝 사이의 곧은 거리와 같다(왔다 갔다 하지 않는다). 자리는 0.1px 단위로 적히므로 그만큼의 차이는 둔다.
      let path = 0;
      for (let index = 1; index < steps.length; index++) path += apart(steps[index].offset, steps[index - 1].offset);
      const straight = apart(steps[0].offset, end.offset);
      assert.ok(path < straight + 3, `${label}: 간 길 ${path.toFixed(1)}px / 곧은 거리 ${straight.toFixed(1)}px`);
      if (straight > 5) moved++;
      // 카메라가 선 장에는 말풍선도 제자리에 거의 닿아 있다.
      const arrived = steps.find(step => apart(step.point, end.point) < 0.2);
      assert.ok(apart(arrived.offset, end.offset) < 5, `${label}: 카메라가 섰을 때 ${apart(arrived.offset, end.offset).toFixed(1)}px 남음`);
    }
    assert.ok(moved > 0, `${size.join("×")}: 자리를 옮겨 간 말풍선이 있다`);
  }
  // 돌려 둔 화면에서 앉을 자리가 없어 숨어 있던 말풍선은 돌아가기 시작한 첫 장부터 처음 보기의 모양으로 건물 위의 제자리에 바로 나타난다. 숨기 전에 앉았던 자리에서부터
  // 미끄러져 오지 않는다. 633×338 지도를 쉬어 가며 네 번 확대하면, 학생회관과 도서관의 말풍선은 이름 든 말풍선으로 앉아 있다가 숨는다(건물 위의 점이 지도 단추 자리에 와서
  // 핀도 세우지 못한다). 둘 다 처음 보기에서는 핀이다.
  const box = [633, 338], home = await mapPage({ routes: liveLike(), size: box, reduced: true }), zoomed = await mapPage({ routes: liveLike(), size: box });
  rest(home); rest(zoomed);
  const back = ["학생회관", "도서관"].map(name => [name, zoomed.bubble(name), home.bubble(name)]);
  for (let press = 0; press < 3; press++) { zoomed.node("canvas").fire("keydown", { key: "+" }); rest(zoomed); }
  assert.deepEqual(back.map(([, button]) => shapeOf(button)), ["이름", "이름"], "세 번 확대한 화면");
  zoomed.node("canvas").fire("keydown", { key: "+" }); rest(zoomed);
  assert.deepEqual(back.map(([, button]) => shapeOf(button)), ["숨김", "숨김"], "네 번 확대한 화면");
  assert.deepEqual(back.map(([, , there]) => shapeOf(there)), ["핀", "핀"], "처음 보기");
  zoomed.node("reset").click();
  for (let turn = 1; turn <= 4; turn++) {
    zoomed.frame(1 / 60);
    for (const [name, button, there] of back) {
      assert.ok(shapeOf(button) === "핀" && apart(offsetOf(button), offsetOf(there)) < 0.2, `돌아가기 시작한 ${turn}번째 장의 ${name}: ${shapeOf(button)}${button.classes.has("off") ? "" : `, 제자리에서 ${apart(offsetOf(button), offsetOf(there)).toFixed(1)}px`}`);
    }
  }
  // 보이던 말풍선은 모양이 바뀌어도(숫자 핀 → 이름) 서 있던 데서 새 자리로 미끄러져 간다. '지금 그리는 자리'를 버리는 것은 숨어 있던 말풍선뿐이다.
  // 모양이 바뀔 때도 버리면 돌아가기를 누른 다음 장에 새 자리 곁에서 불쑥 나타난다(작업자가 그렇게 바꿔 잰 값: 서 있던 데서 약 150px 떨어진 곳).
  const pinned = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(pinned);
  for (let turn = 0; turn < 6; turn++) pinned.node("canvas").fire("keydown", { key: "ArrowLeft" });
  rest(pinned);
  const middle = button => { const [x, y] = numbers(button), pin = shapeOf(button) === "핀"; return [x + (pin ? 16 : 55), y + (pin ? 16 : 18)]; };
  const library = pinned.bubble("도서관"), stood = middle(library);
  assert.equal(shapeOf(library), "핀", "돌려 놓은 화면에서 도서관은 숫자 핀이다");
  pinned.node("reset").click();
  pinned.frame(1 / 60);
  assert.ok(shapeOf(library) === "이름" && apart(middle(library), stood) < 40, `돌아가기 시작한 첫 장의 도서관: ${shapeOf(library)}, 서 있던 데서 ${apart(middle(library), stood).toFixed(1)}px`);
  rest(pinned);
  assert.ok(apart(middle(library), stood) > 100, "처음 보기의 자리는 서 있던 데서 멀다(그래서 위의 확인이 뜻을 가진다)");
  // 거꾸로 이름에서 숫자 핀으로 바뀌는 말풍선도 서 있던 데서 미끄러져 간다(건물 위의 점에서 본 자리로 견준다).
  const shrunk = await mapPage({ routes: liveLike(), size: [633, 338] });
  rest(shrunk);
  for (let turn = 0; turn < 2; turn++) shrunk.node("canvas").fire("keydown", { key: "ArrowLeft" });
  rest(shrunk);
  const offset = button => { const [x, y] = middle(button), [px, py] = pointOf(button); return [x - px, y - py]; };
  const wide = shrunk.bubbles().filter(button => shapeOf(button) === "이름").map(button => [button, offset(button)]);
  shrunk.node("reset").click();
  shrunk.frame(1 / 60);
  const turned = wide.filter(([button]) => shapeOf(button) === "핀");
  assert.ok(turned.length > 0, "이름에서 숫자 핀으로 바뀌는 말풍선이 있다");
  for (const [button, from] of turned) assert.ok(apart(offset(button), from) < 40, "이름에서 숫자 핀으로 바뀌어도 서 있던 데서 미끄러져 간다");
});

test("처음 보기에서 지도를 조금 움직이면 앉을 수 있는 말풍선은 처음 보기의 자리를 지킨다", async () => {
  // 처음 보기를 벗어나면 다시 장마다 자리를 고르되 지난 장의 자리를 먼저 살핀다. 처음 보기에서 앉았던 자리도 지난 장의 자리다.
  // 그래야 지도를 건드리자마자 말풍선들이 한꺼번에 다른 자리로 옮겨 가지 않는다. 지난 자리를 살피지 않으면 아래 화면들에서 자리를 지키는 말풍선이 절반쯤으로 준다
  // (작업자가 그 규칙을 빼고 잰 값: 6 → 3, 8 → 5, 5 → 0). 아래 수는 지금 지키는 수 그대로다. 하나라도 줄면 실패한다.
  const moves = [[[633, 338], ["+"], 6], [[674, 471], ["ArrowLeft", "ArrowUp"], 8], [[674, 471], ["ArrowRight", "ArrowRight", "ArrowRight", "ArrowRight"], 5]];
  for (const [size, keys, least] of moves) {
    const app = await mapPage({ routes: liveLike(), size });
    rest(app);
    const home = new Map(app.bubbles().filter(button => shapeOf(button) === "이름").map(button => [button, offsetOf(button)]));
    for (const key of keys) app.node("canvas").fire("keydown", { key });
    rest(app);
    const kept = [...home].filter(([button, offset]) => shapeOf(button) === "이름" && apart(offsetOf(button), offset) < 0.3).length;
    assert.ok(kept >= least, `${size.join("×")}, ${keys.join(" ")}: 처음 보기의 자리를 지킨 말풍선 ${kept}/${home.size}`);
    assertTidy(app, size, `${size.join("×")}, ${keys.join(" ")}`);
  }
});

test("말풍선은 처음 보기로 가는 동안에도 손으로 돌리는 동안에도 지도 자리 밖으로 나가 잘리지 않는다", async () => {
  // 말풍선은 건물을 따라가며 새 자리(건물 위의 점에서 떨어진 거리)로 미끄러진다. 처음 보기로 가는 동안에는 그 자리가 처음 보기에서 고른 자리라, 카메라가 아직
  // 멀리 있으면 지도 가장자리를 넘을 수 있다. 넘으면 가장자리에서 잘려 보이므로 가장자리 안쪽에 붙여 그린다. 줄기는 붙여 그린 말풍선에서 건물 위의 점까지 긋는다.
  // 건물이 화면 밖에 있는 말풍선은 가는 동안에도 보이지 않는다. 가장자리에 붙여 둔 채 떠 있지 않는다.
  const shown = app => app.bubbles().filter(button => !button.classes.has("off"));
  const inside = (app, size, at) => {
    for (const button of shown(app)) {
      const [x, y] = numbers(button), pin = button.classes.has("compact"), w = pin ? 32 : 110, h = pin ? 32 : 36, [px, py] = pointOf(button), label = `${size.join("×")}, ${at}: ${nameOf(button)}`;
      assert.ok(x >= 4 && y >= 4 && x + w <= size[0] - 4 && y + h <= size[1] - 2, `${label} (${x}, ${y})`);
      assert.ok(px > 7.8 && px < size[0] - 7.8 && py > 7.8 && py < size[1] + 24.2, `${label}의 건물이 화면 밖에 있다 (${px.toFixed(1)}, ${py.toFixed(1)})`);
      if (!pin) assertStem(button, w, h, label);
    }
  };
  // 왼쪽으로 돌린 뒤에는 말풍선이 오른쪽·위·아래 가장자리를, 오른쪽으로 돌려 확대한 뒤에는 왼쪽 가장자리를 넘으려 한다.
  const stirs = { "13번 돌린 뒤": Array(13).fill("ArrowLeft"), "26번 돌린 뒤": Array(26).fill("ArrowLeft"), "크게 확대한 뒤": Array(6).fill("+"), "확대하고 13번 돌린 뒤": [...Array(6).fill("+"), ...Array(13).fill("ArrowLeft")], "오른쪽으로 돌려 확대한 뒤": [...Array(13).fill("ArrowRight"), ...Array(4).fill("+")] };
  for (const size of [[674, 471], [480, 340]]) for (const [stir, keys] of Object.entries(stirs)) {
    const app = await mapPage({ routes: liveLike(), size });
    rest(app);
    const first = seating(app), atHome = shown(app).length, zoomed = stir === "크게 확대한 뒤";
    for (const key of keys) app.node("canvas").fire("keydown", { key });
    rest(app);
    if (zoomed) assert.ok(shown(app).length < atHome - 2, `${size.join("×")}: 확대한 화면에는 건물 몇 곳만 보인다(${shown(app).length}/${atHome})`);
    app.node("reset").click();
    let frames = 0, whole = null;
    do {
      inside(app, size, `${stir} ${frames}번째 장`);
      // 화면에 들어온 건물의 말풍선이 모두 나타난 첫 장에 본관의 점이 어디 있었는지 적어 둔다.
      if (frames && !whole && shown(app).length === atHome) whole = pointOf(app.bubble("본관"));
      frames++;
    } while (app.frame(1 / 60) && frames < 600);
    assert.ok(frames > 20, `${frames}장`);
    assert.deepEqual(seating(app), first);
    // 건물이 화면에 들어온 말풍선은 카메라가 다 가서 서기를 기다리지 않고, 가는 길에 그 자리에서 나타난다.
    if (zoomed) assert.ok(apart(pointOf(app.bubble("본관")), whole) > 20, `${size.join("×")}: 말풍선이 모두 나타난 장에 카메라는 아직 ${apart(pointOf(app.bubble("본관")), whole).toFixed(0)}px 남았다`);
  }
  // 손으로 돌리는 동안에도 같다. 자리를 옮겨 가던 말풍선이 건물과 함께 가장자리로 밀려나면 그 안쪽에 붙여 그린다(전에는 잘려 보였다).
  for (const size of [[674, 471], [480, 340]]) for (const key of ["ArrowLeft", "ArrowRight"]) {
    const app = await mapPage({ routes: liveLike(), size });
    rest(app);
    for (let press = 0; press < 40; press++) { app.node("canvas").fire("keydown", { key }); app.frame(1 / 60); inside(app, size, `${key}를 ${press + 1}번 누른 장`); }
  }
  // 처음 도는 동안에도 같다. 건물이 붐비는 좁은 지도(가상 장소를 하나씩 붙인 아홉 건물, 480×340)에서는 도는 동안 처음 보기의 자리가 가장자리를 넘는다.
  const nine = [...new Set(mapData.buildings.map(building => building.name))].filter(Boolean).slice(3, 12);
  const crowd = await mapPage({ routes: { places: { pins: nine.map((building, index) => ({ building, places: [place(`e${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } }, size: [480, 340] });
  let turning = 0;
  do inside(crowd, [480, 340], `처음 도는 ${turning}번째 장`); while (crowd.frame(1 / 60) && ++turning < 600);
  assert.ok(turning > 100, `${turning}장`);
});

test("지도 크기가 바뀌면 처음 보기에 서 있던 지도는 그 크기의 처음 보기로 다시 맞추고, 돌리거나 확대해 둔 지도는 보던 시점을 지킨다", async () => {
  // 전에는 지도를 한 번이라도 누르거나 키를 누르면 '손댄 지도'로 쳐서, 크기가 바뀌어도 옛 크기에 맞춘 거리에 그대로 두었다. 끌지 않고 누르기만 했거나
  // 돌아오는 길에 키를 눌러 카메라가 처음 보기에 그대로 서 있어도 그랬다.
  // 지금은 카메라가 처음 보기에 서 있는지만 본다. 돌아오는 움직임은 어떻게 끝나든 처음 보기의 값에 정확히 서고, 확대했다가 같은 만큼 축소해 돌아온 지도도
  // 처음 보기에 선 지도다(곱했다가 나눈 값은 계산 끝자리가 어긋날 수 있어, 10억분의 1까지는 같다고 본다. 축소 단추는 확대 단추의 역수다).
  const big = [1034, 480], small = [336, 340];
  const large = seating(await mapPage({ routes: liveLike(), size: big, reduced: true })), want = seating(await mapPage({ routes: liveLike(), size: small, reduced: true }));
  const key = (app, name) => app.node("canvas").fire("keydown", { key: name });
  const far = app => { for (let turn = 0; turn < 30; turn++) key(app, "ArrowLeft"); key(app, "+"); rest(app); };
  const homeward = app => { far(app); app.node("reset").click(); app.frame(1 / 60); app.frame(1 / 60); key(app, "ArrowRight"); };
  const paths = {
    "지도를 톡 누르기만 한 뒤": app => { for (const type of ["pointerdown", "pointerup"]) app.node("canvas").fire(type, { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 }); },
    // 가까운 쪽으로 돌아오므로 방향 값은 처음 보기에서 한 바퀴만큼 어긋난 데로 간다. 움직임이 있든 없든(동작 줄이기) 닿으면 처음 보기의 값 그대로 놓는다.
    "반 바퀴 넘게 돌렸다가 처음 보기를 누른 뒤": app => { far(app); app.node("reset").click(); },
    "반 바퀴 넘게 돌렸다가 돌아오는 길에 방향키를 누른 뒤": homeward,
    "돌아오는 길에 방향키를 누르고 동작 줄이기를 켠 뒤": app => { homeward(app); app.state.reduced = true; for (const listener of app.media.get("(prefers-reduced-motion: reduce)").listeners) listener({ matches: true }); },
    "건물 안내를 닫고 돌아오는 길에 방향키를 누른 뒤": app => { app.bubbles().find(button => !button.classes.has("off")).click(); rest(app); app.root.fire("keydown", { key: "Escape" }); app.frame(1 / 60); key(app, "ArrowRight"); },
    // 돌아오는 길에는 확대 단추와 휠도 카메라를 붙잡지 못한다.
    "반 바퀴 넘게 돌렸다가 돌아오는 길에 확대 단추를 누른 뒤": app => { far(app); app.node("reset").click(); app.frame(1 / 60); app.frame(1 / 60); app.node("zoom-in").click(); },
    "반 바퀴 넘게 돌렸다가 돌아오는 길에 휠을 굴린 뒤": app => { far(app); app.node("reset").click(); app.frame(1 / 60); app.frame(1 / 60); app.node("canvas").fire("wheel", { deltaY: -120, ctrlKey: true }); },
    // 방향키로 돌렸다가 같은 만큼 되돌린 지도도 처음 보기에 선 지도다(더했다가 뺀 값도 계산 끝자리가 어긋날 수 있다).
    "방향키로 열 번 돌렸다가 열 번 되돌린 뒤": app => { for (const name of [...Array(10).fill("ArrowLeft"), ...Array(10).fill("ArrowRight"), "ArrowUp", "ArrowDown"]) key(app, name); },
    "키로 두 번 확대했다가 두 번 축소한 뒤": app => { for (const name of ["+", "+", "-", "-"]) key(app, name); },
    // = 키도 + 키와 같은 만큼 확대한다(Shift 없이 누른 + 자리).
    "= 키로 확대했다가 - 키로 축소한 뒤": app => { for (const name of ["=", "-"]) key(app, name); },
    "휠로 확대했다가 같은 만큼 축소한 뒤": app => { for (const deltaY of [-120, -120, 120, 120]) app.node("canvas").fire("wheel", { deltaY, ctrlKey: true }); },
    "단추로 확대했다가 축소한 뒤": app => { app.node("zoom-in").click(); app.node("zoom-out").click(); },
    "단추로 축소했다가 확대한 뒤": app => { app.node("zoom-out").click(); app.node("zoom-in").click(); },
    // 확대 단추는 거리를 4분의 3으로 줄인다. 한 번 누른 뒤 휠로 꼭 그만큼(3분의 4배) 물러나면 처음 보기다.
    "확대 단추를 누르고 휠로 3분의 4배 물러난 뒤": app => { app.node("zoom-in").click(); app.node("canvas").fire("wheel", { deltaY: Math.log(4 / 3) / 0.0012, ctrlKey: true }); },
    // 마우스로 끌어 여러 번에 나눠 기울였다가 같은 만큼 되돌린 지도도, 끌어 옮겼다가(Shift) 같은 만큼 되돌린 지도도 처음 보기에 선 지도다.
    // 나눠 더한 기울기는 합이 0이어도 계산 끝자리가 남고(1이 0.9999999999999999가 된다), 옮겼다 되돌린 '보는 곳'의 좌표도 그렇다(0에 가까운 좌표도 10억분의 1까지 같다고 본다).
    "끌어서 여러 번에 나눠 기울였다가 같은 만큼 되돌린 뒤": app => drag(app, [[0, 6], [0, -8], [0, 0], [0, -7], [0, -7], [0, 16]]),
    "끌어 옮겼다가 같은 만큼 되돌린 뒤": app => drag(app, [[40, 15], [-40, -15]], true),
  };
  // 마우스로 누른 채 차례로 끌고 뗀다(moves: 한 번에 끄는 거리들). shift를 주면 돌리지 않고 지도를 옮긴다.
  function drag(app, moves, shiftKey = false) {
    const canvas = app.node("canvas");
    let x = 5, y = 5;
    canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: x, clientY: y });
    for (const [dx, dy] of moves) { x += dx; y += dy; canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: x, clientY: y, shiftKey }); }
    canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: x, clientY: y });
  }
  const shrink = app => { app.state.size = small; for (const watcher of app.watchers.resize) watcher.callback([]); rest(app); };
  for (const [path, go] of Object.entries(paths)) for (const reduced of [false, true]) {
    const app = await mapPage({ routes: liveLike(), size: big, reduced }), label = `${path}${reduced ? " (동작 줄이기)" : ""}`;
    rest(app); go(app); rest(app);
    // 동작 줄이기에서는 돌아가는 길이 없다(바로 놓인다). 그때 누른 방향키·확대 단추·휠은 처음 보기에 선 지도를 돌리거나 확대해 놓으므로, 그 화면은 아래의 '돌려 둔 지도'와 같다.
    const turned = reduced && path.includes("돌아오는 길에");
    if (!turned) assert.deepEqual(seating(app), large, `${label}: 처음 보기에 서 있다`);
    shrink(app);
    if (turned) assert.notDeepEqual(seating(app), want, `${label}: 돌려 놓은 지도는 보던 시점을 지킨다`);
    else assert.deepEqual(seating(app), want, `${label}: 새 크기로 처음 연 화면과 같다`);
    assert.equal(app.frames.length, 0);
  }
  // 처음 보기에 서 있던 지도는 크기가 바뀐 바로 다음 장에 새 크기의 처음 보기에 서 있다. 그리로 미끄러져 가지 않는다(창 크기를 끄는 동안 지도가 뒤따라오며 흔들리지 않게).
  // 말풍선만 새 자리로 미끄러진다. 건물 위의 점은 카메라에만 달려 있으므로 그 점으로 견준다.
  const fresh = await mapPage({ routes: liveLike(), size: small, reduced: true }), snapped = await mapPage({ routes: liveLike(), size: big });
  rest(snapped);
  snapped.state.size = small;
  for (const watcher of snapped.watchers.resize) watcher.callback([]);
  snapped.frame(1 / 60);
  const both = snapped.bubbles().map((button, index) => [button, fresh.bubbles()[index]]).filter(pair => pair.every(button => !button.classes.has("off")));
  assert.ok(both.length >= 6 && both.every(([now, there]) => apart(pointOf(now), pointOf(there)) < 0.5), `크기가 바뀐 다음 장에 카메라는 새 크기의 처음 보기에 서 있다 (견준 건물 ${both.length}곳)`);
  assert.ok(rest(snapped) > 3, "말풍선은 새 자리로 미끄러져 간다");
  assert.deepEqual(seating(snapped), want);
  // 돌리거나, 기울이거나, 확대하거나, 옮겨 둔 지도는 전과 같이 보던 시점을 지킨다(처음 보기와 값이 하나만 달라도 처음 보기가 아니다).
  // 그 지도에서 처음 보기를 누르면 새 크기의 처음 보기로 간다.
  const changes = {
    "돌려 둔 지도": app => key(app, "ArrowLeft"), "기울여 둔 지도": app => key(app, "ArrowUp"), "확대해 둔 지도": app => key(app, "+"),
    "옮겨 둔 지도": app => {
      const canvas = app.node("canvas");
      canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 300, clientY: 200 });
      canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 340, clientY: 215, shiftKey: true });
      canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: 340, clientY: 215 });
    },
    // 지도를 누른 채 0 키로 처음 보기에 보냈다가 손을 떼지 않고 끌어 돌린 지도도 돌려 둔 지도다. 전에는 손대지 않은 지도로 쳐서 크기가 바뀌면 처음 보기로 되돌렸다.
    "누른 채 처음 보기로 보냈다가 끌어 돌린 지도": app => {
      const canvas = app.node("canvas");
      canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 300, clientY: 200 });
      key(app, "0"); rest(app);
      canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 360, clientY: 200 });
      canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: 360, clientY: 200 });
    },
  };
  for (const [what, change] of Object.entries(changes)) {
    const kept = await mapPage({ routes: liveLike(), size: big });
    rest(kept);
    const before = kept.bubbles().map(pointOf);
    change(kept); rest(kept);
    assert.ok(kept.bubbles().some((button, index) => !button.classes.has("off") && apart(pointOf(button), before[index]) > 3), `${what}: 카메라가 움직였다`);
    // 보던 시점을 지킨다: 카메라가 그대로이면 지도 크기가 바뀌어도 건물 위의 점은 지도 높이의 같은 비율 자리에 있다(가로 자리는 지도의 가로세로 비에 따라 달라진다).
    const share = () => new Map(kept.bubbles().filter(button => !button.classes.has("off")).map(button => [button, pointOf(button)[1] / kept.state.size[1]]));
    const held = share();
    shrink(kept);
    assert.notDeepEqual(seating(kept), want, what);
    const now = share(), both = [...held.keys()].filter(button => now.has(button));
    assert.ok(both.length >= 4 && both.every(button => Math.abs(now.get(button) - held.get(button)) * small[1] < 1), `${what}: 보던 시점이 달라졌다 (견준 건물 ${both.length}곳)`);
    kept.node("reset").click(); rest(kept);
    assert.deepEqual(seating(kept), want, `${what}에서 처음 보기를 누른 뒤`);
  }
  // 같다고 보는 것은 계산 끝자리의 차이까지다. 눈에 띄지 않을 만큼만 확대해 둔 지도(0.12%)도 처음 보기가 아니어서 보던 시점을 지킨다.
  const nudged = await mapPage({ routes: liveLike(), size: big, reduced: true });
  nudged.node("canvas").fire("wheel", { deltaY: -1, ctrlKey: true }); rest(nudged);
  shrink(nudged);
  assert.notDeepEqual(seating(nudged), want, "아주 조금 확대해 둔 지도");
});

test("처음 보기로 돌아가는 도중에 지도 크기가 바뀌거나 키를 누르거나 동작 줄이기를 켜도, 닿은 처음 보기의 말풍선은 그 화면을 처음 연 것과 같다", async () => {
  const turn = app => { for (const key of ["ArrowLeft", "ArrowLeft", "ArrowUp", "+"]) app.node("canvas").fire("keydown", { key }); rest(app); };
  // 크기가 바뀌면 새 크기의 처음 보기로 마저 간다. 전에는 옛 크기에 맞춘 거리에 가서 섰다. 폭이 좁아져 처음 보기의 거리가 늘어나는 크기(336×340)와
  // 거리가 그대로인 크기(800×400), 거꾸로 폭이 넓어져 거리가 줄어드는 쪽(336×340에서 1034×480으로)을 모두 본다. 가는 곳의 거리를 늘어날 때만(또는 줄어들 때만)
  // 고치면 한쪽에서는 옛 거리로 갔다가 끝에서 건너뛴다.
  for (const [from, size] of [[[1034, 480], [336, 340]], [[1034, 480], [800, 400]], [[336, 340], [1034, 480]]]) {
    const small = await mapPage({ routes: liveLike(), size, reduced: true });
    const resized = await mapPage({ routes: liveLike(), size: from });
    rest(resized); turn(resized);
    resized.node("reset").click();
    resized.frame(1 / 60); resized.frame(1 / 60);
    resized.state.size = size;
    for (const watcher of resized.watchers.resize) watcher.callback([]);
    // 장마다 보이는 말풍선의 건물 위의 점을 적는다(카메라가 움직이면 점이 움직인다).
    const trail = [];
    while (resized.frame(1 / 60) && trail.length < 2000) trail.push(new Map(resized.bubbles().filter(button => !button.classes.has("off")).map(button => [button, pointOf(button)])));
    assert.ok(trail.length > 5, "한 번에 건너뛰지 않고 마저 간다");
    assert.deepEqual(seating(resized), seating(small), `${size.join("×")}: 새 크기로 처음 연 화면과 같다`);
    assert.equal(resized.frames.length, 0);
    // 카메라는 새 크기의 처음 보기까지 느려지며 가서 선다. 옛 크기의 처음 보기로 갔다가 끝에서 건너뛰지 않는다: 서기 바로 앞 장들이 이미 끝 화면과 거의 같다.
    // 끝 화면과의 차이는, 보이는 말풍선이 끝 화면과 같으면 건물 위의 점이 가장 멀리 떨어진 거리이고 다르면 아직 먼 것으로 친다.
    // 말풍선이 미끄러지는 동안에는 적힌 자리가 0.1px씩 흔들리므로, 차이가 0.3px 아래로 든 첫 장을 카메라가 선 장으로 본다.
    const end = trail.at(-1);
    const away = frame => (frame.size === end.size && [...end.keys()].every(button => frame.has(button)) ? Math.max(...[...end].map(([button, point]) => apart(point, frame.get(button)))) : Infinity);
    const stopped = trail.findIndex(frame => away(frame) < 0.3);
    assert.ok(stopped > 5 && away(trail[stopped - 1]) < 2 && away(trail[stopped - 3]) < 6, `${size.join("×")}: 카메라가 서기 한 장 앞 ${away(trail[stopped - 1]).toFixed(1)}px, 세 장 앞 ${away(trail[stopped - 3]).toFixed(1)}px (${stopped}번째 장에 섬)`);
  }

  // 지도 칸의 크기는 그대로인데 크기 알림만 와도(창 크기가 바뀌면 지도 칸이 그대로여도 온다) 가던 길은 달라지지 않는다. 처음부터 다시 가지도, 거리를 건너뛰지도 않는다.
  {
    const plain = await mapPage({ routes: liveLike(), size: [1034, 480] }), noticed = await mapPage({ routes: liveLike(), size: [1034, 480] });
    for (const app of [plain, noticed]) { rest(app); turn(app); app.node("reset").click(); for (let frame = 0; frame < 5; frame++) app.frame(1 / 60); }
    for (const watcher of noticed.watchers.resize) watcher.callback([]);
    let frames = 0;
    while (plain.frame(1 / 60) + noticed.frame(1 / 60) > 0 && frames < 2000) assert.deepEqual(seating(noticed), seating(plain), `크기 알림 뒤 ${++frames}번째 장`);
    assert.ok(frames > 20, `${frames}장`);
  }
  const large = await mapPage({ routes: liveLike(), size: [1034, 480], reduced: true });
  // 가는 길에 누른 방향키는 카메라를 붙잡지 못한다(카메라는 그대로 처음 보기에 닿는다). 말풍선도 처음 그대로다.
  const keyed = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(keyed); turn(keyed);
  keyed.node("reset").click();
  keyed.frame(1 / 60); keyed.frame(1 / 60);
  keyed.node("canvas").fire("keydown", { key: "ArrowLeft" });
  rest(keyed);
  assert.deepEqual(seating(keyed), seating(large));
  // 가는 길에 동작 줄이기를 켜면 바로 처음 보기에 선다.
  const switched = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(switched); turn(switched);
  switched.node("reset").click();
  switched.frame(1 / 60); switched.frame(1 / 60);
  switched.state.reduced = true;
  for (const listener of switched.media.get("(prefers-reduced-motion: reduce)").listeners) listener({ matches: true });
  assert.equal(switched.frame(), 1);
  assert.equal(switched.frames.length, 0, "한 장으로 끝난다");
  assert.deepEqual(seating(switched), seating(large));
  // 가는 길에 지도를 눌러 붙잡으면 카메라는 그 자리에 서고, 말풍선은 선 화면에 맞게 겹치지 않는 자리로 옮겨 앉는다. 다시 처음 보기를 누르면 처음 그대로다.
  const held = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(held); turn(held);
  held.node("reset").click();
  for (let frame = 0; frame < 8; frame++) held.frame(1 / 60);
  held.node("canvas").fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
  held.node("canvas").fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
  const stopped = held.bubbles().map(pointOf);
  rest(held);
  assert.ok(held.bubbles().every((button, index) => apart(pointOf(button), stopped[index]) < 0.2), "카메라가 멈췄다");
  assert.notDeepEqual(seating(held), seating(large));
  assertTidy(held, [1034, 480], "붙잡은 화면");
  held.node("reset").click(); rest(held);
  assert.deepEqual(seating(held), seating(large));
  // 가는 길에 그래픽 장치를 잃었다가 되찾거나(WebGL context), 지도가 화면 밖으로 나갔다 돌아와도 마저 가서 처음 그대로 선다.
  const lost = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(lost); turn(lost);
  lost.node("reset").click();
  lost.frame(1 / 60); lost.frame(1 / 60);
  lost.node("canvas").fire("webglcontextlost");
  assert.equal(lost.frames.length, 0, "잃은 동안에는 그리지 않는다");
  lost.node("canvas").fire("webglcontextrestored");
  assert.ok(rest(lost) > 5, "되찾으면 마저 간다");
  assert.deepEqual(seating(lost), seating(large));
  const away = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(away); turn(away);
  away.node("reset").click();
  away.frame(1 / 60); away.frame(1 / 60);
  await away.see(false);
  assert.equal(away.frames.length, 0);
  await away.see(true);
  assert.ok(rest(away) > 5);
  assert.deepEqual(seating(away), seating(large));
  // 끌어 옮겨 둔(Shift) 지도가 돌아가는 도중에 크기 알림이 와도, 가는 곳은 거리만 새 크기에 맞추고 보는 곳은 건드리지 않는다.
  // 보는 곳까지 그 자리에서 다시 잡으면 길의 끝에서 지도가 통째로 건너뛴다(작업자가 그렇게 바꿔 잰 값: 마지막 장에 건물의 점이 약 170px).
  // 느려지며 닿는 길이므로, 알림 뒤로는 어느 장에서도 건물의 점이 앞 장보다 더 멀리 움직이지 않는다.
  for (const size of [[1034, 480], [866, 442]]) {
    const moved = await mapPage({ routes: liveLike(), size: [1034, 480] }), canvas = moved.node("canvas");
    rest(moved);
    canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 300, clientY: 200 });
    canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 520, clientY: 300, shiftKey: true });
    canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: 520, clientY: 300 });
    rest(moved);
    moved.node("reset").click();
    const points = () => moved.bubbles().map(button => (button.classes.has("off") ? null : pointOf(button)));
    const farthest = (from, to) => Math.max(0, ...to.map((point, index) => (point && from[index] ? apart(point, from[index]) : 0)));
    for (let frame = 0; frame < 7; frame++) moved.frame(1 / 60);
    const seventh = points();
    moved.frame(1 / 60);
    const eighth = points();
    moved.state.size = size;
    for (const watcher of moved.watchers.resize) watcher.callback([]);
    moved.frame(1 / 60);
    // 크기가 바뀌는 알림은 화면이 달라지므로 그다음 장부터 견준다. 크기가 그대로인 알림은 알림을 받은 바로 그 장도 본다.
    if (size[0] === 1034) assert.ok(farthest(eighth, points()) <= farthest(seventh, eighth) + 0.5, "크기는 그대로인 알림을 받은 장에서도 건물의 점이 앞 장보다 더 멀리 움직이지 않는다");
    let before = points(), step = Infinity, more = true, frames = 0;
    while (more && frames++ < 900) {
      more = moved.frame(1 / 60);
      const now = points(), far = farthest(before, now);
      assert.ok(far <= step + 0.5, `끌어 옮긴 뒤 돌아가는 길에 ${size.join("×")} 알림, ${frames}번째 장: 건물의 점이 ${far.toFixed(1)}px 움직였다(앞 장 ${step.toFixed(1)}px)`);
      step = far; before = now;
    }
    assert.ok(frames > 5 && frames < 900, `돌아가는 길을 끝까지 보았다 (${frames}장)`);
  }
});

test("지도가 조금 좁거나 건물이 많아도 말풍선이 한꺼번에 숫자 핀으로 줄지 않는다", async () => {
  // 전에는 앞 말풍선이 뒤 건물의 핀 자리를 덮은 것을 여러 건물 뒤에서야 알아차려, 엉뚱한 말풍선의 자리만 바꿔 보다 찾는 횟수를 다 쓰고 모두 핀으로 줄였다.
  // 처음 도는 움직임 없이 바로 놓는 화면(움직임을 줄인 화면, CPU로 그리는 화면)에서 그랬다. 아래 크기 가운데 뒤의 넷은 창 폭 960 · 920 · 880 · 840px일 때의 지도 칸이고,
  // 전에는 이 가짜 화면의 826×423 · 786×405 · 746×386에서 아홉 건물이 모두 숫자만 남았다(실제 브라우저에서는 넷 모두에서 그랬다).
  // 아래의 이름 든 말풍선 수는 끝까지 찾았을 때 얻는 가장 많은 수다(작업자가 찾는 횟수의 한도를 300만으로 늘려 견준 값과 같다).
  // 찾다가 길을 하나라도 잘못 버리면 이 수가 준다(더 나아질 수 있는 길까지 버리게 바꾸면 9 · 8 · 7 · 7 · 7이 8 · 7 · 6 · 6 · 7이 된다).
  for (const [size, names] of [[[1034, 480], 9], [[866, 442], 8], [[826, 423], 7], [[786, 405], 7], [[746, 386], 7]]) {
    const app = await mapPage({ routes: liveLike(), size, reduced: true });
    const boxes = assertTidy(app, size, size.join("×"));
    assert.equal(boxes.length, 9, `${size.join("×")}: 아홉 건물 모두 보인다`);
    assert.equal(boxes.filter(box => !box.pin).length, names, `${size.join("×")}: 이름 든 말풍선`);
  }
  // 건물이 열여섯이면 돌리는 동안 한 장의 한도(SEARCH_BUDGET) 안에 배치를 하나도 찾지 못하는 장이 생긴다. 그때도 모두 핀으로 줄이지 않고,
  // 뒤 건물의 핀 자리를 막지 않는 자리에는 이름을 남긴다. 어느 장에서도 말풍선은 자리 규칙을 지킨다. 건물 위의 점이 화면 밖으로 나간 건물(53장 가운데 3장에서 한 곳씩)
  // 말고는 열여섯 건물이 모두 보인다.
  const sixteen = [...new Set(mapData.buildings.map(building => building.name))].slice(0, 16);
  const routes = { places: { pins: sixteen.map((building, index) => ({ building, places: [place(`c${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } };
  const app = await mapPage({ routes, size: [1034, 480], reduced: true });
  let fewest = Infinity, whole = 0;
  for (let turn = 0; turn <= 52; turn++) {
    if (turn) { app.node("canvas").fire("keydown", { key: "ArrowLeft" }); app.frame(1 / 60); }
    const boxes = assertTidy(app, [1034, 480], `열여섯 건물, ${turn}번 돌린 뒤`);
    assert.ok(boxes.length >= 15, `열여섯 건물, ${turn}번 돌린 뒤: 보이는 말풍선 ${boxes.length}개`);
    if (boxes.length === 16) whole++;
    fewest = Math.min(fewest, boxes.filter(box => !box.pin).length);
  }
  assert.ok(whole >= 50, `열여섯 건물이 모두 보인 장: 53장 가운데 ${whole}장`);
  assert.ok(fewest >= 6, `이름 든 말풍선이 가장 적은 장: ${fewest}개`);
});

test("건물이 열두 곳인 아래 두 지도의 처음 보기에서는 한도 안에 끝까지 찾아, 이름을 줄 수 있는 건물에는 모두 이름을 준다", async () => {
  // 처음 보기의 배치는 한 번 골라 두고 쓰므로 한 장의 한도(SEARCH_BUDGET)보다 오래 찾는다(HOME_BUDGET). 찾는 동안에는 뒤 건물이 이름 자리도 핀 자리도 잃는 길을
  // 바로 버리고, 남은 건물 가운데 이름 자리가 남은 건물이 모두 이름을 얻어도 지금까지의 최선을 넘지 못하는 길도 버린다. 이 셋 가운데 하나만 빠져도
  // 이 지도(1034×480, 열두 건물)에서는 한도 안에 끝까지 찾지 못해 이름 든 말풍선이 열하나에서 아홉이나 열로 준다(작업자가 하나씩 빼고 잰 값).
  // 열하나는 공지·장소가 많은 건물부터 자리를 골라야 나오는 수이기도 하다(장소 수를 순서에서 빼거나 공지가 적은 건물부터 고르게 하면 아홉이 된다).
  const placed = ["본관", "테크노관", "디지털관", "글로벌관", "학생회관", "산학협력관", "도서관", "관리동", "국제교육관", "벤처창업관", "체육관", "에디슨관"], posted = { 본관: 3, 도서관: 2, 학생회관: 1, 테크노관: 1 };
  const routes = () => {
    let no = 0;
    return {
      places: { pins: placed.map((building, index) => ({ building, places: Array.from({ length: 1 + index % 3 }, (_, at) => place(`d-${index}-${at}`, `가상 장소 ${building} ${at}`, `${building} 가상 위치`)) })), unpinned: [] },
      notices: fictionalNotices({ pins: Object.entries(posted).map(([building, count]) => ({ building, notices: Array.from({ length: count }, () => notice(++no, `가상 공지 ${no}`, { office: office("가상 부서", `${building} 101호`, "가상 부서 안내") })) })), unpinned: [] }),
    };
  };
  const still = await mapPage({ routes: routes(), size: [1034, 480], reduced: true });
  const boxes = assertTidy(still, [1034, 480], "열두 건물");
  assert.equal(boxes.length, 12);
  assert.equal(boxes.filter(box => !box.pin).length, 11, "이름 든 말풍선");
  // 처음 도는 움직임을 거쳐도, 돌렸다가 돌아와도 같은 배치다.
  const moving = await mapPage({ routes: routes(), size: [1034, 480] });
  rest(moving);
  assert.deepEqual(seating(moving), seating(still));
  for (let turn = 0; turn < 9; turn++) moving.node("canvas").fire("keydown", { key: "ArrowLeft" });
  rest(moving);
  assertTidy(moving, [1034, 480], "열두 건물, 돌린 화면");
  moving.node("reset").click(); rest(moving);
  assert.deepEqual(seating(moving), seating(still));
  // 한도(HOME_BUDGET)가 모자라면 찾다 만 배치를 쓰게 된다. 지도 자료의 넷째부터 열두 건물에 가상 장소를 하나씩 붙인 786×405 화면은 끝까지 찾는 데 한도의 절반 넘게 든다.
  // 그때 이름 든 말풍선은 여덟이고(한도를 300만으로 늘려 찾은 것과 같은 배치다), 한도가 절반(5000)이면 일곱에서 멈춘다(작업자가 한도만 바꿔 잰 값).
  const twelve = [...new Set(mapData.buildings.map(building => building.name))].filter(Boolean).slice(3, 15);
  const deep = await mapPage({ routes: { places: { pins: twelve.map((building, index) => ({ building, places: [place(`f${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } }, size: [786, 405], reduced: true });
  assert.equal(assertTidy(deep, [786, 405], "열두 건물, 786×405").filter(box => !box.pin).length, 8, "이름 든 말풍선");
  // 거꾸로 한도가 더 크면 더 찾는 화면도 있다. 지도 자료의 첫 열여섯 건물에 가상 장소를 하나씩 붙인 644×338 화면에서는 한도 안에 이름 아홉을 찾고 멈춘다.
  // 끝까지 찾으면 열이다(14,049번째에 찾는다. 작업자가 한도만 바꿔 잰 값: 12,000번이면 아홉, 15,000번이면 열). 한도는 느린 기기에서 처음 보기의 배치를 고르는
  // 시간을 묶어 두려고 둔 값이다. 한도를 늘리면 이 수와 함께 그 시간도 늘어나므로, 바꿀 때는 UI_NOTES.md 「처음 보기의 말풍선 자리」의 측정을 다시 한다.
  const sixteen = [...new Set(mapData.buildings.map(building => building.name))].filter(Boolean).slice(0, 16);
  const capped = await mapPage({ routes: { places: { pins: sixteen.map((building, index) => ({ building, places: [place(`k${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } }, size: [644, 338], reduced: true });
  assert.equal(assertTidy(capped, [644, 338], "열여섯 건물, 644×338").filter(box => !box.pin).length, 9, "한도 안에서 찾은 이름 든 말풍선");
});

test("말풍선은 고른 건물, 공지가 많은 건물, 장소가 많은 건물, 가까운 건물의 순서로 자리를 고르고, 처음 보기의 배치도 그 순서로 고른다", async () => {
  // 앞선 건물이 먼저 자리를 얻으므로, 순서가 달라지면 같은 화면에서도 다른 배치가 나온다. 아래 값들은 작업자가 순서만 바꿔 가며 잰 것이다.
  // 공지: 공지만 붙은 관리동(2건)은 장소만 붙은 건물들보다 먼저 골라 건물 바로 위(첫 줄)에 앉는다. 공지 수를 순서에서 빼면 건물 옆자리로 밀린다.
  const live = await mapPage({ routes: liveLike(), size: [1034, 480], reduced: true });
  assert.ok(Math.abs(offsetOf(live.bubble("관리동"))[1] + 30) < 0.2, `관리동의 자리: 건물 위의 점에서 ${offsetOf(live.bubble("관리동")).map(value => value.toFixed(1)).join(", ")}`);
  // 장소: 열두 건물 검사(위)의 이름 열하나가 장소가 많은 건물부터 골라야 나오는 수다.
  // 가까운 건물: 가상 장소를 하나씩 붙인 아홉 건물(공지가 없고 장소 수가 같아 거리만으로 순서가 정해진다)의 626×340 화면에서는 일곱 건물이 이름을 얻는다.
  // 먼 건물부터 고르면 다섯, 거리를 보지 않고 만든 순서대로 고르면 여섯이 된다. 처음 보기의 배치만 순서 없이 골라도 여섯이다.
  const nine = [...new Set(mapData.buildings.map(building => building.name))].filter(Boolean).slice(3, 12);
  const routes = () => ({ places: { pins: nine.map((building, index) => ({ building, places: [place(`g${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } });
  const still = await mapPage({ routes: routes(), size: [626, 340], reduced: true });
  assert.equal(assertTidy(still, [626, 340], "아홉 건물, 626×340").filter(box => !box.pin).length, 7, "이름 든 말풍선");
  const moving = await mapPage({ routes: routes(), size: [626, 340] });
  rest(moving);
  assert.deepEqual(seating(moving), seating(still), "처음 도는 움직임을 거친 화면");
  // 고른 건물: 안내를 연 건물이 맨 먼저 자리를 고른다. 그래서 지도가 그 건물로 다가간 뒤에도 그 건물의 말풍선은 앉아 있던 자리(건물 위의 점에서 떨어진 거리)를 지킨다.
  // 고른 건물을 순서에서 빼면 아래 건물들의 말풍선이 다른 말풍선에 밀려 다른 자리로 옮겨 앉는다.
  for (const [size, reduced, names] of [[[626, 340], true, ["테크노관", "글로벌관"]], [[626, 340], false, ["테크노관", "글로벌관", "산학협력관"]], [[866, 442], false, ["국제교육관", "글로벌관"]]]) for (const name of names) {
    const app = await mapPage({ routes: liveLike(), size, reduced });
    rest(app);
    const before = offsetOf(app.bubble(name)), what = `${size.join("×")}${reduced ? ", 동작 줄이기" : ""}, ${name}`;
    assert.equal(shapeOf(app.bubble(name)), "이름", what);
    app.bubble(name).click(); rest(app);
    assert.equal(app.node("sheet").hidden, false, what);
    assert.ok(apart(offsetOf(app.bubble(name)), before) < 0.2, `${what}: 안내를 연 건물의 말풍선이 자리를 옮겼다 (${before.map(value => value.toFixed(0)).join(", ")} → ${offsetOf(app.bubble(name)).map(value => value.toFixed(0)).join(", ")})`);
  }
});

test("말풍선은 지도 가장자리에서 왼쪽·오른쪽·위 4px, 아래 2px 안쪽에만 앉고, 지도 단추 아래에 깔릴 핀은 세우지 않는다", async () => {
  // 자리를 고를 때(arrange)와 그릴 때(placeLabels) 같은 여백을 쓴다(campus-map.js의 EDGE, EDGE_BELOW). 아래의 값들은 작업자가 여백을 하나씩 바꿔 가며 잰 것이다.
  const turned = async (size, keys, routes = liveLike()) => {
    const app = await mapPage({ routes, size, reduced: true });
    for (const key of keys) app.node("canvas").fire("keydown", { key });
    rest(app);
    return app;
  };
  // 오른쪽 4px: 674×471 화면을 두 번 확대하면 산학협력관의 건물 옆자리가 오른쪽 가장자리에서 1px 남짓 떨어진다. 자리를 고를 때 오른쪽 여백을 보지 않으면 그 자리를 골라,
  // 그릴 때 안쪽으로 당겨진 말풍선이 자리 표에 없는 자리에 선다(assertTidy가 본다).
  const right = await turned([674, 471], ["+", "+"]);
  assert.equal(assertTidy(right, [674, 471], "두 번 확대한 674×471").filter(box => !box.pin).length, 9);
  assert.ok(Math.abs(offsetOf(right.bubble("산학협력관"))[1] + 30) < 0.2, "산학협력관은 건물 위에 앉는다");
  // 아래 2px: 아래 여백은 다른 쪽보다 좁다. 786×405 화면을 다섯 번 확대하면 본관의 점이 지도 아래 가장자리 밖으로 9px쯤 나가고, 본관의 말풍선은 그 바로 위에 앉아
  // 아래 끝이 가장자리에서 3px쯤 떨어진다. 아래 여백이 4px이면 그 자리에 앉지 못하고 한 줄 위로 올라간다.
  const below = await turned([786, 405], ["+", "+", "+", "+", "+"]);
  const low = assertTidy(below, [786, 405], "다섯 번 확대한 786×405").find(box => box.name === "본관");
  assert.ok(!low.pin && 405 - (low.y + low.h) > 2.4 && 405 - (low.y + low.h) < 3.6 && Math.abs(offsetOf(below.bubble("본관"))[1] + 30) < 0.2, `본관의 말풍선: 아래 끝이 가장자리에서 ${(405 - (low.y + low.h)).toFixed(1)}px`);
  // 지도 단추 아래에 깔릴 핀: 480×340 화면을 왼쪽으로 다섯 번 돌리고 네 번 확대하면 학생회관의 점이 지도 단추 곁의 아래 가장자리 밖으로 나간다. 핀은 가장자리 안쪽으로 당겨 세우므로
  // 지도 단추 아래에 깔린다(누를 수 없다). 그런 건물은 말풍선을 세우지 않는다. 핀 자리를 당기지 않은 자리로 따지면 단추 아래에 핀이 선다(assertTidy가 본다).
  const pressed = await turned([480, 340], [...Array(5).fill("ArrowLeft"), ...Array(4).fill("+")]);
  assert.equal(assertTidy(pressed, [480, 340], "다섯 번 돌리고 네 번 확대한 480×340").length, 4);
  assert.equal(shapeOf(pressed.bubble("학생회관")), "숨김");
  // 아래 가장자리의 핀: 건물 위의 점이 아래 가장자리에 붙어 있고 이름 든 자리가 모두 막힌 건물은 핀이 아래 가장자리에서 2px 안쪽에 선다. 지도 자료의 첫 열여섯 건물에 가상 장소를
  // 하나씩 붙인 626×340 화면을 다섯 번 확대하고 아래 방향키를 두 번 누르면 본관이 그렇게 선다. 핀 자리를 고를 때의 아래 여백이 그릴 때와 다르면 핀이 건물 위의 점에서 어긋난다(assertTidy가 본다).
  const sixteen = [...new Set(mapData.buildings.map(building => building.name))].filter(Boolean).slice(0, 16);
  const crowded = await mapPage({ routes: { places: { pins: sixteen.map((building, index) => ({ building, places: [place(`g${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } }, size: [626, 340], reduced: true });
  for (const key of [...Array(5).fill("+"), "ArrowDown", "ArrowDown"]) crowded.node("canvas").fire("keydown", { key });
  rest(crowded);
  const edge = assertTidy(crowded, [626, 340], "열여섯 건물, 다섯 번 확대하고 아래로 두 번 누른 626×340").find(box => box.name === "본관");
  assert.ok(edge.pin && Math.abs(340 - (edge.y + edge.h) - 2) < 0.05, `본관의 핀: 아래 끝이 가장자리에서 ${(340 - (edge.y + edge.h)).toFixed(1)}px`);

  // 여백은 1px만 달라도 배치가 달라진다. 아래는 가장자리에서 여백보다 1px 안쪽(왼쪽·오른쪽·위 4~5px, 아래 2~3px)에 딱 앉는 말풍선이 있는 화면들이다.
  // 여백을 1px 넓히면 그 말풍선이 다른 자리로 가거나 핀이 된다(검토에서 변이 실험으로 찾은 화면을 작업자가 다시 잰 값이다).
  const one = (names, tag) => ({ places: { pins: names.map((building, index) => ({ building, places: [place(`${tag}${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } });
  const nine = [...new Set(mapData.buildings.map(building => building.name))].filter(Boolean).slice(3, 12);
  const tight = [
    // [가상 자료, 지도 크기, 누른 키, 건물, 어느 쪽 가장자리, 그 가장자리까지의 거리(px)]
    [one(nine, "h"), [786, 405], ["-", "ArrowLeft", "+", "ArrowLeft"], "야외음악당", "아래", 2.7],
    [one(nine, "h"), [633, 338], ["ArrowDown", "ArrowLeft", "ArrowLeft", "+", "ArrowDown", "ArrowLeft", "+", "+", "+", "ArrowLeft"], "학군단", "왼쪽", 4.5],
    [liveLike(), [674, 471], ["+", "ArrowLeft", "ArrowRight", "+", "ArrowDown", "+"], "산학협력관", "오른쪽", 4.3],
    [liveLike(), [633, 338], ["ArrowLeft", "ArrowRight", "-", "ArrowRight", "-", "ArrowDown", "ArrowLeft", "+", "ArrowRight"], "산학협력관", "위", 4.6],
  ];
  for (const [routes, size, keys, name, side, gap] of tight) {
    const label = `${size.join("×")}에서 ${keys.join(" ")}`, box = assertTidy(await turned(size, keys, routes), size, label).find(found => found.name === name);
    const far = { 왼쪽: box.x, 위: box.y, 오른쪽: size[0] - (box.x + box.w), 아래: size[1] - (box.y + box.h) }[side];
    assert.ok(!box.pin && Math.abs(far - gap) < 0.15, `${label}: ${name}의 말풍선은 ${side} 가장자리에서 ${gap}px에 앉는다 (${box.pin ? "핀" : `${far.toFixed(1)}px`})`);
  }
  // 거꾸로 여백을 1px 좁히면, 가장자리에서 3px 남짓한 자리를 골랐다가 그릴 때 4px 안쪽으로 당겨져 자리 표에 없는 자리에 서는 말풍선이 생긴다(assertTidy가 본다).
  // 왼쪽: 아홉 건물의 674×471 화면(학군단은 핀으로 남는다). 오른쪽: 674×471 화면(테크노관은 건물 위 둘째 줄에 앉는다).
  const leftward = assertTidy(await turned([674, 471], ["+", "ArrowLeft", "ArrowRight", "+", "ArrowDown", "+", "ArrowLeft", "ArrowRight", "ArrowRight"], one(nine, "h")), [674, 471], "왼쪽 여백을 보는 아홉 건물의 674×471");
  assert.ok(leftward.find(box => box.name === "학군단").pin, "학군단은 핀이다");
  const rightward = await turned([674, 471], ["+", "ArrowRight", "+", "ArrowRight", "ArrowUp", "ArrowUp"]);
  assert.equal(assertTidy(rightward, [674, 471], "오른쪽 여백을 보는 674×471").filter(box => !box.pin).length, 9);
  assert.ok(apart(offsetOf(rightward.bubble("테크노관")), [0, -60]) < 0.2, "테크노관은 건물 위 둘째 줄에 앉는다");
  // 핀도 지도 가장자리 안쪽으로 당긴 자리로 따진다. 건물 위의 점이 왼쪽 가장자리에 붙은 건물이 있는 화면(열여섯 건물, 336×340)에서, 핀 자리를 당기지 않거나
  // 가장자리 끝(0px)까지만 당겨 따지면 본관이 건물 왼쪽 자리의 이름을 잃고 핀이 된다.
  const pinned = await turned([336, 340], ["ArrowLeft", "ArrowRight", "ArrowDown", "ArrowRight", "+"], one(sixteen, "h"));
  assertTidy(pinned, [336, 340], "열여섯 건물, 336×340");
  assert.ok(shapeOf(pinned.bubble("본관")) === "이름" && apart(offsetOf(pinned.bubble("본관")), [-71, 0]) < 0.2, `본관은 건물 왼쪽 자리에 이름으로 앉는다 (${shapeOf(pinned.bubble("본관"))})`);
});

test("돌려 놓은 화면에서는 한 장에 찾는 횟수의 한도 안에서만 자리를 찾는다", async () => {
  // 처음 보기의 배치는 한 번 골라 두고 쓰므로 오래 찾아도 되지만(HOME_BUDGET), 지도를 돌리는 동안에는 장마다 다시 고르므로 한 장의 한도(SEARCH_BUDGET)를 넘기지 않는다.
  // 한도가 작으면 이름 든 말풍선이 줄고, 크면 느린 기기에서 돌리는 화면이 끊긴다. 아래 화면(아홉 건물, 1034×480, 왼쪽으로 아홉 번 돌린 뒤)에서
  // 한도 600은 이름 일곱을 찾는다. 작업자가 한도만 바꿔 잰 값은 60일 때 넷, 10000일 때 여덟이다. 처음 보기로 돌아오면 다시 아홉 모두 이름을 얻는다.
  const app = await mapPage({ routes: liveLike(), size: [1034, 480], reduced: true });
  const names = () => app.bubbles().filter(button => shapeOf(button) === "이름").length;
  assert.equal(names(), 9);
  for (let turn = 0; turn < 9; turn++) { app.node("canvas").fire("keydown", { key: "ArrowLeft" }); app.frame(1 / 60); }
  assertTidy(app, [1034, 480], "아홉 번 돌린 뒤");
  assert.equal(names(), 7, "한 장의 한도 안에서 찾은 이름 든 말풍선");
  app.node("reset").click(); rest(app);
  assert.equal(names(), 9);
  // 한도를 위아래로 묶는 화면도 둔다. 가상 장소를 하나씩 붙인 열두 건물의 786×405에서 아래에 적은 키들을 차례로 누른 화면은 한도 600에서 이름 아홉을 찾는다
  // (작업자가 한도만 바꿔 잰 값: 550이면 여덟, 700이면 열).
  const twelve = [...new Set(mapData.buildings.map(building => building.name))].filter(Boolean).slice(3, 15);
  const turned = await mapPage({ routes: { places: { pins: twelve.map((building, index) => ({ building, places: [place(`q${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } }, size: [786, 405], reduced: true });
  for (const key of ["+", "ArrowLeft", "ArrowLeft", "ArrowLeft", "ArrowLeft", "-", "-", "ArrowLeft"]) turned.node("canvas").fire("keydown", { key });
  rest(turned);
  assert.equal(assertTidy(turned, [786, 405], "열두 건물, 돌려 놓은 786×405").filter(box => !box.pin).length, 9, "한 장의 한도 안에서 찾은 이름 든 말풍선");
});

test("말풍선은 지도 단추와 떠 있는 알림 줄을 피해 앉고, 알림 줄이 사라지면 그 자리까지 써서 처음 연 화면처럼 앉는다", async () => {
  // 장소 안내를 받지 못하면 지도 위쪽 가운데에 알림 줄(다시 시도 단추가 든 알약)이 뜬다. 공지는 받았으므로 말풍선은 선다. 말풍선은 지도 단추와 마찬가지로
  // 알림 줄을 덮지 않는다. 처음 보기의 배치도 그렇다(가리는 것까지가 '그 화면'이다). 가짜 화면은 알림 줄에 크기를 주지 않으므로 여기서만 자리를 정해 준다(rects).
  const posted = { 본관: 3, 관리동: 2, 국제교육관: 1, 테크노관: 1, 디지털관: 2, 글로벌관: 1, 학생회관: 1, 산학협력관: 1, 도서관: 2 };
  const notices = () => { let no = 0; return fictionalNotices({ pins: Object.entries(posted).map(([building, count]) => ({ building, notices: Array.from({ length: count }, () => notice(++no, `가상 공지 ${no}`, { office: office("가상 부서", `${building} 101호`, "가상 부서 안내") })) })), unpinned: [] }); };
  const named = app => app.bubbles().filter(button => shapeOf(button) === "이름").length;
  for (const size of [[1034, 480], [800, 400]]) {
    const pill = [size[0] / 2 - 165, 12, 330, 58], rects = { "campus-map-notice": pill }, at = step => `${size.join("×")}: ${step}`;
    const still = await mapPage({ routes: { places: 503, notices: notices() }, size, reduced: true, rects });
    assert.equal(still.node("notice").hidden, false, "알림 줄이 떠 있다");
    assert.equal(still.bubbles().length, 9);
    const first = seating(still);
    assertTidy(still, size, at("알림 줄이 뜬 처음 보기"), [pill]);
    // 알림 줄이 자리를 차지하지 않았다면 그 자리에 이름 든 말풍선이 더 앉았을 화면이다(그래야 이 검사가 뜻이 있다).
    const bare = await mapPage({ routes: { places: 503, notices: notices() }, size, reduced: true });
    assert.ok(named(bare) > named(still), at(`알림 줄이 없을 때 ${named(bare)}개, 있을 때 ${named(still)}개`));
    // 처음 도는 움직임을 거쳐도, 돌렸다가 돌아와도 같은 배치다. 돌려 놓은 화면에서도 알림 줄을 피한다.
    const routes = { places: 503, notices: notices() };
    const app = await mapPage({ routes, size, rects });
    rest(app);
    assert.deepEqual(seating(app), first, at("처음 도는 움직임을 거친 화면"));
    for (const key of ["ArrowLeft", "ArrowLeft", "+"]) app.node("canvas").fire("keydown", { key });
    rest(app);
    assertTidy(app, size, at("돌려 놓은 화면"), [pill]);
    app.node("reset").click(); rest(app);
    assert.deepEqual(seating(app), first, at("돌아온 뒤"));
    // 다시 시도해 장소 안내를 받으면 알림 줄이 사라진다. 말풍선은 알림 줄 없이 처음 연 화면과 같은 자리에 선다.
    routes.places = liveLike().places;
    app.node("retry").click(); await app.settle(); rest(app);
    assert.equal(app.node("notice").hidden, true);
    const clear = await mapPage({ routes: { places: liveLike().places, notices: notices() }, size, reduced: true, rects });
    assert.deepEqual(seating(app), seating(clear), at("알림 줄이 사라진 뒤"));
    assert.ok(named(app) > named(still), at("알림 줄이 있던 자리에도 앉는다"));
    assertTidy(app, size, at("알림 줄이 사라진 뒤"));
  }
  // 지도 단추(오른쪽 아래)도 같다. 가상 장소가 하나씩 붙은 아홉 건물의 633×338 화면에서는 야외음악당의 말풍선이 단추 곁에 앉으려다 물러나 이름 든 말풍선이 여덟이다.
  // 단추와의 4px을 띄우지 않으면 아홉이 되고(그 말풍선이 단추에 닿는다), 찾다가 길을 잘못 버리면 일곱이 된다(작업자가 하나씩 바꿔 잰 값).
  const nine = ["벤처창업관", "테크노관", "도서관", "학생회관", "글로벌관", "디지털관", "본관", "야외음악당", "체육관"];
  const crowd = await mapPage({ routes: { places: { pins: nine.map((building, index) => ({ building, places: [place(`n${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } }, size: [633, 338], reduced: true });
  const boxes = assertTidy(crowd, [633, 338], "아홉 건물");
  assert.equal(boxes.length, 9);
  assert.equal(boxes.filter(box => !box.pin).length, 8, "이름 든 말풍선");
});

test("건물 안내가 지도를 가리는 동안에는 말풍선이 그 판을 피해 앉고, 닫으면 처음 연 화면처럼 앉는다", async () => {
  // 넓은 화면에서는 건물 안내가 지도 왼쪽에 판으로 뜬다(왼쪽·위·아래 12px, 폭 360px. campus-map.css의 .campus-map-sheet). 창 폭 1024px이면 지도 칸이 674×471이라
  // 판이 지도의 절반 넘게 가린다. 가짜 화면은 판에 크기를 주지 않으므로 여기서만 자리를 정해 준다(rects).
  const size = [674, 471], sheet = [12, 12, 360, 447], rects = { "campus-map-sheet": sheet };
  const still = await mapPage({ routes: liveLike(), size, reduced: true, rects });
  const first = seating(still);
  for (const reduced of [true, false]) {
    const at = step => `${reduced ? "동작 줄이기, " : ""}${step}`;
    const app = await mapPage({ routes: liveLike(), size, reduced, rects });
    rest(app);
    assert.deepEqual(seating(app), first, at("판이 닫혀 있을 때는 판 자리도 쓴다"));
    const opened = app.bubble("도서관");
    opened.click(); rest(app);
    assert.equal(app.node("sheet").hidden, false);
    // 고른 건물은 판이 가리지 않은 쪽의 가운데로 온다(판의 오른쪽 끝 372px과 지도의 오른쪽 끝 674px의 가운데).
    assert.ok(Math.abs(pointOf(opened)[0] - 523) < 1, at(`고른 건물의 자리 ${pointOf(opened)[0].toFixed(1)}px`));
    assert.equal(opened.classes.has("off"), false, at("고른 건물의 말풍선은 보인다"));
    // 보이는 말풍선은 모두 판을 피해 앉는다. 건물 위의 점이 판 아래에 놓인 건물은 말풍선을 숨긴다.
    const boxes = assertTidy(app, size, at("안내가 열린 화면"), [sheet]);
    assert.equal(boxes.length, 7, at("판 밖에 점이 보이는 건물의 말풍선"));
    // 닫으면 처음 보기로 돌아가고, 판이 가리던 자리까지 써서 처음 연 화면과 같다.
    app.root.fire("keydown", { key: "Escape" }); rest(app);
    assert.deepEqual(seating(app), first, at("안내를 닫은 뒤"));
  }
  // 판이 열린 채 카메라가 처음 보기에 서 있을 수도 있다(말풍선을 누르자마자 지도를 눌러, 다가가는 움직임이 한 장도 가기 전에 멈춘 때).
  // 그때의 처음 보기는 판을 피한 배치다. 처음 보기의 배치는 가리는 것까지 본 그 화면의 배치이기 때문이다. 닫으면 처음 연 화면으로 돌아온다.
  const held = await mapPage({ routes: liveLike(), size, rects });
  rest(held);
  const points = held.bubbles().map(pointOf);
  held.bubble("본관").click();
  for (const type of ["pointerdown", "pointerup"]) held.node("canvas").fire(type, { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
  assert.ok(rest(held) > 5, "말풍선이 판을 피해 미끄러져 옮겨 앉는다");
  assert.equal(held.node("sheet").hidden, false);
  assert.ok(held.bubbles().every((button, index) => apart(pointOf(button), points[index]) < 0.01), "카메라는 처음 보기에 그대로 있다");
  assertTidy(held, size, "판이 열린 채 처음 보기에 선 화면", [sheet]);
  assert.notDeepEqual(seating(held), first);
  held.root.fire("keydown", { key: "Escape" }); rest(held);
  assert.deepEqual(seating(held), first, "판이 열린 채 처음 보기에 섰다가 닫은 뒤");
});

test("처음 도는 움직임 도중에 지도를 톡 누르면 말풍선이 멈춘 화면에 맞는 자리로 옮겨 앉고, 동작 줄이기를 켜면 바로 처음 보기에 선다", async () => {
  // 도는 동안 말풍선은 처음 보기의 자리에 앉은 채 건물을 따라간다. 그 자리는 처음 보기의 화면에서 고른 것이라, 도는 도중의 화면에 그대로 세워 두면 서로 닿는다.
  // 그래서 지도를 눌러 멈추면(끌지 않고 누르기만 해도) 한 장을 더 그려 멈춘 화면에 맞게 다시 고른다.
  for (const size of [[1034, 480], [633, 338]]) {
    const still = await mapPage({ routes: liveLike(), size, reduced: true });
    for (const after of [5, 30]) {
      const app = await mapPage({ routes: liveLike(), size }), label = `${size.join("×")}, ${after}장 뒤에 누른 화면`;
      for (let turn = 0; turn < after; turn++) app.frame(1 / 60);
      const riding = seating(app);
      for (const type of ["pointerdown", "pointerup"]) app.node("canvas").fire(type, { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
      const stopped = app.bubbles().map(pointOf);
      assert.ok(rest(app) > 5, `${label}: 말풍선이 미끄러져 옮겨 앉는다`);
      assert.ok(app.bubbles().every((button, index) => apart(pointOf(button), stopped[index]) < 0.2), `${label}: 카메라가 멈췄다`);
      assert.notDeepEqual(seating(app), riding, label);
      assertTidy(app, size, label);
      // 멈춘 지도에서 처음 보기를 누르면 처음 연 화면과 같다.
      app.node("reset").click(); rest(app);
      assert.deepEqual(seating(app), seating(still), `${label}에서 처음 보기를 누른 뒤`);
    }
    // 도는 도중에 동작 줄이기를 켜면 남은 움직임 없이 바로 처음 보기에 선다(도는 도중의 화면에 멈춰 서지 않는다).
    const switched = await mapPage({ routes: liveLike(), size });
    for (let turn = 0; turn < 10; turn++) switched.frame(1 / 60);
    switched.state.reduced = true;
    for (const listener of switched.media.get("(prefers-reduced-motion: reduce)").listeners) listener({ matches: true });
    assert.equal(switched.frame(), 1);
    assert.equal(switched.frames.length, 0, "한 장으로 끝난다");
    assert.deepEqual(seating(switched), seating(still), `${size.join("×")}: 도는 도중에 동작 줄이기를 켠 화면`);
  }
});

test("건물 안내를 열어 그 건물로 다가가는 동안에는 처음 보기의 배치를 쓰지 않고, 도중에 크기 알림이 오거나 동작 줄이기를 켜도 그 건물 앞에 선다", async () => {
  // 처음 보기의 배치를 그대로 쓰는 것은 처음 보기에 서 있을 때와 그리로 가는 동안뿐이다. 건물로 다가가는 움직임은 처음 보기에서 떠나는 길이다.
  // 다가가는 도중에 이미 가까운 화면의 이름표(말풍선이 없는 건물의 이름)가 보이는 것으로 확인한다. 처음 보기의 배치에는 이름표가 없으므로,
  // 다가가는 동안에도 그 배치를 쓴다면 이름표는 카메라가 다 가서 선 뒤에야 나타난다.
  for (const size of [[1034, 480], [633, 338]]) {
    const app = await mapPage({ routes: liveLike(), size });
    rest(app);
    assert.equal(tags(app).length, 0);
    const opened = app.bubble("도서관");
    opened.click();
    const log = [];
    while (app.frame(1 / 60) && log.length < 600) log.push({ tags: tags(app).length, point: pointOf(opened) });
    const first = log.find(frame => frame.tags > 0);
    assert.ok(first, `${size.join("×")}: 다가간 화면에는 이름표가 보인다`);
    const left = apart(first.point, log.at(-1).point);
    assert.ok(left > 15, `${size.join("×")}: 이름표가 처음 보인 장에 카메라는 아직 ${left.toFixed(0)}px 남았다`);
  }
  // 다가가는 도중에 지도 크기 알림이 와도(크기는 그대로) 가던 건물 앞에 가서 선다. 처음 보기로 가는 길이 아니므로 가는 곳을 처음 보기의 거리로 바꾸지 않는다.
  const plain = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(plain); plain.bubble("본관").click(); rest(plain);
  const noticed = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(noticed); noticed.bubble("본관").click(); noticed.frame(1 / 60); noticed.frame(1 / 60);
  for (const watcher of noticed.watchers.resize) watcher.callback([]);
  rest(noticed);
  assert.equal(noticed.node("sheet").hidden, false);
  assert.deepEqual(seating(noticed), seating(plain), "다가가는 도중에 크기 알림이 온 화면");
  // 다가가는 도중에 동작 줄이기를 켜면 남은 길을 건너뛰어 그 건물 앞에 바로 선다(처음 보기로 돌아가지도, 가던 자리에 멈추지도 않는다).
  const midway = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(midway); midway.bubble("본관").click(); midway.frame(1 / 60); midway.frame(1 / 60);
  midway.state.reduced = true;
  for (const listener of midway.media.get("(prefers-reduced-motion: reduce)").listeners) listener({ matches: true });
  assert.equal(midway.frame(), 1);
  assert.equal(midway.frames.length, 0, "한 장으로 끝난다");
  const pairs = plain.bubbles().map((button, index) => [button, midway.bubbles()[index]]).filter(pair => pair.every(button => !button.classes.has("off")));
  assert.ok(pairs.length >= 4 && pairs.every(([there, here]) => apart(pointOf(there), pointOf(here)) < 0.01), `가던 건물 앞에 선다 (견준 건물 ${pairs.length}곳)`);
});

// 스타일시트를 규칙([고르는 말, [[속성, 값], …], 안에 규칙을 겹쳐 적었는가])으로 나눈다. 주석은 지우고, @media처럼 규칙을 묶는 것은 풀어서 안의 규칙도 모은다(@keyframes와 @font-face는 건너뛴다).
// 규칙 안에 겹쳐 적은 규칙(CSS nesting)은 읽지 못하므로 겹쳐 적었다는 것만 표시해 둔다.
function cssRules(text) {
  const rules = [];
  const walk = body => {
    let depth = 0, start = 0, head = "";
    for (let at = 0; at < body.length; at++) {
      if (body[at] === "{" && depth++ === 0) { head = body.slice(start, at).trim().replace(/\s+/g, " "); start = at + 1; }
      else if (body[at] === "}" && --depth === 0) {
        const inner = body.slice(start, at);
        if (!head.startsWith("@")) rules.push([head, inner.split(";").map(part => part.split(":")).filter(parts => parts.length > 1).map(([name, ...value]) => [name.trim().toLowerCase(), value.join(":").replace(/!important/i, "").trim()]), inner.includes("{")]);
        else if (!/^@(?:keyframes|font-face)\b/.test(head)) walk(inner);
        start = at + 1;
      }
    }
  };
  // 주석을 지우고, 따옴표 안에 든 { } ; 는 빈칸으로 바꿔 규칙의 경계로 읽지 않는다. 묶음 없이 문으로 끝나는 @규칙(@import, @charset 등)은 건너뛴다.
  const plain = text.replace(/\/\*[\s\S]*?\*\//g, "").replace(/"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'/g, quoted => quoted.replace(/[{};]/g, " "));
  walk(plain.replace(/@(?:import|charset|namespace|layer)\b[^;{]*;/g, ""));
  return rules;
}
// 고르는 말이 what(클래스 이름이자 id)인 요소 자체를 고르는가: 쉼표로 나눈 것 가운데, 마지막 덩어리(공백 · > · + · ~ 뒤)에 그 클래스나 id가 있는 것이 있는가
// (.이름, #이름, [id="이름"]처럼 속성으로 적은 것까지).
// 지도가 글 목록으로 바뀐 때(data-mode가 list · failed)에만 걸리는 것은 뺀다. 그때는 지도 자리가 화면에 없다.
// :not(…) 안에 적은 data-mode는 거꾸로 지도가 보이는 때에 걸리므로 빼지 않는다. 따옴표는 어느 쪽이든 같게 읽는다.
function cssTargets(selector, what) {
  const split = (text, marks) => {
    const parts = [];
    let depth = 0, from = 0;
    for (let at = 0; at < text.length; at++) {
      if ("([".includes(text[at])) depth++;
      else if (")]".includes(text[at])) depth--;
      else if (depth === 0 && marks.includes(text[at])) { parts.push(text.slice(from, at)); from = at + 1; }
    }
    return [...parts, text.slice(from)];
  };
  return split(selector, ",").some(one => !/data-mode=["'](?:list|failed)["']/.test(one.replace(/:not\((?:[^()]|\([^()]*\))*\)/g, "")) && new RegExp(`(?:[.#]|=\\s*["']?)${what}(?![-\\w])`).test(cssLast(one)));
}
// 고르는 말의 마지막 덩어리(쉼표로 나눈 하나에서).
function cssLast(one) {
  let depth = 0, from = 0;
  const text = one.trim();
  for (let at = 0; at < text.length; at++) {
    if ("([".includes(text[at])) depth++;
    else if (")]".includes(text[at])) depth--;
    else if (depth === 0 && " >+~".includes(text[at])) from = at + 1;
  }
  return text.slice(from);
}

test("자리를 옮겨 가는 말풍선은 지도 단추와 알림 줄 아래로 지나간다", () => {
  // 처음 보기로 돌아가는 동안 말풍선은 건물을 따라 움직이므로 잠깐 지도 단추나 알림 줄 자리를 지날 수 있다. 그때 단추를 가리거나 눌림을 가로채면 안 된다.
  // 말풍선 층(.campus-map-labels)이 제 안에서만 위아래를 가리므로(자리 잡은 층의 z-index: 0) 말풍선끼리의 순서(z-index 1 · 2)가 층 밖으로 나가지 않고,
  // 단추 묶음과 알림 줄은 자리 잡은 채로(position이 static이 아니다) 문서에서 그 층 뒤에 오므로 늘 위에 그려진다. 가짜 화면은 그리는 순서를 모르므로
  // 스타일 규칙과 문서 순서만 본다(실제 브라우저에서 따로 확인했다). 읽는 범위는 이렇다: 페이지가 <link>로 부르는 스타일시트 모두에서,
  // 화면 폭에 따라 걸리는 묶음(@media) 안까지, 고르는 말의 마지막 덩어리에 그 요소의 클래스나 id를 적은 규칙을 모아 어긋나는 값이 하나도 없는지 본다.
  // 줄을 바꾸거나 속성 순서를 바꿔 적은 것, 대문자로 적은 값, 쉼표 뒤 빈칸과 따옴표 종류만 다른 것은 같게 읽는다.
  // 그렇게 읽을 수 없는 꼴(겹쳐 적은 규칙, @import, 다르게 적은 <link>, 지도의 이름 없이 고르는 규칙, :not(…), id · class · data-map…을 일부만 맞춰 고르는 속성)은 아래에서 따로 걸러 낸다.
  // 「지도의 이름 없이 고르는 규칙」은 지도 묶음 · 지도 자리 · 말풍선 층 · 단추 묶음의 이름이 앞에 적혀 있거나, 마지막 덩어리에 data-map-live · .quiet · .compact · .short만 적은 것이다.
  // 그래도 스타일을 글로 읽는 검사라 그리는 순서를 바꾸는 모든 방법을 막지는 못하고, 순서를 지키는 다른 적는 법(isolation: isolate, var(…) 등)도 실패로 본다.
  // 실제로 그려지는 순서와 눌림은 실제 브라우저에서 확인한다.
  const sheets = [...html.matchAll(/<link rel="stylesheet" href="\/chat-assets\/([\w.-]+\.css)[^"]*">/g)].map(match => match[1]);
  assert.ok(sheets.includes("campus-map.css") && sheets.includes("chat.css"), `페이지가 부르는 스타일시트: ${sheets.join(", ")}`);
  // 위의 꼴로 부른 스타일시트만 읽으므로, 다르게 불러 온 것(속성 순서를 달리 적은 <link>, @import)이 생기면 여기서 걸린다.
  assert.equal([...html.matchAll(/<link\b[^>]*>/g)].filter(([tag]) => /stylesheet/i.test(tag)).length, sheets.length, "스타일시트를 부르는 <link>는 모두 위의 꼴이다");
  for (const name of sheets) assert.doesNotMatch(asset(name).replace(/\/\*[\s\S]*?\*\//g, ""), /@import\b/, `${name}: 다른 스타일시트를 @import로 부르지 않는다`);
  // 문서 안에 적은 <style>도 함께 읽는다(지금은 없다).
  const rules = [...sheets.map(name => asset(name)), ...[...html.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map(match => match[1])].flatMap(cssRules);
  const valuesOf = (what, property) => rules.filter(([selector]) => cssTargets(selector, what)).flatMap(([, declared]) => declared.filter(([name]) => name === property).map(([, value]) => value.toLowerCase()));
  const kinds = values => [...new Set(values)];
  assert.deepEqual(rules.filter(([, , nested]) => nested).map(([selector]) => selector), [], "규칙 안에 규칙을 겹쳐 적지 않는다(겹쳐 적은 규칙은 이 검사가 읽지 못한다)");
  assert.deepEqual(kinds(valuesOf("campus-map-labels", "position")), ["absolute"], "말풍선 층은 자리 잡은 층이다");
  assert.deepEqual(kinds(valuesOf("campus-map-labels", "z-index")), ["0"], "말풍선 층의 z-index는 어느 규칙에서도 0이다");
  assert.deepEqual(kinds(valuesOf("campus-map-labels", "overflow")), ["hidden"], "말풍선 층은 지도 자리 밖을 그리지 않는다");
  assert.deepEqual(kinds(valuesOf("campus-map-labels", "pointer-events")), ["none"], "말풍선 층은 눌림을 받지 않는다(말풍선만 받는다)");
  assert.deepEqual(valuesOf("campus-map-labels", "display"), [], "말풍선 층의 상자를 없애거나 바꾸지 않는다(display)");
  // 말풍선끼리의 순서를 정하는 규칙은 아래 둘뿐이다.
  const spaced = selector => selector.replace(/\s*,\s*/g, ", ");
  const zOf = selector => rules.filter(([text]) => spaced(text) === selector).flatMap(([, declared]) => declared.filter(([name]) => name === "z-index").map(([, value]) => value));
  assert.deepEqual(zOf(".campus-map-bubble:not(.quiet)"), ["1"]);
  assert.deepEqual(zOf(".campus-map-bubble:is(:hover, :focus-visible, .selected)"), ["2"]);
  assert.deepEqual(rules.filter(([selector, declared]) => cssTargets(selector, "campus-map-bubble") && declared.some(([name]) => name === "z-index")).map(([selector]) => spaced(selector)), [".campus-map-bubble:not(.quiet)", ".campus-map-bubble:is(:hover, :focus-visible, .selected)"], "말풍선의 z-index를 정하는 규칙");
  for (const what of ["campus-map-controls", "campus-map-notice"]) {
    const position = valuesOf(what, "position"), z = valuesOf(what, "z-index");
    assert.ok(position.length > 0 && position.every(value => ["absolute", "relative", "fixed", "sticky"].includes(value)), `${what}: 자리 잡은 요소여야 말풍선 층 위에 그려진다 (position: ${position.join(", ")})`);
    assert.ok(z.every(value => value === "auto" || /^\d+$/.test(value)), `${what}: 말풍선 층 아래로 내리지 않는다 (z-index: ${z.join(", ")})`);
  }
  // all은 위에서 본 속성을 한꺼번에 되돌린다.
  for (const what of ["campus-map-labels", "campus-map-controls", "campus-map-notice"]) assert.deepEqual(valuesOf(what, "all"), [], `${what}: all로 한꺼번에 되돌리지 않는다`);
  // 지도 자리가 따로 층을 만들면 알림 줄이 지도 아래로 가고, 캔버스를 올리면 말풍선과 단추를 덮는다. 바깥 묶음(campus-map-body)은 알림 줄까지 함께 품고 있어 순서가 바뀌지 않지만, 엄격하게 같이 본다.
  for (const what of ["campus-map-stage", "campus-map-body", "campus-map-canvas"]) assert.ok(valuesOf(what, "z-index").every(value => value === "auto"), `${what}: z-index를 정하지 않는다 (${valuesOf(what, "z-index").join(", ")})`);
  // 단추 묶음 안의 단추가 스스로 층 아래로 내려가지도 않는다(단추를 제 id로 골라 적은 규칙도 본다).
  assert.deepEqual(rules.filter(([selector, declared]) => /campus-map-(?:controls|zoom-in|zoom-out|reset)(?![-\w])/.test(selector) && declared.some(([name, value]) => name === "z-index" && value.startsWith("-"))).map(([selector]) => selector), [], "단추 묶음 안에서 음수 z-index를 쓰지 않는다");
  // 지도 묶음·지도 자리 안의 요소를 지도의 클래스나 id(campus-map-…) 없이 고르는 규칙은 위의 눈에 걸리지 않는다
  // (.campus-map-stage > *, .campus-map-stage > .short, .campus-map-stage > [data-map-live]처럼 마지막 덩어리에 태그 · * · 다른 클래스 · 속성만 적은 것).
  // 그런 규칙이 순서나 자리 잡기를 정하지 않는지 따로 본다.
  // 말풍선 층이나 단추 묶음 안의 것(.campus-map-labels > .quiet, .campus-map-controls > button)과, 지도 밖에서 말풍선에 붙는 이름만 적은 것([data-map-live], .quiet, .compact, .short)도 같이 본다.
  const within = /[.#]campus-map(?:-stage|-body|-labels|-controls)?(?![-\w])/;
  const loose = /\[data-map-live|\.(?:quiet|compact|short)(?![-\w])/;
  const named = part => /[.#]campus-map(?!\w)|=\s*["']?campus-map(?!\w)/.test(part);
  const sets = declared => declared.some(([name]) => ["z-index", "position", "all"].includes(name));
  const blunt = rules.filter(([selector, declared]) => selector.split(",").some(one => (within.test(one) || loose.test(cssLast(one))) && !named(cssLast(one))) && sets(declared));
  assert.deepEqual(blunt.map(([selector]) => selector), [], "지도의 클래스나 id 없이 고르는 규칙이 지도 안 요소의 z-index·position을 정하지 않는다");
  // 마지막 덩어리가 :not(…)이면 이름이 적혀 있어도 그 요소가 아닌 것을 고른다(.campus-map-stage > :not(.campus-map-controls)는 말풍선 층을 고른다).
  // id · class · data-map…을 일부만 맞추는 속성([id$="-labels"] 같은 것)은 지도 밖에 적혀 있어도 지도 안의 요소를 고를 수 있다. 둘 다 순서나 자리 잡기를 정하지 않아야 한다.
  // (href 같은 다른 속성을 일부만 맞추는 규칙은 지도와 상관없으므로 보지 않는다.)
  const partial = /\[\s*(?:id|class|data-map[\w-]*)\s*[~|^$*]=/;
  const vague = rules.filter(([selector, declared]) => selector.split(",").some(one => (within.test(one) && /:not\(/.test(cssLast(one))) || partial.test(cssLast(one))) && sets(declared));
  assert.deepEqual(vague.map(([selector]) => selector), [], ":not(…)이나 이름의 일부로 고르는 규칙이 z-index·position을 정하지 않는다");
  for (const id of ["campus-map-stage", "campus-map-canvas", "campus-map-labels", "campus-map-controls", "campus-map-notice"]) assert.doesNotMatch(section.match(new RegExp(`<[^>]*id="${id}"[^>]*>`))[0], /\sstyle=/, `${id}: 요소에 직접 적은 스타일이 없다`);
  assert.match(section, /<div class="campus-map-stage" id="campus-map-stage">\s*<canvas\b[^>]*><\/canvas>\s*<div class="campus-map-labels" id="campus-map-labels"/, "말풍선 층은 지도 자리의 자식으로 캔버스 바로 뒤에 온다(다른 요소로 감싸 올리지 않는다)");
  assert.doesNotMatch(script, /zIndex|z-index|style\.position/, "스크립트가 그리는 순서를 따로 정하지 않는다");
  assert.doesNotMatch(script, /\.(?:append|prepend|appendChild|insertBefore|before|after|replaceWith|replaceChildren|insertAdjacentElement)\([^()]*\blabelsBox\b/, "스크립트가 말풍선 층을 문서의 다른 자리로 옮기지 않는다");
  const others = [...html.matchAll(/<script\b[^>]*\bsrc="\/chat-assets\/([\w.-]+\.js)[^"]*"/g)].map(match => match[1]).filter(name => name !== "campus-map.js");
  assert.ok(others.includes("chat.js"), "페이지가 부르는 다른 스크립트: " + others.join(", "));
  for (const name of others) assert.doesNotMatch(asset(name), /campus-map-(?:stage|canvas|labels|controls|notice)/, name + ": 다른 스크립트가 지도 안의 요소를 직접 건드리지 않는다");
  const order = ["campus-map-labels", "campus-map-controls", "campus-map-notice"].map(id => section.indexOf(`id="${id}"`));
  assert.ok(order[0] > 0 && order[0] < order[1] && order[1] < order[2], "말풍선 층, 지도 단추, 알림 줄의 순서");
  // 규칙을 읽는 도우미가 제대로 읽는지 지어낸 스타일로 확인한다(묶음 안의 규칙, 여러 줄, 마지막 덩어리만 보기, 목록 화면 전용 규칙 빼기, 문 꼴 @규칙, 속성으로 적은 id).
  const sample = cssRules("@import url(x.css); /* 주석 { */ .a .b,\n.c > .campus-map-x:hover { position : absolute ;\n z-index: 3 !important }\n@media (max-width: 9px) { #campus-map-x { z-index: -1; } }\n@keyframes k { from { z-index: 7; } }\n.campus-map-x .d { z-index: 9; }\n.m:is([data-mode=\"list\"], [data-mode=\"failed\"]) .campus-map-x { z-index: 8; }");
  assert.deepEqual(sample.filter(([selector]) => cssTargets(selector, "campus-map-x")).map(([selector, declared]) => [selector, declared.map(pair => pair.join("=")).join("&")]), [[".a .b, .c > .campus-map-x:hover", "position=absolute&z-index=3"], ["#campus-map-x", "z-index=-1"]]);
  assert.ok(cssTargets('.m [id="campus-map-x"]', "campus-map-x") && cssTargets(".m > :is(.campus-map-x, .y)", "campus-map-x") && !cssTargets(".campus-map-x-more", "campus-map-x") && !cssTargets(".campus-map-x .y", "campus-map-x"));
  assert.deepEqual([".campus-map-stage > *", ".campus-map-stage div", ".campus-map-stage > .y", ".campus-map-stage > [data-y]", "canvas", ".campus-mapping", ".campus-map-stage > .campus-map-y", '.campus-map-stage > [id="campus-map-y"]'].map(one => !named(cssLast(one))), [true, true, true, true, true, true, false, false]);
  assert.deepEqual([".campus-map-labels > .quiet", ".campus-map-controls > button", "[data-map-live]", ".quiet", ".campus-map-bubble.quiet", ".site .compact-row"].map(one => (within.test(one) || loose.test(cssLast(one))) && !named(cssLast(one))), [true, true, true, true, false, false]);
  assert.deepEqual(['[id$="-labels"]', '[class*="map-lab"]', '[data-map-live^="x"]', 'a[href^="mailto:"]', '[lang|="ko"]'].map(one => partial.test(one)), [true, true, true, false, false]);
  // 따옴표 안의 중괄호는 규칙의 경계가 아니고, 겹쳐 적은 규칙은 표시만 하며, :not(…) 안의 data-mode는 목록 화면 전용으로 치지 않는다.
  const odd = cssRules(".a::after { content: \"}\"; } .campus-map-x { z-index: 4; } .b { color: red; .campus-map-x { z-index: 5; } }");
  assert.deepEqual(odd.map(([selector, declared, nested]) => [selector, declared.find(([name]) => name === "z-index")?.[1] ?? "", nested]), [[".a::after", "", false], [".campus-map-x", "4", false], [".b", "", true]]);
  assert.ok(cssTargets('.m:not([data-mode="list"]) .campus-map-x', "campus-map-x") && !cssTargets(".m[data-mode='failed'] .campus-map-x", "campus-map-x"));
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
  // 손을 대면 카메라가 바로 멈춘다. 도는 동안 처음 보기의 자리에 앉아 있던 말풍선은 멈춘 화면에 맞는 자리로 옮겨 앉고, 그 뒤로는 그리지 않는다.
  // 확대 단추도 축소 단추도 그렇다.
  for (const button of ["zoom-in", "zoom-out"]) {
    const touched = await mapPage({ routes: liveLike(), size: [1034, 480] });
    touched.node(button).click();
    touched.frame(0.1);
    const seen = touched.bubbles().filter(found => !found.classes.has("off")), stopped = seen.map(pointOf);
    assert.ok(seen.length >= 6, button);
    frames = 0;
    while (touched.frame(0.1) && frames < 100) frames++;
    assert.ok(frames >= 1 && frames <= 20, `${button}: 말풍선이 자리를 잡기까지 ${frames / 10}초`);
    assert.ok(seen.every((found, index) => apart(pointOf(found), stopped[index]) < 0.2), `${button}: 건물 위의 점은 그대로다(카메라가 멈췄다)`);
    assertTidy(touched, [1034, 480], `${button}으로 멈춘 화면`);
    assert.equal(touched.frames.length, 0, button);
  }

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

