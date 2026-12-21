// 가상 그림과 시계로 배경을 확인한다. 학교 사진을 내려받거나 서버를 띄우지 않는다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setImmediate } from "node:timers/promises";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const read = name => readFileSync(new URL(`../../app/chat_web/${name}`, import.meta.url), "utf8");
const script = read("assets/chat.js");
const html = read("index.html");
const styles = read("assets/chat.css");

test("배경 사진 순서와 캔버스의 접근성·보안 약속을 지킨다", () => {
  const names = ["campus-aerial.jpg", "campus-hill.jpg", "campus-gate.jpg", "campus-field.jpg"];
  let previous = -1;
  for (const name of names) {
    const index = script.indexOf(name);
    assert.ok(index > previous, name);
    previous = index;
  }
  assert.match(html, /<canvas\b[^>]*aria-hidden="true"[^>]*>/);
  // 움직이는 배경을 그리지 못할 때 남는 정지 사진도 테마를 따른다. 라이트는 낮 사진, 다크 두 블록은 밤 사진이다.
  assert.match(styles, /\.campus-backdrop\s*\{[^}]*background:\s*var\(--navy\) var\(--campus-still\) center \/ cover no-repeat;/);
  assert.deepEqual([...styles.matchAll(/--campus-still:\s*url\("\/chat-assets\/(campus-[a-z]+\.jpg)"\)/g)].map(match => match[1]),
    ["campus-aerial.jpg", "campus-gate.jpg", "campus-gate.jpg"]);
  // 사진마다 낮·밤 구분이 붙어 있다. 라이트 테마는 낮 두 장, 다크 테마는 밤 두 장을 돈다.
  assert.match(script, /\["campus-aerial\.jpg","양호동 캠퍼스","day"\], \["campus-hill\.jpg","디지털관과 금오산 자락","day"\],\s*\["campus-gate\.jpg","정문의 밤","night"\], \["campus-field\.jpg","대운동장의 저녁","night"\]/);
  // 테마 값(data-theme)은 배경을 시작하기 전에 정해진다. setupLang이 setupTheme을 부른다.
  const themeReady = script.search(/^setupLang\(\);$/m);
  assert.ok(themeReady >= 0 && themeReady < script.indexOf("void initializeCampusBackdrop();"));
  assert.doesNotMatch(html, /\sstyle=|<style\b|<script(?![^>]*\bsrc=)/);
  // 스크립트가 style로 넘기는 것은 이름이 정해진 CSS 변수뿐이다. 과목별 진단의 진행 막대 길이(--path-progress)도 그 가운데 하나다.
  assert.doesNotMatch(script, /\.src\s*=|\.style\b(?!\??\.(?:setProperty|removeProperty)(?:\?\.)?\(["`]--(?:techmo|conversation-menu|choice-menu|handwriting|guide|lettering|page-scroll|path)-)|setInterval/);
  assert.match(script, /setTimeout/);
});

test("셰이더 핵심의 물결·합성 수식과 uniform을 유지한다", () => {
  for (const expression of [
    "float win=min(1.0,aspect/imgAspect)*0.94;",
    "for(int i=0;i<16;i++)",
    "if(age<0.0||age>1.8) continue;",
    "float front=age*0.085;",
    "exp(-age*2.2)*smoothstep(0.075,0.0,abs(r-front))*smoothstep(0.0,0.012,r)",
    "cos((r-front)*70.0)*env",
    "off+=(d/r)*w*0.00375;",
    "off+=still*0.0004*vec2(sin(uv.y*18.0+t*0.9),cos(uv.x*14.0-t*0.7));",
    "c+=vec3(0.70,0.92,1.0)*max(light,0.0)*0.05;",
    "c-=vec3(0.08,0.06,0.03)*max(-light,0.0)*0.09;",
    "uv.y=1.0-uv.y;",
    "texture2D(a,cover(uv,panA,zoomA)).rgb",
    "texture2D(b,cover(uv,panB,zoomB)).rgb",
    "gl_FragColor=vec4(c,1.0);",
  ]) assert.ok(script.includes(expression), expression);
  assert.match(script, /uniform\s+vec3\s+drops\[16\]/);
  for (const constant of ["CLAMP_TO_EDGE", "LINEAR"]) assert.ok(script.includes(constant));
  assert.doesNotMatch(script, /generateMipmap\s*\(/);
});

// theme을 주면 문서에 data-theme 값이 있고(light·dark), 주지 않으면 테마를 정하기 전의 문서다(네 장을 모두 돈다).
async function backdrop({ unavailable = false, reduced = false, brokenPhoto = false, brokenShader = false, delayedPhoto = null, failures = {}, storedMotion = null, storageFailure = false, renderer = null, pixelRatio = 3, initiallyHidden = false, legacyMedia = false, theme = null } = {}) {
  let themeValue = theme;
  // 스크립트가 <html>에 남긴 표시(data-theme 말고).
  const marks = new Map();
  const themeWatchers = [];
  const listeners = new Map(), pending = new Map(), uniforms = new Map(), requests = [], parameters = [];
  const windowListeners = new Map();
  let finishPhoto;
  const delayed = new Promise(resolve => { finishPhoto = resolve; });
  let next = 0, draws = 0, now = 0;
  const mediaListeners = [];
  const media = { get matches() { return reduced; } };
  if (legacyMedia) media.addListener = listener => { mediaListeners.push(listener); };
  else {
    media.addEventListener = (name, listener) => {
      assert.equal(name, "change");
      mediaListeners.push(listener);
    };
    // 현대식이 있으면 옛 방식을 부르지 않아야 한다. 부르면 바로 실패한다.
    media.addListener = () => assert.fail("addEventListener가 있으면 addListener를 부르지 않는다");
  }
  const storage = new Map([["kumoh-campus-motion:v1", storedMotion]]);
  const localStorage = {
    getItem(key) { if (storageFailure) throw new Error("fictional storage failure"); return storage.get(key) ?? null; },
    setItem(key, value) { if (storageFailure) throw new Error("fictional storage failure"); storage.set(key, value); },
    removeItem(key) { if (storageFailure) throw new Error("fictional storage failure"); storage.delete(key); },
  };
  const toggleListeners = new Map();
  // 화면 언어. words는 지금 언어의 사전이고, 비어 있으면 한국어 화면이다.
  let words = {};
  const langListeners = [];
  const toggle = { setAttribute(name, value) { this[name] = value; },
    addEventListener(name, fn) { toggleListeners.set(name, fn); } };
  const gl = new Proxy({
    getShaderPrecisionFormat: () => ({ precision: 23 }),
    // 그리기 장치 이름. renderer를 주지 않으면 이름을 알려 주지 않는 브라우저다.
    getExtension: name => (renderer && name === "WEBGL_debug_renderer_info" ? { UNMASKED_RENDERER_WEBGL: "fictional-renderer-key" } : null),
    getParameter: key => (key === "fictional-renderer-key" ? renderer : null),
    getShaderParameter: () => !brokenShader,
    getProgramParameter: () => true,
    getUniformLocation: (_program, name) => name,
    uniform1f: (name, value) => uniforms.set(name, value),
    uniform3fv: (name, value) => uniforms.set(name, Array.from(value)),
    texParameteri: (...args) => parameters.push(args),
    drawArrays: () => { draws++; },
  }, { get: (target, key) => key in target ? target[key] : /^[A-Z_0-9]+$/.test(key) ? key : () => ({}) });
  const canvas = { hidden: true, getContext: () => unavailable ? null : gl,
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 1280, height: 800 }),
    addEventListener: (name, fn) => listeners.set(name, fn) };
  const label = {};
  const caption = { hidden: true };
  const progress = { children: [], replaceChildren(...children) { this.children = children; } };
  const document = { hidden: initiallyHidden,
    ...(theme === null ? {} : { documentElement: { getAttribute: name => name === "data-theme" ? themeValue : (marks.get(name) ?? null), setAttribute: (name, value) => { marks.set(name, String(value)); } } }),
    querySelector: selector => ({ "#campus-canvas": canvas, "#campus-name": label, "#campus-caption": caption, "#campus-progress": progress, "#campus-motion-toggle": toggle })[selector] ?? null,
    createElement: () => ({ setAttribute(name, value) { this[name] = value; } }),
    addEventListener: (name, fn) => listeners.set(name, fn),
  };
  class MutationObserver {
    constructor(callback) { this.callback = callback; }
    observe(target, options) { themeWatchers.push({ callback: this.callback, target, options }); }
  }
  const context = { document, MutationObserver, reducedMotion: () => reduced, localStorage,
    motionPreference: () => media,
    t: text => words[text] ?? text, onLangChange: listener => { langListeners.push(listener); }, performance: { now: () => now },
    window: { innerWidth: 1280, innerHeight: 800, devicePixelRatio: pixelRatio,
      localStorage, performance: { now: () => now },
      matchMedia: query => query === "(prefers-reduced-motion: reduce)"
        ? media
        : { matches: false, addEventListener() {} },
      requestAnimationFrame: fn => { pending.set(++next, fn); return next; },
      cancelAnimationFrame: id => pending.delete(id),
      addEventListener: (name, listener, options) => windowListeners.set(name, { listener, options }),
    },
    fetch: async path => {
      requests.push(path);
      if (path.endsWith(delayedPhoto ?? "never-delayed")) await delayed;
      const filename = path.split("/").at(-1);
      if (failures[filename] === "network") throw new Error("fictional connection failure");
      return { ok: !brokenPhoto && failures[filename] !== "404", blob: async () => ({ filename }) };
    },
    createImageBitmap: async ({ filename }) => {
      if (failures[filename] === "decode") throw new Error("fictional broken image");
      return { width: 1920, height: failures[filename] === "dimensions" ? 281 : 280, close() {} };
    },
  };
  const start = script.indexOf("async function initializeCampusBackdrop()");
  assert.ok(start >= 0);
  const source = script.slice(start, script.indexOf("void initializeCampusBackdrop();", start));
  await runInNewContext(`${source}\ninitializeCampusBackdrop()`, context);
  await setImmediate();
  return { canvas, caption, uniforms, requests, parameters, pending, document, label, toggle, storage, marks,
    window: context.window,
    clickToggle() { toggleListeners.get("click")?.(); },
    language(dictionary) { words = dictionary; for (const listener of langListeners) listener(); },
    themeWatchers,
    setTheme(value) { themeValue = value; for (const { callback } of themeWatchers) callback([]); },
    setReduced(value) {
      reduced = value;
      for (const listener of mediaListeners) listener({ matches: value });
    },
    get mediaSubscriptions() { return mediaListeners.length; },
    get steps() { return progress.children; }, draws: () => draws,
    async finishPhoto() { finishPhoto(); await setImmediate(); },
    tick(time) { now = time; const callbacks = [...pending.values()]; pending.clear(); for (const fn of callbacks) fn(time); },
    fire(name, event = {}) {
      const dispatched = { type: name, preventDefault() {}, ...event };
      windowListeners.get(name)?.listener(dispatched);
      listeners.get(name)?.(dispatched);
    },
    dispatchOnTarget(name, event, targetListener) {
      const registered = windowListeners.get(name);
      assert.ok(registered, "포인터를 window에서 받는다");
      assert.equal(registered.options.capture, true, "패널의 전파 중단 전에 받는다");
      assert.equal(registered.options.passive, true);
      let stopped = false;
      const dispatched = { type: name, ...event, stopPropagation() { stopped = true; } };
      if (registered.options.capture) registered.listener(dispatched);
      targetListener(dispatched);
      if (!stopped && !registered.options.capture) registered.listener(dispatched);
      return stopped;
    },
  };
}

test("사진은 24초 유지하고 6초 겹치며 절반을 넘으면 이름과 진행 칸을 바꾼다", async () => {
  const page = await backdrop();
  assert.equal(page.requests.length, 4);
  assert.equal(page.parameters.filter(args => args[2] === "CLAMP_TO_EDGE").length, 8);
  assert.equal(page.parameters.filter(args => args[2] === "LINEAR").length, 8);
  page.tick(0);
  assert.equal(page.canvas.width, 1920);
  assert.equal(page.canvas.height, 1200);
  page.tick(24000);
  assert.equal(page.uniforms.get("mixv"), 0);
  page.tick(27000);
  assert.ok(Math.abs(page.uniforms.get("mixv") - 0.5) < 1e-8);
  assert.equal(page.label.textContent, "양호동 캠퍼스");
  page.tick(27001);
  assert.equal(page.label.textContent, "디지털관과 금오산 자락");
  assert.equal(page.steps[1]["data-current"], "true");
  page.tick(30000);
  assert.equal(page.uniforms.get("mixv"), 0);
  assert.equal(page.label.textContent, "디지털관과 금오산 자락");
});

test("사진 이름 자막은 화면 언어를 따르고, 언어를 바꾸면 보이는 자막을 바로 바꾼다", async () => {
  const english = { "양호동 캠퍼스": "Yangho-dong campus", "디지털관과 금오산 자락": "Digital Bldg. and the foot of Mt. Geumo" };
  const page = await backdrop();
  page.tick(0);
  page.tick(24000);
  assert.equal(page.label.textContent, "양호동 캠퍼스");
  page.language(english);
  assert.equal(page.label.textContent, "Yangho-dong campus");
  page.tick(27001);
  assert.equal(page.label.textContent, "Digital Bldg. and the foot of Mt. Geumo");
  page.language({});
  assert.equal(page.label.textContent, "디지털관과 금오산 자락");
  // 네 사진 이름은 모두 영어·중국어 사전에 있다.
  for (const table of ["en", "zh"]) {
    const block = script.slice(script.indexOf(`  ${table}: {`), script.indexOf("  },", script.indexOf(`  ${table}: {`)));
    for (const name of ["양호동 캠퍼스", "디지털관과 금오산 자락", "정문의 밤", "대운동장의 저녁"]) {
      assert.match(block, new RegExp(`\n    "${name}": "[^"\uac00-\ud7a3]+",\n`), `${table} ${name}`);
    }
  }
});

test("여러 사진 주기의 교체 직전 panB와 교체 직후 panA는 1e-6 이내로 이어진다", async () => {
  const page = await backdrop();
  page.tick(0);
  const HOLD = 24, FADE = 6, period = HOLD + FADE, life = HOLD + 2 * FADE;
  const expectedPan = (number, local) => {
    const p = Math.max(0, Math.min(1, local / life));
    return number % 2 === 0 ? 0.28 + p * 0.44 : 0.72 - p * 0.44;
  };
  for (let k = 0; k < 12; k++) {
    assert.ok(Math.abs(expectedPan(k + 1, period - HOLD) - expectedPan(k + 1, FADE)) < 1e-6);
    page.tick(((k + 1) * period - 1e-7) * 1000);
    const before = page.uniforms.get("panB");
    assert.ok(Math.abs(before - expectedPan(k + 1, FADE)) < 1e-6);
    page.tick((k + 1) * period * 1000 + 1e-6);
    assert.ok(Math.abs(before - page.uniforms.get("panA")) < 1e-6, `cycle ${k}`);
  }
});

test("다음 사진이 늦으면 그 주기를 건너뛰고 다음 주기까지 현재 사진과 위치를 유지한다", async () => {
  const page = await backdrop({ delayedPhoto: "campus-hill.jpg" });
  page.tick(0);
  assert.equal(page.canvas.hidden, false, "첫 사진은 다음 사진을 기다리지 않고 보인다");
  page.tick(24000);
  const heldPan = page.uniforms.get("panA");
  await page.finishPhoto();
  page.tick(27001);
  assert.equal(page.uniforms.get("mixv"), 0, "준비가 끝나도 이미 건너뛴 주기는 전환하지 않는다");
  assert.equal(page.label.textContent, "양호동 캠퍼스");
  page.tick(29999.999);
  const beforeSkippedBoundary = page.uniforms.get("panA");
  page.tick(30000);
  assert.equal(page.label.textContent, "양호동 캠퍼스");
  assert.equal(page.uniforms.get("mixv"), 0);
  assert.ok(Math.abs(beforeSkippedBoundary - page.uniforms.get("panA")) < 1e-6);
  assert.ok(page.uniforms.get("panA") >= heldPan);
  page.tick(54000);
  page.tick(57001);
  assert.equal(page.label.textContent, "디지털관과 금오산 자락");
  page.tick(59999.999);
  const beforeSuccessfulBoundary = page.uniforms.get("panB");
  page.tick(60000.00001);
  assert.ok(Math.abs(beforeSuccessfulBoundary - page.uniforms.get("panA")) < 1e-6);
});

const photoFiles = ["campus-aerial.jpg", "campus-hill.jpg", "campus-gate.jpg", "campus-field.jpg"];

for (const legacyMedia of [false, true]) {
  test(`${legacyMedia ? "addListener만" : "addEventListener가"} 있을 때 동작 줄이기를 켜면 재생 중인 캠퍼스 배경을 멈추고 정적 배경을 표시한다`, async () => {
    const page = await backdrop({ legacyMedia });
    assert.equal(page.mediaSubscriptions, 1);
    page.tick(0);
    page.tick(1000);
    assert.equal(page.canvas.hidden, false);
    assert.equal(page.caption.hidden, false);
    assert.equal(page.pending.size, 1);
    const [lateFrame] = page.pending.values();

    page.setReduced(false);
    assert.equal(page.pending.size, 1, "matches:false는 재생을 끊지 않는다");
    assert.equal(page.canvas.hidden, false);
    page.setReduced(true);
    assert.equal(page.mediaSubscriptions, 1);
    assert.equal(page.pending.size, 0);
    assert.equal(page.canvas.hidden, true);
    assert.equal(page.caption.hidden, true);
    const draws = page.draws();
    page.tick(2000);
    lateFrame(2500);
    page.setReduced(true);
    assert.equal(page.draws(), draws, "늦은 프레임이나 같은 변경이 다시 와도 그리지 않는다");
    assert.equal(page.pending.size, 0);
    assert.equal(page.canvas.hidden, true);
    assert.equal(page.caption.hidden, true);
  });
}
const photoLabels = ["양호동 캠퍼스", "디지털관과 금오산 자락", "정문의 밤", "대운동장의 저녁"];

test("첫 사진을 포함해 어느 한 장이 404여도 성공한 세 장과 진행 칸으로 계속 그린다", async () => {
  for (let missing = 0; missing < photoFiles.length; missing++) {
    const page = await backdrop({ failures: { [photoFiles[missing]]: "404" } });
    const available = photoLabels.filter((_, index) => index !== missing);
    page.tick(0);
    assert.equal(page.canvas.hidden, false);
    assert.equal(page.caption.hidden, false);
    assert.equal(page.steps.length, 3);
    assert.equal(page.label.textContent, available[0]);
    page.tick(27001);
    assert.equal(page.label.textContent, available[1]);
    assert.equal(page.steps.filter(step => step["data-current"] === "true").length, 1);
    page.fire("pointerdown", { clientX: 256, clientY: 160 });
    page.tick(27100);
    assert.ok(page.uniforms.get("drops[0]").some((value, index) => index % 3 === 2 && value > 1.5));
    assert.equal(page.pending.size, 1);
  }
});

test("어느 한 장만 성공해도 이름과 진행 칸 하나를 보이고 30초 뒤에도 흐름과 물결을 유지한다", async () => {
  for (let only = 0; only < photoFiles.length; only++) {
    const failures = Object.fromEntries(photoFiles.filter((_, index) => index !== only).map(filename => [filename, "404"]));
    const page = await backdrop({ failures });
    page.tick(0);
    assert.equal(page.label.textContent, photoLabels[only]);
    assert.equal(page.steps.length, 1);
    assert.equal(page.uniforms.get("imgAspect"), 1920 / 280);
    page.tick(30000);
    const first = page.uniforms.get("panA");
    page.fire("pointerdown", { clientX: 256, clientY: 160 });
    page.tick(31000);
    assert.notEqual(page.uniforms.get("panA"), first);
    assert.equal(page.uniforms.get("mixv"), 0);
    assert.equal(page.canvas.hidden, false);
    assert.equal(page.caption.hidden, false);
    assert.equal(page.steps[0]["data-current"], "true");
    assert.ok(page.uniforms.get("drops[0]").some((value, index) => index % 3 === 2 && value === 30));
    assert.equal(page.pending.size, 1);
  }
});

test("연결·판독·비율 오류는 그 사진만 제외하고 남은 두 장의 전환 위치를 이어 그린다", async () => {
  for (const failure of ["network", "decode", "dimensions"]) {
    const page = await backdrop({ failures: { "campus-aerial.jpg": failure, "campus-gate.jpg": "404" } });
    page.tick(0);
    assert.equal(page.steps.length, 2);
    assert.equal(page.label.textContent, "디지털관과 금오산 자락");
    page.tick(29999.999);
    const before = page.uniforms.get("panB");
    page.tick(30000.00001);
    assert.equal(page.label.textContent, "대운동장의 저녁");
    assert.ok(Math.abs(before - page.uniforms.get("panA")) < 1e-6);
    page.tick(60000.00001);
    assert.equal(page.label.textContent, "디지털관과 금오산 자락");
    assert.equal(page.canvas.hidden, false);
    assert.equal(page.pending.size, 1);
  }
});

test("사진이 중간 위치일 때 한 장만 남아도 위치를 이어 받고 계속 흐른다", async () => {
  const page = await backdrop({
    delayedPhoto: "campus-hill.jpg",
    failures: { "campus-hill.jpg": "404", "campus-gate.jpg": "404", "campus-field.jpg": "404" },
  });
  page.tick(0);
  const initialPhase = Math.acos((0.5 - page.uniforms.get("panA")) / 0.22);
  const midpoint = (Math.PI / 2 - initialPhase) * 36 / Math.PI * 1000;
  page.tick(midpoint);
  const before = page.uniforms.get("panA");
  assert.ok(Math.abs(before - 0.5) < 1e-6);
  await page.finishPhoto();
  page.tick(midpoint);
  assert.ok(Math.abs(page.uniforms.get("panA") - before) < 1e-6);
  page.tick(midpoint + 1000);
  assert.notEqual(page.uniforms.get("panA"), before);
  assert.equal(page.steps.length, 1);
  assert.equal(page.canvas.hidden, false);
});

test("첫 사진만 늦어도 받은 사진을 먼저 그리고 늦은 준비 완료는 현재 사진을 되돌리지 않는다", async () => {
  const page = await backdrop({ delayedPhoto: "campus-aerial.jpg" });
  page.tick(0);
  assert.equal(page.label.textContent, "디지털관과 금오산 자락");
  assert.equal(page.steps.length, 3);
  page.tick(5000);
  const before = page.uniforms.get("panA");
  await page.finishPhoto();
  assert.equal(page.steps.length, 4);
  page.tick(5000);
  assert.equal(page.label.textContent, "디지털관과 금오산 자락");
  assert.equal(page.uniforms.get("panA"), before);
  page.tick(27001);
  assert.equal(page.label.textContent, "정문의 밤");
});

test("모든 사진이 실패한 경우에만 사진 이름·진행 칸과 캔버스를 숨긴다", async () => {
  const failures = Object.fromEntries(photoFiles.map((filename, index) => [filename, ["404", "network", "decode", "dimensions"][index]]));
  const page = await backdrop({ failures });
  assert.equal(page.canvas.hidden, true);
  assert.equal(page.caption.hidden, true);
  assert.equal(page.steps.length, 0);
  assert.equal(page.pending.size, 0);
  assert.equal(page.requests.length, 4);
});

test("다음 사진이 계속 준비 중이면 첫 주기만 기다리고 받은 사진끼리 전환한다", async () => {
  const page = await backdrop({ delayedPhoto: "campus-hill.jpg", failures: { "campus-field.jpg": "404" } });
  page.tick(0);
  assert.equal(page.steps.length, 2);
  page.tick(24000);
  page.tick(27001);
  assert.equal(page.uniforms.get("mixv"), 0);
  assert.equal(page.label.textContent, "양호동 캠퍼스");
  page.tick(30000);
  page.tick(54000);
  page.tick(57001);
  assert.equal(page.label.textContent, "정문의 밤");
  assert.ok(page.uniforms.get("mixv") > 0.5);
  assert.equal(page.steps.length, 2);
  assert.equal(page.canvas.hidden, false);
});

test("한 장과 준비 중인 사진만 있어도 계속 흐르고 늦은 합류와 전환 경계에서 위치가 이어진다", async () => {
  const page = await backdrop({
    delayedPhoto: "campus-hill.jpg",
    failures: { "campus-gate.jpg": "404", "campus-field.jpg": "404" },
  });
  page.tick(0);
  page.tick(30000);
  const beforeLatePhoto = page.uniforms.get("panA");
  page.tick(31000);
  assert.notEqual(page.uniforms.get("panA"), beforeLatePhoto);
  const beforeReady = page.uniforms.get("panA");
  await page.finishPhoto();
  page.tick(31000);
  assert.equal(page.uniforms.get("panA"), beforeReady, "새 사진을 받는 순간 현재 흐름을 초기화하지 않는다");
  assert.equal(page.steps.length, 2);
  page.tick(54000);
  page.tick(57001);
  assert.equal(page.label.textContent, "디지털관과 금오산 자락");
  page.tick(59999.999);
  const beforeBoundary = page.uniforms.get("panB");
  page.tick(60000.00001);
  assert.ok(Math.abs(beforeBoundary - page.uniforms.get("panA")) < 1e-6);
  assert.equal(page.canvas.hidden, false);
});

test("초기 물방울 세 개와 포인터 간격·거리를 그리기 시각으로 처리한다", async () => {
  const page = await backdrop();
  page.tick(0);
  assert.ok(page.uniforms.get("drops[0]").filter((_, i) => i % 3 === 2).every(value => value < 0));
  page.tick(300); page.tick(900); page.tick(1500);
  let drops = page.uniforms.get("drops[0]");
  assert.equal(drops.filter((value, i) => i % 3 === 2 && value >= 0).length, 3);
  page.fire("pointermove", { clientX: 100, clientY: 100 });
  page.fire("pointermove", { clientX: 300, clientY: 300 });
  page.tick(1600);
  assert.equal(page.uniforms.get("drops[0]").filter((value, i) => i % 3 === 2 && value >= 0).length, 4);
  page.fire("pointermove", { clientX: 101, clientY: 101 });
  page.tick(1700);
  assert.equal(page.uniforms.get("drops[0]").filter((value, i) => i % 3 === 2 && value >= 0).length, 4);
  page.fire("pointermove", { clientX: 300, clientY: 300 });
  page.fire("pointerdown", { clientX: 301, clientY: 301 });
  page.tick(1800);
  assert.equal(page.uniforms.get("drops[0]").filter((value, i) => i % 3 === 2 && value >= 0).length, 6);
});

test("위쪽 20% 입력란의 포인터도 window에서 먼저 받아 물방울 y를 0.8로 보낸다", async () => {
  const page = await backdrop();
  page.tick(0);
  const stopped = page.dispatchOnTarget("pointerdown", { clientX: 256, clientY: 160 }, event => event.stopPropagation());
  page.tick(1);
  const drops = page.uniforms.get("drops[0]");
  assert.equal(stopped, true, "입력란이 이벤트 전파를 멈췄다");
  assert.ok(Math.abs(drops[0] - 0.2) < 1e-6);
  assert.ok(Math.abs(drops[1] - 0.8) < 1e-6);
  assert.equal(drops[2], 0);
});

test("움직임은 70ms와 26px를 모두 채워야 하고 누르기는 간격과 무관하다", async () => {
  const page = await backdrop();
  const count = () => page.uniforms.get("drops[0]").filter((value, index) => index % 3 === 2 && value >= 0).length;
  page.tick(0);
  page.fire("pointermove", { clientX: 100, clientY: 100 });
  page.tick(69);
  assert.equal(count(), 1);
  page.fire("pointermove", { clientX: 126, clientY: 100 });
  page.tick(70);
  assert.equal(count(), 1, "26px를 채워도 69ms에서는 넣지 않는다");
  page.fire("pointermove", { clientX: 125, clientY: 100 });
  page.tick(70);
  assert.equal(count(), 1, "70ms를 채워도 25px에서는 넣지 않는다");
  page.fire("pointermove", { clientX: 126, clientY: 100 });
  page.tick(71);
  assert.equal(count(), 2);
  page.dispatchOnTarget("pointerdown", { clientX: 127, clientY: 100 }, event => event.stopPropagation());
  page.tick(72);
  assert.equal(count(), 3);
});

test("가려진 시간은 제외하고 재개하며 그래픽·사진 실패와 움직임 줄이기는 정지 배경을 남긴다", async () => {
  const page = await backdrop();
  page.tick(0); page.tick(1000);
  page.document.hidden = true; page.fire("visibilitychange");
  assert.equal(page.pending.size, 0);
  page.document.hidden = false; page.fire("visibilitychange");
  page.tick(100000); page.tick(101000);
  assert.equal(page.uniforms.get("t"), 2);
  page.fire("webglcontextlost");
  assert.equal(page.canvas.hidden, true);
  assert.equal(page.pending.size, 0);
  page.document.hidden = true; page.fire("visibilitychange");
  page.document.hidden = false; page.fire("visibilitychange");
  assert.equal(page.pending.size, 0, "그래픽 실패 뒤 탭을 다시 열어도 정지 배경을 유지한다");
  for (const options of [{ unavailable: true }, { reduced: true }, { brokenPhoto: true }, { brokenShader: true }]) {
    const failed = await backdrop(options);
    assert.equal(failed.canvas.hidden, true);
    assert.equal(failed.pending.size, 0);
  }
});

test("일시정지는 장면과 물결을 유지하고 재개할 때 멈춘 시간을 뺀다", async () => {
  const page = await backdrop();
  page.tick(0); page.tick(1000);
  page.clickToggle();
  assert.equal(page.toggle["aria-pressed"], "true");
  assert.equal(page.storage.get("kumoh-campus-motion:v1"), "paused");
  assert.equal(page.pending.size, 0);
  const scene = new Map(page.uniforms);
  const label = page.label.textContent;
  const draws = page.draws();
  page.fire("pointerdown", { clientX: 250, clientY: 250 });
  page.tick(100000);
  assert.equal(page.draws(), draws);
  assert.deepEqual(page.uniforms, scene);
  assert.equal(page.label.textContent, label);
  page.document.hidden = true; page.fire("visibilitychange");
  page.document.hidden = false; page.fire("visibilitychange");
  assert.equal(page.pending.size, 0);
  page.clickToggle();
  assert.equal(page.toggle["aria-pressed"], "false");
  page.tick(100000); page.tick(101000);
  assert.equal(page.uniforms.get("t"), 2);
});

test("저장된 정지는 첫 장면을 그리고 늦은 사진과 창 크기 변경 뒤에도 유지한다", async () => {
  const page = await backdrop({ storedMotion: "paused", delayedPhoto: "campus-hill.jpg" });
  page.tick(0);
  assert.equal(page.canvas.hidden, false);
  assert.equal(page.toggle["aria-pressed"], "true");
  assert.equal(page.pending.size, 0);
  const time = page.uniforms.get("t");
  const name = page.label.textContent;
  page.tick(50000);
  await page.finishPhoto();
  assert.equal(page.pending.size, 0);
  assert.equal(page.steps.filter(step => step["data-current"] === "true").length, 1);
  page.window.innerWidth = 390;
  page.window.innerHeight = 844;
  page.fire("resize");
  page.tick(50000);
  assert.equal(page.canvas.width, 585);
  assert.equal(page.canvas.height, 1266);
  assert.equal(page.uniforms.get("t"), time);
  assert.equal(page.label.textContent, name);
  assert.equal(page.pending.size, 0);
});

test("숨은 탭에서 로드한 정지 배경은 복귀 시 첫 장면과 재생 버튼을 보여 준다", async () => {
  const page = await backdrop({ storedMotion: "paused", initiallyHidden: true });
  assert.equal(page.draws(), 0);
  assert.equal(page.caption.hidden, true);
  assert.equal(page.pending.size, 0);

  page.document.hidden = false;
  page.fire("visibilitychange");
  page.tick(50000);
  assert.equal(page.draws(), 1);
  assert.equal(page.canvas.hidden, false);
  assert.equal(page.caption.hidden, false);
  assert.equal(page.toggle["aria-pressed"], "true");
  assert.equal(page.uniforms.get("t"), 0);
  assert.equal(page.pending.size, 0);

  page.clickToggle();
  assert.equal(page.toggle["aria-pressed"], "false");
  assert.equal(page.pending.size, 1);
});

test("저장 실패와 알 수 없는 저장 값에서도 현재 화면의 정지 조작을 받는다", async () => {
  for (const options of [{ storageFailure: true }, { storedMotion: "unexpected" }]) {
    const page = await backdrop(options);
    page.tick(0);
    assert.equal(page.pending.size, 1);
    page.clickToggle();
    assert.equal(page.toggle["aria-pressed"], "true");
    assert.equal(page.pending.size, 0);
    page.clickToggle();
    assert.equal(page.pending.size, 1);
  }
});

test("정지 중 동작 줄이기나 WebGL 실패가 생기면 캡션과 버튼을 숨긴다", async () => {
  for (const failure of ["reduced", "webgl"]) {
    const page = await backdrop({ storedMotion: "paused" });
    page.tick(0);
    if (failure === "reduced") page.setReduced(true);
    else page.fire("webglcontextlost");
    assert.equal(page.caption.hidden, true);
    assert.equal(page.pending.size, 0);
    page.document.hidden = false; page.fire("visibilitychange");
    await page.finishPhoto();
    assert.equal(page.pending.size, 0);
  }
});

test("확대 방향은 사진마다 번갈고 전환 경계에서 이어진다", async () => {
  const page = await backdrop();
  page.tick(0);
  let before = page.uniforms.get("zoomA");
  page.tick(20000);
  assert.ok(page.uniforms.get("zoomA") > before);
  for (let cycle = 1; cycle <= 8; cycle++) {
    page.tick(cycle * 30000 - 0.00001);
    before = page.uniforms.get("zoomB");
    assert.ok(before >= 1 && before <= 1.05);
    page.tick(cycle * 30000 + 0.00001);
    assert.ok(Math.abs(page.uniforms.get("zoomA") - before) < 1e-6);
    const start = page.uniforms.get("zoomA");
    page.tick(cycle * 30000 + 10000);
    const direction = page.uniforms.get("zoomA") - start;
    assert.ok(cycle % 2 === 0 ? direction > 0 : direction < 0);
  }
});

test("사진 한 장의 확대는 범위를 지키며 왕복한다", async () => {
  const failures = Object.fromEntries(photoFiles.slice(1).map(name => [name, "404"]));
  const page = await backdrop({ failures });
  const values = [];
  for (let time = 0; time <= 150000; time += 1000) {
    page.tick(time);
    values.push(page.uniforms.get("zoomA"));
  }
  assert.ok(values.every(value => value >= 1 && value <= 1.05));
  assert.ok(values.some((value, index) => index && value > values[index - 1]));
  assert.ok(values.some((value, index) => index && value < values[index - 1]));
  assert.ok(values.every((value, index) => !index || Math.abs(value - values[index - 1]) < 0.005));
});

// 테마별 사진 묶음(저장소 소유자 결정, 2026-12-07). 라이트는 낮 사진, 다크는 밤 사진이다.
const dayLabels = ["양호동 캠퍼스", "디지털관과 금오산 자락"], nightLabels = ["정문의 밤", "대운동장의 저녁"];
const stepNames = page => page.steps.map(step => step["data-campus-step"]);

test("라이트 테마는 낮 사진 두 장만, 다크 테마는 밤 사진 두 장만 오가며 돈다", async () => {
  for (const [theme, labels, steps] of [["light", dayLabels, ["0", "1"]], ["dark", nightLabels, ["2", "3"]]]) {
    const page = await backdrop({ theme });
    // 네 장을 모두 받아 둔다. 테마를 바꿨을 때 기다리지 않고 바로 바꾸기 위해서다.
    assert.equal(page.requests.length, 4);
    assert.equal(page.themeWatchers.length, 1);
    // 다른 실행 맥락에서 만든 객체라 글자로 바꿔 견준다.
    assert.equal(JSON.stringify(page.themeWatchers[0].options), JSON.stringify({ attributes: true, attributeFilter: ["data-theme"] }));
    page.tick(0);
    assert.equal(page.canvas.hidden, false);
    assert.deepEqual(stepNames(page), steps);
    assert.equal(page.label.textContent, labels[0]);
    page.tick(27001);
    assert.equal(page.label.textContent, labels[1]);
    page.tick(57001);
    assert.equal(page.label.textContent, labels[0]);
    page.tick(87001);
    assert.equal(page.label.textContent, labels[1]);
    assert.equal(page.steps.filter(step => step["data-current"] === "true").length, 1);
  }
});

test("테마가 바뀌면 겹쳐 넘기지 않고 새 묶음의 첫 사진부터 처음 시각으로 다시 돈다", async () => {
  const page = await backdrop({ theme: "light" });
  page.tick(0);
  page.tick(27001);
  assert.equal(page.label.textContent, dayLabels[1]);
  page.fire("pointerdown", { clientX: 256, clientY: 160 });
  page.setTheme("dark");
  assert.equal(page.pending.size, 1);
  assert.deepEqual(stepNames(page), ["2", "3"]);
  page.tick(27100);
  assert.equal(page.canvas.hidden, false);
  assert.equal(page.caption.hidden, false);
  assert.equal(page.label.textContent, nightLabels[0]);
  assert.equal(page.uniforms.get("mixv"), 0);
  assert.equal(page.uniforms.get("t"), 0);
  // 앞 테마에서 남긴 물결은 지운다.
  assert.ok(page.uniforms.get("drops[0]").every((value, index) => index % 3 !== 2 || value === -1000));
  assert.deepEqual(page.steps.map(step => step["data-current"]), ["true", "false"]);
  page.tick(27100 + 27001);
  assert.equal(page.label.textContent, nightLabels[1]);
  // 같은 테마를 다시 알려도 처음으로 돌아가지 않는다.
  page.setTheme("dark");
  assert.equal(page.pending.size, 1);
  page.tick(27100 + 27017);
  assert.equal(page.label.textContent, nightLabels[1]);
  assert.ok(page.uniforms.get("t") > 27);
  page.setTheme("light");
  page.tick(27100 + 27033);
  assert.equal(page.label.textContent, dayLabels[0]);
  assert.deepEqual(stepNames(page), ["0", "1"]);
});

test("정지 상태에서 테마가 바뀌면 새 묶음의 첫 장면을 그리고 정지를 유지한다", async () => {
  const page = await backdrop({ theme: "light", storedMotion: "paused" });
  page.tick(0);
  assert.equal(page.label.textContent, dayLabels[0]);
  const draws = page.draws();
  page.setTheme("dark");
  assert.equal(page.draws(), draws + 1);
  assert.equal(page.canvas.hidden, false);
  assert.equal(page.caption.hidden, false);
  assert.equal(page.label.textContent, nightLabels[0]);
  assert.equal(page.toggle["aria-pressed"], "true");
  assert.equal(page.pending.size, 0);
});

test("가려진 탭에서 테마가 바뀌면 돌아왔을 때 새 묶음을 그린다", async () => {
  const page = await backdrop({ theme: "light" });
  page.tick(0);
  page.document.hidden = true;
  page.fire("visibilitychange");
  page.setTheme("dark");
  assert.equal(page.pending.size, 0);
  assert.equal(page.canvas.hidden, true);
  page.document.hidden = false;
  page.fire("visibilitychange");
  assert.equal(page.pending.size, 1);
  page.tick(5000);
  assert.equal(page.canvas.hidden, false);
  assert.equal(page.label.textContent, nightLabels[0]);
});

test("테마에 맞는 사진이 한 장이라도 있으면 그 사진만 쓰고, 모두 받지 못했을 때만 나머지 사진으로 대신한다", async () => {
  const one = await backdrop({ theme: "dark", failures: { "campus-gate.jpg": "404" } });
  one.tick(0);
  assert.deepEqual(stepNames(one), ["3"]);
  assert.equal(one.label.textContent, nightLabels[1]);
  one.tick(27001);
  one.tick(57001);
  assert.equal(one.label.textContent, nightLabels[1]);
  assert.equal(one.pending.size, 1);

  const none = await backdrop({ theme: "dark", failures: { "campus-gate.jpg": "404", "campus-field.jpg": "decode" } });
  none.tick(0);
  assert.equal(none.canvas.hidden, false);
  assert.deepEqual(stepNames(none), ["0", "1"]);
  assert.equal(none.label.textContent, dayLabels[0]);
  none.tick(27001);
  assert.equal(none.label.textContent, dayLabels[1]);
});

test("테마에 맞는 사진을 받는 중이면 다른 사진을 먼저 보이지 않고 기다린다", async () => {
  const page = await backdrop({ theme: "dark", delayedPhoto: "campus-field.jpg", failures: { "campus-gate.jpg": "404" } });
  page.tick(0);
  assert.equal(page.canvas.hidden, true);
  assert.equal(page.caption.hidden, true);
  assert.equal(page.pending.size, 0);
  assert.deepEqual(stepNames(page), []);
  await page.finishPhoto();
  page.tick(16);
  assert.equal(page.canvas.hidden, false);
  assert.deepEqual(stepNames(page), ["3"]);
  assert.equal(page.label.textContent, nightLabels[1]);
});

test("테마를 정하기 전의 문서에서는 네 장을 모두 돌고 테마 변화를 지켜보지 않는다", async () => {
  const page = await backdrop();
  assert.equal(page.themeWatchers.length, 0);
  page.tick(0);
  assert.deepEqual(stepNames(page), ["0", "1", "2", "3"]);
});

// 느린 기기 보호(저장소 소유자 요청, 2026-12-20: 컴퓨터 사양에 따라 나쁜 영향이 없게 한다).
// 장 사이 간격은 가짜 시계로 준다. 실제 기기 이름은 쓰지 않고, 그리기 장치 이름은 지어낸 것이다.
const run = (page, from, gap, frames) => { let time = from; for (let i = 0; i < frames; i++) { time += gap; page.tick(time); } return time; };

test("장 사이가 계속 느리면 화소를 한 단계씩 줄이고, 더 줄일 수 없으면 저장하지 않고 스스로 정지한다", async () => {
  const page = await backdrop();
  page.tick(0);
  assert.equal(page.canvas.width, 1920, "처음에는 화소 비율 1.5");
  let time = run(page, 0, 50, 45);
  page.tick(time += 50);
  assert.equal(page.canvas.width, 1280, "느린 45장 뒤에는 화소 비율 1");
  assert.equal(page.toggle["aria-pressed"], "false");
  time = run(page, time, 50, 45);
  page.tick(time += 50);
  assert.equal(page.canvas.width, 768, "그래도 느리면 화소 비율 0.6");
  assert.equal(page.toggle["aria-pressed"], "false");
  const before = page.draws();
  time = run(page, time, 50, 60);
  assert.equal(page.toggle["aria-pressed"], "true", "더 줄일 단계가 없으면 정지한다");
  assert.equal(page.pending.size, 0, "정지한 뒤에는 그리기를 예약하지 않는다");
  assert.ok(page.draws() - before < 60);
  assert.equal(page.storage.get("kumoh-campus-motion:v1"), null, "스스로 정지한 것은 저장하지 않는다");
  assert.equal(page.canvas.hidden, false, "정지한 장면은 그대로 보인다");
  assert.equal(page.caption.hidden, false);
  // 사용자가 다시 재생하면 그 뒤로는 느려도 스스로 정지하지 않는다.
  page.clickToggle();
  assert.equal(page.toggle["aria-pressed"], "false");
  assert.equal(page.storage.get("kumoh-campus-motion:v1"), "playing");
  run(page, time + 1000, 50, 300);
  assert.equal(page.toggle["aria-pressed"], "false");
  assert.equal(page.pending.size, 1);
});

test("화소 비율이 1인 화면에서는 줄일 단계가 하나뿐이고, 빠른 기기와 가려졌다 돌아온 긴 간격은 건드리지 않는다", async () => {
  const slow = await backdrop({ pixelRatio: 1 });
  slow.tick(0);
  assert.equal(slow.canvas.width, 1280);
  let time = run(slow, 0, 60, 46);
  assert.equal(slow.canvas.width, 768, "1에서 바로 0.6으로 내린다");
  run(slow, time, 60, 60);
  assert.equal(slow.toggle["aria-pressed"], "true");

  const fast = await backdrop();
  fast.tick(0);
  run(fast, 0, 16, 600);
  assert.equal(fast.canvas.width, 1920);
  assert.equal(fast.toggle["aria-pressed"], "false");
  assert.equal(fast.pending.size, 1);
  // 처음 몇 초만 잰다. 그 뒤에 느려져도(다른 프로그램이 잠깐 바쁜 때) 화질을 내리지 않는다.
  run(fast, 600 * 16, 60, 200);
  assert.equal(fast.canvas.width, 1920);
  assert.equal(fast.toggle["aria-pressed"], "false");

  // 탭이 가려졌다 돌아온 것 같은 긴 간격은 느린 것으로 세지 않는다.
  const away = await backdrop();
  away.tick(0);
  run(away, 0, 300, 200);
  assert.equal(away.canvas.width, 1920);
  assert.equal(away.toggle["aria-pressed"], "false");
});

test("저장된 재생이 있으면 느려도 화소만 줄이고 정지하지 않는다", async () => {
  const page = await backdrop({ storedMotion: "playing" });
  page.tick(0);
  run(page, 0, 50, 400);
  assert.equal(page.canvas.width, 768);
  assert.equal(page.toggle["aria-pressed"], "false");
  assert.equal(page.pending.size, 1);
});

test("그래픽 가속 없이 CPU로 그리는 브라우저에서는 첫 장면만 그린 채 정지해서 시작하고, 재생은 사용자가 고른다", async () => {
  for (const renderer of ["Fictional SwiftShader Device", "ANGLE (Fictional, Microsoft Basic Render Driver)", "fictional llvmpipe (LLVM 99)"]) {
    const page = await backdrop({ renderer });
    assert.equal(page.toggle["aria-pressed"], "true", renderer);
    assert.equal(page.canvas.hidden, false, "첫 장면은 보인다");
    assert.equal(page.caption.hidden, false);
    assert.equal(page.draws(), 1);
    assert.equal(page.pending.size, 0, "그리기를 예약하지 않는다");
    assert.equal(page.storage.get("kumoh-campus-motion:v1"), null, "저장하지 않는다");
    page.clickToggle();
    assert.equal(page.toggle["aria-pressed"], "false");
    assert.equal(page.pending.size, 1);
    run(page, 0, 50, 300);
    assert.equal(page.toggle["aria-pressed"], "false", "사용자가 재생을 골랐으면 느려도 스스로 정지하지 않는다");
  }
  // 그래픽 장치로 그리는 브라우저와, 이름을 알려 주지 않는 브라우저에서는 전과 같이 움직인다.
  for (const renderer of ["ANGLE (Fictional GPU Direct3D11)", null]) {
    const page = await backdrop({ renderer });
    assert.equal(page.toggle["aria-pressed"], "false");
    assert.equal(page.pending.size, 1);
  }
  // 전에 재생을 골라 저장해 둔 사용자는 CPU로 그리는 브라우저에서도 움직이는 채로 시작한다.
  const chosen = await backdrop({ renderer: "Fictional SwiftShader Device", storedMotion: "playing" });
  assert.equal(chosen.toggle["aria-pressed"], "false");
  assert.equal(chosen.pending.size, 1);
  // CPU로 그린다는 표시는 재생 여부와 상관없이 <html>에 남는다. 그래픽 장치로 그리면 남기지 않는다. <html>을 읽을 수 없어도 멈추지 않는다(위의 경우들).
  const marked = await backdrop({ renderer: "Fictional SwiftShader Device", storedMotion: "playing", theme: "light" });
  assert.equal(marked.marks.get("data-render"), "software");
  const paused = await backdrop({ renderer: "fictional llvmpipe (LLVM 99)", theme: "dark" });
  assert.equal(paused.marks.get("data-render"), "software");
  assert.equal(paused.toggle["aria-pressed"], "true");
  const plain = await backdrop({ renderer: "ANGLE (Fictional GPU Direct3D11)", theme: "light" });
  assert.equal(plain.marks.has("data-render"), false);
  assert.equal((await backdrop({ theme: "light" })).marks.has("data-render"), false);
});
