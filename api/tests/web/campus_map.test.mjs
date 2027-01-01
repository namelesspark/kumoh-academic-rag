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
const chat = asset("chat.js"), script = asset("campus-map.js"), css = asset("campus-map.css"), seats = asset("campus-map-seats.js"), menuScript = asset("campus-map-menus.js");
const mapData = JSON.parse(asset("campus-map-data.json"));
const language = chat.slice(0, chat.indexOf("// 교내 주요 사이트 퀵링크"));
const section = html.match(/<section class="campus-map" id="campus-map"[\s\S]*?<p class="campus-map-credit"[\s\S]*?<\/p>\s*<\/section>/)?.[0] ?? "";
// 힌디어 사전은 chat.js보다 먼저 받는 파일이다. 화면을 만들 때도 같은 순서로 읽는다.
const hindi = asset("lang-hi.js"), languages = ["en", "zh", "hi"];
const tables = runInNewContext(`${hindi}\n${language}\n({ en: uiText.en, zh: uiText.zh, hi: uiText.hi })`, { document: {}, window: {} });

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

// 가상 식단. 오늘은 2099년 1월 1일 목요일이고 이번 주는 2098년 12월 29일 월요일부터다. 한 끼는 [이름, 음식 목록, 그 밖의 것]으로 적는다.
const MENUS = "/api/v1/campus-map/menus";
const meal = (name, items, extra = {}) => ({ name, note: null, closed: false, items, ...extra });
const menuDays = (monday, meals) => Array.from({ length: 7 }, (_, index) => ({ date: new Date(Date.parse(`${monday}T00:00:00Z`) + index * 86400000).toISOString().slice(0, 10), meals: meals[index] ?? [] }));
const thisWeek = meals => ({ week: { from: "2098-12-29", to: "2099-01-04" }, days: menuDays("2098-12-29", meals) });
const diner = (id, building, name, extra = {}) => ({ id, building, name, room: `${building} 가상 자리`, hours: "가상 운영 시간",
  source: { title: `${name} 가상 식단 쪽`, url: `https://${building === "생활관" ? "dorm" : "www"}.kumoh.ac.kr/ko/fictional_${id}.do`, checked_on: "2098-12-08" }, ...thisWeek([]), next_week: null, pork_note: null, ...extra });
const fictionalMenus = (extra = {}) => ({
  status: "live", fetched_at: "2099-01-01T00:10:00+00:00", today: "2099-01-01",
  places: [
    // 오늘은 비어 있고 어제만 음식이 있는 식당, 오늘 두 끼가 있는 식당, 학교가 이번 주를 올리지 않은 식당.
    diner("hall-a", "학생회관", "가상 정찬", thisWeek({ 2: [meal("중식", ["가상 어제밥"])] })),
    diner("hall-b", "학생회관", "가상 일품", { ...thisWeek({ 3: [meal("중식", ["가상 덮밥", "*가상 국"], { note: "11:00~13:30" }), meal("석식", [], { closed: true })], 4: [meal("중식", ["가상 볶음밥"])] }), pork_note: "* 표시는 돼지고기 (가상)" }),
    diner("hall-c", "학생회관", "가상 분식", { days: [] }),
    // 다음 주가 벌써 올라온 식당과 식단을 받지 못한 식당.
    diner("dorm-a", "생활관", "가상 푸름", { ...thisWeek({ 3: [meal("조식", ["가상 죽"])] }), next_week: { week: { from: "2099-01-05", to: "2099-01-11" }, days: menuDays("2099-01-05", [[meal("조식", ["가상 다음 주 빵"])]]) } }),
    diner("dorm-b", "생활관", "가상 오름", { week: null, days: [] }),
  ],
  ...extra,
});

// 가짜 화면. campus-map.js가 쓰는 만큼만 흉내 낸다.
// renderer는 그리기 장치 이름(지어낸 이름)이다. 주지 않으면 이름을 알려 주지 않는 브라우저다. ink를 주면 2D 캔버스에 그린 것을 거기에 적는다
// ([몇째 캔버스, 한 일, 값…]. 값을 넣은 것은 한 일이 "="이다). onSeat를 주면 자리 고르기(seatBubbles)를 부를 때마다 그 값들로 부른다.
// saved는 브라우저에 적어 둔 값(localStorage)이다. null이면 적어 둘 수 없는 브라우저다. painter를 주면 CPU로 그리는 계산(createMapPainter)이 있는
// 브라우저이고, 주지 않으면 2D 캔버스의 화소를 읽을 수 없어 CPU로도 그리지 못하는 브라우저다.
// routes.menus를 주면 식단을 그리는 파일(campus-map-menus.js)도 함께 돌고, 그 파일의 시계도 pass로 간다. 주지 않으면 그 파일을 받지 못한 화면이다.
function page({ webgl = true, reduced = false, lang = "ko", theme = "light", routes = {}, size = [800, 400], observers = true, renderer = null, pixelRatio = 1, ink = null, rects = {}, onSeat = null, saved = {}, painter = null } = {}) {
  let sheets = 0;
  const frames = [], fetched = [], timers = [], gl = { draws: 0, uploads: 0, pictures: 0 };
  const state = { reduced, size, hidden: false, cancelled: 0, scrolled: 0, focusOptions: [], clock: 0 };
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
    append(...nodes) { this.children.push(...nodes); for (const node of nodes) { node.parent = this; node.connect?.(true); } }
    replaceChildren(...nodes) { this.text = ""; for (const node of this.children) node.connect?.(false); this.children = []; this.append(...nodes); }
    // 문서에서 빠진 요소(다시 그리며 치운 것)를 가린다.
    connect(on) { this.isConnected = on; for (const node of this.children) node.connect?.(on); }
    after(node) { this.next = node; }
    remove() { this.removed = true; }
    addEventListener(type, listener, options) { (this.listeners.get(type) ?? this.listeners.set(type, []).get(type)).push({ listener, options }); }
    fire(type, event = {}) { const full = { type, target: this, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, stopPropagation() {}, ...event }; for (const { listener } of this.listeners.get(type) ?? []) listener(full); return full; }
    click() { return this.fire("click"); }
    focus(options) { document.activeElement = this; state.focusOptions.push(options); }
    scrollIntoView() { state.scrolled++; }
    setPointerCapture() {}
    get offsetWidth() { return this.classes.has("campus-map-bubble") || this.classes.has("campus-map-name") ? 110 : 0; }
    get offsetHeight() { return this.classes.has("campus-map-bubble") || this.classes.has("campus-map-name") ? 36 : 0; }
    // 움직임(transform)을 뺀 자리. 보이는 자리는 getBoundingClientRect가 준다.
    get offsetLeft() { return rects[this.id]?.[0] ?? 0; }
    getBoundingClientRect() {
      // 실제 화면의 자리 값처럼 오른쪽·아래도 준다(건물 안내 판이 지도를 가린 폭을 잴 때 읽는다).
      const box = (left, top, width, height) => ({ left, top, width, height, right: left + width, bottom: top + height });
      if (this.id === "campus-map-controls") return box(state.size[0] - 56, state.size[1] - 160, 44, 148);
      if (this.id === "campus-map-canvas" || this.id === "campus-map-stage") return box(0, 0, this.isConnected ? state.size[0] : 0, this.isConnected ? state.size[1] : 0);
      // 검사가 정해 준 자리(rects: 지도 자리 기준 [왼쪽, 위, 폭, 높이]). 알림 줄이나 건물 안내 판처럼 보일 때만 자리를 차지하는 것에 쓴다.
      const rect = this.hidden ? null : rects[this.id];
      return rect ? box(rect[0] + (rects.slide ?? 0), ...rect.slice(1)) : box(0, 0, 0, 0);
    }
    getContext(kind) {
      if (kind === "2d") {
        const sheetNo = sheets++, pixels = (w, h) => { const data = new Uint8ClampedArray(w * h * 4); for (let i = 0; i < data.length; i++) data[i] = [51, 102, 204, 255][i % 4]; return { data }; };
        const readable = painter ? { getImageData: (x, y, w, h) => pixels(w, h), createImageData: (w, h) => pixels(w, h), putImageData: picture => { if (picture.drawn) gl.pictures++; } } : {};
        return new Proxy(readable, { get: (target, name) => (name in target ? target[name] : (...values) => { ink?.push([sheetNo, name, ...values]); }), set: (target, name, value) => { target[name] = value; ink?.push([sheetNo, "=", name, value]); return true; } });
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
    // 시계는 검사가 돌린다(pass). settle()은 끊긴 받기를 다시 하는 시간까지 기다린다.
    setTimeout: (callback, ms = 0) => { timers.push({ at: state.clock + ms, callback }); return timers.length; },
    clearTimeout: id => { if (timers[id - 1]) timers[id - 1].callback = null; },
    ...(saved ? { localStorage: { getItem: key => saved[key] ?? null, setItem: (key, value) => { saved[key] = String(value); } } } : {}),
    fetch: async url => {
      fetched.push(url);
      // 공지 주소는 따로 답한다. 정해 주지 않으면 서버에 그 주소가 없는 것(404)으로 답한다. 그래서 공지를 다루지 않는 검사는
      // 공지를 받지 못해도 지도와 장소가 전과 같다는 것을 함께 확인한다. 답을 Promise로 주면 그것이 풀릴 때까지 기다린다.
      // 한국어가 아닌 화면은 주소 끝에 ?lang=을 붙인다(#116). 장소·공지의 답을 함수로 주면 그 언어(ko · en · zh · hi)로 불러 답을 얻는다.
      const [path, query = ""] = url.split("?");
      const lang = /(?:^|&)lang=(\w+)/.exec(query)?.[1] ?? "ko";
      const pick = route => (typeof route === "function" ? route(lang) : route);
      const answer = await (path === NOTICES ? pick(routes.notices) ?? 404 : path === MENUS ? pick(routes.menus) : (url.startsWith("/api/") ? pick(routes.places) : routes.map) ?? (url.startsWith("/api/") ? fictionalPins() : mapData));
      if (answer instanceof Error) throw answer;
      return typeof answer === "number" ? { ok: false, status: answer, json: async () => ({}) } : { ok: true, status: 200, json: async () => answer };
    },
    addEventListener(type, listener) { this.listeners.set(type, listener); },
  };
  const context = { document, window, URL, onSeat, performance: { now: () => state.clock }, ImageData: class { constructor(data, width, height) { Object.assign(this, { data, width, height, drawn: true }); } }, ...(painter ? { createMapPainter: painter } : {}), ...("menus" in routes ? { Date: class extends Date { static now() { return 4070908800000 + state.clock; } } } : {}), ...(observers ? { MutationObserver: observer("mutation"), ResizeObserver: observer("resize"), IntersectionObserver: observer("intersection") } : {}) };
  runInNewContext(`${hindi}\n${language}\nuiLang = ${JSON.stringify(lang)};\nglobalThis.changeLanguage = value => { uiLang = value; for (const listener of langListeners) listener(); };\n${seats}\nif (onSeat) { const plain = seatBubbles; seatBubbles = (...values) => { onSeat(values); return plain(...values); }; }\n${"menus" in routes ? menuScript : ""}\n${script}`, context);
  const pass = ms => { state.clock += ms; for (const timer of [...timers]) if (timer.callback && timer.at <= state.clock) { const run = timer.callback; timer.callback = null; run(); } };
  const settle = async () => { for (let round = 0; round < 2; round++) { for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve)); if (!round) pass(1300); } };
  let clock = 0;
  return {
    nodes, root, document, window, frames, fetched, gl, state, watchers, media, settle, pass, saved, language: context.changeLanguage, html: html_,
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
const lineOf = button => button.parent.all("campus-map-line")[button.parent.all("campus-map-bubble").indexOf(button)];
const pointOf = button => numbers(lineOf(button));
// 말풍선 한가운데가 그 점에서 떨어진 거리. 자리를 바꾸면 이 값이 바뀐다(가짜 화면의 말풍선은 110×36이다).
const offsetOf = button => { const [x, y] = numbers(button), [px, py] = pointOf(button); return [x + 55 - px, y + 18 - py]; };
const apart = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
// 그려진 줄기는 건물 위의 점에서 시작해 말풍선 가장자리에서 끝난다. 말풍선이 점의 위나 아래에 있으면 점에서 가까운 곳이고(모서리에서는 12px까지 안쪽. 점의 높이가
// 말풍선에 가까울수록 모서리에 가깝다), 점의 높이가 말풍선의 높이 안에 들면 옆면의 그 높이다. 줄기의 자리(--map-x, --map-y)는 말풍선 테두리(1px) 안쪽에서 잰 값이고, 길이는 --map-w, 방향은 --map-a(라디안)이다. w × h는 말풍선의 크기다.
function assertStem(button, w, h, label) {
  const stem = lineOf(button).all("campus-map-line-stem")[0], [x, y] = numbers(button), point = pointOf(button);
  const length = Number.parseFloat(stem.style.props.get("--map-w")), angle = Number.parseFloat(stem.style.props.get("--map-a"));
  const to = [point[0] + length * Math.cos(angle), point[1] + length * Math.sin(angle)];
  const inset = Math.max(0, Math.min(12, point[1] <= y ? y - point[1] : point[1] - y - h));
  const nearest = [Math.max(x + inset, Math.min(x + w - inset, point[0])), Math.max(y, Math.min(y + h, point[1]))];
  assert.ok(apart(to, nearest) < 0.6, `${label}: 줄기 끝이 말풍선 가장자리에서 ${apart(to, nearest).toFixed(1)}px 떨어져 있다`);
}
async function mapPage(options) {
  const app = page(options);
  await app.see();
  app.frame();
  return app;
}
// 자리 고르기(campus-map-seats.js)만 따로 부른다. 화면도 지도도 쓰지 않는 계산이다.
const seatBubbles = runInNewContext(`${seats}\nseatBubbles`, {});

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
    assert.match(section, new RegExp(`<button type="button" class="campus-map-control" id="${id}" aria-label="지도 [^"]+"><svg\\b[^>]*aria-hidden="true"`));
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
  // 자리 고르기와 CPU로 그리는 계산은 지도보다 먼저 온다.
  for (const name of ["campus-map-seats.js", "campus-map-soft.js"]) {
    const at = head.indexOf(`<script src="/chat-assets/${name}" defer></script>`);
    assert.ok(at > 0 && at < head.indexOf("/chat-assets/campus-map.js"), name);
    assert.doesNotMatch(asset(name), /\b(?:document|window|innerHTML|localStorage|fetch)\b/, `${name}: 화면을 건드리지 않는 계산이다`);
  }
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
  for (const name of ["x", "y", "w"]) assert.match(rules, new RegExp(`var\\(--map-${name}, 0\\)`));
  // 외부 라이브러리와 네트워크 주소를 쓰지 않는다.
  assert.equal(/\bimport\s*[({"']|\brequire\(|https?:\/\/[a-z0-9]/i.test(script), false);
});

test("지도에 보이는 화면 문구는 영어·중국어·힌디어 사전에 모두 있다", () => {
  const visible = section.replace(/<!--[\s\S]*?-->/g, "");
  const texts = [...visible.matchAll(/>([^<>]*[가-힣][^<>]*)</g)].map(match => match[1].trim());
  const labels = [...visible.matchAll(/aria-label="([^"]+)"/g)].map(match => match[1]);
  const said = [...script.matchAll(/\b(?:say|showStatus)\(\s*"((?:[^"\\]|\\.)+)"/g)].map(match => match[1]);
  const fields = [...script.match(/const placeFields = (\[\[[\s\S]*?\]\]);/)[1].matchAll(/, "([^"]+)"\]/g)].map(match => match[1]);
  assert.equal(fields.length, 7);
  const keys = new Set([...texts, ...labels, ...said, ...fields]);
  assert.ok(keys.size >= 43, `열쇠 ${keys.size}개`);
  for (const key of ["공지 지도", "공지 {notices}건", "상단 고정", "부서 위치", "{time} 기준", "학교 공지를 불러오지 못했어요.", "건물을 확인하지 못한 공지 {count}건"]) assert.ok(keys.has(key), key);
  assert.deepEqual([tables.en["공지 지도"], tables.zh["공지 지도"], tables.hi["공지 지도"]], ["Notice map", "公告地图", "नोटिस मैप"]);
  for (const key of keys) {
    for (const lang of languages) {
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
  const app = page({ routes: { notices: fictionalNotices() } });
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
  // 장소만 있는 건물의 말풍선에는 이름만 적는다. 몇 곳인지는 낭독 이름에 있다.
  assert.equal(app.bubble("학생회관").textContent, "학생회관");
  assert.equal(app.bubble("학생회관").all("campus-map-bubble-n").length, 0);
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
  for (const lang of languages) assert.equal(Object.hasOwn(tables[lang], "공식 페이지에서 다시 확인해 주세요."), false, lang);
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

test("지도를 돌리는 동안 말풍선은 이름을 보인 채 건물을 따라가고, 자리를 바꿔 앉을 때에도 1초에 260px보다 빨리 옮겨 가지 않는다", async () => {
  // 저장소 소유자 요청(2026-12-27): 말풍선이 너무 빠르게 휙휙 지나가지 않게, 도중에 숫자만 남지 않게 한다. 전에는 돌리는 장마다 자리를 다시 골라
  // 1초에 1,413px까지 옮겨 갔고(실제 브라우저에서 잰 값), 자리가 모자라면 숫자만 남겼다.
  for (const size of [[1034, 480], [674, 452], [336, 420]]) {
    const app = await mapPage({ routes: liveLike(), size }), canvas = app.node("canvas"), label = size.join("×");
    // 좁은 지도의 말풍선은 화면에 서 있으므로 화면에서 옮겨 간 거리로, 넓은 지도에서는 건물에서 떨어진 거리로 잰다.
    const held = size[0] < 560;
    rest(app);
    // 지도 가장자리에 붙여 그린 말풍선은 건물만 움직여도 건물에서 떨어진 거리가 바뀌므로 빠르기를 재지 않는다.
    const look = () => new Map(shownIn(app).map(button => { const [x, y] = numbers(button); return [button, { offset: held ? [x, y] : offsetOf(button), edge: x < 4.2 || y < 4.2 || x > size[0] - 114.2 || y > size[1] - 38.2 }]; }));
    let before = look(), fastest = 0, moved = 0;
    const go = () => {
      const more = app.frame(1 / 60), now = look();
      for (const [button, { offset, edge }] of now) {
        const was = before.get(button);
        assertStem(button, 110, 36, `${label}: ${nameOf(button)}`);
        if (!was || edge || was.edge) continue;
        const step = apart(offset, was.offset);
        fastest = Math.max(fastest, step * 60); moved += step;
      }
      if (size[0] > 1000) assert.equal(now.size, 12, `${label}: 돌리는 동안에도 열두 말풍선이 모두 보인다`);
      before = now;
      return more;
    };
    canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
    for (let step = 1; step <= 100; step++) { canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 5 + step * 4, clientY: 5 }); go(); }
    canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: 405, clientY: 5 });
    let frames = 0;
    while (go() && frames < 600) frames++;
    assert.ok(moved > 100, `${label}: 자리를 바꿔 앉은 말풍선이 있다 (모두 ${moved.toFixed(0)}px)`);
    // 자리는 0.1px 단위로 적히므로 그만큼(1초에 25px)은 봐준다.
    assert.ok(fastest < 285, `${label}: 건물에 대해 가장 빨리 움직인 말풍선 1초에 ${fastest.toFixed(0)}px`);
    assert.ok(frames / 60 < 3, `${label}: 손을 뗀 뒤 모두 자리를 잡기까지 ${(frames / 60).toFixed(1)}초`);
    assertTidy(app, size, `${label}: 손을 뗀 뒤`);
    // 카메라가 그대로면 말풍선도 그대로다. 말풍선에 마우스를 올려 지도를 다시 그려도 앉은 자리를 옮기지 않는다.
    const still = seating(app);
    app.node("canvas").fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 40, clientY: 40 });
    app.node("canvas").fire("pointerleave", {}); rest(app);
    assert.deepEqual(seating(app), still, `${label}: 쉬는 동안`);
  }
  // 동작 줄이기에서는 미끄러지지 않는다. 단추나 키로 움직이면 한 장 만에 새 시점에 서고, 말풍선도 그 장에 멈춘 화면의 자리에 앉는다.
  const snap = await mapPage({ routes: liveLike(), size: [1034, 480], reduced: true });
  for (let turn = 0; turn < 30; turn++) {
    snap.node("canvas").fire("keydown", { key: "ArrowLeft" });
    snap.frame(0.016);
    assert.equal(snap.frames.length, 0, "한 장으로 끝난다");
    assertTidy(snap, [1034, 480], `동작 줄이기에서 ${turn + 1}번 돌린 화면`);
  }
});

// 보이는 말풍선끼리 겹친 곳: "이름/이름" → 겹친 깊이(px, 두 네모를 떼어 놓으려면 옮겨야 하는 가장 짧은 거리). 2px까지는 겹친 것으로 치지 않는다.
const overlaps = app => {
  const boxes = shownIn(app).map(button => [nameOf(button), [...numbers(button).slice(0, 2), 110, 36]]), found = new Map();
  boxes.forEach(([a, first], index) => boxes.slice(index + 1).forEach(([b, second]) => { const deep = -between(first, second); if (deep > 2.2) found.set(`${a}/${b}`, deep); }));
  return found;
};

test("공지가 늦게 오거나 지도 크기가 바뀌어 배치가 통째로 바뀌어도 말풍선은 서로를 지나가지 않고 새 자리에서 나타난다", async () => {
  // 전에는 말풍선이 한꺼번에 새 자리로 미끄러지며 서로 겹치고 길을 막았다. 공지가 지도보다 0.3초만 늦게 와도 그랬다(실제 화면에서 길게는 5.7초).
  const watch = (app, label) => {
    let frames = 0;
    do {
      assert.deepEqual([...overlaps(app).keys()], [], `${label}: ${frames}번째 장에 겹친 말풍선`);
      assert.equal(shownIn(app).length, 12, `${label}: ${frames}번째 장에 보이는 말풍선`);
    } while (app.frame(1 / 60) && ++frames < 2000);
  };
  for (const size of [[1034, 480], [674, 452], [336, 420], [306, 420]]) for (const after of [6, 60, 150]) {
    let release;
    const routes = liveLike(), answer = routes.notices;
    routes.notices = new Promise(resolve => { release = () => resolve(answer); });
    const app = await mapPage({ routes, size }), label = `${size.join("×")}, 공지가 ${after}장 뒤에 옴`;
    for (let turn = 0; turn < after; turn++) app.frame(1 / 60);
    release(); await app.settle(); app.frame(1 / 60);
    watch(app, label);
    assertTidy(app, size, label);
  }
  // 처음 보기에 서 있던 지도와 아직 처음 도는 지도의 크기가 바뀐다(휴대전화를 돌리거나 창을 좁힌다).
  for (const [from, to] of [[[1034, 480], [674, 452]], [[1034, 480], [336, 420]], [[336, 420], [866, 442]], [[674, 452], [306, 420]]]) for (const turning of [false, true]) {
    const app = await mapPage({ routes: liveLike(), size: from }), label = `${from.join("×")}에서 ${to.join("×")}로${turning ? " (도는 도중)" : ""}`;
    if (turning) for (let turn = 0; turn < 60; turn++) app.frame(1 / 60); else rest(app);
    app.state.size = to;
    for (const watcher of app.watchers.resize) watcher.callback([]);
    app.frame(1 / 60);
    watch(app, label);
    assertTidy(app, to, label);
  }
});

test("돌리다가 겹친 두 말풍선은 하나가 잠깐 비켰다가 제자리에서 다시 나타나고, 고른 말풍선과 초점이 있는 말풍선은 비키지 않는다", async () => {
  // 밀어내는 힘만으로는 못 떼어 놓는 때가 있었다(전에는 이 끌기에서 35px까지, 0.4초 넘게 겹쳤다). 글자를 가릴 만큼(6px 넘게) 겹치면 바로 비키고, 테두리만 스치면 0.3초까지 봐준다.
  // 아래 화면들에서는 돌리는 동안 건물이 모두 지도 안에 있으므로, 숨은 말풍선은 비킨 말풍선이다.
  const turn = async (size, focused = null) => {
    const app = await mapPage({ routes: liveLike(), size }), canvas = app.node("canvas"), at = step => `${size.join("×")}${focused ? `, ${focused}에 초점` : ""}: ${step}`;
    rest(app);
    if (focused) app.bubble(focused).focus();
    const touching = new Map(), away = new Map(), gone = [];
    let frame = 0;
    const go = () => {
      const more = app.frame(1 / 60), now = overlaps(app);
      frame++;
      for (const [pair, deep] of now) {
        assert.ok(deep < 6.3, at(`${frame}번째 장에 ${pair}가 ${deep.toFixed(1)}px 겹친다`));
        touching.set(pair, (touching.get(pair) ?? 0) + 1);
        assert.ok(touching.get(pair) <= 20, at(`${pair}가 ${touching.get(pair)}장째 겹쳐 있다`));
      }
      for (const pair of [...touching.keys()]) if (!now.has(pair)) touching.delete(pair);
      for (const button of app.bubbles()) {
        const name = nameOf(button), off = button.classes.has("off");
        if (off && !away.has(name)) away.set(name, frame);
        else if (!off && away.has(name)) {
          gone.push([name, frame - away.get(name)]); away.delete(name);
          assert.ok(![...now.keys()].some(pair => pair.split("/").includes(name)), at(`${name}이 빈 자리에서 다시 나타난다`));
        }
      }
      assert.ok(away.size <= 4, at(`${frame}번째 장에 ${away.size}개가 비켜 있다`));
      return more;
    };
    canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
    for (let step = 1; step <= 100; step++) { canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 5 + step * 7, clientY: 5 }); go(); }
    canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: 705, clientY: 5 });
    while (go() && frame < 1000);
    assert.ok(frame < 400, at(`${frame}장 만에 선다`));
    assert.equal(assertTidy(app, size, at("선 뒤")).length, 12, at("선 뒤에는 모두 보인다"));
    assert.ok(gone.every(([, frames]) => frames >= 10 && frames < 90), at(`비켜 있던 시간 ${gone.map(([name, frames]) => `${name} ${(frames / 60).toFixed(2)}초`).join(", ")}`));
    return gone.map(([name]) => name);
  };
  for (const size of [[726, 420], [674, 452]]) {
    const gone = await turn(size);
    assert.ok(gone.length > 0 && gone.length < 12, `${size.join("×")}: 비킨 말풍선 ${gone.length}번`);
    // 비켰던 말풍선에 초점을 두고 똑같이 돌리면 그 말풍선은 비키지 않는다.
    for (const name of new Set(gone)) assert.ok(!(await turn(size, name)).includes(name), `${size.join("×")}: 초점이 있는 ${name}`);
  }
  // 고른 건물의 말풍선은 지도가 그 건물로 다가가고 처음 보기로 돌아오는 내내 보인다.
  for (const size of [[1034, 480], [674, 452], [336, 420]]) {
    const names = (await mapPage({ routes: liveLike(), size, reduced: true })).bubbles().map(nameOf);
    for (const name of names) {
      const app = await mapPage({ routes: liveLike(), size });
      rest(app); app.bubble(name).click();
      for (let frames = 0; app.frame(1 / 60) && frames < 600; frames++) assert.ok(!app.bubble(name).classes.has("off"), `${size.join("×")}: 고른 ${name} 말풍선 (${frames}번째 장)`);
    }
  }
  // 비켜 있을 때 동작 줄이기를 켜면 바로 다시 보인다.
  const app = await mapPage({ routes: liveLike(), size: [674, 452] }), canvas = app.node("canvas");
  rest(app);
  canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
  for (let step = 1; shownIn(app).length === 12 && step <= 100; step++) { canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 5 + step * 7, clientY: 5 }); app.frame(1 / 60); }
  assert.ok(shownIn(app).length < 12, "비켜 있는 말풍선이 있다");
  app.state.reduced = true;
  for (const listener of app.media.get("(prefers-reduced-motion: reduce)").listeners) listener({ matches: true });
  app.frame(1 / 60);
  assert.equal(shownIn(app).length, 12);
  // 나타나고 사라지는 데 걸리는 시간은 campus-map.css와 코드에 한 번씩 적혀 있다. 다 사라지기 전에 다시 나타나지 않는다.
  const css = readFileSync(new URL("../../app/chat_web/assets/campus-map.css", import.meta.url), "utf8"), code = readFileSync(new URL("../../app/chat_web/assets/campus-map.js", import.meta.url), "utf8");
  const inTime = Number(css.match(/^\.campus-map-bubble, [^{]*\{ transition: opacity \.(\d+)s/m)?.[1]) * 10, outTime = Number(css.match(/^\.campus-map-bubble\.off, [^{]*\{[^}]*transition-duration: \.(\d+)s/m)?.[1]) * 10;
  assert.equal(Number(code.match(/FADE_IN = (\d+)/)[1]), inTime);
  assert.ok(Number(code.match(/AWAY = (\d+)/)[1]) > outTime && outTime > 0, `사라지는 데 ${outTime}ms`);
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

// 마우스를 지도 위에서 실제로 움직인다. 화면 좌표가 바뀌는 이동이다.
const aimAtMap = (app, at) => { for (const [i, x] of [100, 120].entries()) app.node("stage").fire("pointermove", { pointerType: "mouse", screenX: x, screenY: 100, timeStamp: at + i }); };
const roll = (app, deltaY, timeStamp, more = {}) => app.node("stage").fire("wheel", { deltaY, timeStamp, ...more }).defaultPrevented;

test("휠은 말풍선과 단추 위까지 지도 어디에서나 확대·축소이고, 마우스를 지도에 댄 뒤에만 그렇다", async () => {
  // 저장소 소유자 요청(2026-12-28): 말풍선 위에서 휠을 굴리면 페이지가 내려갔다. 지도가 확대·축소되어야 한다.
  const app = await mapPage({ reduced: true });
  const stage = app.node("stage"), canvas = app.node("canvas");
  // 캔버스가 아니라 캔버스·말풍선·단추를 모두 담은 칸이 받는다. 그래서 마우스가 말풍선 위에 있어도 같다.
  assert.equal(JSON.stringify(stage.listeners.get("wheel").map(entry => entry.options)), '[{"passive":false}]');
  assert.equal(canvas.listeners.has("wheel"), false);
  assert.equal(roll(app, 120, 1000), false, "마우스를 대지 않았으면 페이지의 것이다");
  assert.equal(app.frames.length, 0, "카메라가 움직이지 않아 그리기도 없다");
  aimAtMap(app, 2000);
  assert.equal(roll(app, 120, 2100), true); assert.equal(app.frame(), 1);
  assert.equal(roll(app, -120, 2200), true); app.frame();
  assert.equal(roll(app, 0, 2300, { deltaX: 60 }), false, "옆으로 미는 휠은 건드리지 않는다");
  stage.fire("pointerleave");
  assert.equal(roll(app, 120, 2400), false, "지도 밖으로 나갔다 오면 다시 대야 한다");
  stage.fire("pointerdown", { pointerType: "mouse", screenX: 100, screenY: 100, timeStamp: 2500 });
  assert.equal(roll(app, 120, 2510), true, "누른 것은 댄 것이다");
});

test("페이지를 내리다가 마우스 밑으로 들어온 지도는 휠을 붙잡지 않는다", async () => {
  const app = await mapPage({ reduced: true }), stage = app.node("stage");
  const move = (screenX, timeStamp, pointerType = "mouse") => stage.fire("pointermove", { pointerType, screenX, screenY: 100, timeStamp });
  // 페이지가 밀리면 브라우저는 화면 좌표가 그대로인 이동을 만든다.
  for (const at of [1000, 1100, 1200, 1300]) { move(100, at); assert.equal(roll(app, 120, at + 10), false); }
  // 굴리는 동안과 멈춘 직후의 이동은 손이 떨린 것으로 본다. 그 뒤에도 8px까지는 그렇다.
  move(140, 1500); assert.equal(roll(app, 120, 1510), false);
  move(141, 1900); move(148, 1910); assert.equal(roll(app, 120, 1920), false);
  // 손가락으로 민 것은 마우스를 댄 것이 아니다.
  move(148, 3000); move(400, 3010, "touch"); assert.equal(roll(app, 120, 3020), false);
  assert.equal(app.frames.length, 0);
  // 멈춘 뒤 마우스를 직접 움직이면 지도의 것이 된다.
  move(148, 4000); move(160, 4010); assert.equal(roll(app, 120, 4020), true);
});

test("더 물러나거나 다가갈 수 없는 끝에서는 쉬었다가 다시 굴린 휠을 페이지에 넘긴다", async () => {
  for (const deltaY of [120, -120]) {
    const app = await mapPage({ reduced: true });
    aimAtMap(app, 1000);
    let at = 1100;
    for (let i = 0; i < 60; i += 1, at += 50) assert.equal(roll(app, deltaY, at), true, "한 번에 이어 굴린 휠은 끝에 닿아도 지도의 것이다");
    app.frame();
    assert.equal(roll(app, deltaY, at + 400), false, "쉬었다가 같은 쪽으로 굴리면 페이지가 움직인다");
    assert.equal(roll(app, -deltaY, at + 420), false, "페이지로 넘어간 뒤에는 반대쪽도 페이지의 것이다");
    aimAtMap(app, at + 1000);
    assert.equal(roll(app, -deltaY, at + 1100), true, "다시 대면 끝에서 돌아온다");
  }
});

test("Ctrl(맥은 Command)을 누른 휠과 트랙패드 오므리기는 늘 지도의 것이다", async () => {
  const app = await mapPage({ reduced: true });
  assert.equal(roll(app, 120, 1000, { ctrlKey: true }), true); assert.equal(app.frame(), 1);
  assert.equal(roll(app, 120, 1100, { metaKey: true }), true); app.frame();
  for (let i = 0; i < 40; i += 1) assert.equal(roll(app, 120, 2000 + i * 500, { ctrlKey: true }), true, "끝에서도 브라우저의 글자 확대로 새지 않는다");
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

// ----- 말풍선 자리 -----
// 아래 검사들은 지금 서버가 주는 것과 같은 열두 건물(공지가 붙은 넷, 장소가 붙은 열. 본관과 벤처창업관은 둘 다)로 된 지도를 쓴다. 글은 모두 지어낸 것이다.
const liveLike = () => {
  let no = 0;
  const placed = { 본관: 1, 테크노관: 1, 디지털관: 1, 글로벌관: 1, 학생회관: 3, 산학협력관: 1, 도서관: 2, 에디슨관: 1, 공동실험실습관: 1, 벤처창업관: 1 }, posted = { 본관: 12, 벤처창업관: 3, 생활관: 2, 국제교육관: 1 };
  return {
    places: { pins: Object.entries(placed).map(([building, count]) => ({ building, places: Array.from({ length: count }, (_, index) => place(`p-${building}-${index}`, `가상 장소 ${building} ${index}`, `${building} 가상 위치`)) })), unpinned: [] },
    notices: fictionalNotices({ pins: Object.entries(posted).map(([building, count]) => ({ building, notices: Array.from({ length: count }, () => notice(++no, `가상 공지 ${no}`, { office: office("가상 부서", `${building} 101호`, "가상 부서 안내") })) })), unpinned: [] }),
  };
};
// 가상 장소를 하나씩 붙인 지도.
const oneEach = names => ({ places: { pins: names.map((building, index) => ({ building, places: [place(`one-${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } });
const buildingNames = [...new Set(mapData.buildings.map(building => building.name))].filter(Boolean);
const nameOf = button => button.all("campus-map-bubble-name")[0].textContent;
const shownIn = app => app.bubbles().filter(button => !button.classes.has("off"));
// 말풍선마다 놓인 자리. 멈춘 지도에서는 건물 위의 점이 화면 밖에 있거나, 건물 안내 판에 가리거나, 판 때문에 자리가 모자란 말풍선만 숨는다.
const seating = app => app.bubbles().map(button => `${nameOf(button)}: ${button.classes.has("off") ? "숨김" : where(button)}`);
// 더 그릴 것이 없을 때까지 장을 넘긴다.
const rest = app => { let frames = 0; while (app.frame(1 / 60) && frames < 2000) frames++; return frames; };
// 정해진 순서의 가짜 난수. 검사를 다시 돌려도 같은 조작이 나온다.
const dice = seed => () => { seed = (seed + 0x6D2B79F5) >>> 0; let t = seed; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
// 두 네모([왼쪽, 위, 폭, 높이]) 사이의 px. 겹치면 0보다 작다.
const between = (a, b) => Math.max(a[0] - b[0] - b[2], b[0] - a[0] - a[2], a[1] - b[1] - b[3], b[1] - a[1] - a[3]);
// 제자리에 선 화면의 말풍선이 자리 규칙을 지키는지 본다. 가짜 화면의 말풍선은 모두 110×36이고, 지도 단추 묶음은 오른쪽 아래 44×148이다.
//  · 말풍선은 지도 자리 안에 있다(왼쪽·오른쪽·위 4px, 아래 2px 안쪽).
//  · 말풍선끼리 least(px)보다 가깝지 않다. 지도 단추와 blocks에 준 자리(알림 줄, 건물 안내 판)를 덮지 않는다.
//  · 이름이 보인다. 줄기는 건물 위의 점에서 시작해 말풍선 가장자리에서 끝난다(assertStem).
// 자리는 0.1px 단위로 적히므로 그만큼은 봐준다.
const controlsAt = size => [size[0] - 56, size[1] - 160, 44, 148];
function assertTidy(app, size, label, { blocks = [], least = 2 } = {}) {
  const boxes = shownIn(app).map(button => { const [x, y] = numbers(button); assertStem(button, 110, 36, `${label}: ${nameOf(button)}`); return { name: nameOf(button), rect: [x, y, 110, 36] }; });
  for (const [index, { name, rect: [x, y, w, h], rect }] of boxes.entries()) {
    assert.ok(name, `${label}: 이름이 없는 말풍선`);
    assert.ok(x > 3.8 && y > 3.8 && x + w < size[0] - 3.8 && y + h < size[1] - 1.8, `${label}: ${name} 말풍선이 지도 가장자리에 걸린다 (${x}, ${y})`);
    for (const block of [controlsAt(size), ...blocks]) assert.ok(between(rect, block) > -0.2, `${label}: ${name} 말풍선이 지도 단추나 알림 줄, 안내 판을 덮는다 (${x}, ${y})`);
    for (const other of boxes.slice(index + 1)) assert.ok(between(rect, other.rect) > least - 0.2, `${label}: ${name}과 ${other.name} 말풍선 사이가 ${between(rect, other.rect).toFixed(1)}px이다`);
  }
  return boxes;
}
// 보이는 이름표(말풍선이 없는 건물의 이름 글자).
const tags = app => app.node("labels").all("campus-map-name").filter(node => !node.classes.has("off"));

test("돌리거나 확대한 뒤 처음 보기로 돌아오면 말풍선도 처음과 같은 자리에 같은 모양으로 선다", async () => {
  // 전에는 말풍선이 지난 장에 앉았던 자리를 늘 먼저 다시 골라, 돌아온 길에 따라 처음과 다른 자리에 서거나 이름 든 말풍선이 숫자 핀으로(또는 그 반대로) 남았다.
  const keys = ["ArrowLeft", "ArrowLeft", "ArrowRight", "ArrowRight", "ArrowUp", "ArrowDown", "+", "-"];
  for (const size of [[1034, 480], [800, 420], [633, 420], [336, 420]]) for (const reduced of [false, true]) {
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
      // 돌려 놓은 화면에서도 말풍선과 줄기는 겹치지 않는다. 2px 간격까지는 보지 않는다: 자리 고르기는 멀리 떼어 놓는 것보다 거의 닿은 채 두는 편이
      // 나을 때 그대로 둔다(campus-map-seats.js의 emptySpot). 아무렇게나 돌린 1,080가지 화면에서 재면 2~5번 있는 일이고, 겹친 적은 없다.
      assertTidy(app, size, at(`${round + 1}번째로 돌린 화면`), { least: 0.2 });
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
    // 건물로 다가간 화면에는 말풍선이 없는 건물의 이름표가 보인다(폭이 좁으면 말풍선이 자리를 다 쓴다). 닫으면 처음 보기로 돌아가는 첫 장부터 이름표는 없고, 돌아온 뒤에도 없다.
    if (size[0] > 600) assert.ok(tags(app).length > 0, at("다가간 화면에는 이름표가 보인다"));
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
  for (const [size, pixelRatio] of [[[673.6, 470.4], 1.25], [[335.33, 420.5], 2.625]]) {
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
  for (const size of [[1034, 480], [800, 440], [674, 452], [336, 420]]) {
    const at = step => `${size.join("×")}: ${step}`;
    const still = await mapPage({ routes: liveLike(), size, reduced: true });
    assert.equal(still.frames.length, 0);
    const base = seating(still);
    assert.equal(assertTidy(still, size, at("바로 놓은 화면")).length, 12);
    const moving = await mapPage({ routes: liveLike(), size });
    assert.equal(moving.frames.length, 1, "처음 도는 움직임이 있다");
    // 도는 동안 말풍선은 처음 보기의 자리에 앉은 채 건물을 따라간다. 건물 위의 점에서 떨어진 거리도 거의 그대로다. 서로 닿으려는 둘만 말풍선 키의 반보다 조금 비킨다.
    // 좁은 지도에서는 말풍선이 처음부터 처음 보기의 화면 자리에 서 있고 줄기만 건물을 따라간다.
    const where = button => (size[0] < 560 ? numbers(button) : offsetOf(button)), homeOffset = new Map(still.bubbles().map(button => [nameOf(button), where(button)]));
    let turning = 0, followed = 0, strayed = 0, farthest = 0;
    do {
      assert.equal(shownIn(moving).length, 12, at(`도는 ${turning}번째 장에도 열두 말풍선이 모두 보인다`));
      for (const button of moving.bubbles()) {
        const [x, y] = numbers(button);
        if (x < 4.2 || y < 4.2 || x > size[0] - 114.2 || y > size[1] - 38.2) continue;
        const off = apart(where(button), homeOffset.get(nameOf(button)));
        farthest = Math.max(farthest, off);
        if (off < 0.3) followed++; else strayed++;
      }
      turning++;
    } while (moving.frame(1 / 60) && turning < 2000);
    assert.ok(turning > 100 && followed > strayed * 5 && farthest < 18, at(`도는 동안 ${turning}장, 제자리를 지킨 말풍선 ${followed}개, 비킨 말풍선 ${strayed}개(가장 멀리 ${farthest.toFixed(1)}px)`));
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
      assert.equal(late.bubbles().length, 10, "공지가 오기 전에는 장소가 붙은 건물만 있다");
      release(); await late.settle(); rest(late);
      assert.equal(late.bubbles().length, 12);
      assert.deepEqual(seating(late), base, at(after === 90 ? "공지가 도는 도중에 온 화면" : "공지가 다 돈 뒤에 온 화면"));
    }
  }
  // 처음 도는 도중에 지도 크기가 바뀌면 새 크기의 처음 보기로 마저 돌고, 새 크기로 바로 연 화면과 같은 배치로 끝난다.
  // 도는 움직임은 처음부터 다시 하지 않고 남은 만큼만 이어진다(창 크기를 끄는 동안 크기 알림이 이어서 오면, 다시 시작하는 움직임은 끝나지 않는다).
  for (const [from, to] of [[[1034, 480], [674, 452]], [[336, 420], [866, 442]]]) {
    const still = await mapPage({ routes: liveLike(), size: to, reduced: true }), at = step => `처음 도는 도중에 ${from.join("×")}에서 ${to.join("×")}로 바뀐 화면: ${step}`;
    const app = await mapPage({ routes: liveLike(), size: from });
    for (let turn = 0; turn < 10; turn++) app.frame(1 / 60);
    app.state.size = to;
    for (const watcher of app.watchers.resize) watcher.callback([]);
    // 카메라가 도는 시간(INTRO_SECONDS)은 크기가 바뀌어도 그대로다. 건물 위의 점이 움직이는 동안을 센다.
    let left = 0, last = 0, points = app.bubbles().map(pointOf);
    while (app.frame(1 / 60) && left < 2000) { left++; const now = app.bubbles().map(pointOf); if (now.some((point, index) => apart(point, points[index]) > 0)) last = left; points = now; }
    assert.ok(last > 200 && 10 + last <= 4.4 * 60 + 2, at(`도는 움직임은 남은 만큼만 이어진다 (열 장 뒤에 크기가 바뀌고 ${last}장)`));
    assert.deepEqual(seating(app), seating(still), at("끝난 배치"));
    assert.ok(app.bubbles().every((button, index) => apart(pointOf(button), pointOf(still.bubbles()[index])) < 0.01), at("카메라는 새 크기의 처음 보기에 선다"));
  }
});

test("처음 보기로 돌아가는 동안 말풍선은 가는 길의 화면에서 자리를 다시 고르지 않고 처음 보기의 자리로 미끄러져 간다", async () => {
  // 전에는 돌아가는 장마다 자리를 다시 골라, 말풍선이 이 자리 저 자리로 옮겨 다니다가 카메라가 선 뒤에야 제자리를 찾아갔다.
  for (const size of [[1034, 480], [674, 452], [336, 420]]) {
    const calls = [], app = await mapPage({ routes: liveLike(), size, onSeat: values => calls.push(values[2]) });
    rest(app);
    const canvas = app.node("canvas"), first = seating(app), label = size.join("×");
    for (const key of ["ArrowLeft", "ArrowLeft", "ArrowLeft", "ArrowLeft", "ArrowUp"]) canvas.fire("keydown", { key });
    rest(app);
    calls.length = 0;
    app.node("reset").click();
    let frames = 0, covered = 0;
    const from = new Map(shownIn(app).map(button => [button, offsetOf(button)]));
    while (app.frame(1 / 60) && frames < 600) {
      frames++;
      const boxes = shownIn(app).map(button => [...numbers(button), 110, 36]);
      let worst = 0;
      boxes.forEach((a, index) => boxes.slice(index + 1).forEach(b => { const w = Math.min(a[0], b[0]) + 110 - Math.max(a[0], b[0]), h = Math.min(a[1], b[1]) + 36 - Math.max(a[1], b[1]); if (w > 2 && h > 2) worst = Math.max(worst, w * h / 3960); }));
      if (worst > 0.25) covered++;
    }
    assert.deepEqual(seating(app), first, label);
    assert.equal(calls.length, 0, `${label}: 가는 길에는 자리를 다시 고르지 않는다`);
    assert.ok(frames / 60 < 3.2, `${label}: 돌아가 모두 자리를 잡기까지 ${(frames / 60).toFixed(1)}초`);
    assert.ok([...from].some(([button, offset]) => apart(offsetOf(button), offset) > 5), `${label}: 자리를 옮겨 간 말풍선이 있다`);
    // 엇갈려 지나가는 말풍선은 서로 비켜 가므로, 다른 말풍선을 4분의 1 넘게 덮는 때는 길어야 잠깐이다.
    assert.ok(covered / 60 < 0.6, `${label}: 한 말풍선이 다른 말풍선을 4분의 1 넘게 덮은 시간 ${(covered / 60).toFixed(2)}초`);
  }
  // 화면 밖에 있다가 들어오는 건물의 말풍선은 앞서 앉았던 자리에서 미끄러져 오지 않고, 들어온 자리에서 바로 나타난다.
  const zoomed = await mapPage({ routes: liveLike(), size: [674, 452] }), home = await mapPage({ routes: liveLike(), size: [674, 452], reduced: true });
  rest(zoomed);
  for (let press = 0; press < 6; press++) zoomed.node("canvas").fire("keydown", { key: "+" });
  rest(zoomed);
  const away = zoomed.bubbles().filter(button => button.classes.has("off"));
  assert.ok(away.length > 0, "크게 확대하면 화면 밖으로 나가 숨는 말풍선이 있다");
  zoomed.node("reset").click();
  const seen = new Set();
  while (zoomed.frame(1 / 60)) for (const button of away) {
    if (seen.has(button) || button.classes.has("off")) continue;
    seen.add(button);
    const [x, y] = numbers(button);
    if (x < 4.2 || y < 4.2 || x > 674 - 114.2 || y > 452 - 38.2) continue;
    assert.ok(apart(offsetOf(button), offsetOf(home.bubble(nameOf(button)))) < 12, `${nameOf(button)}: 나타난 자리가 처음 보기의 자리에서 ${apart(offsetOf(button), offsetOf(home.bubble(nameOf(button)))).toFixed(1)}px 떨어져 있다`);
  }
  assert.equal(seen.size, away.length);
});

test("처음 보기에서 지도를 조금 움직이면 앉을 수 있는 말풍선은 처음 보기의 자리를 지킨다", async () => {
  // 돌리는 동안에는 지금 앉은 자리를 지키고(PLANS의 calm) 겹칠 것만 비킨다. 그래야 지도를 건드리자마자 말풍선들이 한꺼번에 옮겨 가지 않는다.
  for (const [size, key, least] of [[[1034, 480], "ArrowLeft", 9], [[1034, 480], "ArrowUp", 9], [[674, 452], "ArrowRight", 7]]) {
    const app = await mapPage({ routes: liveLike(), size });
    rest(app);
    const home = new Map(app.bubbles().map(button => [button, offsetOf(button)]));
    app.node("canvas").fire("keydown", { key });
    // 한 걸음(0.35초) 동안만 본다. 멈춘 뒤에 한 번 고르게 다시 앉는 것은 위의 검사에서 본다.
    for (let frame = 0; frame < 21; frame++) app.frame(1 / 60);
    const kept = [...home].filter(([button, offset]) => !button.classes.has("off") && apart(offsetOf(button), offset) < 12).length;
    assert.ok(kept >= least, `${size.join("×")}, ${key}: 처음 보기의 자리를 지킨 말풍선 ${kept}/${home.size}`);
    rest(app);
    assertTidy(app, size, `${size.join("×")}, ${key}`);
  }
});

test("말풍선은 처음 보기로 가는 동안에도 손으로 돌리는 동안에도 지도 자리 밖으로 나가 잘리지 않는다", async () => {
  // 말풍선은 건물을 따라가며 새 자리(건물 위의 점에서 떨어진 거리)로 미끄러진다. 처음 보기로 가는 동안에는 그 자리가 처음 보기에서 고른 자리라, 카메라가 아직
  // 멀리 있으면 지도 가장자리를 넘을 수 있다. 넘으면 가장자리에서 잘려 보이므로 가장자리 안쪽에 붙여 그린다. 줄기는 붙여 그린 말풍선에서 건물 위의 점까지 긋는다.
  // 건물이 화면 밖에 있는 말풍선은 가는 동안에도 보이지 않는다. 가장자리에 붙여 둔 채 떠 있지 않는다.
  const inside = (app, size, at) => {
    for (const button of shownIn(app)) {
      const [x, y] = numbers(button), [px, py] = pointOf(button), label = `${size.join("×")}, ${at}: ${nameOf(button)}`;
      assert.ok(x >= 4 && y >= 4 && x + 110 <= size[0] - 4 && y + 36 <= size[1] - 2, `${label} (${x}, ${y})`);
      assert.ok(px > 7.8 && px < size[0] - 7.8 && py > 7.8 && py < size[1] + 24.2, `${label}의 건물이 화면 밖에 있다 (${px.toFixed(1)}, ${py.toFixed(1)})`);
      assertStem(button, 110, 36, label);
    }
  };
  const stirs = { "13번 돌린 뒤": Array(13).fill("ArrowLeft"), "26번 돌린 뒤": Array(26).fill("ArrowLeft"), "크게 확대한 뒤": Array(6).fill("+"), "확대하고 13번 돌린 뒤": [...Array(6).fill("+"), ...Array(13).fill("ArrowLeft")], "오른쪽으로 돌려 확대한 뒤": [...Array(13).fill("ArrowRight"), ...Array(4).fill("+")] };
  for (const size of [[674, 452], [336, 420]]) for (const [stir, keys] of Object.entries(stirs)) {
    const app = await mapPage({ routes: liveLike(), size });
    rest(app);
    const first = seating(app), atHome = shownIn(app).length, zoomed = stir === "크게 확대한 뒤";
    for (const key of keys) app.node("canvas").fire("keydown", { key });
    rest(app);
    if (zoomed) assert.ok(shownIn(app).length < atHome - 2, `${size.join("×")}: 확대한 화면에는 건물 몇 곳만 보인다(${shownIn(app).length}/${atHome})`);
    app.node("reset").click();
    let frames = 0, whole = null;
    do {
      inside(app, size, `${stir} ${frames}번째 장`);
      // 화면에 들어온 건물의 말풍선이 모두 나타난 첫 장에 본관의 점이 어디 있었는지 적어 둔다.
      if (frames && !whole && shownIn(app).length === atHome) whole = pointOf(app.bubble("본관"));
      frames++;
    } while (app.frame(1 / 60) && frames < 600);
    assert.ok(frames > 20, `${frames}장`);
    assert.deepEqual(seating(app), first);
    // 건물이 화면에 들어온 말풍선은 카메라가 다 가서 서기를 기다리지 않고, 가는 길에 그 자리에서 나타난다.
    if (zoomed) assert.ok(apart(pointOf(app.bubble("본관")), whole) > 5, `${size.join("×")}: 말풍선이 모두 나타난 장에 카메라는 아직 ${apart(pointOf(app.bubble("본관")), whole).toFixed(0)}px 남았다`);
  }
  // 손으로 돌리는 동안과 처음 도는 동안에도 같다.
  for (const size of [[674, 452], [336, 420]]) for (const key of ["ArrowLeft", "ArrowRight"]) {
    const app = await mapPage({ routes: liveLike(), size });
    let turning = 0;
    do inside(app, size, `처음 도는 ${turning}번째 장`); while (app.frame(1 / 60) && ++turning < 600);
    assert.ok(turning > 100, `${turning}장`);
    for (let press = 0; press < 40; press++) { app.node("canvas").fire("keydown", { key }); app.frame(1 / 60); inside(app, size, `${key}를 ${press + 1}번 누른 장`); }
  }
});

test("처음 보기로 돌아가는 길에 누른 확대·축소 단추는 버려지지 않고, 처음 보기에서 한 걸음 더 간 곳에 선다", async () => {
  // 전에는 돌아가는 1초 남짓 동안 누른 단추가 아무 일도 하지 않아 고장 난 것처럼 보였다(2027-01-01).
  for (const button of ["zoom-in", "zoom-out"]) for (const wait of [1, 20, 50]) {
    const size = [1034, 480], plain = await mapPage({ routes: liveLike(), size }), app = await mapPage({ routes: liveLike(), size });
    rest(plain); plain.node(button).click(); rest(plain);
    rest(app);
    for (let turn = 0; turn < 12; turn++) app.node("canvas").fire("keydown", { key: "ArrowLeft" });
    rest(app); app.node("reset").click();
    for (let i = 0; i < wait; i++) app.frame(1 / 60);
    app.node(button).click(); rest(app);
    for (const bubble of plain.bubbles().filter(each => !each.classes.has("off"))) {
      const there = app.bubbles().find(each => each.getAttribute("aria-label") === bubble.getAttribute("aria-label"));
      assert.ok(apart(pointOf(bubble), pointOf(there)) < 0.5, `${button}, ${wait}장 뒤: ${bubble.getAttribute("aria-label")}`);
    }
  }
});

test("처음 보기로 돌아가는 길에 단추를 누르고 곧바로 또 누르거나 방향키·휠을 써도 지도가 휙 돌지 않는다", async () => {
  // 전에는 두 번째로 누른 것이 남은 길을 한 걸음의 시간(0.35초)에 몰아서, 건물이 한 장에 100px 넘게 뛰었다(2027-01-01 검토에서 찾음).
  const size = [1034, 480];
  const ride = async (...presses) => {
    const app = await mapPage({ routes: liveLike(), size });
    rest(app); for (let turn = 0; turn < 25; turn++) app.node("canvas").fire("keydown", { key: "ArrowLeft" });
    rest(app); app.node("reset").click();
    let most = 0, last = null, frames = 0;
    const points = () => new Map(app.bubbles().filter(button => !button.classes.has("off")).map(button => [button, pointOf(button)]));
    do {
      if (frames === 6) presses[0]?.(app);
      if (frames === 15) presses[1]?.(app);
      const now = points();
      if (last) for (const [button, at] of now) if (last.has(button)) most = Math.max(most, apart(at, last.get(button)));
      last = now;
    } while (app.frame(1 / 60) && ++frames < 600);
    rest(app);
    return { app, most };
  };
  const closer = app => app.node("zoom-in").click(), calm = await ride();
  for (const [what, second] of Object.entries({
    "한 번만": undefined, "단추를 한 번 더": closer, "방향키": app => app.node("canvas").fire("keydown", { key: "ArrowLeft" }),
    "휠": app => app.node("stage").fire("wheel", { deltaY: -120, ctrlKey: true }),
  })) {
    const { app, most } = await ride(closer, second);
    assert.ok(most < calm.most * 1.8, `${what}: 한 장에 ${most.toFixed(1)}px (누르지 않으면 ${calm.most.toFixed(1)}px)`);
    // 닿는 곳은 처음 보기에서 누른 만큼 확대한 곳이다. 방향키와 휠은 그 길을 끊지 못한다.
    const plain = await mapPage({ routes: liveLike(), size });
    rest(plain); closer(plain); if (second === closer) closer(plain); rest(plain);
    for (const bubble of plain.bubbles().filter(each => !each.classes.has("off"))) {
      const there = app.bubbles().find(each => each.getAttribute("aria-label") === bubble.getAttribute("aria-label"));
      assert.ok(apart(pointOf(bubble), pointOf(there)) < 0.5, `${what}: ${bubble.getAttribute("aria-label")}`);
    }
  }
});

test("흐려진 축소 단추는 지도가 넓어진 뒤에 눌러도 지도를 거꾸로 키우지 않는다", async () => {
  // 지도가 넓어지면 물러날 수 있는 끝이 가까워진다. 전에는 그때 축소 단추를 누르면 그 끝으로 당겨져 지도가 커졌다.
  for (const [narrow, wide] of [[[336, 420], [700, 420]], [[360, 420], [1034, 480]]]) for (const reduced of [false, true]) {
    const app = await mapPage({ routes: liveLike(), size: narrow, reduced });
    rest(app); app.node("zoom-out").click(); app.node("zoom-out").click(); rest(app);
    app.state.size = wide; for (const watcher of app.watchers.resize) watcher.callback([]); rest(app);
    assert.equal(app.node("zoom-out").getAttribute("aria-disabled"), "true");
    const before = app.bubbles().map(pointOf);
    app.node("zoom-out").click(); rest(app);
    assert.ok(app.bubbles().every((button, index) => apart(pointOf(button), before[index]) < 0.01), `${narrow.join("×")} → ${wide.join("×")}`);
  }
});

test("확대·축소 단추는 끝에 닿으면 흐려지고, 처음 보기에서 축소는 두 걸음이다", async () => {
  const app = await mapPage({ routes: liveLike(), reduced: true }), ends = () => ["zoom-in", "zoom-out"].map(id => app.node(id).getAttribute("aria-disabled"));
  const gap = () => { const shown = ["본관", "도서관"].map(name => pointOf(app.bubble(name))); return apart(...shown); };
  rest(app); assert.deepEqual(ends(), ["false", "false"]);
  const wide = [gap()];
  app.node("zoom-out").click(); rest(app); wide.push(gap()); assert.deepEqual(ends(), ["false", "false"], "한 걸음 물러나도 더 물러날 수 있다");
  app.node("zoom-out").click(); rest(app); wide.push(gap()); assert.deepEqual(ends(), ["false", "true"], "두 걸음이면 끝이다");
  // 두 번째 걸음도 첫 걸음만큼 줄어든다(전에는 거의 움직이지 않았다).
  assert.ok(wide[1] / wide[0] < 0.85 && wide[2] / wide[1] < 0.85, wide.map(Math.round).join(" → "));
  app.node("zoom-out").click(); rest(app); assert.ok(Math.abs(gap() - wide[2]) < 0.01, "끝에서는 더 움직이지 않는다");
  app.node("zoom-in").click(); rest(app); assert.deepEqual(ends(), ["false", "false"], "돌아오면 다시 또렷하다");
  for (let i = 0; i < 20; i++) app.node("zoom-in").click();
  rest(app); assert.deepEqual(ends(), ["true", "false"]);
  app.node("reset").click(); rest(app); assert.deepEqual(ends(), ["false", "false"]);
  // 단추의 한 걸음과 더하기·빼기 키의 한 걸음은 같다.
  for (const [button, key] of [["zoom-in", "+"], ["zoom-out", "-"]]) {
    app.node(button).click(); rest(app); const pressed = gap(); app.node("reset").click(); rest(app);
    app.node("canvas").fire("keydown", { key }); rest(app); assert.ok(Math.abs(gap() - pressed) < 0.01, key); app.node("reset").click(); rest(app);
  }
  // 초점을 잃지 않게 disabled는 쓰지 않는다. 이름표는 다른 그림 버튼처럼 낭독기가 읽는 이름과 같은 글이다.
  assert.doesNotMatch(script, /zoom(?:In|Out)\.disabled/);
  assert.match(asset("campus-map.css"), /\.campus-map-control:is\(:hover, :focus-visible\)::after \{\s*content: attr\(aria-label\)/);
});

test("지도의 공지도 열면 「열어 본 공지」로 적는다. 그 일을 맡은 파일이 없어도 공지는 그대로 보인다", async () => {
  const calls = [], app = await mapPage({ routes: liveLike(), reduced: true });
  app.window.RelatedNotices = { track: (link, url) => calls.push([link.className, url]) };
  rest(app); app.bubble("본관").click();
  assert.ok(calls.length > 0 && calls.every(([name, url]) => name === "campus-map-post-link" && url.startsWith("https://www.kumoh.ac.kr/")), JSON.stringify(calls));
});

test("지도 크기가 바뀌면 처음 보기에 서 있던 지도는 그 크기의 처음 보기로 다시 맞추고, 돌리거나 확대해 둔 지도는 보던 시점을 지킨다", async () => {
  // 전에는 지도를 한 번이라도 누르거나 키를 누르면 '손댄 지도'로 쳐서, 크기가 바뀌어도 옛 크기에 맞춘 거리에 그대로 두었다. 끌지 않고 누르기만 했거나
  // 돌아오는 길에 키를 눌러 카메라가 처음 보기에 그대로 서 있어도 그랬다.
  // 지금은 카메라가 처음 보기에 서 있는지만 본다. 돌아오는 움직임은 어떻게 끝나든 처음 보기의 값에 정확히 서고, 확대했다가 같은 만큼 축소해 돌아온 지도도
  // 처음 보기에 선 지도다(곱했다가 나눈 값은 계산 끝자리가 어긋날 수 있어, 10억분의 1까지는 같다고 본다. 축소 단추는 확대 단추의 역수다).
  const big = [1034, 480], small = [336, 340];
  const large = seating(await mapPage({ routes: liveLike(), size: big, reduced: true })), want = seating(await mapPage({ routes: liveLike(), size: small, reduced: true }));
  const key = (app, name) => app.node("canvas").fire("keydown", { key: name });
  // 반 바퀴 넘게 돌린다. 쉬지 않고 서른 번 누르면 지도가 가까운 쪽으로 돌아 반 바퀴를 넘지 않으므로, 반쯤에서 한 번 멈춘다.
  const far = app => { for (let turn = 0; turn < 30; turn++) { key(app, "ArrowLeft"); if (turn === 14) rest(app); } key(app, "+"); rest(app); };
  const homeward = app => { far(app); app.node("reset").click(); app.frame(1 / 60); app.frame(1 / 60); key(app, "ArrowRight"); };
  const paths = {
    "지도를 톡 누르기만 한 뒤": app => { for (const type of ["pointerdown", "pointerup"]) app.node("canvas").fire(type, { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 }); },
    // 가까운 쪽으로 돌아오므로 방향 값은 처음 보기에서 한 바퀴만큼 어긋난 데로 간다. 움직임이 있든 없든(동작 줄이기) 닿으면 처음 보기의 값 그대로 놓는다.
    "반 바퀴 넘게 돌렸다가 처음 보기를 누른 뒤": app => { far(app); app.node("reset").click(); },
    "반 바퀴 넘게 돌렸다가 돌아오는 길에 방향키를 누른 뒤": homeward,
    "돌아오는 길에 방향키를 누르고 동작 줄이기를 켠 뒤": app => { homeward(app); app.state.reduced = true; for (const listener of app.media.get("(prefers-reduced-motion: reduce)").listeners) listener({ matches: true }); },
    "건물 안내를 닫고 돌아오는 길에 방향키를 누른 뒤": app => { app.bubbles().find(button => !button.classes.has("off")).click(); rest(app); app.root.fire("keydown", { key: "Escape" }); app.frame(1 / 60); key(app, "ArrowRight"); },
    // 확대·축소 단추는 받는다. 확대했다가 축소하면 처음 보기다(방향 값이 한 바퀴만큼 어긋나 있어도 그렇다).
    "반 바퀴 넘게 돌렸다가 처음 보기로 가는 길에 단추로 확대하고, 닿은 뒤 축소한 뒤": app => { far(app); app.node("reset").click(); app.frame(1 / 60); app.frame(1 / 60); app.node("zoom-in").click(); rest(app); app.node("zoom-out").click(); },
    // 돌아오는 길에는 휠도 카메라를 붙잡지 못한다.
    "반 바퀴 넘게 돌렸다가 돌아오는 길에 휠을 굴린 뒤": app => { far(app); app.node("reset").click(); app.frame(1 / 60); app.frame(1 / 60); app.node("stage").fire("wheel", { deltaY: -120, ctrlKey: true }); },
    // 방향키로 돌렸다가 같은 만큼 되돌린 지도도 처음 보기에 선 지도다(더했다가 뺀 값도 계산 끝자리가 어긋날 수 있다).
    "방향키로 열 번 돌렸다가 열 번 되돌린 뒤": app => { for (const name of [...Array(10).fill("ArrowLeft"), ...Array(10).fill("ArrowRight"), "ArrowUp", "ArrowDown"]) key(app, name); },
    "키로 두 번 확대했다가 두 번 축소한 뒤": app => { for (const name of ["+", "+", "-", "-"]) key(app, name); },
    // = 키도 + 키와 같은 만큼 확대한다(Shift 없이 누른 + 자리).
    "= 키로 확대했다가 - 키로 축소한 뒤": app => { for (const name of ["=", "-"]) key(app, name); },
    "휠로 확대했다가 같은 만큼 축소한 뒤": app => { for (const deltaY of [-120, -120, 120, 120]) app.node("stage").fire("wheel", { deltaY, ctrlKey: true }); },
    "단추로 확대했다가 축소한 뒤": app => { app.node("zoom-in").click(); app.node("zoom-out").click(); },
    "단추로 축소했다가 확대한 뒤": app => { app.node("zoom-out").click(); app.node("zoom-in").click(); },
    // 확대 단추는 거리를 5분의 4로 줄인다. 한 번 누른 뒤 휠로 꼭 그만큼(4분의 5배) 물러나면 처음 보기다.
    "확대 단추를 누르고 휠로 4분의 5배 물러난 뒤": app => { app.node("zoom-in").click(); app.node("stage").fire("wheel", { deltaY: Math.log(5 / 4) / 0.0012, ctrlKey: true }); },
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
  // 말풍선도 그 장에 벌써 새 자리에 있다(전에는 열두 개가 한꺼번에 새 자리로 미끄러지며 서로 겹쳤다). 아주 가까운 새 자리로만 미끄러진다. 건물 위의 점은 카메라에만 달려 있으므로 그 점으로 카메라를 견준다.
  const fresh = await mapPage({ routes: liveLike(), size: small, reduced: true }), snapped = await mapPage({ routes: liveLike(), size: big });
  rest(snapped);
  snapped.state.size = small;
  for (const watcher of snapped.watchers.resize) watcher.callback([]);
  snapped.frame(1 / 60);
  const both = snapped.bubbles().map((button, index) => [button, fresh.bubbles()[index]]).filter(pair => pair.every(button => !button.classes.has("off")));
  assert.ok(both.length >= 6 && both.every(([now, there]) => apart(pointOf(now), pointOf(there)) < 0.5), `크기가 바뀐 다음 장에 카메라는 새 크기의 처음 보기에 서 있다 (견준 건물 ${both.length}곳)`);
  assert.ok(both.every(([now, there]) => apart(numbers(now), numbers(there)) < 4.2), "말풍선도 새 자리에 서 있다");
  rest(snapped);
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
  nudged.node("stage").fire("wheel", { deltaY: -1, ctrlKey: true }); rest(nudged);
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
  // 길의 반을 지나면 느려지며 닿으므로, 그 뒤에 온 알림부터는 어느 장에서도 건물의 점이 앞 장보다 더 멀리 움직이지 않는다.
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
    for (let frame = 0; frame < 38; frame++) moved.frame(1 / 60);
    const earlier = points();
    moved.frame(1 / 60);
    const latest = points();
    moved.state.size = size;
    for (const watcher of moved.watchers.resize) watcher.callback([]);
    moved.frame(1 / 60);
    // 크기가 바뀌는 알림은 화면이 달라지므로 그다음 장부터 견준다. 크기가 그대로인 알림은 알림을 받은 바로 그 장도 본다.
    if (size[0] === 1034) assert.ok(farthest(latest, points()) <= farthest(earlier, latest) + 0.5, "크기는 그대로인 알림을 받은 장에서도 건물의 점이 앞 장보다 더 멀리 움직이지 않는다");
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

test("지도가 좁거나 건물이 많아도 이름을 모두 보인 채 서로 겹치지 않게 앉고, 사이를 넓게 둔다", async () => {
  // 저장소 소유자 요청(2026-12-27): 숫자만 남는 말풍선이 없어야 하고, 말풍선 사이를 더 멀리 둔다. 전에는 넓은 지도에서도 4px만 띄웠다.
  for (const [size, least] of [[[1034, 480], 14], [[866, 460], 10], [[800, 440], 10], [[674, 452], 8], [[633, 420], 6], [[336, 420], 2]]) {
    const app = await mapPage({ routes: liveLike(), size, reduced: true });
    assert.equal(assertTidy(app, size, size.join("×"), { least }).length, 12, `${size.join("×")}: 열두 건물 모두 보인다`);
  }
  // 건물이 열여섯이고 한 바퀴를 돌려도 같다. 건물 위의 점이 화면 밖으로 나간 건물만 숨는다.
  const app = await mapPage({ routes: oneEach(buildingNames.slice(0, 16)), size: [1034, 480], reduced: true });
  let whole = 0;
  for (let turn = 0; turn <= 52; turn++) {
    if (turn) { app.node("canvas").fire("keydown", { key: "ArrowLeft" }); app.frame(1 / 60); }
    const boxes = assertTidy(app, [1034, 480], `열여섯 건물, ${turn}번 돌린 뒤`);
    assert.ok(boxes.length >= 15, `열여섯 건물, ${turn}번 돌린 뒤: 보이는 말풍선 ${boxes.length}개`);
    if (boxes.length === 16) whole++;
  }
  assert.ok(whole >= 50, `열여섯 건물이 모두 보인 장: 53장 가운데 ${whole}장`);
});

test("자리 고르기는 같은 값에 늘 같은 답을 주고, 가장자리와 가리면 안 되는 자리를 지키며, 지금 자리에서 되도록 움직이지 않는다", () => {
  const random = dice(7), near = (a, b, gap) => Math.abs(a - b) < gap;
  const area = { w: 900, h: 460, edge: [4, 4, 4, 2], blocks: [[844, 300, 44, 148], [285, 12, 330, 58]] }, home = { gap: 28, tries: 40, calm: 0, reach: 0 };
  const boxOf = (bubble, seat) => [bubble.x + seat.dx - bubble.w / 2, bubble.y + seat.dy - bubble.h / 2, bubble.w, bubble.h];
  // 말풍선 하나는 건물 바로 위에 앉는다.
  const [alone] = seatBubbles([{ x: 450, y: 300, w: 120, h: 38, now: null }], area, home);
  assert.ok(near(alone.dx, 0, 0.01) && near(alone.dy, -14 - 19, 0.01), `점에서 (${alone.dx}, ${alone.dy})`);
  let widest = 0;
  for (let round = 0; round < 25; round++) {
    const bubbles = Array.from({ length: 5 + Math.floor(random() * 9) }, () => ({ x: 60 + random() * 780, y: 90 + random() * 350, w: 80 + random() * 70, h: 34 + random() * 14, now: null }));
    const found = seatBubbles(bubbles, area, home), again = seatBubbles(bubbles, area, home);
    assert.equal(JSON.stringify(found), JSON.stringify(again), "같은 화면이면 같은 배치다");
    const boxes = found.map((seat, index) => boxOf(bubbles[index], seat));
    boxes.forEach((box, index) => {
      assert.ok(box[0] > 3.99 && box[1] > 3.99 && box[0] + box[2] < 896.01 && box[1] + box[3] < 458.01, `가장자리 안쪽: ${box.map(Math.round)}`);
      for (const block of area.blocks) assert.ok(between(box, block) > 0, `단추와 알림 줄을 덮지 않는다: ${box.map(Math.round)}`);
      const hits = boxes.filter((other, at) => at !== index && between(box, other) < 0).length;
      assert.equal(found[index].hits, hits, "겹친 말풍선의 수를 함께 돌려준다");
      assert.equal(hits, 0, `${bubbles.length}개를 겹치지 않게 앉힌다`);
    });
    widest = Math.max(widest, Math.min(...boxes.flatMap((box, index) => boxes.slice(index + 1).map(other => between(box, other)))));
    // 지금 자리에서 겹치지 않으면 옮기지 않는다. 조금 움직인 화면에서는 대부분 제자리를 지키고, 옮기더라도 한도(reach) 안에서만 옮긴다.
    const seated = bubbles.map((bubble, index) => ({ ...bubble, now: found[index] })), moving = { gap: 17, tries: 4, calm: 7, reach: 110 };
    const held = seatBubbles(seated, area, moving);
    assert.ok(held.every((seat, index) => near(seat.dx, found[index].dx, 0.01) && near(seat.dy, found[index].dy, 0.01)), "그대로인 화면에서는 그대로 앉아 있다");
    const nudged = seated.map(bubble => ({ ...bubble, x: bubble.x + 12 * (random() - 0.5), y: bubble.y + 12 * (random() - 0.5) })), next = seatBubbles(nudged, area, moving);
    const stayed = next.filter((seat, index) => Math.hypot(seat.dx - found[index].dx, seat.dy - found[index].dy) < 13).length;
    assert.ok(stayed >= next.length * 0.6, `조금 움직인 화면에서 자리를 지킨 말풍선 ${stayed}/${next.length}`);
    assert.ok(next.every((seat, index) => Math.hypot(seat.dx - found[index].dx, seat.dy - found[index].dy) < 110.01), "한 번에 110px보다 멀리 옮기지 않는다");
  }
  assert.ok(widest > 24, `자리가 넉넉한 화면에서는 말풍선 사이를 넓게 둔다 (가장 넓은 화면에서 ${widest.toFixed(0)}px)`);
  // 앉을 데가 없을 만큼 좁아도 답은 준다. 숨기지 않고, 겹친 수를 알려 준다.
  const crammed = seatBubbles(Array.from({ length: 9 }, () => ({ x: 60, y: 40, w: 110, h: 36, now: null })), { w: 130, h: 90, edge: [4, 4, 4, 2], blocks: [] }, home);
  assert.ok(crammed.length === 9 && crammed.every(seat => Number.isFinite(seat.dx) && Number.isFinite(seat.dy)) && crammed.some(seat => seat.hits > 0));
  assert.equal(seatBubbles([], area, home).length, 0);
});

test("자리 고르기는 아직 겹친 말풍선이 있으면 정한 횟수까지 더 골라 보고, 그래도 겹치면 빈자리를 찾아 앉힌다", () => {
  // 좁은 자리에 말풍선 열넷을 앉힌다. 한 번만 고르면 겹치는 배치가 나온다.
  const random = dice(11), area = { w: 400, h: 300, edge: [4, 4, 4, 2], blocks: [] }, total = { once: 0, more: 0, spare: 0 };
  for (let round = 0; round < 30; round++) {
    const bubbles = Array.from({ length: 14 }, () => ({ x: 40 + random() * 340, y: 60 + random() * 220, w: 90 + random() * 40, h: 36, now: null }));
    const hits = plan => seatBubbles(bubbles, area, { gap: 12, tries: 1, most: 1, calm: 0, reach: 1, way: 0, ...plan }).reduce((sum, seat) => sum + seat.hits, 0);
    // reach가 있으면(손으로 돌리는 중) 빈자리를 찾지 않는다. 그래서 더 골라 보는 것만 따로 볼 수 있다.
    const once = hits({}), more = hits({ most: 60 }), spare = hits({ reach: 0 });
    assert.ok(more <= once && spare <= once, `${round}번째: 한 번 ${once}, 더 골라서 ${more}, 빈자리로 ${spare}`);
    total.once += once; total.more += more; total.spare += spare;
  }
  assert.ok(total.once >= 4, `한 번만 골랐을 때 겹친 수 ${total.once}`);
  assert.ok(total.more < total.once / 2, `더 골라 봤을 때 ${total.more}/${total.once}`);
  assert.ok(total.spare < total.once / 2, `빈자리를 찾았을 때 ${total.spare}/${total.once}`);
});

test("지도를 돌리는 동안에는 0.24초에 한 번만 자리를 다시 고르고, 멈추면 한 번 고르게 앉힌 뒤 더 고르지 않는다", async () => {
  // 장마다 자리를 다시 고르면 말풍선이 이리저리 옮겨 다니고(저장소 소유자 지적, 2026-12-27) 느린 기기에서는 돌리는 화면이 끊긴다.
  const calls = [], app = await mapPage({ routes: liveLike(), size: [1034, 480], onSeat: values => calls.push(values[2]) }), canvas = app.node("canvas");
  assert.equal(calls.length, 1, "처음 보기의 자리는 한 번 고른다");
  rest(app);
  assert.equal(calls.length, 1, "처음 도는 동안에는 다시 고르지 않는다");
  canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
  for (let step = 1; step <= 120; step++) { canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 5 + step * 2, clientY: 5 }); app.frame(1 / 60); }
  canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: 245, clientY: 5 });
  const moving = calls.length - 1;
  assert.ok(moving >= 7 && moving <= 9, `2초 동안 ${moving}번`);
  assert.ok(calls.slice(1).every(plan => plan.calm > 0 && plan.reach > 0 && plan.tries <= 4), "돌리는 동안에는 짧게 고르고 지금 자리를 지킨다");
  rest(app);
  assert.equal(calls.length, moving + 2, "멈춘 뒤 한 번");
  assert.ok(calls.at(-1).gap > calls.at(-2).gap, "멈춘 화면에서는 사이를 더 넓게 잡는다");
  app.node("reset").click(); rest(app);
  assert.equal(calls.length, moving + 2, "처음 보기로 돌아갈 때는 골라 둔 자리를 쓴다");
});

test("휴대전화처럼 좁은 지도에서는 돌리는 동안 말풍선이 화면의 제자리에 서 있고 줄기만 건물을 따라간다", async () => {
  // 좁은 지도에서는 건물들이 한데 몰려 있다. 말풍선이 저마다 건물을 따라다니면 도는 동안 절반이 넘는 장에서 서로 겹쳤다(실제 브라우저, 360px 폭, 2026-12-28).
  const turn = async size => {
    const app = await mapPage({ routes: liveLike(), size }), canvas = app.node("canvas"), seen = { still: 0, all: 0, crowded: 0, frames: 0, ground: 0 };
    rest(app);
    const look = () => new Map(shownIn(app).map(button => [button, { place: numbers(button), point: pointOf(button) }]));
    let before = look();
    canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
    for (let step = 1; step <= 120; step++) {
      canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 5 + step * 2, clientY: 5 }); app.frame(1 / 60);
      const now = look(), boxes = [...now.values()].map(({ place }) => [...place, 110, 36]);
      for (const [button, { place, point }] of now) { const was = before.get(button); if (!was) continue; seen.all++; seen.ground += apart(point, was.point); if (apart(place, was.place) < 0.15) seen.still++; }
      seen.frames++; if (boxes.some((a, i) => boxes.some((b, j) => j > i && between(a, b) < -2))) seen.crowded++;
      before = now;
    }
    canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: 245, clientY: 5 }); rest(app);
    assertTidy(app, size, `${size.join("×")}: 멈춘 뒤`);
    return seen;
  };
  for (const size of [[336, 420], [306, 420]]) {
    const seen = await turn(size), at = `${size.join("×")}: 제자리 ${seen.still}/${seen.all}, 겹친 장 ${seen.crowded}/${seen.frames}, 건물이 옮겨 간 거리 ${seen.ground.toFixed(0)}px`;
    assert.ok(seen.ground > 1000, at);
    assert.ok(seen.still > seen.all * 0.6 && seen.crowded < seen.frames * 0.4, at);
  }
  // 넓은 지도에서는 말풍선이 건물과 함께 움직인다.
  const wide = await turn([1034, 480]);
  assert.ok(wide.still < wide.all * 0.2, `넓은 지도: 제자리 ${wide.still}/${wide.all}`);
});

test("돌리는 동안 말풍선이 잠깐 겹치면 앞에 있는 건물의 말풍선이 위에 온다", async () => {
  const app = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(app);
  for (let turn = 0; turn < 4; turn++) {
    const order = app.bubbles().map(button => ({ name: nameOf(button), z: Number(button.style.props.get("--map-z")), y: pointOf(button)[1] }));
    assert.deepEqual(order.map(({ z }) => z).sort((a, b) => a - b), order.map((_, index) => index + 1), "순서는 겹치지 않는다");
    // 땅이 거의 평평하므로 화면에서 훨씬 아래에 있는 건물이 카메라에 가깝다.
    for (const a of order) for (const b of order) if (a.y > b.y + 90) assert.ok(a.z > b.z, `${turn}번째: ${a.name}(${a.z})이 ${b.name}(${b.z})보다 앞이다`);
    for (let press = 0; press < 13; press++) app.node("canvas").fire("keydown", { key: "ArrowLeft" });
    rest(app);
  }
  assert.match(css, /\.campus-map-bubble\s*\{[^}]*z-index:\s*var\(--map-z, 0\)/);
});

test("말풍선은 지도 단추와 떠 있는 알림 줄을 피해 앉고, 알림 줄이 사라지면 그 자리까지 써서 처음 연 화면처럼 앉는다", async () => {
  // 장소 안내를 받지 못하면 지도 위쪽 가운데에 알림 줄(다시 시도 단추가 든 알약)이 뜬다. 공지는 받았으므로 말풍선은 선다. 말풍선은 지도 단추와 마찬가지로
  // 알림 줄을 덮지 않는다. 처음 보기의 배치도 그렇다(가리는 것까지가 '그 화면'이다). 가짜 화면은 알림 줄에 크기를 주지 않으므로 여기서만 자리를 정해 준다(rects).
  const posted = { 본관: 3, 생활관: 2, 국제교육관: 1, 테크노관: 1, 디지털관: 2, 글로벌관: 1, 학생회관: 1, 산학협력관: 1, 도서관: 2 };
  const notices = () => { let no = 0; return fictionalNotices({ pins: Object.entries(posted).map(([building, count]) => ({ building, notices: Array.from({ length: count }, () => notice(++no, `가상 공지 ${no}`, { office: office("가상 부서", `${building} 101호`, "가상 부서 안내") })) })), unpinned: [] }); };
  for (const size of [[1034, 480], [800, 440]]) {
    const pill = [size[0] / 2 - 165, 12, 330, 58], rects = { "campus-map-notice": pill }, at = step => `${size.join("×")}: ${step}`;
    const still = await mapPage({ routes: { places: 503, notices: notices() }, size, reduced: true, rects });
    assert.equal(still.node("notice").hidden, false, "알림 줄이 떠 있다");
    assert.equal(still.bubbles().length, 9);
    const first = seating(still);
    assertTidy(still, size, at("알림 줄이 뜬 처음 보기"), { blocks: [pill] });
    // 알림 줄이 자리를 차지하지 않았다면 그 자리에 말풍선이 앉았을 화면이다(그래야 이 검사가 뜻이 있다).
    const bare = await mapPage({ routes: { places: 503, notices: notices() }, size, reduced: true });
    assert.ok(shownIn(bare).some(button => between([...numbers(button), 110, 36], pill) < 0), at("알림 줄이 없으면 그 자리에 앉는 말풍선이 있다"));
    // 처음 도는 움직임을 거쳐도, 돌렸다가 돌아와도 같은 배치다. 돌려 놓은 화면에서도 알림 줄을 피한다.
    const routes = { places: 503, notices: notices() };
    const app = await mapPage({ routes, size, rects });
    rest(app);
    assert.deepEqual(seating(app), first, at("처음 도는 움직임을 거친 화면"));
    for (const key of ["ArrowLeft", "ArrowLeft", "+"]) app.node("canvas").fire("keydown", { key });
    rest(app);
    assertTidy(app, size, at("돌려 놓은 화면"), { blocks: [pill] });
    app.node("reset").click(); rest(app);
    assert.deepEqual(seating(app), first, at("돌아온 뒤"));
    // 다시 시도해 장소 안내를 받으면 알림 줄이 사라진다. 말풍선은 알림 줄 없이 처음 연 화면과 같은 자리에 선다.
    routes.places = liveLike().places;
    app.node("retry").click(); await app.settle(); rest(app);
    assert.equal(app.node("notice").hidden, true);
    const clear = await mapPage({ routes: { places: liveLike().places, notices: notices() }, size, reduced: true, rects });
    assert.deepEqual(seating(app), seating(clear), at("알림 줄이 사라진 뒤"));
    assertTidy(app, size, at("알림 줄이 사라진 뒤"));
  }
  // 지도 단추(오른쪽 아래)도 같다. 한 바퀴를 돌리면 건물이 단추 뒤로 지나가지만, 말풍선은 단추를 덮지 않는다(assertTidy가 단추 자리를 늘 본다).
  const nine = ["벤처창업관", "테크노관", "도서관", "학생회관", "글로벌관", "디지털관", "본관", "야외음악당", "체육관"], size = [633, 420];
  const crowd = await mapPage({ routes: oneEach(nine), size, reduced: true });
  let behind = 0;
  for (let turn = 0; turn < 53; turn++) {
    crowd.node("canvas").fire("keydown", { key: "ArrowRight" }); crowd.frame(1 / 60);
    assertTidy(crowd, size, `아홉 건물, ${turn + 1}번 돌린 뒤`);
    const [cx, cy, cw, ch] = controlsAt(size);
    if (shownIn(crowd).some(button => { const [x, y] = pointOf(button); return x > cx - 40 && x < cx + cw && y > cy - 20 && y < cy + ch + 40; })) behind++;
  }
  assert.ok(behind > 3, `건물이 단추 곁을 지나간 장 ${behind}번`);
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
    const boxes = assertTidy(app, size, at("안내가 열린 화면"), { blocks: [sheet] });
    assert.ok(boxes.length >= 5, at(`판 밖에 앉은 말풍선 ${boxes.length}개`));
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
  assertTidy(held, size, "판이 열린 채 처음 보기에 선 화면", { blocks: [sheet] });
  assert.notDeepEqual(seating(held), first);
  held.root.fire("keydown", { key: "Escape" }); rest(held);
  assert.deepEqual(seating(held), first, "판이 열린 채 처음 보기에 섰다가 닫은 뒤");
});

test("건물 안내가 열려 남은 자리가 모자라면 겹치는 말풍선은 세우지 않고, 닫으면 모두 다시 나온다", async () => {
  // 태블릿과 작은 노트북에서는 판이 지도의 반을 가려, 영어나 힌디어처럼 긴 이름의 말풍선은 앉을 자리가 모자란다(전에는 멈춘 화면에서도 겹쳐 있었다).
  // 가짜 화면의 말풍선은 짧으므로(110×36) 지도를 좁혀 자리를 모자라게 한다. 판 오른쪽에 남는 폭은 168px이다.
  const size = [540, 420], sheet = [12, 12, 360, 396], rects = { "campus-map-sheet": sheet };
  const first = seating(await mapPage({ routes: liveLike(), size, reduced: true, rects })), names = first.map(line => line.split(":")[0]);
  let missing = 0;
  for (const reduced of [true, false]) for (const name of names) {
    const app = await mapPage({ routes: liveLike(), size, reduced, rects }), at = step => `${reduced ? "동작 줄이기, " : ""}${name}: ${step}`;
    rest(app); app.bubble(name).click(); rest(app);
    assert.equal(app.bubble(name).classes.has("off"), false, at("고른 건물의 말풍선은 보인다"));
    const boxes = shownIn(app).map(button => [nameOf(button), [...numbers(button).slice(0, 2), 110, 36]]);
    boxes.forEach(([one, box], index) => {
      assert.ok(between(box, sheet) > -0.2, at(`${one}이 판을 덮는다`));
      for (const [other, rect] of boxes.slice(index + 1)) assert.ok(between(box, rect) > -0.2, at(`${one}과 ${other}이 겹친다`));
    });
    // 건물이 판 밖의 화면 안에 있는데도 세우지 않은 말풍선.
    missing += app.bubbles().filter(button => { const [x, y] = pointOf(button); return button.classes.has("off") && x > 380 && x < size[0] - 12 && y > 12 && y < size[1] - 12; }).length;
    app.root.fire("keydown", { key: "Escape" }); rest(app);
    assert.deepEqual(seating(app), first, at("닫은 뒤"));
  }
  assert.ok(missing > 0, "자리가 모자라 세우지 않은 말풍선이 있다");
});

test("안내 판이 밀려 들어오는 동안 연 건물에서도 말풍선이 판 밑에 앉지 않는다", async () => {
  // 판은 18px 왼쪽에서 0.28초 동안 들어온다(slide). 전에는 막 열렸을 때 보이는 자리로 재서, 태블릿에서 말풍선 끝이 11px까지 판 밑에 있었다.
  const size = [726, 420], sheet = [12, 12, 360, 396];
  let near = 0;
  for (const name of (await mapPage({ routes: liveLike(), size, reduced: true })).bubbles().map(nameOf)) {
    const rects = { "campus-map-sheet": sheet }, app = await mapPage({ routes: liveLike(), size, rects });
    rest(app); rects.slide = -18; app.bubble(name).click();
    for (let turn = 0; turn < 17; turn++) { app.frame(1 / 60); rects.slide = -18 + 18 * (turn + 1) / 17; }
    rest(app);
    for (const button of shownIn(app)) {
      const gap = between([...numbers(button).slice(0, 2), 110, 36], sheet);
      assert.ok(gap > -0.2, `${name}: ${nameOf(button)}이 판 밑에 ${(-gap).toFixed(1)}px 들어간다`);
      if (gap < 18) near++;
    }
  }
  assert.ok(near > 0, "판 가까이 앉은 말풍선이 있다");
});

test("처음 도는 움직임 도중에 지도를 톡 누르면 말풍선이 멈춘 화면에 맞는 자리로 옮겨 앉고, 동작 줄이기를 켜면 바로 처음 보기에 선다", async () => {
  // 도는 동안 말풍선은 처음 보기의 자리에 앉은 채 건물을 따라간다. 그 자리는 처음 보기의 화면에서 고른 것이라, 도는 도중의 화면에 그대로 세워 두면 서로 닿는다.
  // 그래서 지도를 눌러 멈추면(끌지 않고 누르기만 해도) 한 장을 더 그려 멈춘 화면에 맞게 다시 고른다.
  for (const size of [[1034, 480], [633, 420]]) {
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
  for (const size of [[1034, 480], [866, 442]]) {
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
    assert.ok(left > 8, `${size.join("×")}: 이름표가 처음 보인 장에 카메라는 아직 ${left.toFixed(0)}px 남았다`);
  }
  // 다가가는 도중에 지도 크기 알림이 와도(크기는 그대로) 가던 건물 앞에 가서 선다. 처음 보기로 가는 길이 아니므로 가는 곳을 처음 보기의 거리로 바꾸지 않는다.
  const plain = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(plain); plain.bubble("본관").click(); rest(plain);
  const noticed = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(noticed); noticed.bubble("본관").click(); noticed.frame(1 / 60); noticed.frame(1 / 60);
  for (const watcher of noticed.watchers.resize) watcher.callback([]);
  rest(noticed);
  assert.equal(noticed.node("sheet").hidden, false);
  assert.ok(noticed.bubbles().every((button, index) => apart(pointOf(button), pointOf(plain.bubbles()[index])) < 0.2), "다가가는 도중에 크기 알림이 온 화면: 카메라가 서는 곳");
  assertTidy(noticed, [1034, 480], "다가가는 도중에 크기 알림이 온 화면");
  // 다가가는 도중에 동작 줄이기를 켜면 남은 길을 건너뛰어 그 건물 앞에 바로 선다(처음 보기로 돌아가지도, 가던 자리에 멈추지도 않는다).
  const midway = await mapPage({ routes: liveLike(), size: [1034, 480] });
  rest(midway); midway.bubble("본관").click(); midway.frame(1 / 60); midway.frame(1 / 60);
  midway.state.reduced = true;
  for (const listener of midway.media.get("(prefers-reduced-motion: reduce)").listeners) listener({ matches: true });
  assert.equal(midway.frame(), 1);
  assert.equal(midway.frames.length, 0, "한 장으로 끝난다");
  const pairs = plain.bubbles().map((button, index) => [button, midway.bubbles()[index]]).filter(pair => pair.every(button => !button.classes.has("off")));
  assert.ok(pairs.length >= 4 && pairs.every(([there, here]) => apart(pointOf(there), pointOf(here)) < 0.2), `가던 건물 앞에 선다 (견준 건물 ${pairs.length}곳)`);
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
  // 말풍선끼리의 순서를 정하는 규칙은 아래뿐이다. 가까운 건물(--map-z), 최근 공지가 있는 건물, 가리키거나 고른 말풍선이 차례로 위다.
  // ::after는 네온 빛이고 제 말풍선의 면 아래로만 내려간다.
  const spaced = selector => selector.replace(/\s*,\s*/g, ", ");
  const zOf = selector => rules.filter(([text]) => spaced(text) === selector).flatMap(([, declared]) => declared.filter(([name]) => name === "z-index").map(([, value]) => value));
  const layers = [[".campus-map-bubble", "var(--map-z, 0)"], [".campus-map-bubble[data-fresh]", "calc(var(--map-z, 0) + 24)"], [".campus-map-bubble:is(:hover, :focus-visible, .selected)", "50"], [".campus-map-bubble[data-fresh]::after", "-1"]];
  for (const [selector, value] of layers) assert.deepEqual(zOf(selector), [value], selector);
  assert.deepEqual(rules.filter(([selector, declared]) => cssTargets(selector, "campus-map-bubble") && declared.some(([name]) => name === "z-index")).map(([selector]) => spaced(selector)), layers.map(([selector]) => selector), "말풍선의 z-index를 정하는 규칙");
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
    // 단추의 한 걸음은 0.35초 동안 간다. 그 뒤로 카메라는 움직이지 않는다.
    for (let turn = 0; turn < 5; turn++) touched.frame(0.1);
    const seen = touched.bubbles().filter(found => !found.classes.has("off")), stopped = seen.map(pointOf);
    assert.ok(seen.length >= 6, button);
    frames = 0;
    while (touched.frame(0.1) && frames < 100) frames++;
    assert.ok(frames >= 1 && frames <= 30, `${button}: 말풍선이 자리를 잡기까지 ${frames / 10}초`);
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

test("문서에서 빠졌다가 같은 크기로 다시 붙은 지도는 말풍선을 그대로 두고 지도 그림만 한 장 다시 그린다", async () => {
  let picks = 0;
  const app = await mapPage({ routes: liveLike(), onSeat: () => { picks++; } });
  rest(app);
  const shown = seating(app);
  assert.ok(picks > 0);
  // 졸업 요건 진단이나 채팅을 열면 첫 화면이 통째로 빠져 지도의 크기가 없어지고, 돌아오면 다시 붙는다. 브라우저는 두 번 다 알린다.
  const notify = () => { for (const watcher of app.watchers.resize) watcher.callback([]); };
  const leave = async () => { app.node("canvas").isConnected = false; notify(); await app.see(false); };
  const comeBack = async () => { app.node("canvas").isConnected = true; picks = 0; app.gl.draws = 0; notify(); await app.see(true); return rest(app); };
  await leave();
  assert.equal(app.frames.length, 0);
  // 그림은 한 장만 새로 그린다. 한 장은 건물의 면과 선을 한 번씩 그리는 것이다.
  assert.equal(await comeBack(), 1);
  assert.deepEqual([picks, app.gl.draws], [0, 2]);
  assert.deepEqual(seating(app), shown);
  // 돌리고 확대해 둔 지도도 보던 그대로다.
  for (const key of ["ArrowLeft", "ArrowLeft", "ArrowUp", "+"]) app.node("canvas").fire("keydown", { key });
  rest(app);
  const turned = seating(app);
  assert.notDeepEqual(turned, shown);
  await leave();
  assert.equal(await comeBack(), 1);
  assert.deepEqual([picks, app.gl.draws], [0, 2]);
  assert.deepEqual(seating(app), turned);
  // 한 장 그린 뒤에는 더 그릴 것이 없다.
  await app.see(true);
  assert.equal(app.frames.length, 0);
  // 빠져 있는 동안 달라진 것(색 테마)이 있으면 말풍선까지 다시 그린다.
  await leave();
  app.html.setAttribute("data-theme", "dark");
  for (const watcher of app.watchers.mutation) watcher.callback([]);
  await comeBack();
  assert.ok(picks > 0);
  assert.equal(app.gl.draws, 2, "지도 그림은 이때도 한 장만 그린다");
  app.node("reset").click(); rest(app);
  // 빠져 있는 동안 창의 크기나 화소 비율이 바뀌었으면 예전처럼 다시 맞춘다.
  await leave();
  app.state.size = [500, 400];
  await comeBack();
  assert.ok(picks > 0);
  const fresh = await mapPage({ routes: liveLike(), size: [500, 400], reduced: true });
  assert.deepEqual(seating(app), seating(fresh));
  await leave();
  app.window.devicePixelRatio = 2;
  await comeBack();
  assert.equal(app.node("canvas").width, 1000);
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
  // 잠깐 끊긴 것일 수 있으므로 화면이 스스로 한 번은 다시 받아 본다.
  const once = ["/chat-assets/campus-map-data.json?v=fictional", "/api/v1/campus-map", NOTICES, "/api/v1/campus-map", NOTICES];
  assert.deepEqual(app.fetched, once);
  delete routes.places;
  app.node("retry").click();
  await app.settle();
  // 받지 못한 공지(이 검사에서는 서버에 공지 주소가 없어 늘 못 받는다)도 다시 시도 때 함께 다시 받는다.
  assert.deepEqual(app.fetched, [...once, "/api/v1/campus-map", NOTICES, NOTICES], "받은 지도 자료는 다시 받지 않는다");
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

test("건물 이름은 지도 자료의 names 한 곳에 있고, 지도에 이름이 있는 건물은 모두 영어·중국어·힌디어 이름을 갖는다", () => {
  const onMap = mapData.buildings.map(building => building.name).filter(name => typeof name === "string" && name.trim());
  assert.ok(onMap.length > 20);
  for (const name of onMap) {
    assert.ok(Object.hasOwn(mapData.names, name), name);
    assert.deepEqual(Object.keys(mapData.names[name]), languages, name);
    for (const lang of languages) assert.doesNotMatch(mapData.names[name][lang], hangul, `${name} ${lang}`);
  }
  // 지도에 없는 이름은 관리동(부서 위치 「생활관(관리동)」에 쓰는 이름)뿐이다. 지도의 그 건물은 학생이 찾는 이름인 생활관으로 부른다(저장소 소유자 요청, 2026-12-27).
  assert.ok(onMap.includes("생활관"));
  assert.deepEqual(Object.keys(mapData.names).filter(name => !onMap.includes(name)), ["관리동"]);
  // 화면은 이 표를 지도 자료에서 읽는다. 건물 이름을 스크립트나 사전에 따로 적지 않는다.
  assert.match(script, /data\?\.names/);
  assert.doesNotMatch(script, /Student Union|学生会馆|छात्र केंद्र/);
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
  app.html.setAttribute("lang", "hi");
  app.language("hi");
  assert.equal(app.bubble("पुस्तकालय").getAttribute("aria-label"), "पुस्तकालय, जगहें: 1");
  assert.equal(app.node("sheet-title").textContent, "छात्र केंद्र");
  await app.settle();
  assert.match(app.node("sheet-body").textContent, /Fictional cafeteria hi/);
  assert.match(app.node("sheet-body").textContent, /छात्र केंद्र B1/);
  assert.doesNotMatch(app.node("labels").textContent, hangul);
  app.html.setAttribute("lang", "ko");
  app.language("ko");
  assert.equal(app.bubble("도서관").getAttribute("aria-label"), "도서관, 장소 안내 1곳");
  assert.equal(app.bubble("도서관").all("campus-map-bubble-name")[0].getAttribute("lang"), null);
  await app.settle();
  assert.deepEqual(placesAsked(app), [PLACES_URL, `${PLACES_URL}?lang=en`, `${PLACES_URL}?lang=zh`, `${PLACES_URL}?lang=hi`, PLACES_URL]);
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
  const app = page({ routes: { notices: fictionalNotices() } });
  app.node("canvas").isConnected = false;
  await app.see();
  assert.equal(app.fetched.length, 3);
  assert.equal(app.root.getAttribute("data-mode"), "loading");
  assert.equal(app.gl.uploads, 0);
  app.node("canvas").isConnected = true;
  for (const watcher of app.watchers.resize) watcher.callback([]);
  assert.equal(app.root.getAttribute("data-mode"), "map");
  assert.equal(app.bubbles().length, 3);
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

test("일곱 건물의 말풍선은 어느 폭에서나 이름을 다 보이고 서로 떨어져 앉는다", async () => {
  // 저장소의 실제 장소 배치와 같은 일곱 건물(본관 포함). 좁은 지도에서도 모든 건물이 버튼으로 남는다.
  const seven = ["테크노관", "디지털관", "글로벌관", "학생회관", "본관", "산학협력관", "도서관"];
  const routes = { places: { pins: seven.map((building, index) => ({ building, places: [place(`p${index}`, `가상 장소 ${index}`, building)] })), unpinned: [] } };
  for (const size of [[1034, 480], [674, 471], [336, 420]]) {
    const app = await mapPage({ routes, size, reduced: true });
    assert.equal(assertTidy(app, size, `${size[0]}px`, { least: size[0] < 560 ? 4 : 10 }).length, 7, `${size[0]}px: 일곱 건물 모두 보인다`);
    assert.equal(app.node("labels").classes.has("short"), size[0] < 560);
  }
  // 폭이 좁아도 이름은 숨기지 않는다. 숨기는 것은 색 점과 "공지 N건"(숫자로 줄여 이름 옆에 둔다)뿐이다.
  const hidden = [...css.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/([^{}]+)\{[^}]*display:\s*none[^}]*\}/g)].map(([, selector]) => selector.trim()).filter(selector => /bubble/.test(selector));
  assert.deepEqual(hidden, [".campus-map-bubble-n", ".campus-map-labels.short .campus-map-bubble > :is(.campus-map-bubble-dot, .campus-map-bubble-news)", ".campus-map-bubble-star"]);
  assert.doesNotMatch(css + script, /\bcompact\b/, "숫자만 남는 모양은 없앴다");
});

test("IntersectionObserver가 없는 브라우저에서는 바로 불러온다", async () => {
  const app = page({ observers: false, routes: { notices: fictionalNotices() } });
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
  assert.equal(hall.getAttribute("aria-label"), "학생회관, 공지 3건, 장소 안내 2곳, 가장 새 공지");
  const parts = button => button.children.map(child => child.className.replace("campus-map-bubble-", ""));
  assert.deepEqual(parts(hall), ["dot", "words", "news", "n", "star"]);
  assert.deepEqual(["name", "news", "n"].map(part => hall.all(`campus-map-bubble-${part}`)[0].textContent), ["학생회관", "공지 3건", "3"]);
  // 공지만 있는 건물. 좁은 화면에서 이름 옆에 남는 숫자는 공지 수다.
  assert.equal(main.getAttribute("aria-label"), "본관, 공지 1건, 두 번째로 새 공지");
  assert.deepEqual(["name", "news", "n"].map(part => main.all(`campus-map-bubble-${part}`)[0].textContent), ["본관", "공지 1건", "1"]);
  // 장소만 있는 건물에는 공지 수가 없고, 점을 테두리만 그리는 표시(quiet)가 붙는다. 시설 하나만 안내하는 건물은 그 시설의 이름을 둘째 줄에 적는다.
  assert.equal(library.getAttribute("aria-label"), "도서관, 장소 안내 1곳");
  assert.deepEqual(parts(library), ["dot", "words", "star"]);
  assert.deepEqual(library.all("campus-map-bubble-words")[0].children.map(child => child.textContent), ["도서관", "가상 복사실"]);
  assert.deepEqual([hall, main, library].map(button => button.classes.has("quiet")), [false, false, true]);
  // 말풍선이 선 건물은 이름표(글자)를 따로 두지 않는다.
  const plain = app.node("labels").all("campus-map-name").map(name => name.textContent);
  assert.ok(plain.length > 5 && !plain.includes("본관") && !plain.includes("학생회관"));
  // 건물을 확인하지 못한 공지는 건물 위 어디에도 없다.
  assert.doesNotMatch(app.node("labels").textContent, /채용설명회|통학버스/);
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
  assert.deepEqual(shape(news), ["p.campus-map-news-line", "p.campus-map-news-row", "details.campus-map-drawer unpinned"]);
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
  // 제목 줄에는 묶음의 이름과, 가리키면 펼쳐지는 글쓴이별 건수가 있다.
  assert.deepEqual(shape(details), ["summary.campus-map-drawer-head", "ul.campus-map-posts"]);
  assert.deepEqual(details.children[0].children.map(child => [child.className, child.textContent]), [["campus-map-drawer-mark", ""], ["campus-map-drawer-name", "건물을 확인하지 못한 공지 2건"], ["campus-map-drawer-peek", "가상 글쓴이 2"]]);
  assert.deepEqual(details.all("campus-map-post").map(item => item.children.map(child => child.textContent)), [
    ["가상 채용설명회 (학교 공지, 새 탭에서 열림)", "즐겨찾기", "가상 행사 게시판 · 가상 글쓴이 · 2098년 12월 30일"],
    ["가상 통학버스 안내 (학교 공지, 새 탭에서 열림)", "즐겨찾기", "가상 학사 게시판 · 가상 글쓴이 · 2098년 12월 20일"],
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
  assert.deepEqual(shape(stale.node("news")), ["p.campus-map-news-line", "p.hint", "p.campus-map-news-row", "details.campus-map-drawer unpinned"]);
  assert.equal(stale.node("news").children[1].textContent, "학교 홈페이지에 연결하지 못해 앞서 받아 둔 목록을 보여 드려요.");
  assert.doesNotMatch(news.textContent, /앞서 받아 둔/);

  // 건물에 붙은 공지가 하나도 없으면 제목과 말풍선은 그대로다.
  const loose = await noticePage({ routes: { notices: fictionalNotices({ pins: [] }) } });
  assert.equal(loose.node("title").textContent, "캠퍼스 지도");
  assert.deepEqual(names(loose), ["학생회관", "도서관"]);
  assert.ok(loose.bubbles().every(button => !button.classes.has("quiet")));
  assert.equal(loose.node("news").children[0].textContent, "학교 공지 2건은 올린 부서의 건물을 확인하지 못해 지도에 표시하지 않았어요 · 2099년 1월 1일 12:20 기준");
  assert.equal(loose.node("news").all("unpinned")[0].all("campus-map-drawer-name")[0].textContent, "건물을 확인하지 못한 공지 2건");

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

test("지도를 그릴 수 없으면 공지도 건물별 글 목록에 적고, 건물을 확인하지 못한 공지는 그 아래 접힌 목록에 둔다", async () => {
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
  assert.deepEqual(news.all("unpinned")[0].all("campus-map-post-link").map(link => link.textContent), ["가상 채용설명회 (학교 공지, 새 탭에서 열림)", "가상 통학버스 안내 (학교 공지, 새 탭에서 열림)"]);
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
  const details = app.node("news").all("unpinned")[0];
  assert.equal(details.all("campus-map-drawer-name")[0].textContent, "건물을 확인하지 못한 공지 3건");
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
  // 화면이 스스로 한 번 더 받아 본 것이다(잠깐 끊긴 것일 수 있다).
  const once = [MAP_SRC, PLACES, NOTICES, PLACES, NOTICES];
  assert.deepEqual(app.fetched, once);
  // 공지만 돌아왔다. 장소는 여전히 받지 못해 알림 줄과 다시 시도 버튼이 남는다.
  routes.notices = fictionalNotices();
  app.node("retry").click();
  await app.settle();
  assert.deepEqual(names(app), ["학생회관", "본관"]);
  assert.equal(app.bubble("학생회관").getAttribute("aria-label"), "학생회관, 공지 3건, 가장 새 공지");
  assert.equal(app.node("title").textContent, "공지 지도");
  assert.equal(app.node("status").textContent, "장소 안내를 불러오지 못했어요.");
  assert.equal(app.node("retry").hidden, false);
  // 장소도 돌아왔다. 받은 공지는 다시 받지 않는다.
  delete routes.places;
  app.node("retry").click();
  await app.settle();
  assert.deepEqual(app.fetched, [...once, PLACES, NOTICES, PLACES, PLACES]);
  assert.deepEqual(names(app), ["학생회관", "본관", "도서관"]);
  assert.equal(app.bubble("학생회관").getAttribute("aria-label"), "학생회관, 공지 3건, 장소 안내 2곳, 가장 새 공지");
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
  app.node("news").all("unpinned")[0].open = true;
  app.html.setAttribute("lang", "en");
  app.language("en");
  app.frame();
  // 건물 이름과 화면 문구는 바로 바뀐다.
  assert.equal(app.node("title").textContent, "Notice map");
  assert.equal(app.bubble("Student Union").getAttribute("aria-label"), "Student Union, notices: 3, places listed: 2, newest notice");
  await app.settle();
  app.frame();
  assert.deepEqual(noticesAsked(app), [NOTICES, `${NOTICES}?lang=en`]);
  const bubble = app.bubble("Student Union");
  assert.equal(bubble.getAttribute("aria-label"), "Student Union, notices: 3, places listed: 2, newest notice");
  assert.deepEqual(["name", "news"].map(part => bubble.all(`campus-map-bubble-${part}`)[0].textContent), ["Student Union", "Notices 3"]);
  assert.equal(app.bubble("Main Office").getAttribute("aria-label"), "Main Office, notices: 1, second newest notice");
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
  // 덧붙인 말은 화면의 언어라서, 한국어라고 적힌 링크 안에서 따로 적는다.
  assert.equal(link.children.at(-1).getAttribute("lang"), "en");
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
  const details = news.all("unpinned")[0];
  assert.equal(details.open, true);
  assert.equal(details.all("campus-map-drawer-name")[0].textContent, "Notices whose building could not be confirmed: 2");
  // 글쓴이는 학교가 쓴 글이라 옮기지 않는다.
  assert.deepEqual([details.all("campus-map-drawer-peek")[0].textContent, details.all("campus-map-drawer-peek")[0].getAttribute("lang")], ["가상 글쓴이 2", "ko"]);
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
  assert.equal(app.bubble("学生会馆").getAttribute("aria-label"), "学生会馆，公告 3 条，地点指南 2 处，最新公告");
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
  assert.equal(app.node("news").all("unpinned")[0].open, true);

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
  // 좁은 지도에서는 "공지 N건" 대신 숫자만 이름 옆에 남는다.
  has(".campus-map-labels.short .campus-map-bubble > :is(.campus-map-bubble-dot, .campus-map-bubble-news) { display: none; }");
  // 장소만 있는 건물(quiet): 점을 채우지 않고 테두리만 그린다.
  has(".campus-map-bubble.quiet .campus-map-bubble-dot { border: 2px solid var(--accent); background: none; }");
  // 부서 칸은 장소 칸과 같은 면이다.
  assert.match(rules, /\.campus-map-place, \.campus-map-office \{[^}]*background: var\(--relief-surface, var\(--main-backing\)\);[^}]*box-shadow: var\(--map-raise\);/);
  assert.match(rules, /\.campus-map-sheet-body > :is\(\.campus-map-part, \.campus-map-part-name\) \{ grid-column: 1 \/ -1; \}/);
  assert.match(rules, /\.campus-map-post-link \{[^}]*min-height: 44px;[^}]*color: var\(--link-ink\);[^}]*text-decoration: underline;/);
  // 접힌 묶음의 제목 줄은 본문보다 큰 글자이고 48px 이상이다. 가리키거나 초점이 가면 커지며 글쓴이별 건수가 펼쳐진다(저장소 소유자 요청, 2026-12-27).
  assert.match(rules, /\.campus-map-drawer-head \{[^}]*min-height: 48px;[^}]*font-size: 1\.08rem;[^}]*cursor: pointer;/);
  assert.match(rules, /@media \(hover: hover\) and \(pointer: fine\) \{\s*\.campus-map-drawer-head:is\(:hover, :focus-visible\) \{[^}]*min-height: 60px;/);
  has(".campus-map-drawer-head:is(:hover, :focus-visible) .campus-map-drawer-peek { max-width: 560px; opacity: 1; }");
  // 가리킬 수 없는 화면에서는 건수가 처음부터 보인다.
  assert.match(rules, /@media \(hover: none\), \(pointer: coarse\) \{[^@]*\.campus-map-drawer-peek \{[^}]*max-width: none;[^}]*opacity: 1;/);
  // 좁은 화면에서는 "불러오지 못했어요" 글이 한 줄을 다 쓰고 링크는 아래 줄에 모인다.
  assert.match(rules, /@media \(max-width: 680px\) \{[^@]*\.campus-map-news-lead \{ flex-basis: 100%; \}/);
  // 화면에 붙는 자리(fixed, sticky)는 쓰지 않는다. 건물 안내는 지도 자리 안에만 뜬다(absolute).
  assert.doesNotMatch(rules, /position:\s*(?:fixed|sticky)/);
  // CSS로 움직이는 것: 말풍선·이름표가 옅어지며 나타나고 사라지는 것, 건물 안내 판이 옆에서 들어오는 것(저장소 소유자 결정, 2026-12-10),
  // 가장 새 공지의 네온이 숨 쉬는 것, 별과 접힌 묶음의 제목 줄이 가리킬 때 커지는 것(저장소 소유자 요청, 2026-12-27).
  // 말풍선이 자리를 옮기는 움직임은 campus-map.js가 장마다 그린다. 동작 줄이기에서는 모두 끈다.
  const moves = [...rules.matchAll(/([^{}]+)\{[^{}]*?\b(?:transition|animation):(?!\s*none)[^;{}]*;/g)].map(([, selector]) => selector.trim());
  assert.deepEqual(moves, ['.campus-map-bubble[data-fresh="1"]::after', ".campus-map-bubble, .campus-map-line, .campus-map-name", ".campus-map-sheet", ".campus-map-star-shape", ".campus-map-drawer-head", ".campus-map-drawer-head::after", ".campus-map-drawer-mark", ".campus-map-drawer-peek"]);
  const calm = [...rules.matchAll(/@media \(prefers-reduced-motion: reduce\) \{((?:[^{}]*\{[^{}]*\})*)\s*\}/g)].map(([, inside]) => inside).join("\n");
  for (const selector of moves) for (const one of selector.split(", ")) assert.ok(new RegExp(`(?:^|[\\s,}])${one.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?=[\\s,{])[^{}]*\\{ (?:transition|animation): none; \\}`).test(calm), `동작 줄이기에서 끈다: ${one}`);
  // 최근 공지 셋의 색은 chat.css에 있고, 빛은 ::after에만 있다. CPU로 그리는 브라우저에서는 숨 쉬지 않는다.
  has('.campus-map[data-render="software"] .campus-map-bubble[data-fresh="1"]::after { animation: none; }');
  assert.ok(Number(/\[data-fresh="2"\]::after \{[^}]*opacity: ([.\d]+)/.exec(rules)[1]) > Number(/\[data-fresh="3"\]::after \{[^}]*opacity: ([.\d]+)/.exec(rules)[1]), "차례가 뒤일수록 옅다");
  assert.match(rules, /@media \(prefers-reduced-motion: reduce\) \{\s*\.campus-map-bubble, \.campus-map-line, \.campus-map-name \{ transition: none; \}\s*\}/);
  assert.match(rules, /@media \(prefers-reduced-motion: reduce\) \{\s*\.campus-map-sheet \{ animation: none; \}\s*\}/);
  // 건물 안내: 넓은 지도에서는 지도 왼쪽에 뜬 판이고 판 안에서만 스크롤한다. 760px 이하에서는 지도 아래의 글 흐름이다.
  assert.match(rules, /\.campus-map-sheet \{[^}]*position: absolute;[^}]*left: 12px;[^}]*top: 12px;[^}]*bottom: 12px;[^}]*width: min\(360px, calc\(100% - 24px\)\);[^}]*overflow-y: auto;[^}]*overscroll-behavior: contain;/);
  assert.match(rules, /@media \(max-width: 760px\) \{\s*\.campus-map-sheet \{ position: static; width: auto; margin-top: 12px; box-shadow: none; overflow-y: visible; animation: none; \}\s*\}/);
  // 줄기는 건물 위의 점에서 말풍선 쪽으로 돌려 긋는 선이다. 방향은 --map-a 변수로 받는다.
  has(".campus-map-line-stem { left: 0; top: -1px; width: var(--map-w, 0); height: 2px; transform-origin: 0 50%; transform: rotate(var(--map-a, 0rad)); }");
  // 모든 줄기는 말풍선들 아래의 한 층에 있어, 남의 말풍선 자리를 지나더라도 글자를 가리지 않는다.
  has(".campus-map-lines { position: absolute; inset: 0; z-index: 0; }");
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
    // 손을 대면 그때만 그린다. 한 걸음(0.35초)과 말풍선이 자리를 잡는 동안만 그리고 멈춘다.
    soft.node("zoom-in").click();
    assert.equal(soft.frame(), 1);
    const more = rest(soft);
    assert.ok(more > 1 && more < 300, `${renderer}: ${more}장`);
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
  assert.match(script, /return clamp\(\(bayPx - WINDOWS_FROM\) \/ \(WINDOWS_FULL - WINDOWS_FROM\), 0, 1\);/);
  assert.match(script, /gl\.uniform1f\(SP\.u\.u_win, windowsSeen\(canvas\.height\)\)/);
  // 불 켠 창은 다크 테마에만 있다.
  const themes = script.slice(script.indexOf("const THEMES = {"), script.indexOf("const rgb = hex"));
  const light = themes.slice(themes.indexOf("light: {"), themes.indexOf("dark: {")), dark = themes.slice(themes.indexOf("dark: {"));
  assert.match(light, /\blamp: null\b/);
  assert.match(dark, /\blamp: "#[0-9A-F]{6}"/);
  assert.match(script, /THEMES\[theme\]\.lamp \? \[\.\.\.rgb\(THEMES\[theme\]\.lamp\), LAMP_SHARE\] : \[0, 0, 0, 0\]/);
  // 기와지붕 건물(청운대)의 벽에는 창을 내지 않는다.
  assert.match(script, /giwa \? null : \[\[0, v0\], \[bays, v0\], \[bays, floors\], \[0, floors\]\]/);
});

// ----- 식단 (저장소 소유자 요청, 2026-12-27: 학생회관의 식단 안내와 기숙사 식단 안내가 필요하고, 둘은 식단이 다르다) -----
// 식단은 campus-map-menus.js가 그린다. 음식 이름은 모두 가상이고, 주소는 앞머리만 학교 것이다.
const menuPage = (options = {}) => mapPage({ reduced: true, ...options, routes: { menus: fictionalMenus(), notices: fictionalNotices(), ...options.routes } });
const tagOf = button => button.all("campus-map-bubble-menu")[0];
const openMenu = (app, building) => { const button = app.bubble(building); button.fire("click", { target: tagOf(button) }); return app.settle(); };
const views = app => app.node("sheet-body").all("campus-map-views")[0]?.children ?? [];
const pressedOf = buttons => buttons.map(button => button.getAttribute("aria-pressed") === "true");
const menuOf = app => app.node("sheet-body").all("campus-menu")[0];
const rowOf = (app, name) => menuOf(app).all(`campus-menu-${name}`)[0]?.children ?? [];
const mealsOn = app => menuOf(app).all("campus-menu-meals")[0].children.map(part => part.textContent);
const menusAsked = app => app.fetched.filter(url => url.split("?")[0] === MENUS);

test("식당이 있는 두 건물에는 공지나 장소가 없어도 「식단」이 붙은 말풍선이 서고, 식단 파일을 받지 못한 화면에서는 식단만 빠진다", async () => {
  const app = await menuPage();
  // 생활관에는 가상 공지도 가상 장소도 없다.
  assert.deepEqual(names(app), ["학생회관", "본관", "도서관", "생활관"]);
  assert.deepEqual(app.bubbles().map(button => button.all("campus-map-bubble-menu").map(tag => tag.textContent)), [["식단"], [], [], ["식단"]]);
  assert.deepEqual(["학생회관", "생활관"].map(name => app.bubble(name).getAttribute("aria-label")), ["학생회관, 공지 3건, 장소 안내 2곳, 식단, 가장 새 공지", "생활관, 식단"]);
  assert.deepEqual(menusAsked(app), [], "식단은 건물 안내를 열 때 받는다");
  const bare = await noticePage();
  assert.deepEqual(names(bare), ["학생회관", "본관", "도서관"]);
  assert.equal(bare.node("labels").all("campus-map-bubble-menu").length, 0);
  // 표시의 글자는 작아도 누를 수 있는 자리는 말풍선의 높이만큼 넓다.
  assert.match(css, /\.campus-map-bubble-menu::after\s*\{[^}]*position: absolute;/);
});

test("식당이 있는 건물의 안내는 공지·식단·장소 안내 가운데 하나만 보이고, 위의 단추나 말풍선의 「식단」으로 고른다", async () => {
  const app = await menuPage(), body = app.node("sheet-body"), hall = app.bubble("학생회관"), tag = tagOf(hall);
  hall.click();
  assert.deepEqual(views(app).map(button => button.textContent), ["공지3", "식단", "장소 안내"]);
  assert.deepEqual([body.children[0].getAttribute("role"), body.children[0].getAttribute("aria-label")], ["group", "학생회관"]);
  assert.deepEqual(pressedOf(views(app)), [true, false, false], "공지가 있으면 공지가 먼저다");
  assert.deepEqual(shape(body), ["div.campus-map-views", "p.hint", "div.campus-map-offices"]);
  views(app)[1].click();
  assert.deepEqual([shape(body), pressedOf(views(app))], [["div.campus-map-views", "div.campus-menu"], [false, true, false]]);
  assert.equal(app.document.activeElement, views(app)[1], "누른 단추가 초점을 지킨다");
  assert.equal(app.state.focusOptions.at(-1)?.preventScroll, true);
  views(app)[2].click();
  assert.deepEqual(shape(body), ["div.campus-map-views", "article.campus-map-place", "article.campus-map-place"]);
  assert.deepEqual(body.all("campus-map-place-name").map(name => name.tagName), ["h5", "h5"]);
  // 열린 건물의 「식단」을 누르면 닫지 않고 식단으로 바꾼다. 식단을 보는 중에 다시 누르면 닫는다.
  hall.fire("click", { target: tag });
  assert.deepEqual([app.node("sheet").hidden, pressedOf(views(app))], [false, [false, true, false]]);
  hall.fire("click", { target: tag });
  assert.equal(app.node("sheet").hidden, true);
  // 닫힌 건물의 「식단」을 누르면 식단이 먼저 열린다. 다음에 말풍선을 그냥 누르면 다시 공지가 먼저다.
  hall.fire("click", { target: tag });
  assert.deepEqual(pressedOf(views(app)), [false, true, false]);
  hall.click(); hall.click();
  assert.deepEqual(pressedOf(views(app)), [true, false, false]);
  // 공지도 장소도 없으면 고를 것이 없으므로 단추 줄 없이 식단만 놓는다. 식당이 없는 건물은 전과 같다.
  app.bubble("생활관").click();
  assert.deepEqual(shape(body), ["div.campus-menu"]);
  app.bubble("본관").click();
  assert.deepEqual(shape(body), ["section.campus-map-part"]);
});

test("식단은 오늘 음식이 있는 식당의 오늘부터 보이고, 식당이나 날이나 주를 고르면 그날의 식단으로 바뀐다", async () => {
  const app = await menuPage(), hall = app.bubble("학생회관");
  hall.fire("click", { target: tagOf(hall) });
  assert.equal(menuOf(app).textContent, "식단을 불러오는 중이에요…");
  await app.settle();
  assert.deepEqual(menusAsked(app), [MENUS]);
  assert.deepEqual(rowOf(app, "places").map(button => button.textContent), ["가상 정찬", "가상 일품", "가상 분식"], "다른 건물의 식당은 섞이지 않는다");
  assert.deepEqual(pressedOf(rowOf(app, "places")), [false, true, false], "앞의 식당은 오늘이 비어 있다");
  assert.deepEqual(rowOf(app, "days").map(button => button.textContent), ["월29", "화30", "수31", "오늘1", "금2", "토3", "일4"]);
  assert.deepEqual(pressedOf(rowOf(app, "days")), [false, false, false, true, false, false, false]);
  assert.deepEqual([3, 4].map(index => rowOf(app, "days")[index].getAttribute("aria-label")), ["2099년 1월 1일 오늘", "2099년 1월 2일 금"]);
  assert.deepEqual(rowOf(app, "days").map(button => button.classes.has("empty")), [true, true, true, false, false, true, true], "음식이 없는 날은 옅다");
  assert.equal(rowOf(app, "weeks").length, 0, "다음 주가 아직 없으면 주를 고르는 줄도 없다");
  assert.deepEqual(mealsOn(app), ["중식11:00~13:30가상 덮밥*가상 국", "석식운영하지 않아요", "* 표시는 돼지고기 (가상)"]);
  // 식당 자리, 운영 시간, 학교 식단 쪽으로 가는 링크, 식단을 읽은 시각(한국 시간).
  const foot = menuOf(app).all("campus-menu-foot")[0];
  assert.deepEqual(foot.children.map(line => line.textContent), ["위치 · 학생회관 가상 자리", "운영 시간 · 가상 운영 시간", "학교 식단 보기 (가상 일품, 새 탭에서 열림) · 2099년 1월 1일 09:10 기준"]);
  assert.deepEqual(foot.tags("a").map(link => [link.getAttribute("href"), opensNewTab(link)]), [["https://www.kumoh.ac.kr/ko/fictional_hall-b.do", true]]);
  // 날과 식당을 고른다. 고른 날은 식당을 바꿔도 그대로다.
  rowOf(app, "days")[4].click();
  assert.deepEqual(mealsOn(app), ["중식가상 볶음밥", "* 표시는 돼지고기 (가상)"]);
  rowOf(app, "days")[2].click();
  assert.deepEqual(mealsOn(app), ["이날은 식단이 없어요."]);
  rowOf(app, "places")[0].click();
  assert.deepEqual([pressedOf(rowOf(app, "days")), mealsOn(app)], [[false, false, true, false, false, false, false], ["중식가상 어제밥"]]);
  // 학교가 이번 주를 올리지 않은 식당에는 날을 고르는 줄이 없고, 학교 식단 쪽으로 가는 링크는 남는다.
  rowOf(app, "places")[2].click();
  assert.deepEqual([rowOf(app, "days").length, mealsOn(app)], [0, ["학교가 이번 주 식단을 올리지 않았어요."]]);
  assert.equal(menuOf(app).tags("a").length, 1);

  // 생활관은 식당도 식단도 다르다. 다음 주가 올라온 식당에는 주를 고르는 줄이 있다.
  await openMenu(app, "생활관");
  assert.deepEqual(rowOf(app, "places").map(button => button.textContent), ["가상 푸름", "가상 오름"]);
  assert.deepEqual([rowOf(app, "weeks").map(button => button.textContent), pressedOf(rowOf(app, "weeks"))], [["이번 주", "다음 주"], [true, false]]);
  assert.deepEqual(mealsOn(app), ["조식가상 죽"]);
  rowOf(app, "weeks")[1].click();
  assert.deepEqual([rowOf(app, "days").map(button => button.textContent)[0], pressedOf(rowOf(app, "days"))[0], mealsOn(app)], ["월5", true, ["조식가상 다음 주 빵"]]);
  rowOf(app, "weeks")[0].click();
  assert.deepEqual([pressedOf(rowOf(app, "days"))[3], mealsOn(app)], [true, ["조식가상 죽"]], "이번 주로 돌아오면 오늘이다");
  // 식단을 받지 못한 식당은 그렇다고 적고, 읽은 시각은 적지 않는다.
  rowOf(app, "places")[1].click();
  assert.deepEqual([rowOf(app, "days").length, mealsOn(app)], [0, ["식단을 불러오지 못했어요."]]);
  assert.deepEqual(menuOf(app).all("campus-menu-foot")[0].children.at(-1).textContent, "학교 식단 보기 (가상 오름, 새 탭에서 열림)");
  assert.equal(menuOf(app).tags("a")[0].getAttribute("href"), "https://dorm.kumoh.ac.kr/ko/fictional_dorm-b.do");
  // 다른 건물을 보고 와도 고른 식당과 날을 지킨다.
  await openMenu(app, "학생회관");
  assert.deepEqual(pressedOf(rowOf(app, "places")), [false, false, true]);
  assert.deepEqual(menusAsked(app).length, 1, "건물마다 다시 받지 않는다");
});

test("받지 못한 식단은 다시 시도할 수 있고, 받은 식단은 10분 동안 다시 묻지 않으며, 다시 그려도 초점을 잃지 않는다", async () => {
  let answer = 500;
  const app = await menuPage({ routes: { menus: () => answer } });
  await openMenu(app, "학생회관");
  assert.equal(menuOf(app).textContent, "식단을 불러오지 못했어요.다시 시도");
  assert.equal(menuOf(app).children[0].getAttribute("role"), "status");
  // 지도와 공지는 그대로다.
  assert.equal(app.root.getAttribute("data-mode"), "map");
  assert.equal(app.node("notice").hidden, true);
  answer = fictionalMenus();
  const again = menuOf(app).tags("button")[0];
  again.focus(); again.click();
  assert.equal(menuOf(app).textContent, "식단을 불러오는 중이에요…");
  app.document.activeElement = null; // 초점이 있던 단추가 사라지면 브라우저는 초점을 놓는다.
  await app.settle();
  assert.equal(app.document.activeElement, rowOf(app, "places")[0], "식단이 오면 첫 단추가 초점을 받는다");
  rowOf(app, "days")[4].focus(); rowOf(app, "days")[4].click();
  assert.deepEqual([app.document.activeElement === rowOf(app, "days")[4], pressedOf(rowOf(app, "days"))[4]], [true, true]);

  const asked = () => menusAsked(app).length, first = asked(), reopen = () => { views(app)[0].click(); views(app)[1].click(); return app.settle(); };
  await reopen();
  assert.equal(asked(), first);
  app.pass(9 * 60 * 1000); await reopen();
  assert.equal(asked(), first, "10분 안에는 받아 둔 것을 쓴다");
  // 다시 받지 못해도 받아 둔 식단은 지우지 않고, 다음에 열 때 또 묻는다.
  answer = new Error("가상 연결 실패"); app.pass(61 * 1000); await reopen();
  assert.deepEqual([asked(), rowOf(app, "places").length], [first + 1, 3]);
  answer = fictionalMenus(); await reopen();
  assert.equal(asked(), first + 2);
  // 초점이 다른 곳에 있는 동안 식단이 와도 초점을 가져가지 않는다.
  app.node("zoom-in").focus(); app.pass(601 * 1000); app.bubble("학생회관").fire("click", { target: tagOf(app.bubble("학생회관")) });
  await openMenu(app, "생활관");
  const at = app.document.activeElement;
  assert.ok(!rowOf(app, "places").includes(at));

  // 서버에 식단이 아직 하나도 없으면(unavailable) 식당마다 링크만 놓고, 1분 뒤에 연 때부터 다시 묻는다.
  const none = () => fictionalMenus({ status: "unavailable", fetched_at: null, places: fictionalMenus().places.map(each => ({ ...each, week: null, days: [], next_week: null, pork_note: null })) });
  const empty = await menuPage({ routes: { menus: none } });
  await openMenu(empty, "생활관");
  assert.deepEqual([rowOf(empty, "places").length, rowOf(empty, "days").length, mealsOn(empty), menuOf(empty).tags("a").length], [2, 0, ["식단을 불러오지 못했어요."], 1]);
  const before = menusAsked(empty).length;
  empty.bubble("생활관").click(); await openMenu(empty, "생활관");
  assert.equal(menusAsked(empty).length, before);
  empty.pass(61 * 1000); empty.bubble("생활관").click(); await openMenu(empty, "생활관");
  assert.equal(menusAsked(empty).length, before + 1);
});

test("식단 응답의 모양이 다르거나 주소가 학교 것이 아니면 그 응답에서는 아무것도 그리지 않는다", async () => {
  const cases = [
    ["모르는 상태", data => { data.status = "fresh"; }],
    ["오늘이 날짜가 아님", data => { data.today = "오늘"; }],
    ["시간대가 없는 시각", data => { data.fetched_at = "2099-01-01T00:10:00"; }],
    ["식당 목록이 없음", data => { data.places = null; }],
    ["식당 이름이 빔", data => { data.places[0].name = " "; }],
    ["출처가 없음", data => { data.places[0].source = null; }],
    ["다른 누리집", data => { data.places[0].source.url = "https://www.kumoh.ac.kr.example.invalid/menu"; }],
    ["학교의 다른 주소", data => { data.places[0].source.url = "https://mail.kumoh.ac.kr/menu"; }],
    ["http 주소", data => { data.places[0].source.url = "http://www.kumoh.ac.kr/menu"; }],
    ["여섯 날", data => { data.places[0].days.pop(); }],
    ["날짜가 틀림", data => { data.places[0].days[0].date = "2098-13-01"; }],
    ["음식이 글이 아님", data => { data.places[0].days[2].meals[0].items = [1]; }],
    ["운영 여부가 없음", data => { delete data.places[0].days[2].meals[0].closed; }],
    ["다음 주가 틀림", data => { data.places[3].next_week.days = null; }],
    ["알림이 글이 아님", data => { data.places[1].pork_note = 3; }],
  ];
  for (const [label, spoil] of cases) {
    const menus = fictionalMenus();
    spoil(menus);
    const app = await menuPage({ routes: { menus } });
    await openMenu(app, "학생회관");
    assert.equal(menuOf(app).textContent, "식단을 불러오지 못했어요.다시 시도", label);
    assert.equal(menuOf(app).tags("a").length, 0, label);
  }
});

test("화면 언어를 바꾸면 식단도 그 언어로 다시 받고, 학교가 쓴 음식 이름은 한국어로 남아 낭독기가 한국어로 읽는다", async () => {
  const waiting = {};
  const menus = lang => {
    const data = fictionalMenus();
    if (lang !== "ko") for (const each of data.places) Object.assign(each, { name: `Fictional ${each.id} (${lang})`, room: "Fictional room", hours: "Fictional hours" });
    return waiting[lang] ?? data;
  };
  const app = await menuPage({ routes: { menus } });
  await openMenu(app, "학생회관");
  rowOf(app, "days")[4].click();
  const turn = lang => { app.html.setAttribute("lang", lang === "zh" ? "zh-Hans" : lang); app.language(lang); };
  turn("en"); await app.settle();
  assert.deepEqual(menusAsked(app), [MENUS, `${MENUS}?lang=en`]);
  assert.deepEqual(views(app).map(button => button.textContent), ["Notices3", "Menu", "Places"].map((text, index) => (index ? tables.en[["", "식단", "장소 안내"][index]] : `${tables.en["공지"]}3`)));
  assert.equal(tagOf(app.bubble("Student Union Building") ?? app.bubbles()[0]).textContent, tables.en["식단"]);
  assert.deepEqual(rowOf(app, "places").map(button => button.textContent), ["Fictional hall-a (en)", "Fictional hall-b (en)", "Fictional hall-c (en)"]);
  assert.deepEqual([rowOf(app, "days")[3].children[0].textContent, pressedOf(rowOf(app, "days"))[4]], [tables.en["오늘"], true], "고른 날은 언어를 바꿔도 그대로다");
  const dish = menuOf(app).all("campus-menu-items")[0].children[0];
  assert.deepEqual([dish.textContent, dish.getAttribute("lang")], ["가상 볶음밥", "ko"]);
  // 받는 사이 언어를 또 바꾸면 늦게 온 식단은 버린다.
  let arrive; waiting.zh = new Promise(resolve => { arrive = resolve; });
  turn("zh"); await app.settle();
  turn("ko"); await app.settle();
  const late = fictionalMenus(); late.places[0].name = "늦게 온 가상 식당"; arrive(late); await app.settle();
  assert.deepEqual(rowOf(app, "places").map(button => button.textContent), ["가상 정찬", "가상 일품", "가상 분식"]);
  // 요일 일곱과 화면 문구는 세 언어의 사전에 있다.
  const said = [...menuScript.matchAll(/\b(?:say|line)\((?:failed \? )?"((?:[^"\\]|\\.)+)"(?: : "((?:[^"\\]|\\.)+)")?/g)].flatMap(match => [match[1], match[2]]).filter(Boolean);
  for (const key of new Set([...said, "이번 주", "다음 주", "위치", "운영 시간"])) for (const lang of languages) {
    assert.ok(Object.hasOwn(tables[lang], key), `${lang} 사전에 없음: ${key}`);
    assert.doesNotMatch(tables[lang][key], /[가-힣]/, key);
  }
  assert.ok(said.length >= 14, `찾은 문구 ${said.length}개`);
  for (const lang of languages) assert.equal(tables[lang]["월 화 수 목 금 토 일"].split(" ").length, 7);
});

test("지도를 그릴 수 없는 화면의 글 목록에도 식당이 있는 두 건물의 식단이 놓인다", async () => {
  const app = page({ webgl: false, routes: { menus: fictionalMenus(), notices: fictionalNotices() } });
  await app.see();
  assert.equal(app.root.getAttribute("data-mode"), "list");
  const groups = app.node("list").all("campus-map-group");
  assert.deepEqual(groups.map(group => group.children[0].textContent), ["학생회관", "본관", "도서관", "지도에 없는 가상 건물", "생활관"]);
  assert.deepEqual(groups.map(group => group.all("campus-map-part").map(part => part.children[0].textContent)), [["공지", "식단"], ["공지"], [], [], ["식단"]]);
  assert.deepEqual(groups[0].all("campus-menu-places")[0].children.map(button => button.textContent), ["가상 정찬", "가상 일품", "가상 분식"]);
  assert.deepEqual(menusAsked(app).length, 1);
});

// ----- 즐겨찾기와 새 공지의 차례 (저장소 소유자 요청, 2026-12-27) -----
const STARS = "kumoh-notice-stars:v1";
const starsOf = app => app.node("news").all("starred")[0];

test("공지의 별을 누르면 이 브라우저에만 적어 두고, 지도 아래에 즐겨찾기한 공지가 모이며, 그 건물의 말풍선에 별이 붙는다", async () => {
  const saved = {}, app = await noticePage({ saved });
  app.bubble("본관").click();
  const star = app.node("sheet-body").all("campus-map-star")[0], asked = app.fetched.length;
  assert.deepEqual([star.tagName, star.getAttribute("aria-label"), star.getAttribute("aria-pressed")], ["button", "즐겨찾기: 가상 수강신청 안내", "false"]);
  assert.equal(starsOf(app), undefined);
  star.focus(); star.click();
  assert.equal(star.getAttribute("aria-pressed"), "true");
  assert.equal(app.document.activeElement, star);
  assert.equal(starsOf(app).all("campus-map-drawer-name")[0].textContent, "즐겨찾기한 공지 1건");
  assert.deepEqual(shape(app.node("news")).slice(-2), ["details.campus-map-drawer starred", "details.campus-map-drawer unpinned"], "건물을 확인하지 못한 공지보다 앞에 놓는다");
  assert.deepEqual(app.bubbles().map(button => button.classes.has("starred")), [false, true, false]);
  // 적어 두는 것은 다시 열 때 필요한 여섯 가지뿐이고, 서버로 보내지 않는다.
  assert.deepEqual(JSON.parse(saved[STARS]), [{ id: "fictional-4", title: "가상 수강신청 안내", url: school("fictional_academic.do?mode=view&articleNo=4"), board: "가상 학사 게시판", writer: "가상 글쓴이", posted_on: "2098-12-30" }]);
  assert.deepEqual([Object.keys(saved), app.fetched.length], [[STARS], asked]);
  // 새로 고른 것이 앞에 온다. 지도 아래의 묶음은 다시 그리지만, 누른 별이 있던 묶음의 같은 별이 초점을 지킨다.
  const inUnpinned = () => app.node("news").all("unpinned")[0].all("campus-map-star")[1];
  inUnpinned().focus(); inUnpinned().click();
  assert.equal(app.document.activeElement, inUnpinned());
  assert.equal(inUnpinned().getAttribute("aria-pressed"), "true");
  assert.deepEqual(starsOf(app).all("campus-map-post-link").map(link => link.textContent.replace(/ \(.*$/, "")), ["가상 통학버스 안내", "가상 수강신청 안내"]);

  // 다시 연 화면에도 남아 있다. 게시판 첫 쪽에서 내려가 받은 목록에 없는 공지도 적어 둔 제목과 주소로 열 수 있다.
  const again = await noticePage({ saved });
  assert.equal(starsOf(again).all("campus-map-drawer-name")[0].textContent, "즐겨찾기한 공지 2건");
  assert.ok(again.bubble("본관").classes.has("starred"));
  const gone = await noticePage({ saved, routes: { notices: fictionalNotices({ pins: [] }) } });
  const link = starsOf(gone).all("campus-map-post-link")[1];
  assert.deepEqual([link.textContent, link.getAttribute("href")], ["가상 수강신청 안내 (학교 공지, 새 탭에서 열림)", school("fictional_academic.do?mode=view&articleNo=4")]);
  // 공지를 받지 못한 화면에서도 즐겨찾기는 보인다.
  const offline = await noticePage({ saved, routes: { notices: 500 } });
  assert.equal(starsOf(offline).all("campus-map-post-link").length, 2);
  // 묶음 안의 별을 누르면 빠진다. 초점은 그 묶음의 제목으로, 묶음이 없어지면 다음 묶음의 제목으로 간다.
  const unstar = () => { const button = starsOf(gone).all("campus-map-star").at(-1); button.focus(); button.click(); };
  unstar();
  assert.deepEqual([JSON.parse(saved[STARS]).length, gone.document.activeElement === starsOf(gone).children[0]], [1, true]);
  unstar();
  assert.deepEqual([saved[STARS], starsOf(gone)], ["[]", undefined]);
  assert.equal(gone.document.activeElement, gone.node("news").all("unpinned")[0].children[0]);
});

test("적어 둔 즐겨찾기가 깨졌거나 학교 주소가 아닌 줄은 버리고, 적어 둘 수 없는 브라우저에서도 이 화면에서는 이어진다", async () => {
  for (const broken of ["{", "null", "7", "\"글\"", "{}", "[null, 1, []]"]) assert.equal(starsOf(await noticePage({ saved: { [STARS]: broken } })), undefined, broken);
  const good = { id: "fictional-90", title: "가상 지난 공지", url: school("fictional_academic.do?articleNo=90"), board: "가상 학사 게시판", writer: "가상 글쓴이", posted_on: "2098-11-02" };
  const bad = [{ url: "https://www.kumoh.ac.kr.example.invalid/x" }, { url: "javascript:alert(1)" }, { posted_on: "어제" }, { title: "" }, { writer: null }, { id: 3 }].map(change => ({ ...good, ...change }));
  const kept = await noticePage({ saved: { [STARS]: JSON.stringify([...bad, good]) } });
  assert.deepEqual(starsOf(kept).all("campus-map-post-link").map(link => link.getAttribute("href")), [good.url]);
  // 많아도 백 건까지만 읽는다.
  const many = await noticePage({ saved: { [STARS]: JSON.stringify(Array.from({ length: 130 }, (_, index) => ({ ...good, id: `fictional-${index}` }))) } });
  assert.equal(starsOf(many).all("campus-map-post").length, 100);
  const full = new Proxy({}, { set() { throw new Error("가상 저장 공간 없음"); } });
  for (const saved of [null, full]) {
    const app = await noticePage({ saved });
    app.bubble("본관").click();
    app.node("sheet-body").all("campus-map-star")[0].click();
    assert.equal(starsOf(app).all("campus-map-drawer-name")[0].textContent, "즐겨찾기한 공지 1건");
  }
});

test("가장 새 공지가 있는 건물 셋에 차례대로 네온이 붙고, 그 차례를 만든 공지 한 건에도 같은 표시가 붙는다", async () => {
  // 건물의 차례는 그 건물의 가장 새 공지로 정한다. 올린 날이 같으면 글 번호가 큰 쪽이 새 공지다.
  const pin = (building, ...items) => ({ building, notices: items.map(([no, posted_on]) => notice(no, `가상 공지 ${no}`, { posted_on, office: office("가상 부서", `${building} 1호`, "가상 안내") })) });
  const notices = fictionalNotices({ unpinned: [], pins: [pin("본관", [11, "2098-12-01"], [12, "2098-12-20"]), pin("도서관", [40, "2098-12-30"]), pin("학생회관", [41, "2098-12-30"], [2, "2098-10-01"]), pin("벤처창업관", [13, "2098-12-19"])] });
  const app = await noticePage({ routes: { notices } });
  assert.deepEqual(app.bubbles().map(button => [nameOf(button), button.getAttribute("data-fresh")]), [["본관", "3"], ["도서관", "2"], ["학생회관", "1"], ["벤처창업관", null]]);
  assert.deepEqual(app.bubbles().map(button => lineOf(button).getAttribute("data-fresh")), ["3", "2", "1", null]);
  assert.match(app.bubble("도서관").getAttribute("aria-label"), /, 두 번째로 새 공지$/);
  assert.match(app.bubble("본관").getAttribute("aria-label"), /, 세 번째로 새 공지$/);
  const marked = box => box.all("campus-map-post").map(row => [row.all("campus-map-post-link")[0].textContent.replace(/ \(.*$/, ""), row.getAttribute("data-fresh")]);
  app.bubble("본관").click();
  assert.deepEqual(marked(app.node("sheet-body")), [["가상 공지 11", null], ["가상 공지 12", "3"]]);
  // 지도를 그리지 못해 글 목록으로 보일 때에도 같은 공지 셋에 표시가 붙는다.
  const list = page({ webgl: false, routes: { notices } });
  await list.see();
  assert.deepEqual(marked(list.node("list")).filter(([, rank]) => rank), [["가상 공지 12", "3"], ["가상 공지 40", "2"], ["가상 공지 41", "1"]]);
});

// ----- 그래픽 기능(WebGL) 없이 그리기 (저장소 소유자 지적, 2026-12-27: "이 기기에서는 지도를 보여줄 수 없다는 안내가 뜬다는데") -----
// 화소를 계산하는 일은 campus-map-soft.js가 하고 campus_map_soft.test.mjs가 본다. 여기서는 언제 그것으로 그리는지만 본다.
function paintLog({ fails = false } = {}) {
  const log = { loads: 0, looks: [] };
  const painter = () => ({
    load() { if (fails) throw new Error("가상 계산 실패"); log.loads++; },
    draw(look) { log.looks.push(look); return new Uint8ClampedArray(look.width * look.height * 4); },
  });
  return { log, painter };
}

test("WebGL을 쓸 수 없어도 같은 지도를 CPU로 그리고, 그것도 할 수 없을 때만 글 목록으로 바꾼다", async () => {
  const { log, painter } = paintLog();
  const app = await mapPage({ webgl: false, painter, routes: { notices: fictionalNotices() } });
  assert.deepEqual([app.root.getAttribute("data-mode"), app.node("notice").hidden, app.node("list").hidden, app.node("stage").hidden], ["map", true, true, false]);
  assert.deepEqual([log.loads, app.gl.draws], [1, 0]);
  assert.ok(app.gl.pictures >= 1 && log.looks.length === app.gl.pictures, "계산한 그림을 화면에 옮긴다");
  assert.deepEqual(names(app), ["학생회관", "본관", "도서관"]);
  assert.ok(app.bubbles().every(button => !button.classes.has("off")));
  // 그림은 원래 캔버스 바로 위에 얹은 새 캔버스에 놓인다. 낭독기에는 원래 캔버스의 이름만 읽힌다.
  const sheet = app.node("canvas").next;
  assert.deepEqual([sheet.tagName, sheet.className, sheet.getAttribute("aria-hidden")], ["canvas", "campus-map-soft", "true"]);
  assert.match(css, /\.campus-map-soft\s*\{[^}]*pointer-events: none;/);
  // 느린 그리기라는 표시를 남기고, 처음 도는 움직임을 하지 않는다.
  assert.equal(app.html.getAttribute("data-render"), "software");
  assert.equal(app.frames.length, 0);
  // 돌리고 확대하는 것, 건물 안내, 처음 보기는 그대로 된다.
  const before = where(app.bubble("도서관"));
  app.node("canvas").fire("keydown", { key: "ArrowLeft" }); rest(app);
  assert.notEqual(where(app.bubble("도서관")), before);
  app.bubble("학생회관").click(); rest(app);
  assert.ok(log.looks.at(-1).selected >= 0, "고른 건물을 강조해 그린다");
  // 문서에서 빠졌다가 같은 크기로 다시 붙으면 캔버스에 남은 그림을 그대로 쓴다. CPU로 한 장 그리는 일은 오래 걸린다.
  app.pass(2000); rest(app); // 쉬면 곱게 다시 그리는 한 장까지 마친 뒤에 센다.
  const drawn = log.looks.length, notify = () => { for (const watcher of app.watchers.resize) watcher.callback([]); };
  const awayAndBack = async () => { app.node("canvas").isConnected = false; notify(); await app.see(false); app.node("canvas").isConnected = true; notify(); await app.see(true); rest(app); };
  await awayAndBack();
  assert.equal(log.looks.length, drawn);
  // 그사이 창의 크기가 바뀌었으면 새 크기로 다시 그린다.
  app.state.size = [500, 400];
  await awayAndBack();
  assert.ok(log.looks.length > drawn);
  assert.equal(log.looks.at(-1).width / log.looks.at(-1).height, 500 / 400);
  // 색 테마를 바꾸면 그 색으로 다시 준비한다.
  app.html.setAttribute("data-theme", "dark");
  for (const watcher of app.watchers.mutation) watcher.callback([]);
  rest(app);
  assert.equal(log.loads, 2);
  assert.ok(log.looks.at(-1).lamp, "다크 테마에는 불 켠 창이 있다");

  const broken = paintLog({ fails: true });
  const list = await mapPage({ webgl: false, painter: broken.painter, routes: { notices: fictionalNotices() } });
  assert.equal(list.root.getAttribute("data-mode"), "list");
  assert.equal(list.node("status").textContent, "이 기기에서는 3D 지도를 그릴 수 없어 목록으로 보여 드려요.");
  assert.equal(list.node("canvas").next.removed, true, "쓰지 못한 캔버스는 치운다");
  assert.ok(list.node("list").all("campus-map-post-link").length > 0);
});

test("그리던 중에 그래픽 기능을 잃으면 잠깐 기다렸다가 CPU로 이어 그리고, 되찾으면 다시 WebGL로 그린다", async () => {
  const { log, painter } = paintLog();
  const app = await mapPage({ painter, reduced: true, routes: { notices: fictionalNotices() } }), canvas = app.node("canvas");
  assert.deepEqual([log.loads, app.html.getAttribute("data-render")], [0, null]);
  canvas.fire("keydown", { key: "ArrowLeft" }); rest(app);
  const seat = where(app.bubble("도서관"));
  // 곧 되찾으면 CPU로 그리지 않는다.
  assert.equal(canvas.fire("webglcontextlost").defaultPrevented, true);
  app.pass(400); canvas.fire("webglcontextrestored"); rest(app); app.pass(2000);
  assert.equal(log.loads, 0);
  // 되찾지 못하면 보던 자리 그대로 CPU로 이어 그린다. 곧 되찾을 수도 있으므로 느린 브라우저라는 표시는 남기지 않는다.
  canvas.fire("webglcontextlost"); app.pass(800); rest(app);
  assert.deepEqual([log.loads, app.root.getAttribute("data-mode"), app.html.getAttribute("data-render")], [1, "map", null]);
  assert.ok(app.gl.pictures > 0);
  assert.equal(where(app.bubble("도서관")), seat, "말풍선 자리는 그대로다");
  const drawnBefore = app.gl.draws;
  canvas.fire("webglcontextrestored"); rest(app);
  assert.equal(canvas.next.removed, true);
  assert.ok(app.gl.draws > drawnBefore, "되찾은 뒤에는 WebGL로 그린다");
  const pictures = app.gl.pictures;
  canvas.fire("keydown", { key: "ArrowRight" }); rest(app);
  assert.equal(app.gl.pictures, pictures);
});

test("CPU로 그릴 때는 움직이는 동안 화소를 줄이고, 쉬면 곱게 다시 그린다", async () => {
  const { log, painter } = paintLog();
  const slow = { cost: 60 }; // 한 장을 그리는 데 걸리는 시간(ms). 화소 수에 비례한다.
  let clockOf = null;
  const timed = () => { const inner = painter(); return { load: inner.load, draw(look) { clockOf.state.clock += slow.cost * look.width * look.height / (800 * 400); return inner.draw(look); } }; };
  const app = page({ webgl: false, painter: timed, size: [800, 400] });
  clockOf = app;
  await app.see(); app.frame();
  const widths = () => log.looks.map(look => look.width);
  assert.equal(widths()[0], 800, "처음 한 장은 화면 화소대로 그린다");
  const canvas = app.node("canvas");
  canvas.fire("pointerdown", { pointerId: 1, pointerType: "mouse", clientX: 5, clientY: 5 });
  for (let step = 1; step <= 30; step++) { canvas.fire("pointermove", { pointerId: 1, pointerType: "mouse", clientX: 5 + step * 4, clientY: 5 }); app.state.clock += 16; app.frame(1 / 60); }
  const moving = widths().at(-1);
  assert.ok(moving < 560 && moving >= 240, `돌리는 동안의 가로 화소 ${moving}`);
  canvas.fire("pointerup", { pointerId: 1, pointerType: "mouse", clientX: 125, clientY: 5 });
  rest(app); app.pass(400); rest(app); app.pass(400); rest(app);
  assert.ok(widths().at(-1) > 800, `쉰 뒤의 가로 화소 ${widths().at(-1)}`);
  assert.equal(app.frames.length, 0, "곱게 그린 뒤에는 멈춘다");
});
