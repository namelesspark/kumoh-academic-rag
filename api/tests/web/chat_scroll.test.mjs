// 답이 끝난 뒤 대화 칸이 어디를 보여 주는지 확인한다. 화면 크기와 차례의 높이는 모두 가상의 값이다.
// 예전에는 늘 맨 아래로 내려, 근거 조문이 긴 답에서 질문과 답의 첫 줄이 화면 위로 밀려났다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("../../app/chat_web/assets/chat.js", import.meta.url), "utf8");
const css = readFileSync(new URL("../../app/chat_web/assets/chat.css", import.meta.url), "utf8");

function between(from, until) {
  const start = script.indexOf(from);
  const end = script.indexOf(until, start);
  assert.ok(start >= 0 && end > start, from);
  return script.slice(start, end);
}

const PADDING = 20, TURN_GAP = 25, BOX_TOP = 100;

// 높이만 가진 가상의 대화 칸. 브라우저처럼 scrollTop을 0과 맨 아래 사이로 당긴다.
function page({ view = 400, heights = [] } = {}) {
  const turns = heights.map(height => ({ height }));
  const offset = index => PADDING + turns.slice(0, index).reduce((sum, turn) => sum + turn.height + TURN_GAP, 0);
  let top = 0;
  const transcript = {
    clientHeight: view,
    get scrollHeight() { return turns.length ? offset(turns.length - 1) + turns.at(-1).height + PADDING : 0; },
    get bottom() { return Math.max(0, this.scrollHeight - this.clientHeight); },
    get scrollTop() { return top = Math.min(top, this.bottom); },
    set scrollTop(value) { top = Math.max(0, Math.min(value, this.bottom)); },
    get lastElementChild() {
      if (!turns.length) return null;
      const index = turns.length - 1;
      return { getBoundingClientRect: () => ({ top: BOX_TOP + offset(index) - transcript.scrollTop }) };
    },
    getBoundingClientRect: () => ({ top: BOX_TOP }),
  };
  const context = { transcript, getComputedStyle: () => ({ paddingTop: `${PADDING}px` }) };
  context.globalThis = context;
  runInNewContext(between("// 대화 칸을 마지막 차례에 맞춘다", "function isSafeSourceUrl("), context);
  return {
    transcript, turns,
    scroll: force => context.scrollToLatest(force),
    // 마지막 차례의 질문이 대화 칸 위쪽 끝에서 얼마나 떨어져 있는지. 음수면 화면 위로 밀려난 것이다.
    questionFromTop: () => offset(turns.length - 1) - transcript.scrollTop,
    ask(height = 60) { turns.push({ height }); context.scrollToLatest(true); },
    grow(height) { turns.at(-1).height += height; context.scrollToLatest(); },
  };
}

test("짧은 답은 전처럼 대화 칸 맨 아래에 붙는다", () => {
  const view = page({ heights: [300, 300] });
  view.ask();
  assert.equal(view.transcript.scrollTop, view.transcript.bottom);
  view.grow(120);
  assert.equal(view.transcript.scrollTop, view.transcript.bottom);
  assert.ok(view.questionFromTop() > PADDING);
});

test("답이 대화 칸보다 길어지면 질문이 칸 맨 위에 머문다", () => {
  const view = page({ heights: [300, 300] });
  view.ask();
  for (let step = 0; step < 30; step++) {
    view.grow(40);
    assert.ok(view.questionFromTop() >= PADDING, `질문이 화면 위로 밀려남: ${view.questionFromTop()}`);
  }
  assert.equal(view.questionFromTop(), PADDING);
  assert.ok(view.transcript.scrollTop < view.transcript.bottom);
});

test("근거 조문이 붙어 차례가 훨씬 길어져도 질문과 답의 첫 줄이 보인다", () => {
  const view = page({ heights: [300] });
  view.ask();
  view.grow(180);
  // 답이 끝나면 근거 조문 상자 다섯 개가 한 번에 붙는다.
  view.grow(2600);
  assert.equal(view.questionFromTop(), PADDING);
  assert.equal(view.transcript.bottom - view.transcript.scrollTop, 2600 + 180 + 60 + PADDING * 2 - 400);
});

test("대화가 한 차례뿐이면 맨 위에서 시작한다", () => {
  const view = page();
  view.ask();
  view.grow(3000);
  assert.equal(view.transcript.scrollTop, 0);
  assert.equal(view.questionFromTop(), PADDING);
});

test("학생이 올리거나 내린 자리는 답이 이어져도 건드리지 않는다", () => {
  for (const moved of [-150, 150]) {
    const view = page({ heights: [300, 300] });
    view.ask();
    view.grow(900);
    const kept = view.transcript.scrollTop = view.transcript.scrollTop + moved;
    view.grow(40); view.grow(2600); view.scroll();
    assert.equal(view.transcript.scrollTop, kept, `${moved}px 옮긴 자리`);
  }
});

test("새 질문을 보내면 학생이 옮겨 둔 자리에서도 새 차례로 간다", () => {
  const view = page({ heights: [300, 300] });
  view.ask();
  view.grow(900);
  view.transcript.scrollTop = 0;
  view.ask();
  assert.equal(view.transcript.scrollTop, view.transcript.bottom);
  view.grow(700);
  assert.equal(view.questionFromTop(), PADDING);
});

test("받던 글이 짧은 글로 바뀌어 화면이 당겨져도 학생이 옮긴 것으로 보지 않는다", () => {
  const view = page({ heights: [300, 300] });
  view.ask();
  view.grow(200);
  // 서버가 받던 글을 짧은 보류 문구로 바꾼다. 브라우저가 scrollTop을 줄어든 맨 아래로 당긴다.
  view.turns.at(-1).height = 90;
  view.scroll();
  assert.equal(view.transcript.scrollTop, view.transcript.bottom);
  view.grow(150);
  assert.equal(view.transcript.scrollTop, view.transcript.bottom);
});

test("빈 대화 칸과 화면에 없는 대화 칸에서도 멈추지 않는다", () => {
  const empty = page();
  empty.scroll(); empty.scroll(true);
  assert.equal(empty.transcript.scrollTop, 0);
  const hidden = page({ view: 0 });
  hidden.scroll(true);
  assert.equal(hidden.transcript.scrollTop, 0);
});

test("새 질문과 대화 열기만 자리를 다시 맞추고, 답을 받는 동안과 끝난 뒤에는 학생의 자리를 따른다", () => {
  assert.match(between("function renderActiveConversation(", "function openConversation("), /scrollToLatest\(true\);/);
  assert.match(between('composer.addEventListener("submit"', "// 클립 버튼은"), /scrollToLatest\(true\);/);
  const ask = between("async function ask(", "function previousQuestions(");
  // 답을 받는 동안, 답 뒤에 관련 공지를 끼울 때, 끝난 뒤. 셋 다 학생이 옮긴 자리를 따른다.
  assert.deepEqual(ask.match(/scrollToLatest\([^)]*\)/g), ["scrollToLatest()", "scrollToLatest()", "scrollToLatest()"]);
  assert.doesNotMatch(between("async function whileBusy(", "function scrollToLatest("), /scrollToLatest\(true\)/);
  assert.doesNotMatch(script, /transcript\.scrollTop = transcript\.scrollHeight/);
});

test("대화 칸은 브라우저가 스크롤 자리를 따로 고치지 않게 한다", () => {
  const rule = css.match(/body\[data-view="chat"\] \.transcript \{[^}]*\}/)[0];
  assert.match(rule, /overflow-y: auto;/);
  assert.match(rule, /overflow-anchor: none;/);
});
