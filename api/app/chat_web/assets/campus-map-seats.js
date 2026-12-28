// 캠퍼스 지도 말풍선의 자리 고르기(campus-map.js가 부른다). 화면(DOM)도 지도도 모르고 숫자만 받는 계산이다.
//
// 말풍선은 어느 때나 이름을 다 적는다. 자리가 모자란다고 숫자만 남기지 않는다. 이 계산은 말풍선을 숨기지도 않는다(겹친 말풍선을 잠깐 내리는 일은
// campus-map.js의 arrange와 giveWay가 한다). 그래서 "앉을 수 있는가"가 아니라 "얼마나 불편한가"를 점수로 매겨 가장 편한 배치를 고른다. 불편한 순서: 다른 말풍선이나 지도 단추와 겹친다 > 줄기끼리 엇갈리거나
// 줄기가 남의 말풍선을 가로지른다 > 남의 건물을 가린다 > 말풍선 사이가 좁다 > 건물에서 멀다.
//
// bubbles: [{ x, y, w, h, now }] — 건물 위의 점(x, y)과 말풍선의 크기, now는 지금 앉은 자리({ dx, dy }, 없으면 null). 앞에 있을수록 먼저 고른다.
// area: { w, h, edge: [왼쪽, 위, 오른쪽, 아래], blocks: [[x, y, 폭, 높이], …] } — 지도의 크기, 가장자리에서 띄울 px, 가리면 안 되는 것.
// plan: { gap: 말풍선 사이에 두고 싶은 px, tries: 순서를 바꿔 다시 골라 보는 횟수, most: 아직 겹친 말풍선이 있으면 여기까지 더 골라 본다,
//         calm: 지금 자리를 지키려는 정도(0이면 상관하지 않는다),
//         reach: 지금 자리에서 옮겨 갈 수 있는 가장 먼 거리(px, 0이면 한도가 없다), way: 옮겨 가는 길에 다른 말풍선을 하나 지나갈 때마다의 불편함 }
// 돌려주는 것: 같은 순서의 [{ dx, dy, hits }] — 점에서 말풍선 한가운데까지의 거리와, 그래도 겹친 다른 말풍선의 수.
//
// 같은 값을 넣으면 늘 같은 배치가 나온다(무작위 대신 정해진 수열을 쓴다).

// 줄기가 말풍선에 닿는 점. 위나 아래에 앉으면 가장자리의 가까운 곳(모서리에서는 조금 안쪽), 옆에 앉으면 옆면에서 점과 같은 높이다.
// 모서리에서 물러나는 폭(inset)은 점이 말풍선의 높이에 가까워질수록 준다. 그래야 말풍선이 옆으로 돌아 내려갈 때 줄기 끝이 튀지 않는다.
function bubbleStemEnd(x, y, left, top, w, h) {
  if (y > top && y < top + h) return [x < left ? left : x > left + w ? left + w : x, y];
  const inset = Math.min(12, w / 2, y <= top ? top - y : y - top - h);
  return [Math.max(left + inset, Math.min(left + w - inset, x)), y <= top ? top : top + h];
}

function seatBubbles(bubbles, area, plan) {
  // 건물 위로 띄우는 높이, 옆으로 비키는 정도(말풍선 폭의 비율), 옆자리와 아래 자리까지의 거리(px).
  const RISES = [14, 40, 68, 98, 130, 166], SIDEWAYS = [0, -0.34, 0.34, -0.7, 0.7, -1.05, 1.05], BESIDE = [18, 46], DROPS = [18, 46, 78];
  const [edgeLeft, edgeTop, edgeRight, edgeBottom] = area.edge;
  const within = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  // 두 네모 사이의 px. 겹치면 0보다 작고, 그 크기가 겹친 깊이다. 네모는 [왼쪽, 위, 오른쪽, 아래]다.
  const apart = (a, b) => Math.max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3]);
  // 선분이 네모를 지나는가. 선분의 어느 부분이 네모의 가로·세로 범위에 함께 드는지로 가린다.
  function crosses(line, box) {
    let from = 0, to = 1;
    for (let axis = 0; axis < 2; axis++) {
      const start = line[axis], run = line[axis + 2] - start, lo = box[axis], hi = box[axis + 2];
      if (Math.abs(run) < 1e-9) { if (start <= lo || start >= hi) return false; continue; }
      const a = (lo - start) / run, b = (hi - start) / run;
      from = Math.max(from, Math.min(a, b)); to = Math.min(to, Math.max(a, b));
      if (from >= to) return false;
    }
    return true;
  }
  const side = (l, x, y) => (l[2] - l[0]) * (y - l[1]) - (l[3] - l[1]) * (x - l[0]);
  const tangled = (a, b) => side(a, b[0], b[1]) * side(a, b[2], b[3]) < 0 && side(b, a[0], a[1]) * side(b, a[2], a[3]) < 0;
  const grown = (box, by) => [box[0] - by, box[1] - by, box[2] + by, box[3] + by];
  const blocks = area.blocks.map(([x, y, w, h]) => grown([x, y, x + w, y + h], 6));

  // 말풍선 하나가 앉아 볼 자리들과, 그 자리 자체의 불편함(own).
  function options(bubble, index) {
    const { x, y, w, h, now } = bubble, list = [], taken = new Set();
    const add = (dx, dy, taste) => {
      // 지도 가장자리를 넘는 자리는 안쪽으로 당긴다. 당긴 자리가 앞의 것과 같으면 더하지 않는다.
      const left = within(x + dx - w / 2, edgeLeft, area.w - edgeRight - w), top = within(y + dy - h / 2, edgeTop, area.h - edgeBottom - h);
      const name = `${Math.round(left)},${Math.round(top)}`;
      if (taken.has(name)) return;
      taken.add(name);
      const box = [left, top, left + w, top + h], [px, py] = bubbleStemEnd(x, y, left, top, w, h), length = Math.hypot(px - x, py - y);
      let own = taste + length * 0.03 + Math.max(0, length - 90) * 0.03;
      if (length < 8) own += 30; // 제 건물을 가린다
      for (const block of blocks) if (apart(box, block) < 0) own += 300; else if (crosses([x, y, px, py], block)) own += 20;
      bubbles.forEach((other, i) => { if (i !== index && apart(box, [other.x - 5, other.y - 5, other.x + 5, other.y + 5]) < 0) own += 6; });
      const at = { dx: left + w / 2 - x, dy: top + h / 2 - y };
      if (plan.calm && now) {
        const far = Math.hypot(at.dx - now.dx, at.dy - now.dy);
        if (plan.reach && far > plan.reach && list.length) return;
        if (far > 1.5) {
          own += plan.calm * (1 + far * 0.02);
          // 옮겨 가는 길에 다른 말풍선을 되도록 지나가지 않는다.
          const way = [x + now.dx, y + now.dy, x + at.dx, y + at.dy];
          bubbles.forEach((other, i) => {
            if (i === index || !other.now) return;
            const ox = other.x + other.now.dx, oy = other.y + other.now.dy, rx = (other.w + w) / 2, ry = (other.h + h) / 2;
            if (crosses(way, [ox - rx, oy - ry, ox + rx, oy + ry])) own += plan.way;
          });
        }
      }
      // around는 말풍선을 4px 넓힌 네모, reach는 말풍선과 줄기를 함께 감싼 네모다. reach가 떨어져 있으면 줄기는 따질 것도 없다.
      const around = grown(box, 4);
      list.push({ ...at, box, around, reach: [Math.min(around[0], x), Math.min(around[1], y), Math.max(around[2], x), Math.max(around[3], y)], line: [x, y, px, py], own });
    };
    if (now) add(now.dx, now.dy, 0.1);
    for (const rise of RISES) for (const lean of SIDEWAYS) add(lean * w, -rise - h / 2, Math.abs(lean) * 0.9);
    for (const reach of BESIDE) for (const lean of [-1, 1]) add(lean * (reach + w / 2), 0, 0.9);
    for (const drop of DROPS) for (const lean of SIDEWAYS.slice(0, 5)) add(lean * w, drop + h / 2, 1.4 + Math.abs(lean) * 0.9);
    return list;
  }
  // 단추나 알림 줄을 덮는 자리는, 덮지 않는 자리가 하나라도 있으면 보지 않는다. 지금 자리(맨 앞)는 어느 때나 남긴다.
  const lists = bubbles.map((bubble, i) => { const list = options(bubble, i), free = list.filter((seat, a) => seat.own < 300 || (a === 0 && bubble.now)); return free.length ? free : list; });

  // 두 자리를 함께 쓸 때의 불편함.
  function clash(a, b) {
    const between = apart(a.box, b.box);
    // 8px보다 가까우면 줄기가 조금 엇갈리는 것보다 불편하고, 겹치면 무엇보다 불편하다.
    let cost = between < 0 ? 84 - between : 14 * Math.max(0, 1 - between / 8);
    if (between >= 0 && between < plan.gap) cost += 7 * (1 - between / plan.gap) ** 2 + 10 * Math.max(0, 1 - between / (plan.gap * 0.6)) ** 2;
    if (between < plan.gap * 2) cost += 0.8 * (1 - Math.max(between, 0) / (plan.gap * 2)) ** 2;
    if (apart(a.reach, b.reach) >= 0) return cost;
    if (crosses(a.line, b.around)) cost += 14;
    if (crosses(b.line, a.around)) cost += 14;
    if (tangled(a.line, b.line)) cost += 16;
    return cost;
  }
  // 자리마다 번호를 매기고(first[i] + a), 한 번 따진 두 자리의 불편함은 적어 둔다. 아직 따지지 않은 칸은 -1이다.
  const first = []; let count = 0;
  for (const list of lists) { first.push(count); count += list.length; }
  const own = Float32Array.from(lists.flat(), seat => seat.own), known = new Float32Array(count * count).fill(-1);
  const meet = (i, a, j, b) => { const p = first[i] + a, q = first[j] + b; return known[p * count + q] = known[q * count + p] = clash(lists[i][a], lists[j][b]); };
  // 말풍선 i를 a번 자리에 앉혔을 때, 다른 말풍선이 chosen대로 앉아 있으면 얼마나 불편한가. 아직 앉지 않은 말풍선(-1)은 세지 않는다.
  function costOf(i, a, chosen) {
    const row = (first[i] + a) * count;
    let cost = own[first[i] + a];
    for (let j = 0; j < chosen.length; j++) {
      if (j === i || chosen[j] < 0) continue;
      const seen = known[row + first[j] + chosen[j]];
      cost += seen < 0 ? meet(i, a, j, chosen[j]) : seen;
    }
    return cost;
  }
  function pick(i, chosen) {
    let best = 0, least = Infinity;
    for (let a = 0; a < lists[i].length; a++) { const cost = costOf(i, a, chosen); if (cost < least - 1e-4) { least = cost; best = a; } }
    return [best, least];
  }
  // 배치 전체의 불편함. 두 자리의 불편함은 양쪽에서 한 번씩 세므로 반만 더한다.
  const whole = chosen => chosen.reduce((sum, a, i) => sum + (costOf(i, a, chosen) + own[first[i] + a]) / 2, 0);

  // 정한 순서대로 하나씩 앉힌 다음, 더 편해지는 자리가 없을 때까지 하나씩 옮겨 앉힌다.
  function settle(chosen, order) {
    for (const i of order) if (chosen[i] < 0) chosen[i] = pick(i, chosen)[0];
    for (let round = 0; round < 12; round++) {
      let moved = false;
      for (const i of order) {
        const [best, least] = pick(i, chosen);
        if (best !== chosen[i] && least < costOf(i, chosen[i], chosen) - 1e-4) { chosen[i] = best; moved = true; }
      }
      if (!moved) break;
    }
    return chosen;
  }
  const order = bubbles.map((_, i) => i);
  // 지금 자리를 지키는 때에는 모두 제자리에 앉은 데서 시작한다. 그래야 겹친 것만 비킨다.
  let best = settle(bubbles.map(bubble => (plan.calm && bubble.now ? 0 : -1)), order), least = whole(best), seed = 20261227;
  const random = () => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return seed / 4294967296; };
  const touching = chosen => chosen.some((a, i) => chosen.some((b, j) => j > i && apart(lists[i][a].box, lists[j][b].box) < 0));
  for (let turn = 1; turn < plan.tries || (turn < plan.most && touching(best)); turn++) {
    const mixed = [...order];
    for (let i = mixed.length - 1; i > 0; i--) { const j = Math.floor(random() * (i + 1)); [mixed[i], mixed[j]] = [mixed[j], mixed[i]]; }
    // 반은 처음부터 다시 앉히고, 반은 지금까지 가장 편한 배치에서 몇 자리만 비우고 다시 앉힌다.
    const chosen = settle(turn % 2 ? bubbles.map(() => -1) : best.map(a => (random() < 0.4 ? -1 : a)), mixed), cost = whole(chosen);
    if (cost < least - 1e-4) { least = cost; best = chosen; }
  }
  // 그래도 겹친 것이 남으면(좁은 화면에서 건물이 한쪽에 몰린 때) 지도 전체를 훑어 빈자리에 앉힌다. 건물에서 멀어도 줄기가 이어 주므로 겹쳐서 못 읽는 것보다 낫다.
  // 거의 닿은 것(4px 안쪽)은 지금보다 많이 멀어지지 않는 빈자리가 있을 때만 옮긴다. 옮겨 갈 거리에 한도가 있는 동안(손으로 돌리는 중)에는 하지 않는다.
  const seats = best.map((a, i) => lists[i][a]);
  const closer = (i, px) => seats.filter((seat, j) => j !== i && apart(seats[i].box, seat.box) < px).length, hits = i => closer(i, 0);
  const uneasy = ({ line, around }, i) => { const length = Math.hypot(line[2] - line[0], line[3] - line[1]); return length + (length < 8 ? 60 : 0) + seats.reduce((sum, seat, j) => sum + (j === i ? 0 : 90 * crosses(line, seat.around) + 90 * crosses(seat.line, around) + 200 * tangled(line, seat.line)), 0); };
  function emptySpot({ x, y, w, h }, i) {
    let found = null, near = Infinity;
    for (let top = edgeTop; top <= area.h - edgeBottom - h; top += 6) for (let left = edgeLeft; left <= area.w - edgeRight - w; left += 6) {
      const box = [left, top, left + w, top + h], around = grown(box, 4);
      if (blocks.some(block => apart(box, block) < 0) || seats.some((seat, j) => j !== i && apart(around, seat.box) < 0)) continue;
      const seat = { dx: left + w / 2 - x, dy: top + h / 2 - y, box, around, line: [x, y, ...bubbleStemEnd(x, y, left, top, w, h)] }, cost = uneasy(seat, i);
      if (cost < near) { near = cost; found = seat; }
    }
    return found && (hits(i) || near < uneasy(seats[i], i) + 20) ? found : seats[i];
  }
  if (!plan.reach) bubbles.forEach((bubble, i) => { if (closer(i, 4)) seats[i] = emptySpot(bubble, i); });
  return seats.map(({ dx, dy }, i) => ({ dx, dy, hits: hits(i) }));
}
