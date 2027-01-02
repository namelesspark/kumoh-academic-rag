// `/how` 화면의 스크립트를 브라우저 없이 본다. 문법이 맞는지, 모형을 그릴 수 없는 기기에서 글 목록으로 넘어가는지.
// 모형이 실제로 그려진 모습과 움직임은 브라우저에서 따로 본다. 응답 헤더와 보안 정책은 api/tests/test_how_page.py가 본다.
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
  assert.match(styles, /\.nogl #gl,[^{]*\{display:none\}/);
});
