import assert from "node:assert/strict";

import { readFileSync } from "node:fs";

import { test } from "node:test";

const css = readFileSync(
  new URL("../../app/chat_web/assets/chat.css", import.meta.url),
  "utf8",
);

function body(selector) {
  const start = css.indexOf(selector + " {");
  assert.notEqual(start, -1, selector);
  return css.slice(start, css.indexOf("}", start));
}
test("가운데 정렬과 테크모 예약 폭은 합의한 경계와 폭을 쓴다", () => {
  assert.match(
    css,
    /@media \(min-width: 961px\) \{\s*:root \{ --pet-reserve: 152px;/,
  );
  assert.match(
    css,
    /@media \(min-width: 1464px\) \{\s*:root \{ --pet-reserve: 192px;/,
  );
  assert.match(
    css,
    /\.masthead-inner, \.main-welcome \{[^}]*margin-inline: auto/,
  );
  assert.match(css, /right: 24px;/);
  // 대화 판은 목록과 나란히 서지 않고 한 줄을 다 쓴다(지난 대화는 왼쪽 끝의 서랍이다). 그래서 폭은 화면 폭에서 양쪽 예약 폭만 뺀다.
  const expected = [
    [961, 152, 657, 657],
    [1280, 152, 976, 760],
    [1384, 152, 1080, 760],
    [1463, 152, 1080, 760],
    [1464, 192, 1080, 760],
    [2000, 192, 1080, 760],
  ];
  for (const [width, reserve, home, chat] of expected) {
    assert.equal(Math.min(1080, width - 2 * reserve), home);
    assert.equal(Math.min(760, width - 2 * reserve), chat);
  }
  // 로그인 화면의 본문도 머리글 안쪽과 같은 폭이라 왼쪽·오른쪽 끝이 한 줄에 선다(저장소 소유자 결정, 2026-12-10).
  assert.match(css, /\.masthead-inner, \.main-welcome \{ width: min\(1080px, calc\(100% - 2 \* var\(--pet-reserve\)\)\);/);
  assert.match(body(".login-content"), /width: min\(1080px, calc\(100% - 2 \* var\(--pet-reserve\)\)\); margin-inline: auto;/);
});

test("채팅은 가운데 대화 열 하나와 고정 높이 입력 줄을 두고, 지난 대화는 왼쪽 끝의 서랍이다", () => {
  // 저장소 소유자 결정(2026-12-10): 목록과 대화 판 사이의 빈 자리를 없앤다. 대화 판 하나가 화면 가운데에 선다.
  assert.match(
    body('body[data-view="chat"] .layout'),
    /grid-template-columns: minmax\(0, 1fr\);/,
  );
  assert.doesNotMatch(css, /grid-template-columns: 260px/);
  assert.match(
    body('body[data-view="chat"] .chat'),
    /justify-self: center; width: min\(760px, 100%\)/,
  );
  assert.match(body('body[data-view="chat"] .transcript'), /overflow-y: auto/);
  assert.match(
    body('body[data-view="chat"] .composer textarea'),
    /height: 44px/,
  );
  assert.match(
    body("#conversation-sidebar"),
    /background: var\(--relief-surface\); color: var\(--ink\); box-shadow: var\(--plate\), 0 18px 40px var\(--shadow-panel\)/,
  );
  assert.match(body(".conversation-unread"), /width: 8px; height: 8px/);
  // 서랍은 화면 왼쪽 끝에 붙은 판이고 첫 화면과 채팅 화면에서 같은 자리다(선택자에 data-view가 없다).
  assert.match(body("#conversation-sidebar"), /position: fixed; left: 0; top: calc\(var\(--chat-header-height\) \+ 19px\); bottom: 16px; z-index: 11; width: 300px;/);
  // 머리글의 새 대화는 넓은 화면의 두 화면 모두에서 보여 버튼 자리가 바뀌지 않는다. 좁은 채팅 화면에서만 숨는다.
  assert.doesNotMatch(css, /body\[data-screen="main"\]\[data-view="chat"\] \.site-footer, body\[data-screen="main"\]\[data-view="chat"\] #reset/);
  assert.match(css, /@media \(max-width: 960px\) \{[\s\S]*?\n  body\[data-screen="main"\]\[data-view="chat"\] #reset \{ display: none; \}/);
});

test("서랍은 닫힌 동안 손잡이만 보이고, 열리면 가린 자리가 걷히며 미끄러져 나온다", () => {
  // 저장소 소유자 결정(2026-12-10): 왼쪽 끝에 마우스를 올리면 모양이 바뀌며 미끄러져 나오는 창으로 대화 기록에 바로 들어간다.
  const sidebar = body("#conversation-sidebar");
  assert.match(sidebar, /transform: translateX\(calc\(var\(--drawer-handle-width\) - 100%\)\);/);
  assert.match(sidebar, /clip-path: inset\(calc\(50% - var\(--drawer-handle-height\) \/ 2\) 0 calc\(50% - var\(--drawer-handle-height\) \/ 2\) calc\(100% - var\(--drawer-handle-width\)\) round 0 var\(--corner\) var\(--corner\) 0\);/);
  assert.match(sidebar, /transition: transform \.36s cubic-bezier\(\.2, \.8, \.2, 1\), clip-path \.36s cubic-bezier\(\.2, \.8, \.2, 1\);/);
  assert.match(body('body[data-conversation-drawer="open"] #conversation-sidebar'), /transform: translateX\(0\); clip-path: inset\(-60px -60px -60px 0 round 0 var\(--corner\) var\(--corner\) 0\);/);
  assert.match(css, /body:not\(\[data-conversation-drawer="open"\]\) #conversation-sidebar > \* \{ opacity: 0; \}/);
  assert.match(css, /\n\.layout \{ --drawer-handle-width: 14px; --drawer-handle-height: 112px; \}/);
  assert.match(css, /@media \(pointer: coarse\) \{\s*\.layout \{ --drawer-handle-width: 24px; --drawer-handle-height: 132px; \}\s*\}/);
  // 손잡이는 닫힌 서랍의 보이는 자리와 같은 자리·크기의 버튼이고, 화면 왼쪽 끝 전체(폭 10px)가 마우스를 올리는 자리다.
  const edge = body(".conversation-edge");
  assert.match(edge, /position: fixed; left: 0; top: calc\(\(100dvh \+ var\(--chat-header-height\) \+ 3px\) \/ 2 - var\(--drawer-handle-height\) \/ 2\); z-index: 12;/);
  assert.match(edge, /width: var\(--drawer-handle-width\); height: var\(--drawer-handle-height\);/);
  assert.match(edge, /background: var\(--navy\); color: var\(--white\);/);
  assert.match(body(".conversation-edge::before"), /position: fixed; left: 0; top: calc\(var\(--chat-header-height\) \+ 3px\); bottom: 0; width: 10px;/);
  assert.match(css, /body\[data-conversation-drawer="open"\] \.conversation-edge \{ opacity: 0; pointer-events: none; \}/);
  // 좁은 화면에서는 손잡이 없이 화면 밖에 있고 머리글 버튼이 연다.
  assert.match(css, /@media \(max-width: 960px\) \{[\s\S]*?\n  \.conversation-edge \{ display: none; \}/);
  // 동작 줄이기에서는 미끄러지지 않는다.
  assert.match(css, /@media \(prefers-reduced-motion: reduce\) \{[\s\S]*?#conversation-sidebar, #conversation-sidebar > \*, \.conversation-edge \{ transition: none; \}/);
});

test("화면 전환의 움직임은 투명도와 그림 자리만 바꾸고 서랍은 transform으로 움직인다", () => {
  // 화면의 글은 나타나거나 사라질 뿐이고(part-in, part-out), 커지는 판 안의 그림은 제자리에 있다(part-still).
  for (const [name, property] of [["part-in", "opacity"], ["part-out", "opacity"], ["part-still", "object-position"]]) {
    const start = css.indexOf("@keyframes " + name + " ");
    assert.notEqual(start, -1, name);
    const motion = css.slice(start, css.indexOf("} }", start) + 3);
    assert.deepEqual([...new Set([...motion.matchAll(/([a-z-]+):/g)].map(match => match[1]))], [property], name);
  }
  // 좁은 화면의 서랍. 닫힌 동안 화면 왼쪽 밖에 있고 가린 자리(clip-path) 없이 통째로 미끄러진다.
  assert.match(
    css,
    /#conversation-sidebar \{[^}]*transform: translateX\(-105%\); clip-path: none; transition: transform \.35s ease;/,
  );
  assert.match(css, /@media \(max-width: 960px\)/);
  assert.match(css, /@media \(max-width: 680px\)/);
});

test("제목 그림과 대체 제목은 같은 축에서 로드 상태에 맞춰 보인다", () => {
  assert.match(body(".main-lettering img"), /height: 72px/);
  assert.match(css, /\.main-lettering img \{ height: 48px; \}/);
  // 강조 글자는 흰색이고 노랑은 밑줄로만 쓴다(#131). 흰 사진 위에서 노란 글자는 큰 글자 기준 3:1에 못 미친다.
  assert.match(css, /\.main-title-fallback em \{[^}]*color: var\(--white\);[^}]*text-decoration: underline \.12em var\(--yellow\)/);
  assert.match(
    css,
    /\.main-lettering:not\(\[hidden\]\) \+ \.main-title-fallback \{ display: none; \}/,
  );
});
