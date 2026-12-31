import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const html = readFileSync(new URL("../../app/chat_web/index.html", import.meta.url), "utf8");
const script = readFileSync(new URL("../../app/chat_web/assets/chat.js", import.meta.url), "utf8");

// 시연 계정 일곱 개. [학번, 버튼의 설명 글] 순서다. 20990005부터는 과목별 이수 내역이 있는 가상 학생이고(2026-12-22), 마지막은 학사경고를 받은 가상 학생이다(2026-12-28).
const demoAccounts = [
  ["20990002", "졸업 요건에 가까움"],
  ["20990003", "학점이 많이 남음"],
  ["20990004", "비교과 점수 부족"],
  ["20990005", "2학년 · 계획대로"],
  ["20990006", "2학년 · 재수강 필요"],
  ["20990007", "2학년 · 필수 밀림"],
  ["20990008", "2학년 · 학사경고"],
];

test("시연 계정 일곱 개와 비밀번호 입력란, 둘러보기 진입을 제공한다", () => {
  assert.match(html, /id="login-form"/);
  assert.match(html, /type="password"/);
  assert.match(html, /id="browse-main"/);
  assert.match(html, /로그인 없이 둘러보기/);
  // 일곱 버튼은 목록 안에 학번 순서대로 있고, 모두 같은 꼴(학번 + 설명 글)이다. 문서의 다른 곳에는 시연 계정 버튼이 없다.
  const list = /<div id="demo-student-list">([\s\S]*?)<\/div>/.exec(html)?.[1] ?? "";
  const buttons = [...list.matchAll(/<button\b[\s\S]*?<\/button>/g)].map(match => match[0]);
  assert.equal(buttons.length, demoAccounts.length);
  demoAccounts.forEach(([number, label], index) => {
    assert.equal(buttons[index], `<button type="button" data-demo-account="${number}"><strong>${number}</strong><span>${label}</span></button>`, number);
  });
  assert.equal(html.split("data-demo-account=").length - 1, demoAccounts.length);
  // 스크립트의 학번 → 비밀번호 표도 같은 일곱 개다. 비밀번호는 가상 학생 ID에 -pass를 붙인 값이다.
  const table = /const demoAccounts = \{([^}]*)\};/.exec(script)?.[1] ?? "";
  assert.deepEqual([...table.matchAll(/"(\d+)": "([^"]+)"/g)].map(match => [match[1], match[2]]),
    demoAccounts.map(([number]) => [number, `demo-d0${number.slice(-1)}-pass`]));
  const numberInput = /<input\b[^>]*id="student-number"[^>]*>/.exec(html)?.[0] ?? "";
  for (const attribute of ['inputmode="numeric"', 'maxlength="8"', 'placeholder="예: 20990002"']) assert.ok(numberInput.includes(attribute));
  for (const line of ["학번으로 들어와 보세요!", "좋아요, 로그인을 눌러 보세요", "쉿, 다시 한 번 확인해 볼까요?"]) {
    assert.ok((html + script).includes(line));
  }
});

test("문서 안 실행 코드와 스타일, 외부 라이브러리를 추가하지 않는다", () => {
  // 스크립트는 답변 서식 묶음, 관련 공지 묶음, 학생 기록 묶음, 힌디어 화면 글, chat.js, 그 뒤의 질문 추천, 손글씨 창, 학적 정보 판과 프로필 원형 메뉴, 캠퍼스 지도 넷(CPU로 그리기, 말풍선 자리 고르기, 식단, 지도)이다.
  // 모두 같은 출처 파일이고 순서대로 실행된다(defer).
  assert.deepEqual([...html.matchAll(/<script\b[^>]*>/g)].map(match => match[0]), [
    '<script src="/chat-assets/rich-text.js" defer>', '<script src="/chat-assets/related-notices.js" defer>', '<script src="/chat-assets/student-record.js" defer>',
    '<script src="/chat-assets/lang-hi.js" defer>',
    '<script src="/chat-assets/chat.js" defer>', '<script src="/chat-assets/question-picks.js" defer>', '<script src="/chat-assets/handwriting.js" defer>',
    '<script src="/chat-assets/student-panel.js" defer>', '<script src="/chat-assets/student-ring.js" defer>',
    '<script src="/chat-assets/campus-map-soft.js" defer>', '<script src="/chat-assets/campus-map-seats.js" defer>', '<script src="/chat-assets/campus-map-menus.js" defer>', '<script src="/chat-assets/campus-map.js" defer>',
  ]);
  assert.match(html, /<script src="\/chat-assets\/chat.js" defer><\/script>/);
  assert.doesNotMatch(html, /\sstyle\s*=|<style\b|\son\w+\s*=/i);
  // 스타일은 좌표 변수만 쓴다. 과목별 진단의 진행 막대 길이는 --path-progress 변수다.
  assert.doesNotMatch(script, /document\.cookie|\.src\s*=|\.style\b(?!\??\.(?:setProperty|removeProperty)(?:\?\.)?\(["`]--(?:techmo|conversation-menu|choice-menu|guide|lettering|page-scroll|path)-)/);
  assert.match(script, /setTimeout/);
  assert.equal([...script.matchAll(/prefers-reduced-motion/g)].length, 1);
});

test("확정한 제목 그림과 도면 장식은 같은 글귀의 대체 제목과 함께 제공한다", () => {
  assert.match(html, /<img src="\/chat-assets\/title-lettering\.png" alt="졸업까지, 아이오와 함께"[^>]*>/);
  assert.doesNotMatch(html + script, /calligraphy-title\.png|East Sea Dokdo/);
  assert.match(html, /class="title-lettering"[^>]*data-brand-slot[^>]*hidden/);
  assert.match(html, /<h1 class="title-fallback">졸업까지, <span><em>아이오<\/em>와 함께<\/span><\/h1>/);
  assert.match(html, /class="drawing-dimension"[^>]*aria-hidden="true"[^>]*>KIT · ACADEMIC GUIDE  ⟵ 2026 ⟶<\//);
  assert.match(html, /class="title-ticks"[^>]*aria-hidden="true"/);
  assert.doesNotMatch(html, /feature-pills|가상 학생의 이수 내역으로 졸업 조건을 계산하고/);
});

test("여섯 기능 카드와 두 패널의 배지에는 확정한 직접 그린 선 아이콘을 쓴다", () => {
  const glyphs = {
    graduation: '<path d="M5.2 16.5a8 8 0 1 1 13.6 0"/><path class="a" d="m8.6 12.4 2.5 2.5 4.5-5"/><path d="M4 19.5h16"/>',
    biskit: '<circle cx="5.5" cy="6.5" r="2"/><circle cx="5.5" cy="17.5" r="2"/><circle class="a f" cx="18" cy="12" r="2.6"/><path d="M7.5 6.5H11l3 4.2M7.5 17.5H11l3-4.2"/><path d="M11 6.5v11"/>',
    photo: '<path d="M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16"/><path class="a" d="M3 12h18"/><path d="M8 9h8M8 15h5"/>',
    ask: '<path d="M7 3.5h7.5L19 8v12.5H7Z"/><path d="M14.5 3.5V8H19"/><path class="a" d="m11.2 12-2 2.2 2 2.2M14.8 12l2 2.2-2 2.2"/>',
    calendar: '<path d="M4 4v16h16"/><path d="M7.5 8h6"/><path class="a" d="M10 12h7"/><path d="M8.5 16h4"/>',
    campus: '<path d="M4 9h16M4 15h16M9 4v16M15 4v16"/><circle class="a" cx="12" cy="12" r="3.2"/><circle class="a f" cx="12" cy="12" r="1"/>',
  };
  const badges = [...html.matchAll(/<span class="feature-badge" aria-hidden="true">\s*(<svg[^>]*>[\s\S]*?<\/svg>)\s*<\/span>/g)];
  // 패널은 내용을 보여 주는 두 카드(학사 일정·캠퍼스 안내)에만 있다. 나머지 네 카드는 누르면 바로 기능을 불러 패널이 없다.
  const paneled = ["calendar", "campus"];
  assert.equal(badges.length, Object.keys(glyphs).length + paneled.length);
  assert.deepEqual([...html.matchAll(/<section[^>]*data-panel="([^"]+)"/g)].map(match => match[1]), paneled);
  for (const [feature, expected] of Object.entries(glyphs)) {
    const card = new RegExp(`<button[^>]*data-feature="${feature}"[^>]*>([\\s\\S]*?)<\\/button>`).exec(html)?.[1] ?? "";
    // 패널의 머리줄은 뒤로 버튼과 제목이다. 배지는 제목 안에 있다.
    const panel = new RegExp(`<section[^>]*data-panel="${feature}"[^>]*>[\\s\\S]*?<h4\\b[^>]*>([\\s\\S]*?)<\\/h4>`).exec(html)?.[1] ?? "";
    // 카드에는 배지와 이름만 있다. 설명 글(.card-text)은 두지 않는다.
    assert.doesNotMatch(card, /card-text/, feature);
    for (const region of paneled.includes(feature) ? [card, panel] : [card]) {
      const svg = /<svg\b([^>]*)>([\s\S]*?)<\/svg>/.exec(region);
      assert.ok(svg, feature);
      assert.match(svg[1], /viewBox="0 0 24 24"/);
      assert.equal(svg[2].replace(/>\s+</g, "><").trim(), expected, feature);
    }
  }
});
