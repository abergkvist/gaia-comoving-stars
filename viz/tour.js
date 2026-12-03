// Camera tour through the data. Self-contained: delete this file and <script src="tour.js"> in index.html to remove it.
// The tour: in through the star cloud to near the far edge -> out to an overview -> through the Sun -> onwards
// to a star cluster -> one lap around it. Clicking the view, Esc or the button cancels.
// Pick another destination group with ?group=N in the URL.
//
// The whole tour, including the lap around the cluster, is ONE continuous Catmull-Rom curve. The camera is
// driven by distance along the curve with a monotone cubic speed profile (Fritsch–Carlson), so the speed is
// continuous throughout and the camera glides into the orbit without jerks. Focus fades in during the approach.
import * as THREE from "three";

const wait = () => new Promise(r => { const t = setInterval(() => window.gaia && (clearInterval(t), r()), 100); });
await wait();
const { camera, controls, world, data, uniforms } = window.gaia;

// ---- Pick the destination cluster: ?group=N, else the group nearest the Pleiades, else the largest ----
const PLEIADES = new THREE.Vector3(-121, 29, -54);
function pickGroup() {
  const q = new URLSearchParams(location.search).get("group");
  if (q !== null && data.groups[+q]) return +q;
  let best = 0, bestD = Infinity;
  data.groups.forEach((g, i) => {
    const d = new THREE.Vector3(...g.center).distanceTo(PLEIADES);
    if (d < bestD) { bestD = d; best = i; }
  });
  return bestD < 20 ? best : 0;
}

const toScene = v => world.localToWorld(v.clone());
const V = (x, y, z) => new THREE.Vector3(x, y, z);

const R = 22;            // orbit radius around the cluster (pc)
const H = 6;             // height above the cluster center (pc)
const ORBIT_DUR = 18;    // seconds per lap
const ORBIT_PTS = 36;    // orbit points in the curve
const SLOW_END = [1.3, 1.7, 2.2, 3.0];  // time factors for the last orbit segments: gentle deceleration

function buildPath() {
  world.updateMatrixWorld();
  const gi = pickGroup();
  const G = V(...data.groups[gi].center);
  const u = G.clone().normalize();                                   // direction Sun -> cluster
  const up = V(0, 0, 1);                                             // galactic north pole
  const side = new THREE.Vector3().crossVectors(u, up).normalize();  // perpendicular, in the galactic plane
  const O = V(0, 0, 0);

  // Orbit points around the cluster. Start on the side facing the Sun.
  const a0 = Math.atan2(-u.y, -u.x);
  const orbit = [];
  for (let k = 0; k <= ORBIT_PTS; k++) {
    const th = (k / ORBIT_PTS) * Math.PI * 2;
    orbit.push(G.clone().add(V(Math.cos(a0 + th) * R, Math.sin(a0 + th) * R, H + Math.sin(th) * 3)));
  }

  const startPos = world.worldToLocal(camera.position.clone());
  const startTgt = world.worldToLocal(controls.target.clone());
  // [camera point, look-at point, seconds to get here]
  const keys = [
    [startPos, startTgt, 0],
    [side.clone().multiplyScalar(300).add(V(0, 0, 60)), O, 4],                                  // outside the cloud
    [side.clone().multiplyScalar(60).add(V(0, 0, 10)), side.clone().multiplyScalar(-300), 7],   // in among the stars
    [side.clone().multiplyScalar(-118).add(V(0, 0, 4)), side.clone().multiplyScalar(-400), 7],  // near the far edge
    [u.clone().multiplyScalar(-260).add(V(0, 0, 150)), O, 6],                                   // zoom out, overview
    [u.clone().multiplyScalar(-50).add(V(0, 0, 6)), O, 5],                                      // aim at the Sun
    [V(0, 0, 1.5), G, 3],                                                                       // through the Sun
  ];
  // The approach: timed so the mean speed is close to the orbit speed (the speed profile smooths the rest)
  const orbitSpeed = (2 * Math.PI * R) / ORBIT_DUR;
  // Enter along the orbit tangent, so the camera glides into the lap instead of turning 90°
  const tangent = V(-Math.sin(a0), Math.cos(a0), 0);
  const leadIn = orbit[0].clone().addScaledVector(tangent, -R * 1.4).addScaledVector(u, -R * 0.3);
  const approachLen = keys[keys.length - 1][0].distanceTo(leadIn);
  const approachDur = THREE.MathUtils.clamp(approachLen / (orbitSpeed * 1.6), 6, 12);
  keys.push([leadIn, G, approachDur]);
  const rampFrom = keys.length - 1;              // focus starts fading in on the way here
  keys.push([orbit[0], G, leadIn.distanceTo(orbit[0]) / orbitSpeed]);
  const approachIdx = keys.length - 1;           // first point of the orbit
  const segDur = ORBIT_DUR / ORBIT_PTS;
  for (let k = 1; k <= ORBIT_PTS; k++) {
    const slow = SLOW_END[k - (ORBIT_PTS - SLOW_END.length) - 1] ?? 1;
    keys.push([orbit[k], G, segDur * slow]);
  }

  return { gi, G, keys, approachIdx, rampFrom };
}

const smooth = f => f * f * (3 - 2 * f);

// Monotone cubic interpolation (Fritsch–Carlson) of time -> distance. Gives continuous speed,
// zero speed at the start and end, and never goes backwards.
function monotoneCubic(xs, ys, stops = new Set()) {
  const n = xs.length, d = [], m = new Array(n).fill(0);
  for (let k = 0; k < n - 1; k++) d.push((ys[k + 1] - ys[k]) / (xs[k + 1] - xs[k]));
  for (let k = 1; k < n - 1; k++) m[k] = stops.has(k) || d[k - 1] * d[k] <= 0 ? 0 : (d[k - 1] + d[k]) / 2;
  for (let k = 0; k < n - 1; k++) {
    if (d[k] === 0) { m[k] = m[k + 1] = 0; continue; }
    const a = m[k] / d[k], b = m[k + 1] / d[k], h = a * a + b * b;
    if (h > 9) { const t = 3 / Math.sqrt(h); m[k] = t * a * d[k]; m[k + 1] = t * b * d[k]; }
  }
  return x => {
    if (x <= xs[0]) return ys[0];
    if (x >= xs[n - 1]) return ys[n - 1];
    let k = 0;
    while (x > xs[k + 1]) k++;
    const hk = xs[k + 1] - xs[k], t = (x - xs[k]) / hk, t2 = t * t, t3 = t2 * t;
    return (2 * t3 - 3 * t2 + 1) * ys[k] + (t3 - 2 * t2 + t) * hk * m[k]
         + (-2 * t3 + 3 * t2) * ys[k + 1] + (t3 - t2) * hk * m[k + 1];
  };
}

let tour = null;
const btn = document.createElement("button");
btn.textContent = "🚀 Tour";
btn.title = "Camera tour through the data (click the view or press Esc to cancel)";
document.querySelector("#play").parentElement.appendChild(btn);

function start() {
  const p = buildPath();
  const curve = new THREE.CatmullRomCurve3(p.keys.map(k => toScene(k[0])), false, "centripetal");
  const nSeg = p.keys.length - 1, DIV = 60;
  curve.arcLengthDivisions = nSeg * DIV;
  const lengths = curve.getLengths(nSeg * DIV);           // cumulative distance, shared with getPointAt
  const total = lengths[lengths.length - 1];
  const ends = [], dist = []; let acc = 0;
  p.keys.forEach((k, i) => { acc += k[2]; ends.push(acc); dist.push(lengths[i * DIV]); });
  // Turning points (where the path changes direction by more than ~100°): brake to a standstill instead of whipping around
  const P = p.keys.map(k => k[0]), stops = new Set();
  for (let i = 1; i < p.approachIdx; i++) {
    const a = P[i].clone().sub(P[i - 1]), b = P[i + 1].clone().sub(P[i]);
    if (a.length() > 1e-6 && b.length() > 1e-6 && a.angleTo(b) > THREE.MathUtils.degToRad(100)) stops.add(i);
  }
  tour = { ...p, curve, ends, total, sOfT: monotoneCubic(ends, dist, stops), t: 0, prevFocus: uniforms.uFocus.value };
  controls.enabled = false;
  btn.textContent = "⏹ Stop tour";
  for (const id of ["menuBtn", "ui", "info", "hint"]) document.getElementById(id).style.visibility = "hidden";
  btn.style.cssText = "visibility:visible;position:fixed;top:12px;left:12px;z-index:10";
}

function stop(keepFocus = false) {
  if (!tour) return;
  if (!keepFocus) uniforms.uFocus.value = tour.prevFocus;
  uniforms.uFocusAmt.value = 1;
  controls.target.copy(toScene(tour.G));
  controls.enabled = true;
  tour = null;
  window.gaia.setMenu(false);  // leave the view clear after the tour
  btn.textContent = "🚀 Tour";
  for (const id of ["menuBtn", "ui", "info", "hint"]) document.getElementById(id).style.visibility = "";
  btn.style.cssText = "";
}

btn.onclick = () => (tour ? stop() : start());
document.querySelector("canvas").addEventListener("pointerdown", () => stop());
addEventListener("keydown", e => e.key === "Escape" && stop());

const tgt = new THREE.Vector3();
window.gaia.onFrame.push(dt => {
  if (!tour) return;
  tour.t += dt;
  const { keys, ends, curve, approachIdx, total } = tour;
  const tEnd = ends[ends.length - 1];
  const t = Math.min(tour.t, tEnd);

  // Camera position: distance along the curve as a function of time
  camera.position.copy(curve.getPointAt(Math.min(tour.sOfT(t) / total, 1)));

  // Look-at point and focus: per segment
  let i = 1;
  while (i < ends.length - 1 && t > ends[i]) i++;
  const f = THREE.MathUtils.clamp((t - ends[i - 1]) / (ends[i] - ends[i - 1]), 0, 1);
  tgt.lerpVectors(toScene(keys[i - 1][1]), toScene(keys[i][1]), smooth(f));
  if (i >= tour.rampFrom && i <= approachIdx) {   // fade in focus on the group during the approach
    const a = ends[tour.rampFrom - 1], b = ends[approachIdx];
    uniforms.uFocus.value = tour.gi;
    uniforms.uFocusAmt.value = smooth(THREE.MathUtils.clamp((t - a) / (b - a), 0, 1));
  } else if (i > approachIdx) {
    uniforms.uFocus.value = tour.gi;
    uniforms.uFocusAmt.value = 1;
  }
  if (tour.t >= tEnd) { controls.target.copy(tgt); camera.lookAt(tgt); stop(true); return; }  // stay put with the cluster in focus
  controls.target.copy(tgt);
  camera.lookAt(tgt);
});
