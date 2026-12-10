// 답변 서식과 조문 나눠 보이기(rich-text.js) 검사. 조문과 답은 모두 이 검사를 위해 지어낸 가상 글이다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const asset = name => readFileSync(new URL(`../../app/chat_web/assets/${name}`, import.meta.url), "utf8");
const script = asset("rich-text.js"), chat = asset("chat.js"), css = asset("chat.css");
const index = readFileSync(new URL("../../app/chat_web/index.html", import.meta.url), "utf8");

// 가짜 화면. rich-text.js가 쓰는 만큼만 흉내 낸다. 글자는 자식의 글자를 이어 붙여 읽는다.
class FakeNode {
  constructor(tag, namespace = null) { this.tag = tag; this.namespace = namespace; this.children = []; this.attributes = new Map(); this.className = ""; this.own = ""; }
  append(...nodes) { this.children.push(...nodes); }
  setAttribute(key, value) { this.attributes.set(key, String(value)); if (key === "class") this.className = String(value); }
  getAttribute(key) { return this.attributes.get(key) ?? null; }
  set textContent(value) { this.children = []; this.own = String(value); }
  get textContent() { return this.own + this.children.map(node => node.textContent).join(""); }
}
const document = {
  createElement: tag => new FakeNode(tag),
  createElementNS: (namespace, tag) => new FakeNode(tag, namespace),
  createTextNode: value => { const node = new FakeNode("#text"); node.own = value; return node; },
};
const context = { URL };
runInNewContext(script, context);
const { RichText } = context;
// 묶음은 다른 실행 환경에서 돌기 때문에 돌려준 배열을 이쪽 배열로 옮겨 담아 비교한다.
const answer = value => { const out = RichText.answer(value, document); return out && Array.from(out); };
const regulation = value => { const out = RichText.regulation(value, document); return out && Array.from(out); };
const treeOf = value => JSON.parse(JSON.stringify(RichText.regulationTree(value)));
// 요소를 「태그.클래스(자식…)」 꼴의 글로 옮겨 구조를 한눈에 비교한다.
const shape = node => node.tag === "#text" ? JSON.stringify(node.own)
  : `${node.tag}${node.className ? "." + node.className.split(" ").join(".") : ""}${node.children.length ? `(${node.children.map(shape).join(",")})` : node.own ? `[${node.own}]` : ""}`;
const shapes = nodes => nodes.map(shape).join(" ");
const all = (nodes, pick) => nodes.flatMap(node => [...(pick(node) ? [node] : []), ...all(node.children, pick)]);
const text = nodes => nodes.map(node => node.textContent).join("");

const ARTICLE = "제7조(가상 졸업요건) ① 가상 학생으로 가상 학칙 제3조의 수업연한 이상을 이수한 자 중 다음 각 호를 충족한 자에게는 졸업을 인정한다. " +
  "<개정 2090.2.28., 2093.2.20.> 1. 전 학년 성적 평점평균이 2.0 이상인 자 2. “별표 2”의 이수기준을 충족한 자 <개정 2095.2.7.> " +
  "3. 다음 각 목의 어느 하나에 해당하는 자 가. 가상 논문 심사에 합격한 자 나. 가상 전공시험에 합격한 자 4.‘가상 상담’교과목을 2회 이상 이수한 자 <신설 2095.12.22.> " +
  "② 가상 학칙 제9조 해당자 중 심사에 합격한 자는 학위를 수여한다. <신설 2090.2.28., 개정 2096.2.24.> ③ 제1항의 요건 중 1,000점 기준을 충족하지 못한 자에게는 수료를 인정한다.";

test("한 줄로 온 조문을 제목·항·호·목과 개정 표시로 나눈다", () => {
  const tree = treeOf(ARTICLE);
  assert.equal(tree.title, "제7조(가상 졸업요건)");
  assert.deepEqual(tree.paragraphs.map(paragraph => paragraph.mark), ["①", "②", "③"]);
  const [first, second, third] = tree.paragraphs;
  assert.deepEqual(first.parts.map(part => [Boolean(part.note), part.text]), [
    [false, "가상 학생으로 가상 학칙 제3조의 수업연한 이상을 이수한 자 중 다음 각 호를 충족한 자에게는 졸업을 인정한다. "],
    [true, "<개정 2090.2.28., 2093.2.20.>"],
  ]);
  assert.deepEqual(first.items.map(item => item.mark), ["1.", "2.", "3.", "4."]);
  // 「2.0 이상」의 2와 날짜의 숫자는 호 번호가 아니다. 따옴표가 바로 붙은 「4.‘」는 호 번호다.
  assert.equal(first.items[0].parts[0].text, "전 학년 성적 평점평균이 2.0 이상인 자");
  assert.deepEqual(first.items[1].parts.map(part => part.text), ["“별표 2”의 이수기준을 충족한 자 ", "<개정 2095.2.7.>"]);
  assert.deepEqual(first.items[2].items.map(item => [item.mark, item.parts[0].text]),
    [["가.", "가상 논문 심사에 합격한 자"], ["나.", "가상 전공시험에 합격한 자"]]);
  assert.equal(first.items[3].parts[0].text, "‘가상 상담’교과목을 2회 이상 이수한 자 ");
  assert.equal(second.items.length, 0);
  assert.equal(second.parts[1].text, "<신설 2090.2.28., 개정 2096.2.24.>");
  // 「제1항의」, 「1,000점」은 번호가 아니다.
  assert.deepEqual(third.parts.map(part => part.text), ["제1항의 요건 중 1,000점 기준을 충족하지 못한 자에게는 수료를 인정한다."]);
});

test("조문 글자는 하나도 바꾸지 않고 요소로만 나눈다", () => {
  const nodes = regulation(ARTICLE);
  // 빈칸을 빼고 이어 붙이면 원문과 글자가 같다.
  assert.equal(text(nodes).replace(/\s+/g, ""), ARTICLE.replace(/\s+/g, ""));
  assert.equal(shape(nodes[0]), "strong.reg-title[제7조(가상 졸업요건)]");
  assert.equal(nodes.length, 4);
  const [mark, body, list] = nodes[1].children;
  assert.equal(shape(mark), "span.reg-mark[①]");
  assert.equal(body.className, "reg-body");
  assert.equal(body.children.at(-1).className, "reg-note");
  assert.equal(list.getAttribute("role"), "list");
  assert.deepEqual(list.children.map(item => [item.className, item.getAttribute("role"), item.children[0].textContent]),
    [["reg-item", "listitem", "1."], ["reg-item", "listitem", "2."], ["reg-item", "listitem", "3."], ["reg-item", "listitem", "4."]]);
  // 목은 그 호의 글 안에 겹쳐 놓는다.
  const nested = list.children[2].children[1].children.at(-1);
  assert.equal(nested.className, "reg-items");
  assert.deepEqual(nested.children.map(item => item.children[0].textContent), ["가.", "나."]);
  assert.equal(all(nodes, node => node.className === "reg-note").length, 4);
});

test("나눌 것이 없는 글과 번호가 이어지지 않는 글은 그대로 둔다", () => {
  for (const plain of ["", "   ", "가상 안내 문장입니다. 번호도 꺾쇠도 없습니다.", null, 12]) assert.equal(regulation(plain), null);
  // 괄호 제목이 없어도 항 번호나 「삭제」가 바로 오면 제목이다. 문장 가운데서 시작한 글은 제목으로 보지 않는다.
  assert.equal(treeOf("제8조 ① 가상 항이다.").title, "제8조");
  assert.equal(treeOf("제9조의2 삭제 <2090.3.1.>").title, "제9조의2");
  assert.equal(treeOf("제3조에 따라 가상 심사를 한다. <개정 2090.3.1.>").title, "");
  assert.equal(regulation("제3조 및 제4조에 따라 가상 심사를 한다."), null);
  // 제목만 있는 조문은 제목만 굵게 한다.
  assert.equal(shapes(regulation("제3조(가상 목적) 이 규정은 가상 사항을 정한다.")),
    'strong.reg-title[제3조(가상 목적)] span.reg-para(span.reg-body("이 규정은 가상 사항을 정한다."))');
  // 1부터 차례로 이어지지 않는 숫자는 글자로 둔다. 문장 끝의 「가.」도 목이 아니다.
  const tree = treeOf("제4조(가상 기준) ① 기준은 3. 5 사이로 한다. 2. 가상 문장 ② 다음과 같은가. 아니다.");
  assert.deepEqual(tree.paragraphs.map(paragraph => [paragraph.mark, paragraph.items.length, paragraph.parts[0].text]), [
    ["①", 0, "기준은 3. 5 사이로 한다. 2. 가상 문장"], ["②", 0, "다음과 같은가. 아니다."],
  ]);
  // 날짜의 숫자는 호 번호가 아니다. 앞 낱말이 「숫자.」로 끝나면 번호로 보지 않는다.
  const dated = treeOf("① 가상 기준은 다음과 같다. 1. 2090. 3. 1. 이전 입학자 2. 2090. 3. 1. 이후 입학자 ② 2091. 1. 2.부터 시행한다.");
  assert.deepEqual(dated.paragraphs.map(paragraph => [paragraph.mark, paragraph.items.map(item => item.mark + item.parts[0].text)]), [
    ["①", ["1.2090. 3. 1. 이전 입학자", "2.2090. 3. 1. 이후 입학자"]], ["②", []],
  ]);
  assert.equal(dated.paragraphs[1].parts[0].text, "2091. 1. 2.부터 시행한다.");
  // 꺾쇠 안에 날짜가 없으면 개정 표시가 아니다. 태그처럼 생긴 글도 글자로만 남는다.
  const tagged = regulation('제5조(가상) ① <b>굵게</b> <script>alert(1)</script> 한다.');
  assert.equal(all(tagged, node => ["b", "script"].includes(node.tag)).length, 0);
  assert.match(text(tagged), /<script>alert\(1\)<\/script>/);
});

test("답변의 Markdown을 문단·목록·표·제목·인용·코드로 그린다", () => {
  const plain = answer("가상 답입니다.\n둘째 줄입니다.");
  assert.equal(shapes(plain), '"가상 답입니다." br "둘째 줄입니다."');
  const rich = answer([
    "## 가상 요약", "", "가상 학점은 **130학점**이고 *전공* 60학점, ~~옛 기준~~ `code`입니다.", "",
    "- 첫째", "- 둘째", "  - 안쪽", "", "1. 하나", "2. 둘", "", "> 가상 인용", "", "| 구분 | 학점 |", "| --- | ---: |", "| 전공 | 60 |", "| 교양 \\| 기타 | 30 |",
    "", "```", "let x = 1;", "```", "", "---",
  ].join("\n"));
  assert.deepEqual(rich.map(node => node.className), [
    "md-h md-h2 md-block", "md-p md-block", "md-list md-block", "md-list md-block", "md-quote md-block", "md-table-wrap md-block", "md-pre md-block", "md-hr md-block",
  ]);
  assert.equal(rich[0].getAttribute("role"), "heading");
  assert.equal(rich[0].getAttribute("aria-level"), "4");
  assert.equal(shape(rich[1]), 'span.md-p.md-block("가상 학점은 ",strong("130학점"),"이고 ",em("전공")," 60학점, ",del("옛 기준")," ",code.md-code[code],"입니다.")');
  const [bullets, numbers] = [rich[2], rich[3]];
  assert.equal(bullets.getAttribute("role"), "list");
  assert.deepEqual(bullets.children.map(item => [item.getAttribute("role"), item.children[0].textContent, item.children[0].getAttribute("aria-hidden")]),
    [["listitem", "•", "true"], ["listitem", "•", "true"]]);
  // 들여쓴 항목은 앞 항목의 글 안에 겹친다.
  assert.equal(shape(bullets.children[1].children[1]), 'span.md-body("둘째",span.md-list(span.md-item(span.md-mark[•],span.md-body("안쪽"))))');
  // 번호는 원문에 적힌 대로 보이고 읽힌다.
  assert.deepEqual(numbers.children.map(item => [item.children[0].textContent, item.children[0].getAttribute("aria-hidden")]), [["1.", null], ["2.", null]]);
  const table = rich[5].children[0];
  assert.equal(table.getAttribute("role"), "table");
  assert.deepEqual(table.children.map(row => [row.className, row.getAttribute("role"), row.children.map(cell => `${cell.getAttribute("role")}:${cell.textContent}`).join("/")]), [
    ["md-row md-head", "row", "columnheader:구분/columnheader:학점"], ["md-row", "row", "cell:전공/cell:60"], ["md-row", "row", "cell:교양 | 기타/cell:30"],
  ]);
  assert.equal(shape(rich[6]), "code.md-pre.md-block[let x = 1;]");
  assert.equal(rich[7].getAttribute("role"), "separator");
});

test("서식 기호가 아닌 글자는 그대로 두고, 모델이 적은 주소는 누를 수 없는 글자로만 보인다", () => {
  const kept = "가상 값 2 * 3 * 4, snake_case_name, 5 ~ 6, 값은 $100, $200입니다. \\*별표\\* 닫지 않은 **굵게";
  assert.equal(shapes(answer(kept)), JSON.stringify("가상 값 2 * 3 * 4, snake_case_name, 5 ~ 6, 값은 $100, $200입니다. *별표* 닫지 않은 **굵게"));
  const linked = answer("[가상 안내](https://example.invalid/a?b=1) [나쁜 주소](javascript:alert(1)) [평문](http://example.invalid/)");
  // 누를 수 있는 링크는 서버가 준 출처 목록에서만 나온다. 여기서는 https 주소만 글자로 붙이고 다른 주소는 버린다.
  assert.equal(all(linked, node => node.tag === "a" || node.getAttribute("href") !== null).length, 0);
  assert.equal(text(linked), "가상 안내 (https://example.invalid/a?b=1) 나쁜 주소) 평문");
  assert.doesNotMatch(script, /createElement\("a"\)|"href"|\bel\("a"/);
  // 태그처럼 생긴 글은 글자로만 남는다.
  const tagged = answer('<img src=x onerror=alert(1)> **<b>가상</b>**');
  assert.equal(all(tagged, node => ["img", "b"].includes(node.tag)).length, 0);
  assert.equal(text(tagged), "<img src=x onerror=alert(1)> <b>가상</b>");
  // 「제N조」는 눈에 띄게 굵게 한다. 글자는 그대로다.
  assert.equal(shapes(answer("제38조에 따르면 가상 기준은 제5조의2와 같습니다.")),
    'strong.md-ref[제38조] "에 따르면 가상 기준은 " strong.md-ref[제5조의2] "와 같습니다."');
  for (const empty of ["", "  \n ", null, 3, "가".repeat(20001)]) assert.equal(answer(empty), null);
});

test("LaTeX 수식을 MathML로 옮기고, 모르는 명령은 원문을 코드 글자로 보인다", () => {
  const inline = answer("가상 평점은 $\\frac{\\sum_{i=1}^{n} c_i g_i}{\\sum c_i} \\ge 2.0$ 이고 \\(x^2\\) 입니다.");
  const maths = all(inline, node => node.tag === "math");
  assert.equal(maths.length, 2);
  for (const math of all(maths, () => true)) assert.equal(math.namespace, "http://www.w3.org/1998/Math/MathML");
  assert.equal(maths[0].getAttribute("display"), null);
  assert.equal(shape(maths[0]),
    "math.md-math(mfrac(mrow(msubsup(mo[∑],mrow(mi[i],mo[=],mn[1]),mi[n]),msub(mi[c],mi[i]),msub(mi[g],mi[i])),mrow(mo[∑],msub(mi[c],mi[i]))),mo[≥],mn[2.0])");
  assert.equal(shape(maths[1]), "math.md-math(msup(mi[x],mn[2]))");
  // 펼친 수식은 따로 한 줄을 차지하고, 합 기호의 범위를 위아래에 놓는다.
  // <math>에는 모양 클래스(md-block)를 붙이지 않는다. 줄을 차지하는 틀(span)이 따로 있다.
  const [block] = answer("$$\n\\text{평점} = \\sum_{i=1}^{n} \\sqrt[3]{x} \\times \\left( \\alpha + 1 \\right)\n$$");
  assert.equal(block.children[0].getAttribute("display"), "block");
  assert.equal(shape(block),
    "span.md-formula.md-block(math.md-math(mtext[평점],mo[=],munderover(mo[∑],mrow(mi[i],mo[=],mn[1]),mi[n]),mroot(mi[x],mn[3]),mo[×],mo[(],mi[α],mo[+],mn[1],mo[)]))");
  assert.equal(shape(answer("\\[ a - b \\]")[0]), "span.md-formula.md-block(math.md-math(mi[a],mo[−],mi[b]))");
  // 모르는 명령, 닫지 않은 묶음은 원문 그대로 코드 글자다.
  assert.equal(shapes(answer("가상 $\\unknowncmd{x}$ 값")), '"가상 " code.md-code[$\\unknowncmd{x}$] " 값"');
  assert.equal(shape(answer("$$ \\frac{1}{ $$")[0]), "code.md-pre.md-block[$$ \\frac{1}{ $$]");
});

test("화면은 글자를 먼저 넣고 그 위에 서식을 입힌다. 서식 묶음이 없으면 글자가 그대로 남는다", () => {
  // 서식 묶음은 chat.js보다 먼저 받는다.
  assert.ok(index.indexOf('<script src="/chat-assets/rich-text.js" defer></script>') > 0);
  // 오래된 브라우저가 모르는 문법이 하나라도 있으면 묶음 전체가 돌지 않는다.
  assert.doesNotMatch(script, /\(\?<[=!]|\.at\(|innerHTML|insertAdjacentHTML|document\.write|\beval\(/);
  assert.ok(index.indexOf("/chat-assets/rich-text.js") < index.indexOf("/chat-assets/chat.js"));
  const make = (broken = false) => {
    const node = new FakeNode("p");
    node.ownerDocument = document;
    node.classList = { add: name => { node.className = name; } };
    node.replaceChildren = (...nodes) => { if (broken) throw new Error("가상 오류"); node.own = ""; node.children = nodes; };
    node.textContent = "제1조는 **가상**입니다.";
    return node;
  };
  const painted = make();
  assert.equal(RichText.paint(painted, "answer", "제1조는 **가상**입니다."), true);
  assert.equal(shape(painted), 'p.rich(strong.md-ref[제1조],"는 ",strong("가상"),"입니다.")');
  // 그릴 것이 없거나 그리다 실패하면 넣어 둔 글자가 그대로 남는다.
  // 「제1조는 …」은 조문 제목이 아니라 문장이라서 조문으로 나누지 않는다.
  const plain = make(), failed = make(true);
  assert.equal(RichText.paint(plain, "regulation", "제1조는 **가상**입니다."), false);
  assert.equal(RichText.paint(failed, "answer", "제1조는 **가상**입니다."), false);
  for (const node of [plain, failed]) assert.equal(shape(node), "p[제1조는 **가상**입니다.]");
  // 답 자리에 조문이 그대로 오면 답도 조문으로 그린다(AI 답을 만들지 못해 서버가 첫 근거 조문을 답으로 보낼 때). 줄바꿈이 섞여 있어도 같다.
  for (const [name, sent] of [["한 줄", ARTICLE], ["여러 줄", ARTICLE.replace(/ (?=\d\. |[①-⑳])/g, "\n")], ["항으로 시작", ARTICLE.slice(ARTICLE.indexOf("②"))],
    ["항 없이 호만", "제8조(가상 휴학) 가상 휴학은 다음 각 호와 같다. <개정 2090.2.28.> 1. 가상 일반휴학 2. 가상 군휴학"],
    ["개정 표시만", "제9조(가상 후기졸업) 가상 후기졸업은 학기말에 한다. <개정 2090.2.28.>"]]) {
    const node = make();
    assert.equal(RichText.paint(node, "answer", sent), true, name);
    assert.equal(text(node.children).replace(/\s+/g, ""), sent.replace(/\s+/g, ""), name);
    assert.ok(node.children.every(child => ["reg-title", "reg-para"].includes(child.className)), name);
    assert.ok(all(node.children, child => child.className === "reg-note").length >= 1, name);
  }
  // 「제N조(제목)에 따르면 …」처럼 조문을 가리키는 문장은 답변 글이다. 조문으로 나누지 않는다.
  for (const prose of ["제7조(가상 졸업요건)에 따르면 가상 평점은 2.0 이상입니다.", "제7조에 따라 ① 가상 심사를 합니다.", "가상 답입니다. ① 첫째 ② 둘째",
    "제7조(가상 졸업요건) 제1항에 따르면 가상 평점은 2.0 이상입니다.", "제7조(가상 졸업요건) 가상 졸업은 학기말에 합니다."]) {
    const node = make();
    assert.equal(RichText.paint(node, "answer", prose), true);
    assert.equal(all(node.children, child => String(child.className).startsWith("reg-")).length, 0, prose);
    assert.equal(text(node.children), prose);
  }
  // 받는 중인 답, 다 받은 답, 멈춘 답, 저장해 둔 답, 사진 글 답과 근거 조문이 서식을 거친다. 질문 글은 거치지 않는다.
  // 묶음을 받지 못한 화면에서는 부르지 않고(?.) 글자만 남는다.
  assert.deepEqual(chat.match(/RichText\S*\((?:[^()]|\([^()]*\))*\)/g), [
    'RichText?.paint(snippet, "regulation", citation.snippet)', 'RichText?.paint(body, "answer", answer)',
    'RichText?.paint(body, "answer", message.text)', 'RichText?.paint(answerNode, "answer", answerRaw, true)',
    'RichText?.paint(answerNode, "answer", text)', 'RichText?.paint(answerNode, "answer", partial)',
  ]);
  assert.equal(chat.match(/globalThis\.RichText\?\.paint\(/g).length, 6);
  assert.match(chat, /if \(message\.role === "answer"\) globalThis\.RichText\?\.paint\(body, "answer", message\.text\);/);
  for (const line of ["answerNode.textContent = answerRaw;", "answerNode.textContent = text;", "answerNode.textContent = partial;",
    'element("blockquote", null, citation.snippet)', 'element("p", null, answer)', 'element("p", className, message.text)']) assert.ok(chat.includes(line), line);
  // 받는 중인 글은 화면 요소가 아니라 따로 모아 둔 원문에 이어 붙인다. 화면 요소의 글자에는 서식 기호가 없기 때문이다.
  assert.match(chat, /answerRaw = data\.replace \? data\.text : answerRaw \+ data\.text;/);
  assert.doesNotMatch(chat, /answerNode\??\.textContent\.trim\(\)/);
});

test("받는 중인 답은 반쯤 온 굵은 글씨·목록 기호를 글자로 보이지 않는다", () => {
  // 마지막 줄만 다듬는다: 내용 없는 목록 기호는 그리지 않고, 열린 굵은 글씨는 닫고, 줄 끝에 걸린 별 하나는 그리지 않는다.
  for (const [sent, shown] of [
    ["", ""], ["가상 답", "가상 답"], ["가상 답\n", "가상 답\n"], ["가상 답\n\n-", "가상 답\n\n"], ["가상 답\n\n- ", "가상 답\n\n"],
    ["가상 답\n\n- 가", "가상 답\n\n- 가"], ["가상\n1.", "가상\n"], ["가상\n1", "가상\n1"], ["가상\n*", "가상\n"],
    ["가상 면담 *", "가상 면담 "], ["가상 면담 **", "가상 면담 "], ["가상 면담 ** ", "가상 면담 "], ["**", ""],
    ["가상 면담 **2", "가상 면담 **2**"], ["가상 면담 **2회 ", "가상 면담 **2회**"], ["가상 면담 **2회*", "가상 면담 **2회**"],
    ["가상 면담 **2회**", "가상 면담 **2회**"], ["가상 면담 **2회** 이상 *", "가상 면담 **2회** 이상 "],
    // 닫힌 기울임과 별표 목록 기호는 그대로 둔다.
    ["가 *기울임*", "가 *기울임*"], ["* 가상 별표 항목", "* 가상 별표 항목"],
    // 앞줄은 건드리지 않는다.
    ["가상 **열린 줄\n- 가상 **2", "가상 **열린 줄\n- 가상 **2**"],
  ]) assert.equal(RichText.pending(sent), shown, JSON.stringify(sent));

  const make = raw => {
    const node = new FakeNode("p");
    node.ownerDocument = document;
    node.classList = { add: name => { node.className = name; } };
    node.replaceChildren = (...nodes) => { node.own = ""; node.children = nodes; };
    node.textContent = raw;
    return node;
  };
  // 한 글자씩 받아도 별표가 화면에 글자로 나타나지 않고, 굵은 글씨는 열리자마자 굵게 보인다.
  const full = "제3조에 따르면 가상 조건은 다음과 같습니다.\n\n- 가상 면담 **2회** 이상\n- 가상 학점 **12학점** 이상";
  for (let cut = 1; cut <= full.length; cut += 1) {
    const raw = full.slice(0, cut), node = make(raw);
    assert.equal(RichText.paint(node, "answer", raw, true), true, JSON.stringify(raw));
    assert.doesNotMatch(node.textContent, /\*/, JSON.stringify(raw));
    const items = all(node.children, child => child.className === "md-item");
    assert.ok(items.every(item => item.textContent.replace(/^[•\s]+/, "") !== ""), JSON.stringify(raw));
    if (raw.endsWith("**2")) assert.equal(all(node.children, child => child.tag === "strong" && child.className === "").map(child => child.textContent).join(), "2");
  }
  // 다 받은 답과 조문은 다듬지 않는다. 넷째 값이 없으면 닫히지 않은 기호는 글자로 남는다.
  const whole = make(full), strict = make("가상 면담 **2"), article = make(ARTICLE);
  RichText.paint(whole, "answer", full, true);
  const done = make(full);
  RichText.paint(done, "answer", full);
  assert.equal(shape(whole), shape(done));
  RichText.paint(strict, "answer", "가상 면담 **2");
  assert.equal(strict.textContent, "가상 면담 **2");
  RichText.paint(article, "regulation", ARTICLE, true);
  const plainArticle = make(ARTICLE);
  RichText.paint(plainArticle, "regulation", ARTICLE);
  assert.equal(shape(article), shape(plainArticle));
  // 그리다 실패하면 다듬은 글이 아니라 받은 원문이 남는다.
  const failed = make("가상 면담 **2");
  failed.replaceChildren = () => { throw new Error("가상 오류"); };
  assert.equal(RichText.paint(failed, "answer", "가상 면담 **2", true), false);
  assert.equal(failed.textContent, "가상 면담 **2");
  // 받는 중인 답만 이렇게 그린다. 다 받은 답·멈춘 답·저장한 답은 원문 그대로 그린다.
  assert.equal(chat.match(/RichText\?\.paint\([^;]*, true\);/g).length, 1);
  assert.ok(chat.includes('globalThis.RichText?.paint(answerNode, "answer", answerRaw, true);'));
});

test("서식 요소의 모양: 색은 변수만 쓰고 움직임은 더하지 않는다", () => {
  const start = css.indexOf("/* 답변 서식과 조문 나눠 보이기");
  const section = css.slice(start, css.indexOf("/* 질문 수정·다시 답하기와 답변 버전 (#140).", start));
  assert.ok(start > 0 && section.length > 200);
  // 조 번호(「제23조」)는 좁은 화면의 줄 끝에서 「제」와 숫자가 갈라지지 않는다.
  assert.match(css, /\.md-ref \{[^}]*white-space: nowrap;[^}]*\}/);
  for (const selector of [".md-block", ".md-list", ".md-item", ".md-mark", ".md-table", ".md-cell", ".md-pre", ".md-code", ".md-quote", ".md-ref", ".md-math",
    ".reg-title", ".reg-para", ".reg-item", ".reg-items", ".reg-mark", ".reg-note"]) assert.ok(section.includes(selector), selector);
  assert.doesNotMatch(section, /#[0-9a-f]{3,8}\b|rgba?\(|transition|animation/i);
  assert.match(section, /\.reg-note \{[^}]*color: var\(--muted\);[^}]*font-size: \.8em;/);
  assert.match(section, /\.md-table-wrap, \.md-pre, \.md-formula \{[^}]*overflow-x: auto;/);
  // <math>의 display를 바꾸는 규칙은 두지 않는다. 바꾸면 분수와 첨자가 풀린다.
  assert.doesNotMatch(section, /^[^\n{]*math[^\n{]*\{[^}\n]*display/m);
});
