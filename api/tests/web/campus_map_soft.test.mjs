// 그래픽 기능(WebGL) 없이 캠퍼스 지도를 그리는 계산(campus-map-soft.js). 화면도 지도 자료도 쓰지 않고, 작은 도형을 그려 화소 값을 본다.
// 언제 이 계산으로 그리는지는 campus_map.test.mjs가 본다. 실제 지도에서 WebGL로 그린 것과 견준 결과는 web/docs/UI_NOTES.md에 있다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const source = readFileSync(new URL("../../app/chat_web/assets/campus-map-soft.js", import.meta.url), "utf8");
const createMapPainter = runInNewContext(`${source}\ncreateMapPainter`, {});

// 높이 10에서 똑바로 내려다보는 카메라다. 화면의 오른쪽이 x, 위쪽이 북쪽(-z)이고, 높은 것일수록 가깝다. 높이 0에서는 -10~10이 화면에 꽉 찬다.
const SIZE = 60, ABOVE = [1, 0, 0, 0, 0, 0, 0, -1, 0, -1, 0, 0, 0, 0, 0, 10];
const RED = [1, 0, 0], GREEN = [0, 1, 0], BLUE = [0, 0, 1], UP = [0, 1, 0], NO_WALL = [-1, 0];
const pack = ([r, g, b]) => (255 << 24 | b << 16 | g << 8 | r) >>> 0;
// 땅: 한 변 4점의 그물(그중 네 귀퉁이만 쓰인다). 그림은 북쪽 반이 north, 남쪽 반이 south 색이다.
function land(half, north = [10, 20, 30], south = [40, 50, 60]) {
  const pos = [], uv = [];
  for (let j = 0; j < 4; j++) for (let i = 0; i < 4; i++) { pos.push(-half + i / 3 * half * 2, 0, half - j / 3 * half * 2); uv.push(i / 3, j / 3); }
  const levels = [64, 32].map(size => ({ size, data: Uint32Array.from({ length: size * size }, (_, at) => pack(at < size * size / 2 ? north : south)) }));
  return { terrain: { pos, uv }, levels };
}
// 꼭짓점 하나는 자리 3, 법선 3, 색 3, 건물 번호 1, 벽 좌표 2로 열두 칸이다(campus-map.js의 buildScene과 같다).
const vertex = ([x, h, z], { colour = RED, normal = UP, id = 0, wall = NO_WALL } = {}) => [x, h, z, ...normal, ...colour, id, ...wall];
const flat = (x0, z0, x1, z1, h, look = {}) => {
  const at = [[x0, z0], [x1, z0], [x1, z1], [x0, z1]].map(([x, z], i) => vertex([x, h, z], { ...look, wall: look.walls?.[i] ?? look.wall }));
  return [...at[0], ...at[1], ...at[2], ...at[0], ...at[2], ...at[3]];
};
const SUN = { light: UP, ambient: 0.5, norm: 1 };
function painter({ solid = [], lines = [], ground = land(0.001) } = {}) {
  const made = createMapPainter();
  made.load({ terrain: ground.terrain, solid, lines }, ground.levels, SUN);
  return (look = {}) => {
    const full = { width: SIZE, height: SIZE, mvp: ABOVE, near: 1, clear: [0, 0, 0], selected: -99, hover: -99, accent: BLUE, glass: BLUE, lamp: null, lampShare: 0.3, windows: 0, stroke: 1, ...look };
    const data = made.draw(full).slice(); // 돌려준 배열은 다음 장을 그릴 때 다시 쓰이므로 베껴 둔다.
    assert.equal(data.length, full.width * full.height * 4);
    return { data, at: (x, y) => [...data.slice((y * full.width + x) * 4, (y * full.width + x) * 4 + 3)], count: test => { let n = 0; for (let i = 0; i < data.length; i += 4) if (test(data[i], data[i + 1], data[i + 2])) n++; return n; } };
  };
}

test("땅 그림은 북쪽이 위로 놓이고, 아무것도 없는 곳은 바탕색이며, 모든 화소가 불투명하다", () => {
  const shot = painter({ ground: land(5) })({ clear: [1, 1, 1] });
  assert.deepEqual([shot.at(30, 20), shot.at(30, 40)], [[10, 20, 30], [40, 50, 60]]);
  for (const [x, y] of [[2, 2], [57, 2], [2, 57], [57, 57]]) assert.deepEqual(shot.at(x, y), [255, 255, 255]);
  assert.ok(shot.data.every((value, index) => index % 4 !== 3 || value === 255));
});

test("가까운 면이 먼 면을 가리고, 어느 것을 먼저 그려도 같다", () => {
  const low = flat(-4, -4, 4, 4, 1, { colour: RED }), high = flat(-1, -1, 1, 1, 5, { colour: GREEN });
  const shots = [[...low, ...high], [...high, ...low]].map(solid => painter({ solid, ground: land(8) })());
  for (const shot of shots) {
    assert.deepEqual(shot.at(30, 30), [0, 255, 0]);
    assert.deepEqual(shot.at(30, 20), [255, 0, 0]);
    assert.deepEqual(shot.at(30, 12), [10, 20, 30], "땅은 건물 뒤에 있다");
  }
  assert.deepEqual(shots[0].data, shots[1].data);
});

test("면의 밝기는 해를 향한 정도로 정하고, 고른 건물에는 강조색을 반, 가리킨 건물에는 조금 섞는다", () => {
  const solid = [...flat(-8, -4, -4, 4, 0.1, { id: 1 }), ...flat(-2, -4, 2, 4, 0.1, { id: 2, normal: [1, 0, 0] }), ...flat(4, -4, 8, 4, 0.1, { id: 3 })];
  const shoot = painter({ solid }), plain = shoot(), marked = shoot({ selected: 1, hover: 3 });
  assert.deepEqual([12, 30, 48].map(x => plain.at(x, 30)), [[255, 0, 0], [128, 0, 0], [255, 0, 0]], "해를 등진 면은 반만 밝다");
  assert.deepEqual([12, 30, 48].map(x => marked.at(x, 30)), [[128, 0, 128], [128, 0, 0], [194, 0, 61]]);
});

test("창은 벽에만 그리고, 켜는 정도가 0이면 그리지 않으며, 불 켠 창은 정한 비율만큼이다", () => {
  const corners = [[0, 0], [10, 0], [10, 10], [0, 10]], side = 300, big = { width: side, height: side };
  const wall = painter({ solid: flat(-8, -8, 8, 8, 1, { walls: corners }) }), roof = painter({ solid: flat(-8, -8, 8, 8, 1) });
  const blue = shot => shot.count((r, g, b) => b > 200 && r < 60), face = wall({ ...big }).count(r => r > 0);
  assert.equal(blue(wall({ ...big })), 0);
  // 창 하나는 칸의 가로 0.6, 세로 0.48이다.
  const share = blue(wall({ ...big, windows: 1 })) / face;
  assert.ok(Math.abs(share - 0.6 * 0.48) < 0.02, `창의 넓이 ${share.toFixed(3)}`);
  assert.equal(blue(roof({ ...big, windows: 1 })), 0, "지붕에는 창이 없다");
  // 맨 아래는 어둡고 위로 갈수록 밝아진다.
  const dark = wall({ ...big });
  assert.ok(dark.at(150, 30)[0] < 225 && dark.at(150, 250)[0] === 255, `아래 ${dark.at(150, 30)[0]}, 위 ${dark.at(150, 250)[0]}`);
  const night = wall({ ...big, windows: 1, lamp: [1, 1, 0] }), warm = night.count((r, g, b) => r > 200 && g > 200 && b < 60);
  assert.ok(warm > 0 && warm / (warm + blue(night)) > 0.15 && warm / (warm + blue(night)) < 0.45, `불 켠 창 ${(warm / (warm + blue(night))).toFixed(2)}`);
});

test("이웃한 면 사이에 틈이 생기지 않고, 카메라 뒤로 넘어가는 면은 앞쪽만 그린다", () => {
  // 네모 하나를 어긋난 그물로 잘게 나눠 그린다. 안쪽에 바탕색이 한 화소라도 남으면 틈이다.
  let seed = 7;
  const random = () => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return seed / 4294967296; };
  for (let round = 0; round < 12; round++) {
    const n = 9, points = Array.from({ length: n * n }, (_, at) => { const i = at % n, j = at / n | 0, edge = i === 0 || j === 0 || i === n - 1 || j === n - 1, shake = () => (edge ? 0 : (random() - 0.5) * 1.1); return [-7 + i * 1.75 + shake(), random() * 0.6, -7 + j * 1.75 + shake()]; });
    const solid = [];
    for (let j = 0; j < n - 1; j++) for (let i = 0; i < n - 1; i++) {
      const [a, b, c, d] = [j * n + i, j * n + i + 1, (j + 1) * n + i, (j + 1) * n + i + 1].map(at => vertex(points[at]));
      solid.push(...a, ...b, ...d, ...a, ...d, ...c);
    }
    const shot = painter({ solid })({ width: 200, height: 200 });
    for (let y = 36; y < 164; y++) for (let x = 36; x < 164; x++) assert.equal(shot.at(x, y)[0], 255, `${round}번째 그물의 (${x}, ${y})`);
  }
  // 한 꼭짓점이 카메라보다 높이 있는 삼각형.
  const over = [...vertex([-3, 0, 3]), ...vertex([3, 0, 3]), ...vertex([0, 14, -3])], shot = painter({ solid: over })();
  assert.ok(shot.count(r => r === 255) > 100);
  assert.deepEqual(shot.at(2, 58), [0, 0, 0]);
  // 모두 카메라 뒤에 있으면 아무것도 그리지 않는다.
  assert.equal(painter({ solid: flat(-3, -3, 3, 3, 12) })().count(r => r > 0), 0);
});

test("지붕 둘레의 선은 가려지지 않은 곳에만 긋고, 화면 밖으로 나가도 멈추지 않는다", () => {
  const edge = (from, to) => [...vertex(from, { colour: GREEN }), ...vertex(to, { colour: GREEN })];
  const roof = flat(-4, -4, 4, 4, 2);
  const green = (lines, look = {}) => painter({ solid: roof, lines })(look).count((r, g) => g === 255 && r === 0);
  const top = green(edge([-4, 2, 0], [4, 2, 0]));
  assert.ok(top >= 28 && top <= 32, `지붕 위의 선 ${top}화소`);
  assert.equal(green(edge([-4, 0, 0], [4, 0, 0])), 0, "지붕 아래의 선은 가려진다");
  assert.ok(green(edge([-4, 2, 0], [4, 2, 0]), { stroke: 2 }) >= top * 1.9, "곱게 그릴 때는 선도 그만큼 굵다");
  const across = green(edge([-900, 2, 0], [900, 2, 0]));
  assert.ok(across >= 58, `화면을 가로지르는 긴 선 ${across}화소`);
  assert.equal(green(edge([-900, 2, 40], [900, 2, 40])), 0);
});

test("같은 값이면 같은 그림이고, 큰 장과 작은 장을 번갈아 그려도 앞의 그림이 남지 않는다", () => {
  const shoot = painter({ solid: flat(-4, -4, 4, 4, 1), ground: land(6) });
  const first = shoot().data, small = shoot({ width: 24, height: 18 }).data, again = shoot().data;
  assert.deepEqual(again, first);
  assert.equal(small.length, 24 * 18 * 4);
  assert.deepEqual([...small.slice(0, 3)], [0, 0, 0]);
});
