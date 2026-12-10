// 답변 글과 규정 조문에 서식을 입히는 묶음(저장소 소유자 요청, 2026-12-10: 한 덩어리 글은 눈에 들어오지 않는다).
// 글을 받아 화면 요소의 목록을 돌려준다. 그릴 것이 없으면 null을 돌려주고, 그때 화면은 넣어 둔 글자를 그대로 보인다.
// - RichText.paint(요소, "answer" | "regulation", 글, 받는 중): 글자가 이미 들어 있는 요소 위에 서식을 입힌다.
//   그릴 것이 없거나 그리다 실패하면 넣어 둔 글자를 그대로 둔다. chat.js는 이 함수만 부른다.
//   받는 중인 답(넷째 값이 true)은 RichText.pending으로 끝을 다듬어 그린다. 반쯤 온 「**」가 글자로 깜박이지 않는다.
//   답 자리에 조문이 그대로 오면(AI 답을 만들지 못해 서버가 근거 조문을 답으로 보낼 때) 답도 조문으로 그린다.
// - RichText.answer(글, document): 모델이 쓴 Markdown(굵게·기울임·목록·표·제목·인용·코드)과
//   LaTeX 수식($…$, $$…$$, \(…\), \[…\])을 그린다. 「제N조」는 눈에 띄게 굵게 한다.
// - RichText.regulation(글, document): 「제N조(제목) ① … 1. … 가. … <개정 …>」처럼 한 줄로 온 조문을
//   항·호·목으로 나눠 그린다. 글자는 하나도 바꾸지 않고 줄과 들여쓰기, 개정 표시의 크기만 바꾼다.
// HTML 문자열을 만들지 않고 요소를 하나씩 만든다. 모델 글이나 조문에 태그가 섞여 있어도 글자로만 보인다.
// 답변 자리는 <p>라서 그 안에 넣을 수 있는 요소(span·strong·em·del·code·br·math)만 쓴다.
// 링크는 만들지 않는다. 누를 수 있는 링크는 서버가 준 출처 목록에서만 나오고(chat.js의 sourceLink),
// 모델이 글에 적은 주소는 「글 (주소)」처럼 글자로만 보인다.
// 목록·표·제목은 역할(role)을 붙인 span으로 만들어 화면 낭독기가 목록과 표로 읽게 한다.
(function (root) {
  "use strict";

  const MATHML = "http://www.w3.org/1998/Math/MathML";
  // 너무 긴 글이나 깊은 겹침은 그리지 않고 글자 그대로 둔다.
  const MAX_TEXT = 20000, MAX_MATH = 2000, MAX_DEPTH = 24;

  function builder(doc) {
    return {
      el(tag, className, text) {
        const node = doc.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
      },
      text: value => doc.createTextNode(value),
      math(tag, text) {
        const node = doc.createElementNS ? doc.createElementNS(MATHML, tag) : doc.createElement(tag);
        if (text !== undefined) node.textContent = text;
        return node;
      },
    };
  }

  // --- 수식: LaTeX의 자주 쓰는 부분만 MathML로 옮긴다. 모르는 명령이 있으면 던지고, 부른 쪽이 원문을 코드 글자로 보인다. ---

  const GREEK = {
    alpha: "α", beta: "β", gamma: "γ", delta: "δ", epsilon: "ε", varepsilon: "ε", zeta: "ζ", eta: "η", theta: "θ",
    iota: "ι", kappa: "κ", lambda: "λ", mu: "μ", nu: "ν", xi: "ξ", pi: "π", rho: "ρ", sigma: "σ", tau: "τ",
    upsilon: "υ", phi: "φ", varphi: "φ", chi: "χ", psi: "ψ", omega: "ω",
    Gamma: "Γ", Delta: "Δ", Theta: "Θ", Lambda: "Λ", Xi: "Ξ", Pi: "Π", Sigma: "Σ", Phi: "Φ", Psi: "Ψ", Omega: "Ω",
  };
  const OPERATORS = {
    times: "×", cdot: "⋅", div: "÷", pm: "±", mp: "∓", le: "≤", leq: "≤", ge: "≥", geq: "≥", ne: "≠", neq: "≠",
    approx: "≈", equiv: "≡", sim: "∼", to: "→", rightarrow: "→", leftarrow: "←", Rightarrow: "⇒", Leftarrow: "⇐",
    leftrightarrow: "↔", infty: "∞", ldots: "…", cdots: "⋯", dots: "…", lt: "<", gt: ">", in: "∈", notin: "∉",
    subset: "⊂", subseteq: "⊆", cup: "∪", cap: "∩", forall: "∀", exists: "∃", partial: "∂", nabla: "∇",
    circ: "∘", ast: "∗", star: "⋆", mid: "∣", parallel: "∥", angle: "∠", therefore: "∴", because: "∵",
    lfloor: "⌊", rfloor: "⌋", lceil: "⌈", rceil: "⌉", langle: "⟨", rangle: "⟩", prime: "′",
  };
  const BIG = { sum: "∑", prod: "∏", int: "∫", bigcup: "⋃", bigcap: "⋂" };
  const FUNCTIONS = new Set(["sin", "cos", "tan", "log", "ln", "exp", "max", "min", "lim", "gcd", "mod"]);
  const SPACES = { ",": "0.17em", ":": "0.22em", ";": "0.28em", "!": "0", " ": "0.33em", quad: "1em", qquad: "2em" };
  const ACCENTS = { bar: "¯", overline: "¯", hat: "^", vec: "→", tilde: "~", dot: "˙" };
  const TEXTS = new Set(["text", "textrm", "mathrm", "operatorname", "textbf", "mathbf", "textit", "mathit"]);
  const ESCAPED = "%$#&_{} ";

  function mathNodes(source, b, display) {
    if (source.length > MAX_MATH) throw new Error("long");
    let at = 0;
    const fail = () => { throw new Error("unsupported"); };
    const skip = () => { while (at < source.length && /\s/.test(source[at])) at++; };
    const group = (nodes) => {
      if (nodes.length === 1) return nodes[0];
      const row = b.math("mrow");
      row.append(...nodes);
      return row;
    };
    function braces() {
      // { … } 안의 글자를 그대로 읽는다(\text 같은 명령의 인자).
      skip();
      if (source[at] !== "{") fail();
      const end = source.indexOf("}", at);
      if (end < 0) fail();
      const value = source.slice(at + 1, end);
      if (value.includes("{")) fail();
      at = end + 1;
      return value;
    }
    function argument(depth) {
      skip();
      if (source[at] === "{") {
        at++;
        const nodes = row(depth + 1, "}");
        at++;
        return group(nodes);
      }
      return atom(depth + 1) ?? fail();
    }
    function command(depth) {
      const match = /^[A-Za-z]+/.exec(source.slice(at));
      const name = match ? match[0] : source[at] ?? fail();
      at += name.length;
      if (name === "frac" || name === "dfrac" || name === "tfrac") {
        const node = b.math("mfrac");
        node.append(argument(depth), argument(depth));
        return node;
      }
      if (name === "sqrt") {
        skip();
        if (source[at] === "[") {
          const end = source.indexOf("]", at);
          if (end < 0) fail();
          const index = mathNodes(source.slice(at + 1, end), b, false);
          at = end + 1;
          const node = b.math("mroot");
          node.append(argument(depth), group(index));
          return node;
        }
        const node = b.math("msqrt");
        node.append(argument(depth));
        return node;
      }
      if (TEXTS.has(name)) {
        const value = braces();
        if (name === "mathbf" || name === "textbf") {
          const node = b.math("mi", value);
          node.setAttribute("mathvariant", "bold");
          return node;
        }
        return b.math(name === "operatorname" ? "mi" : "mtext", value);
      }
      if (name === "left" || name === "right") {
        skip();
        let fence = source[at] ?? fail();
        at++;
        if (fence === "\\") {
          const word = /^[A-Za-z]+|^./.exec(source.slice(at))[0];
          at += word.length;
          fence = OPERATORS[word] ?? (ESCAPED.includes(word) ? word : fail());
        }
        return fence === "." ? b.math("mrow") : b.math("mo", fence);
      }
      if (Object.hasOwn(ACCENTS, name)) {
        const node = b.math("mover");
        const mark = b.math("mo", ACCENTS[name]);
        node.setAttribute("accent", "true");
        node.append(argument(depth), mark);
        return node;
      }
      if (Object.hasOwn(GREEK, name)) return b.math("mi", GREEK[name]);
      if (Object.hasOwn(OPERATORS, name)) return b.math("mo", OPERATORS[name]);
      if (Object.hasOwn(BIG, name)) return b.math("mo", BIG[name]);
      if (FUNCTIONS.has(name)) return b.math("mi", name);
      if (Object.hasOwn(SPACES, name)) {
        const node = b.math("mspace");
        node.setAttribute("width", SPACES[name]);
        return node;
      }
      if (ESCAPED.includes(name)) return b.math("mo", name);
      return fail();
    }
    function atom(depth) {
      if (depth > MAX_DEPTH) fail();
      skip();
      const ch = source[at];
      if (ch === undefined) return null;
      if (ch === "{") {
        at++;
        const nodes = row(depth + 1, "}");
        at++;
        return group(nodes);
      }
      if (ch === "\\") { at++; return command(depth); }
      const number = /^\d+(?:[.,]\d+)*/.exec(source.slice(at));
      if (number) { at += number[0].length; return b.math("mn", number[0]); }
      if (/[A-Za-z]/.test(ch)) { at++; return b.math("mi", ch); }
      // 한글·한자 같은 글자는 이어서 한 덩어리 글로 둔다(예: 학점, 평점).
      const words = /^[\u3131-\u318e\uac00-\ud7a3\u4e00-\u9fff]+/.exec(source.slice(at));
      if (words) { at += words[0].length; return b.math("mtext", words[0]); }
      if ("+-=<>/*()[]|,.:;!'%".includes(ch)) { at++; return b.math("mo", ch === "-" ? "−" : ch === "*" ? "∗" : ch === "'" ? "′" : ch); }
      if (ch === "~") { at++; const node = b.math("mspace"); node.setAttribute("width", "0.33em"); return node; }
      return fail();
    }
    function row(depth, until) {
      const nodes = [];
      for (;;) {
        skip();
        if (at >= source.length) { if (until) fail(); break; }
        if (source[at] === until) break;
        if (source[at] === "}" || source[at] === "^" || source[at] === "_") fail();
        let base = atom(depth);
        if (!base) break;
        let sub = null, sup = null;
        for (;;) {
          skip();
          if (source[at] === "_" && !sub) { at++; sub = argument(depth); }
          else if (source[at] === "^" && !sup) { at++; sup = argument(depth); }
          else break;
        }
        if (sub || sup) {
          // 펼친 수식의 합·곱 기호는 위아래에 범위를 놓는다.
          const stacked = display && Object.values(BIG).includes(base.textContent) && base.textContent !== BIG.int;
          const node = b.math(sub && sup ? (stacked ? "munderover" : "msubsup") : sub ? (stacked ? "munder" : "msub") : (stacked ? "mover" : "msup"));
          node.append(base, ...(sub ? [sub] : []), ...(sup ? [sup] : []));
          base = node;
        }
        nodes.push(base);
      }
      return nodes;
    }
    const nodes = row(0, null);
    if (!nodes.length) fail();
    return nodes;
  }

  // 수식 하나. 옮기지 못하면 원문(구분 기호 포함)을 코드 글자로 보인다.
  function mathElement(source, display, b, original) {
    try {
      const math = b.math("math");
      math.setAttribute("class", "md-math");
      math.append(...mathNodes(source.trim(), b, display));
      if (!display) return math;
      // 펼친 수식은 줄 하나를 차지하는 틀에 넣는다. <math>의 display를 CSS로 바꾸면 수식 배치가 깨지므로 틀에만 모양을 준다.
      math.setAttribute("display", "block");
      const frame = b.el("span", "md-formula md-block");
      frame.append(math);
      return frame;
    } catch {
      return b.el("code", display ? "md-pre md-block" : "md-code", original);
    }
  }

  // --- 글 안의 서식 ---

  const ARTICLE = /제\s?\d+조(?:의\s?\d+)?/g;
  const WORD = /[0-9A-Za-z\u3131-\u318e\uac00-\ud7a3]/;

  function inline(source, b, options, depth = 0) {
    const out = [];
    let buffer = "";
    const flush = () => {
      if (!buffer) return;
      if (options.refs && depth === 0) {
        let last = 0;
        for (const match of buffer.matchAll(ARTICLE)) {
          if (match.index > last) out.push(b.text(buffer.slice(last, match.index)));
          out.push(b.el("strong", "md-ref", match[0]));
          last = match.index + match[0].length;
        }
        if (last < buffer.length) out.push(b.text(buffer.slice(last)));
      } else out.push(b.text(buffer));
      buffer = "";
    };
    const wrap = (tag, className, text) => {
      const node = b.el(tag, className);
      node.append(...inline(text, b, options, depth + 1));
      return node;
    };
    for (let at = 0; at < source.length;) {
      const ch = source[at], next = source[at + 1];
      if (ch === "\n") { flush(); out.push(b.el("br")); at++; continue; }
      if (ch === "\\" && next === "(") {
        const end = source.indexOf("\\)", at + 2);
        if (end > at) { flush(); out.push(mathElement(source.slice(at + 2, end), false, b, source.slice(at, end + 2))); at = end + 2; continue; }
      }
      if ((ch === "\\" && next === "[") || (ch === "$" && next === "$")) {
        const close = ch === "$" ? "$$" : "\\]", end = source.indexOf(close, at + 2);
        if (end > at + 2) { flush(); out.push(mathElement(source.slice(at + 2, end), false, b, source.slice(at, end + 2))); at = end + 2; continue; }
      }
      if (ch === "\\" && next && "\\`*_{}[]()#+-.!|$~>".includes(next)) { buffer += next; at += 2; continue; }
      if (ch === "`") {
        const end = source.indexOf("`", at + 1);
        if (end > at + 1) { flush(); out.push(b.el("code", "md-code", source.slice(at + 1, end))); at = end + 1; continue; }
      }
      if (ch === "$" && next && next !== "$" && !/\s/.test(next)) {
        // 닫는 $ 앞은 빈칸이 아니고 뒤는 숫자가 아니어야 한다. 「$100, $200」 같은 금액을 수식으로 보지 않는다.
        let end = -1;
        for (let k = at + 2; k < source.length && source[k] !== "\n"; k++) {
          if (source[k] === "$" && source[k - 1] !== "\\" && !/\s/.test(source[k - 1]) && !/\d/.test(source[k + 1] ?? "")) { end = k; break; }
        }
        if (end > 0) { flush(); out.push(mathElement(source.slice(at + 1, end), false, b, source.slice(at, end + 1))); at = end + 1; continue; }
      }
      if (depth < MAX_DEPTH && (ch === "*" || ch === "_" || ch === "~")) {
        const mark = next === ch ? ch + ch : ch === "~" ? "" : ch;
        const before = source[at - 1] ?? " ", open = source[at + mark.length];
        // 밑줄은 낱말 가운데(snake_case)에서는 서식이 아니다.
        const allowed = mark && open !== undefined && !/\s/.test(open) && (ch !== "_" || !WORD.test(before));
        if (allowed) {
          let end = -1;
          for (let k = at + mark.length + 1; k <= source.length - mark.length; k++) {
            if (source.startsWith(mark, k) && !/\s/.test(source[k - 1]) && source[k - 1] !== "\\" &&
                (mark.length === 2 || source[k + 1] !== ch) && (ch !== "_" || !WORD.test(source[k + mark.length] ?? " "))) { end = k; break; }
            if (source[k] === "\n" && source[k + 1] === "\n") break;
          }
          if (end > 0) {
            flush();
            out.push(wrap(mark.length === 2 ? (ch === "~" ? "del" : "strong") : "em", null, source.slice(at + mark.length, end)));
            at = end + mark.length;
            continue;
          }
        }
      }
      if (ch === "[") {
        const match = /^\[([^\]\n]{1,300})\]\(([^)\s]{1,2000})\)/.exec(source.slice(at));
        if (match) {
          // 누를 수 있는 링크로 만들지 않는다. https 주소만 글 뒤에 글자로 붙이고, 다른 주소는 버린다.
          flush();
          out.push(...inline(match[1], b, options, depth + 1));
          if (/^https:\/\/[^\s<>"'\\]+$/i.test(match[2]) && match[2] !== match[1]) out.push(b.text(` (${match[2]})`));
          at += match[0].length;
          continue;
        }
      }
      buffer += ch;
      at++;
    }
    flush();
    return out;
  }

  // --- 줄 단위 서식 ---

  const LIST_ITEM = /^(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)$/;
  const TABLE_RULE = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$/;
  // 표의 한 줄을 칸으로 나눈다. 「\|」는 칸을 나누지 않는 글자다.
  function cells(line) {
    const out = [""];
    const body = line.trim().replace(/^\|/, "").replace(/\|$/, "");
    for (let at = 0; at < body.length; at++) {
      if (body[at] === "\\" && body[at + 1] === "|") { out[out.length - 1] += "|"; at++; }
      else if (body[at] === "|") out.push("");
      else out[out.length - 1] += body[at];
    }
    return out.map(cell => cell.trim());
  }

  function answer(text, doc) {
    if (typeof text !== "string" || !text.trim() || text.length > MAX_TEXT) return null;
    const b = builder(doc), options = { refs: true };
    const lines = text.replace(/\r\n?/g, "\n").split("\n");
    const blocks = [];
    let paragraph = [];
    const block = (className, nodes, role) => {
      const node = b.el("span", `${className} md-block`);
      if (role) node.setAttribute("role", role);
      node.append(...nodes);
      blocks.push(node);
      return node;
    };
    const flush = () => {
      if (paragraph.length) blocks.push({ paragraph: inline(paragraph.join("\n"), b, options) });
      paragraph = [];
    };
    function list(items) {
      // 들여쓴 항목은 바로 앞 항목 아래에 겹친다. 번호는 원문에 적힌 대로 보인다.
      const ordered = /\d/.test(items[0].mark);
      const node = b.el("span", "md-list");
      node.setAttribute("role", "list");
      const base = items[0].indent;
      for (let at = 0; at < items.length;) {
        const item = items[at++];
        const row = b.el("span", "md-item");
        row.setAttribute("role", "listitem");
        const mark = b.el("span", "md-mark", ordered ? item.mark : "•");
        if (!ordered) mark.setAttribute("aria-hidden", "true");
        const body = b.el("span", "md-body");
        body.append(...inline(item.text, b, options));
        const nested = [];
        while (at < items.length && items[at].indent > base + 1) nested.push(items[at++]);
        if (nested.length) body.append(list(nested));
        row.append(mark, body);
        node.append(row);
      }
      return node;
    }
    for (let at = 0; at < lines.length;) {
      const line = lines[at];
      if (/^\s*```/.test(line)) {
        flush();
        const body = [];
        for (at++; at < lines.length && !/^\s*```\s*$/.test(lines[at]); at++) body.push(lines[at]);
        at++;
        blocks.push(b.el("code", "md-pre md-block", body.join("\n")));
        continue;
      }
      const opener = /^\s*(\$\$|\\\[)/.exec(line);
      if (opener) {
        const close = opener[1] === "$$" ? "$$" : "\\]";
        let body = line.slice(line.indexOf(opener[1]) + opener[1].length), end = at, found = body.indexOf(close);
        while (found < 0 && end + 1 < lines.length) { body += "\n" + lines[++end]; found = body.indexOf(close); }
        if (found >= 0 && !body.slice(found + close.length).trim()) {
          flush();
          const source = body.slice(0, found);
          blocks.push(mathElement(source.replace(/\n/g, " "), true, b, opener[1] + source + close));
          at = end + 1;
          continue;
        }
      }
      if (!line.trim()) { flush(); at++; continue; }
      const heading = /^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/.exec(line);
      if (heading) {
        flush();
        const node = block(`md-h md-h${heading[1].length}`, inline(heading[2], b, options), "heading");
        node.setAttribute("aria-level", String(Math.min(6, heading[1].length + 2)));
        at++;
        continue;
      }
      if (/^\s{0,3}([-*_])(\s*\1){2,}\s*$/.test(line)) { flush(); block("md-hr", [], "separator"); at++; continue; }
      if (line.includes("|") && TABLE_RULE.test(lines[at + 1] ?? "")) {
        flush();
        const table = b.el("span", "md-table");
        table.setAttribute("role", "table");
        const rows = [cells(line)];
        for (at += 2; at < lines.length && lines[at].includes("|") && lines[at].trim(); at++) rows.push(cells(lines[at]));
        rows.forEach((row, index) => {
          const node = b.el("span", index ? "md-row" : "md-row md-head");
          node.setAttribute("role", "row");
          for (let column = 0; column < rows[0].length; column++) {
            const cell = b.el("span", "md-cell");
            cell.setAttribute("role", index ? "cell" : "columnheader");
            cell.append(...inline(row[column] ?? "", b, options));
            node.append(cell);
          }
          table.append(node);
        });
        block("md-table-wrap", [table]);
        continue;
      }
      if (/^\s{0,3}>/.test(line)) {
        flush();
        const quoted = [];
        for (; at < lines.length && /^\s{0,3}>/.test(lines[at]); at++) quoted.push(lines[at].replace(/^\s{0,3}>\s?/, ""));
        block("md-quote", inline(quoted.join("\n"), b, options));
        continue;
      }
      if (LIST_ITEM.test(line)) {
        flush();
        const items = [];
        for (; at < lines.length; at++) {
          const match = LIST_ITEM.exec(lines[at]);
          if (match) items.push({ indent: match[1].length, mark: match[2], text: match[3] });
          else if (lines[at].trim() && /^\s+/.test(lines[at])) items[items.length - 1].text += "\n" + lines[at].trim();
          else break;
        }
        const node = list(items);
        node.className = "md-list md-block";
        blocks.push(node);
        continue;
      }
      paragraph.push(line.trim());
      at++;
    }
    flush();
    // 문단 하나뿐이면 감싸지 않고 글 안의 요소만 돌려준다. 여럿이면 문단마다 줄을 나눈다.
    if (blocks.length === 1 && blocks[0].paragraph) return blocks[0].paragraph;
    return blocks.map(item => {
      if (!item.paragraph) return item;
      const node = b.el("span", "md-p md-block");
      node.append(...item.paragraph);
      return node;
    });
  }

  // --- 규정 조문 ---

  const CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳";
  const SYLLABLES = "가나다라마바사아자차카타파하";
  // 조문 제목. 「제N조(제목)」이거나, 괄호가 없으면 바로 뒤에 항 번호나 「삭제」가 와야 한다.
  // 「제3조에 따라 …」처럼 문장 가운데서 시작한 글의 첫 낱말을 제목으로 보지 않는다.
  const TITLE = /^\s*(제\s?\d+조(?:의\s?\d+)?(?:\s*\([^)\n]{1,80}\)|(?=\s+(?:[①-⑳]|삭제))))\s*/;
  // 개정·신설 표시. 날짜가 들어 있는 꺾쇠만 본다(예: <개정 2025.2.7.>, <신설 2022.11.21.>).
  const NOTE = /<[^<>\n]{0,40}?\d{4}\.\s?\d{1,2}\.\s?\d{1,2}\.?[^<>\n]{0,400}>/g;
  const MARKER = /(^|\s)(?:([①-⑳])|(\d{1,2})\.(?!\d)|([가-하])\.(?=\s))/g;

  // 조문을 나눈 틀을 돌려준다. 나눌 것이 없으면 null. 화면 없이도 검사할 수 있게 요소는 만들지 않는다.
  function regulationTree(text) {
    if (typeof text !== "string" || !text.trim() || text.length > MAX_TEXT) return null;
    const title = TITLE.exec(text);
    const body = title ? text.slice(title[0].length) : text.trim();
    const paragraphs = [];
    let paragraph = null, item = null, sub = null, found = Boolean(title);
    const target = () => sub ?? item ?? paragraph ?? (paragraph = add(paragraphs, { mark: "", parts: [], items: [] }));
    function add(list, node) { list.push(node); return node; }
    const write = (value, note) => {
      const parts = target().parts, last = parts[parts.length - 1];
      if (!note && last && !last.note) last.text += value;
      else parts.push(note ? { note: true, text: value } : { text: value });
    };
    function words(value) {
      let last = 0;
      MARKER.lastIndex = 0;
      for (let match; (match = MARKER.exec(value));) {
        const [whole, lead, circled, number, syllable] = match;
        const start = match.index + lead.length;
        let open = null;
        if (circled) open = () => { paragraph = add(paragraphs, { mark: circled, parts: [], items: [] }); item = sub = null; };
        // 호 번호는 1부터 차례로 이어져야 하고 뒤에 글이 있어야 한다. 「2021. 3. 1.」 같은 날짜의 숫자는 번호가 아니다.
        else if (number && Number(number) === ((paragraph ?? target()).items.length + 1) && value.slice(match.index + whole.length).trim() &&
                 !/\d\.\s*$/.test(value.slice(0, start))) {
          open = () => { item = add(paragraph.items, { mark: `${number}.`, parts: [], items: [] }); sub = null; };
        } else if (syllable && item && syllable === SYLLABLES[item.items.length]) {
          open = () => { sub = add(item.items, { mark: `${syllable}.`, parts: [] }); };
        }
        if (!open) continue;
        const before = value.slice(last, start);
        if (before.trim()) write(before);
        open();
        found = true;
        last = match.index + whole.length;
      }
      const rest = value.slice(last);
      if (rest.trim()) write(rest);
    }
    let last = 0;
    for (const match of body.matchAll(NOTE)) {
      words(body.slice(last, match.index));
      write(match[0], true);
      found = true;
      last = match.index + match[0].length;
    }
    words(body.slice(last));
    if (!found) return null;
    const tidy = node => {
      node.parts.forEach((part, index) => { part.text = part.note ? part.text : part.text.replace(/\s+/g, " "); if (!part.note && index === 0) part.text = part.text.trimStart(); });
      const tail = node.parts[node.parts.length - 1];
      if (tail && !tail.note) tail.text = tail.text.trimEnd();
      node.parts = node.parts.filter(part => part.text);
      node.items?.forEach(tidy);
    };
    paragraphs.forEach(tidy);
    return { title: title ? title[1].trim() : "", paragraphs };
  }

  function regulation(text, doc) {
    const tree = regulationTree(text);
    if (!tree) return null;
    const b = builder(doc);
    const line = (className, node) => {
      const row = b.el("span", className);
      if (node.mark) row.append(b.el("span", "reg-mark", node.mark));
      const body = b.el("span", "reg-body");
      for (const part of node.parts) {
        if (part.note) body.append(b.text(" "), b.el("span", "reg-note", part.text));
        else body.append(b.text(part.text));
      }
      row.append(body);
      if (node.items?.length) {
        const list = b.el("span", "reg-items");
        list.setAttribute("role", "list");
        for (const child of node.items) {
          const entry = line("reg-item", child);
          entry.setAttribute("role", "listitem");
          list.append(entry);
        }
        (className === "reg-para" ? row : body).append(list);
      }
      return row;
    };
    const out = [];
    if (tree.title) out.push(b.el("strong", "reg-title", tree.title));
    for (const paragraph of tree.paragraphs) out.push(line("reg-para", paragraph));
    return out;
  }

  // 답 자리에 조문이 그대로 왔는지 본다. AI 답을 만들지 못하면 서버가 첫 근거 조문을 답으로 보낸다.
  // 항 번호(①)로 시작하는 글, 또는 「제N조(제목)」 뒤에 빈칸이 오고 그 안에 항 번호·둘 이상의 호·개정 표시가 있는 글만 조문으로 본다.
  // 「제N조(제목)에 따르면 …」, 「제N조(제목) 제1항에 따르면 …」 같은 문장은 답변 글이다.
  function articleLike(text) {
    if (typeof text !== "string") return false;
    const title = TITLE.exec(text);
    if (!title) return /^\s*[①-⑳]/.test(text);
    if (!/\s$/.test(title[0])) return false;
    const tree = regulationTree(text);
    return Boolean(tree) && tree.paragraphs.some(paragraph => paragraph.mark || paragraph.items.length > 1 || paragraph.parts.some(part => part.note));
  }

  // 받는 중인 답의 마지막 줄은 서식 기호가 반쯤만 온 상태일 수 있다. 그대로 그리면 「**」나 「-」가 글자로 보였다가 사라진다.
  // 마지막 줄만 고쳐서 돌려준다. 원문은 바꾸지 않으며, 다 받은 답은 이 함수를 거치지 않는다.
  // - 내용이 아직 없는 목록 기호(「-」「1.」)만 있는 줄은 그리지 않는다.
  // - 열린 채인 굵은 글씨는 닫아서 그린다. 여는 기호만 왔으면 기호를 그리지 않는다.
  // - 줄 끝에 걸린 별 하나(「**」의 앞 절반)는 그리지 않는다.
  function pending(text) {
    const start = text.lastIndexOf("\n") + 1;
    let line = text.slice(start);
    if (/^[ \t]*(?:[-*+]|\d{1,2}[.)])?[ \t]*$/.test(line)) return text.slice(0, start);
    if ((line.match(/\*\*/g) ?? []).length % 2 === 1) {
      // 닫는 기호의 앞 절반과 끝 공백을 떼고 닫는다. 닫는 기호 앞에 공백이 있으면 굵은 글씨로 읽히지 않기 때문이다.
      const body = line.endsWith("**") ? line : line.replace(/\*$/, "").replace(/[ \t]+$/, "");
      line = body.endsWith("**") ? body.slice(0, -2) : body + "**";
    } else if ((line.replace(/\*\*/g, "").match(/\*/g) ?? []).length % 2 === 1) line = line.replace(/([^*])\*$/, "$1");
    return text.slice(0, start) + line;
  }

  function paint(node, kind, text, receiving = false) {
    try {
      const doc = node.ownerDocument;
      const shown = receiving && kind === "answer" ? pending(text) : text;
      const article = kind === "regulation" || articleLike(shown) ? regulation(shown, doc) : null;
      const parts = article ?? (kind === "regulation" ? null : answer(shown, doc));
      if (!parts) return false;
      node.replaceChildren(...parts);
      node.classList.add("rich");
      return true;
    } catch {
      node.textContent = text;
      return false;
    }
  }

  root.RichText = { answer, regulation, regulationTree, paint, pending };
})(typeof globalThis !== "undefined" ? globalThis : this);
