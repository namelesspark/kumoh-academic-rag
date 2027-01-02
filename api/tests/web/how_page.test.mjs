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
  // 화면 폭에 따라 덧붙는 규칙이 아니라, 맨 먼저 나오는 기본 규칙에 있어야 어느 폭에서나 보인다.
  const shown = styles.match(/(?:^|\})\s*\.nogl \.plain\{([^}]*)\}/m);
  assert.ok(shown, "nogl일 때 글 목록의 모양");
  for (const rule of ["clip-path:none", "width:auto", "height:auto"]) {
    assert.ok(shown[1].split(";").includes(rule), rule);
  }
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
    // 보는 자리와 보는 곳 사이의 거리. 모형을 크게 보면 짧아진다.
    distance() { return Math.hypot(sent.uEye[0] - sent.uFoc[0], sent.uEye[1] - sent.uFoc[1], sent.uEye[2] - sent.uFoc[2]); },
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
    const ended = page.yaw();
    page.run(4000);  // 쉬는 동안 화면이 천천히 좌우로 흔들린다(4초 뒤 5도쯤).
    const before = page.yaw();
    // 흔들림이 없으면 튈 것도 없어 아래 확인이 아무것도 보지 않는다.
    assert.ok(Math.abs(turned(before, ended)) > 2, `쉬는 동안 흔들린 각도: ${turned(before, ended).toFixed(2)}도`);
    page.fire(first);
    page.frame();
    const jump = turned(page.yaw(), before);
    assert.ok(Math.abs(jump) < 0.5, `${first}: 한 프레임에 ${jump.toFixed(2)}도`);
  }
});

test("수레를 따라가는 동안 살짝 누르거나 크기만 바꾸면 끝 각도가 그대로이고, 끌어 돌리면 끈 만큼 돌아 그 각도가 남는다", async () => {
  const ride = async during => {
    const page = drawingPage();
    const step = page.handle.go(6);
    page.run(2500);  // 출발 자리로 옮겨 간 뒤(길어야 1.7초), 수레가 달리는 동안이다.
    const marks = during(page) || {};
    await page.finish(step);
    return { ...marks, end: page.yaw() };
  };
  const untouched = await ride(() => {});
  const same = (name, run) => assert.ok(Math.abs(turned(run.end, untouched.end)) < 0.5, `${name}: 끝 각도가 ${turned(run.end, untouched.end).toFixed(2)}도 다르다`);
  // 누른 손이 4픽셀 흔들렸다. 4픽셀까지는 끌기로 치지 않는다.
  same("살짝 누름", await ride(page => {
    page.fire("pointerdown"); page.frame();
    page.fire("pointermove", { clientX: 604 }); page.frame();
    page.fire("pointerup");
  }));
  same("휠", await ride(page => { page.fire("wheel"); page.frame(); page.fire("wheel"); }));
  // 두 손가락을 양쪽으로 70픽셀 벌렸다가 하나를 뗀다. 벌리며 움직인 30픽셀은 끌기가 아니고,
  // 그 뒤 남은 손가락이 3픽셀 흔들려도 끌기가 아니다.
  same("두 손가락", await ride(page => {
    page.fire("pointerdown"); page.fire("pointerdown", { pointerId: 2, clientX: 700 }); page.frame();
    page.fire("pointermove", { clientX: 570 }); page.fire("pointermove", { pointerId: 2, clientX: 740 }); page.frame();
    page.fire("pointerup", { pointerId: 2 }); page.fire("lostpointercapture", { pointerId: 2 });
    page.fire("pointermove", { clientX: 567 }); page.frame();
    page.fire("pointerup");
  }));
  // 100픽셀을 끈다. 첫 움직임은 5픽셀이다. 4픽셀을 넘었으니 이 움직임부터 모두 끌기다.
  const dragged = await ride(page => {
    page.fire("pointerdown"); page.frame();
    const start = page.yaw();
    for (const x of [605, 620, 640, 660, 680, 700]) { page.fire("pointermove", { clientX: x }); page.frame(); }
    page.fire("pointerup");
    return { start, after: page.yaw() };
  });
  // 1픽셀에 0.005라디안을 돈다. 100픽셀이면 28.6도쯤이다.
  const expected = -100 * 0.005 * 180 / Math.PI;
  const turnedByDrag = turned(dragged.after, dragged.start);
  assert.ok(Math.abs(turnedByDrag - expected) < 0.5, `끌어 돌린 각도: ${turnedByDrag.toFixed(2)}도 (바라는 값 ${expected.toFixed(2)}도)`);
  const afterDrag = turned(dragged.end, dragged.after);
  assert.ok(Math.abs(afterDrag) < 0.5, `끈 뒤 끝까지 바뀐 각도: ${afterDrag.toFixed(2)}도`);
});

test("세 손가락 가운데 하나를 떼어도 모형 크기가 한 번에 바뀌지 않는다", async () => {
  const spots = { 1: [500, 300], 2: [600, 300], 3: [800, 500] };
  for (const lifted of [1, 2, 3]) {
    const page = drawingPage();
    await page.finish(page.handle.go(4));
    for (const [id, [x, y]] of Object.entries(spots)) page.fire("pointerdown", { pointerId: Number(id), clientX: x, clientY: y });
    page.frame();
    const before = page.distance();
    page.fire("pointerup", { pointerId: lifted });
    // 남은 두 손가락 가운데 하나가 1픽셀 움직인다. 크기는 그 1픽셀만큼만 바뀌어야 한다.
    const moved = [1, 2, 3].find(id => id !== lifted);
    page.fire("pointermove", { pointerId: moved, clientX: spots[moved][0] + 1, clientY: spots[moved][1] });
    page.frame();
    const ratio = page.distance() / before;
    assert.ok(Math.abs(ratio - 1) < 0.05, `${lifted}번째 손가락을 뗌: 크기 ${ratio.toFixed(3)}배`);
  }
});
