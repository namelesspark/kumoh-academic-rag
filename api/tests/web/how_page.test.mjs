// `/how` 화면의 스크립트를 브라우저 없이 본다. 문법이 맞는지, 모형을 그릴 수 없는 기기에서 글 목록으로 넘어가는지,
// 손으로 돌릴 때 보는 각도가 뜻대로인지. 모형이 실제로 그려진 모습은 브라우저에서 따로 본다. 응답 헤더와 보안 정책은 api/tests/test_how_page.py가 본다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { Script, runInNewContext } from "node:vm";

const read = path => readFileSync(new URL(`../../app/chat_web/${path}`, import.meta.url), "utf8");
const script = read("assets/how.js");
const html = read("how.html");

// 문서에 실제로 있는 id만 찾아 준다. 문서에 없는 id를 스크립트가 찾으면 null이 돌아가, 브라우저에서와 같이 거기서 멈춘다.
function fakePage() {
  const ids = new Set([...html.matchAll(/\sid="([^"]+)"/g)].map(found => found[1]));
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) {
      const classes = new Set();
      elements.set(id, {
        id,
        classes,
        classList: { add: name => classes.add(name), remove: name => classes.delete(name), contains: name => classes.has(name) },
        getContext: () => null,  // 이 기기는 입체 모형을 그릴 수 없다.
      });
    }
    return elements.get(id);
  };
  const window = {};
  const document = {
    getElementById: id => (ids.has(id) ? element(id) : null),
    querySelectorAll: () => [],
  };
  return { window, document, element, ids };
}

test("스크립트는 문법이 맞다", () => {
  assert.doesNotThrow(() => new Script(script, { filename: "how.js" }));
});

test("모형을 그릴 수 없는 기기에서는 오류 없이 글 목록으로 넘어간다", async () => {
  const page = fakePage();
  assert.ok(page.ids.has("stage") && page.ids.has("gl") && page.ids.has("plain"));
  runInNewContext(script, { window: page.window, document: page.document }, { filename: "how.js" });
  // 글 목록(.plain)은 맨 바깥 요소에 nogl이 붙어야 보인다(how.css).
  assert.equal(page.element("stage").classes.has("nogl"), true);
  const handle = page.window.__rag;
  assert.equal(handle.webgl, false);
  assert.equal(handle.ready, true);
  assert.equal(await handle.go(3), 3);
});

test("글 목록은 평소에는 화면을 읽어 주는 도구에만 들리고, nogl일 때 모형 자리에 보인다", () => {
  const styles = read("assets/how.css").replace(/\/\*[\s\S]*?\*\//g, "");
  // 평소: 크기 1px로 잘라 눈에는 안 보이지만 문서에는 남는다(display:none이 아니다).
  const usual = styles.match(/(?:^|\})\s*\.plain\{([^}]*)\}/m);
  assert.ok(usual, "글 목록의 평소 모양");
  assert.match(usual[1], /clip-path:inset\(50%\)/);
  assert.doesNotMatch(usual[1], /display:none/);
  // nogl: 자르기를 풀고, 모형과 조작 줄을 숨긴다.
  assert.match(styles, /\.nogl \.plain\{[^}]*clip-path:none/);
  assert.match(styles, /\.nogl \.plain\{[^}]*width:auto/);
  assert.match(styles, /\.nogl \.plain\{[^}]*height:auto/);
  assert.match(styles, /\.nogl #gl,[^{]*\{display:none\}/);
});

// 그릴 수 있는 기기를 흉내 낸다. 그리기 명령은 아무 일도 하지 않고, 보는 자리(uEye)와 보는 곳(uFoc)만 적어 둔다.
// 시간은 16ms씩 손으로 넘긴다. 눈에 보이는 모습이 아니라, 손으로 돌릴 때 보는 각도가 뜻대로인지만 본다.
function drawingPage() {
  const ids = new Set([...html.matchAll(/\sid="([^"]+)"/g)].map(found => found[1]));
  const sent = {};
  const gl = new Proxy({}, {
    get: (_, name) => {
      if (name === "getUniformLocation") return (_program, uniform) => uniform;
      if (name === "uniform3f" || name === "uniform4f") return (uniform, ...values) => { sent[uniform] = values; };
      if (name === "createShader" || name === "createProgram" || name === "createBuffer") return () => ({});
      return () => true;
    },
  });
  const makeElement = (extra = {}) => {
    const classes = new Set();
    const handlers = new Map();
    return {
      handlers,
      classList: {
        add: name => classes.add(name), remove: name => classes.delete(name), contains: name => classes.has(name),
        toggle: (name, on) => ((on === undefined ? !classes.has(name) : on) ? classes.add(name) : classes.delete(name)),
      },
      style: { setProperty() {} }, dataset: {},
      offsetWidth: 90, offsetHeight: 22, clientWidth: 1366, clientHeight: 768,
      textContent: "", className: "", hidden: false, disabled: false, firstChild: null,
      addEventListener(type, handler) { handlers.set(type, [...(handlers.get(type) || []), handler]); },
      setAttribute() {}, removeAttribute() {}, removeChild() {}, setPointerCapture() {},
      appendChild(child) { this.firstChild = this.firstChild || child; return child; },
      cloneNode: () => makeElement(), querySelector: () => makeElement(), querySelectorAll: () => [],
      getBoundingClientRect: () => ({ left: 0, top: 0, width: 10, height: 10 }),
      ...extra,
    };
  };
  const elements = new Map([["gl", makeElement({ getContext: () => gl })]]);
  const cells = [1, 2, 3, 4, 5, 6, 7].map(number => makeElement({ dataset: { n: String(number) } }));
  let now = 1000, frames = [], timers = [];
  const window = {
    devicePixelRatio: 1, location: { reload() {} }, addEventListener() {},
    matchMedia: () => ({ matches: false, addEventListener() {} }),
  };
  const document = {
    hidden: false, addEventListener() {}, createElement: () => makeElement(),
    getElementById: id => {
      if (!ids.has(id)) return null;
      if (!elements.has(id)) elements.set(id, makeElement());
      return elements.get(id);
    },
    querySelectorAll: selector => (selector === ".cell" ? cells : []),
  };
  runInNewContext(script, {
    window, document,
    requestAnimationFrame: callback => frames.push(callback),
    cancelAnimationFrame: () => { frames = []; },
    setTimeout: (callback, wait) => timers.push({ at: now + (wait || 0), callback }),
    clearTimeout: id => { timers[id - 1] = null; },
    getComputedStyle: () => ({ paddingLeft: "6px", paddingRight: "6px", fontSize: "14px" }),
  }, { filename: "how.js" });
  const page = {
    handle: window.__rag,
    frame() {
      now += 16;
      timers.forEach((timer, index) => { if (timer && timer.at <= now) { timers[index] = null; timer.callback(); } });
      const due = frames; frames = [];
      due.forEach(callback => callback(now));
    },
    run(time) { for (let passed = 0; passed < time; passed += 16) page.frame(); },
    // 걸음이 끝났다고 알려 올 때까지 시간을 넘긴다.
    async finish(step) {
      let done = false;
      step.then(() => { done = true; });
      for (let count = 0; count < 2000 && !done; count += 1) { page.frame(); await new Promise(resolve => setImmediate(resolve)); }
      assert.equal(done, true, "걸음이 끝나지 않았다");
    },
    // 화면에 보이는 가로 각도(도). 그릴 때 넘긴 보는 자리와 보는 곳에서 되짚는다.
    yaw() { return Math.atan2(sent.uEye[0] - sent.uFoc[0], sent.uEye[2] - sent.uFoc[2]) * 180 / Math.PI; },
    fire(type, event = {}) {
      const details = { preventDefault() {}, pointerType: "mouse", button: 0, pointerId: 1, clientX: 600, clientY: 300, deltaY: 100, deltaMode: 0, ...event };
      (elements.get("gl").handlers.get(type) || []).forEach(handler => handler(details));
    },
  };
  return page;
}
const turned = (after, before) => ((after - before + 540) % 360) - 180;

test("6번 걸음이 끝난 뒤 처음 건드려도 보는 각도가 튀지 않는다", async () => {
  for (const first of ["wheel", "pointerdown"]) {
    const page = drawingPage();
    assert.equal(page.handle.webgl, true);
    await page.finish(page.handle.go(6));
    page.run(4000);  // 쉬는 동안 화면이 천천히 좌우로 흔들린다(4초 뒤 5도쯤).
    const before = page.yaw();
    page.fire(first);
    page.frame();
    const jump = turned(page.yaw(), before);
    assert.ok(Math.abs(jump) < 0.5, `${first}: 한 프레임에 ${jump.toFixed(2)}도`);
  }
});

test("수레를 따라가는 동안 살짝 누르면 끝 각도가 그대로이고, 끌어 돌리면 그 각도가 남는다", async () => {
  const endAngle = async during => {
    const page = drawingPage();
    const step = page.handle.go(6);
    page.run(2500);  // 출발 자리로 옮겨 간 뒤(길어야 1.7초), 수레가 달리는 동안이다.
    during(page);
    await page.finish(step);
    return page.yaw();
  };
  const untouched = await endAngle(() => {});
  const pressed = await endAngle(page => {
    page.fire("pointerdown"); page.frame();
    page.fire("pointermove", { clientX: 603 }); page.frame();  // 누른 손이 3픽셀 흔들렸다.
    page.fire("pointerup");
  });
  const dragged = await endAngle(page => {
    page.fire("pointerdown"); page.frame();
    for (let x = 610; x <= 700; x += 10) { page.fire("pointermove", { clientX: x }); page.frame(); }
    page.fire("pointerup");
  });
  assert.ok(Math.abs(turned(pressed, untouched)) < 0.5, `살짝 누름: ${turned(pressed, untouched).toFixed(2)}도`);
  assert.ok(Math.abs(turned(dragged, untouched)) > 5, `끌어 돌림: ${turned(dragged, untouched).toFixed(2)}도`);
});
