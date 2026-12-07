// viewer.js: everything 3D in Waypoint.
// One WebGL canvas shows either the globe or one city. The app (app.js) tells it
// where to go; the viewer moves the camera, loads scenes and reports where the pins sit on screen.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { Reflector } from "three/addons/objects/Reflector.js";

const v3 = (a) => new THREE.Vector3(a[0], a[1], a[2]);
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

// Blender exported the globe with x/y/z = lat/lon on a unit sphere; glTF turns Blender (x, y, z) into (x, z, -y).
export function latLonToVec(lat, lon, r = 1) {
  const la = THREE.MathUtils.degToRad(lat), lo = THREE.MathUtils.degToRad(lon);
  return new THREE.Vector3(Math.cos(la) * Math.cos(lo) * r, Math.sin(la) * r, -Math.cos(la) * Math.sin(lo) * r);
}

// Scenes are GLB files stored as base64 inside JSON, because the artifact host does not serve .glb.
async function fetchScene(url, onProgress) {
  const res = await fetch(url);
  if (!res.ok) throw new Error("Could not load " + url);
  const total = +res.headers.get("content-length") || 0;
  const reader = res.body.getReader();
  const parts = []; let got = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value); got += value.length;
    if (total) onProgress?.(Math.min(0.95, got / total));
  }
  const bytes = new Uint8Array(got); let at = 0;
  for (const p of parts) { bytes.set(p, at); at += p.length; }
  const wrap = JSON.parse(new TextDecoder().decode(bytes));
  const bin = atob(wrap.data); const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out.buffer;
}

export async function createViewer(stage, data, hooks = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NoToneMapping;
  stage.appendChild(renderer.domElement);
  renderer.domElement.setAttribute("aria-label", "3D view. Drag to look around.");

  const camera = new THREE.PerspectiveCamera(32, 1, 0.02, 5000);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; controls.dampingFactor = 0.08; controls.enablePan = false;
  const loader = new GLTFLoader();
  const pmrem = new THREE.PMREMGenerator(renderer);
  const clock = new THREE.Clock();

  let mode = "intro";          // intro | globe | city
  let city = null;             // the loaded city entry while mode is city
  let panel = 0;               // width of the trip panel, so the scene centres in the free space
  let quality = 2;             // 2: bloom + reflections, 1: plain, drops by itself if frames get slow
  let dpr = Math.min(devicePixelRatio || 1, 1.75);
  let introP = 0, introT = 0;
  const GD = hooks.globeDist || 3.3;   // resting distance from the globe
  const tweens = [];

  // ---------- the globe, floating in space ----------
  // Same Blender globe as before, recoloured at load: dark sea, sand land, lit from just over the viewer's shoulder.
  const globeScene = new THREE.Scene();
  globeScene.add(new THREE.HemisphereLight(0x8fa6c8, 0x07080c, 0.5));
  const sun = new THREE.DirectionalLight(0xfff1e0, 3.4); globeScene.add(sun);
  const globeRoot = new THREE.Group(); globeScene.add(globeRoot);
  const glb = await new Promise((res, rej) => fetchScene("globe.scene.json").then((b) => loader.parse(b, "", res, rej), rej));
  const recolor = { "Ocean": "#0E1E30", "Shallow": "#11253A", "Land": "#CFC3A6", "Land Shade": "#C6B99B", "Ice": "#E9ECEE" };
  glb.scene.traverse((o) => {
    if (!o.isMesh) return;
    for (const m of [].concat(o.material)) {
      const k = Object.keys(recolor).find((n) => (m.name || "").toLowerCase() === n.toLowerCase());
      if (k) m.color.set(recolor[k]);
      m.roughness = /ocean|shallow/i.test(m.name) ? 0.55 : 0.92; m.metalness = 0;
      if (m.emissive) m.emissive.set(0x000000);
    }
  });
  globeRoot.add(glb.scene);
  // thin atmosphere: a rim glow outside the planet and a faint haze on its face
  const rim = (inside) => new THREE.ShaderMaterial({
    side: inside ? THREE.FrontSide : THREE.BackSide, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: "varying vec3 vN; varying vec3 vV; void main(){ vec4 mv = modelViewMatrix * vec4(position,1.0); vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }",
    fragmentShader: inside
      ? "varying vec3 vN; varying vec3 vV; void main(){ float f = pow(1.0 - max(dot(vN, vV), 0.0), 3.2); gl_FragColor = vec4(vec3(0.55,0.72,1.0) * f * 0.75, f); }"
      // back faces of a slightly bigger shell: brightest where the view ray grazes the planet, gone at the shell's edge
      : "varying vec3 vN; varying vec3 vV; void main(){ float d = dot(vN, vV); float f = pow(clamp(-d / 0.42, 0.0, 1.0), 2.2); gl_FragColor = vec4(vec3(0.5,0.68,1.0) * f * 0.9, f); }",
  });
  globeRoot.add(new THREE.Mesh(new THREE.SphereGeometry(1.012, 96, 48), rim(true)));
  globeRoot.add(new THREE.Mesh(new THREE.SphereGeometry(1.1, 96, 48), rim(false)));
  // stars on a far shell
  {
    const n = 2600, pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const u = Math.random() * 2 - 1, a = Math.random() * Math.PI * 2, r = 28 + Math.random() * 6;
      const s = Math.sqrt(1 - u * u);
      pos.set([Math.cos(a) * s * r, u * r, Math.sin(a) * s * r], i * 3);
      const b = 0.35 + Math.random() ** 3 * 0.65, warm = Math.random() < 0.2;
      col.set(warm ? [b, b * 0.9, b * 0.78] : [b * 0.9, b * 0.95, b], i * 3);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    globeScene.add(new THREE.Points(g, new THREE.PointsMaterial({ size: 1.6, sizeAttenuation: false, vertexColors: true, depthWrite: false })));
  }
  // a warm light for each city, like a town seen from orbit
  const glowTex = (() => {
    const cv = document.createElement("canvas"); cv.width = cv.height = 64;
    const g = cv.getContext("2d"), gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    gr.addColorStop(0, "rgba(255,226,170,1)"); gr.addColorStop(0.25, "rgba(255,190,110,.55)"); gr.addColorStop(1, "rgba(255,170,90,0)");
    g.fillStyle = gr; g.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(cv);
  })();
  const cityGlows = new Map();
  for (const c of data.cities) {
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true }));
    s.position.copy(latLonToVec(c.lat, c.lon, 1.03)); s.scale.setScalar(0.07); globeRoot.add(s); cityGlows.set(c.id, s);
    const d = new THREE.Mesh(new THREE.SphereGeometry(0.008, 10, 8), new THREE.MeshBasicMaterial({ color: 0xfff3dc }));
    d.position.copy(latLonToVec(c.lat, c.lon, 1.022)); globeRoot.add(d);
  }
  // flight routes: great circle arcs that lift off the surface, and a small plane that rides the active one
  const routeGroup = new THREE.Group(); globeRoot.add(routeGroup);
  function arcPoints(a, b, n = 96) {
    const A = latLonToVec(a.lat, a.lon).normalize(), B = latLonToVec(b.lat, b.lon).normalize();
    const ang = A.angleTo(B), q = new THREE.Quaternion().setFromUnitVectors(A, B), id = new THREE.Quaternion();
    const pts = [];
    for (let i = 0; i <= n; i++) {
      const t = i / n, p = A.clone().applyQuaternion(id.clone().slerp(q, t));
      pts.push(p.multiplyScalar(1.012 + Math.sin(Math.PI * t) * (0.04 + ang * 0.09)));
    }
    return pts;
  }
  const plane = new THREE.Mesh(new THREE.ConeGeometry(0.012, 0.04, 4), new THREE.MeshBasicMaterial({ color: 0xffffff }));
  plane.visible = false; globeRoot.add(plane);
  let activeArc = null;
  function setRoutes(pairs, active) {
    routeGroup.clear(); activeArc = null;
    for (const [a, b] of pairs) {
      const pts = arcPoints(a, b), on = active && active[0] === a && active[1] === b;
      const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),
        new THREE.LineBasicMaterial({ color: on ? 0xffffff : 0xd8cdb4, transparent: true, opacity: on ? 0.95 : 0.4 }));
      routeGroup.add(line);
      if (on) activeArc = pts;
    }
    if (active && !activeArc) {
      activeArc = arcPoints(active[0], active[1]);
      routeGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(activeArc),
        new THREE.LineDashedMaterial({ color: 0xffffff, dashSize: 0.02, gapSize: 0.015, transparent: true, opacity: 0.9 })).computeLineDistances());
    }
    placePlane(active ? 0 : -1);
  }
  function placePlane(t) {
    if (!activeArc || t < 0) { plane.visible = false; return; }
    const i = Math.min(activeArc.length - 2, Math.floor(t * (activeArc.length - 1)));
    const p = activeArc[i], n = activeArc[i + 1];
    plane.visible = true; plane.position.copy(p);
    plane.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), n.clone().sub(p).normalize());
  }

  // ---------- cities ----------
  function makeSky(stops) {
    const cols = stops.map((s) => new THREE.Color(s[1])), pos = stops.map((s) => s[0]);
    while (cols.length < 8) { cols.push(cols[cols.length - 1]); pos.push(1); }
    const mat = new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, fog: false,
      uniforms: { uC: { value: cols.slice(0, 8) }, uP: { value: pos.slice(0, 8) } },
      vertexShader: "varying vec3 vDir; void main(){ vDir = normalize(position); vec4 p = projectionMatrix * modelViewMatrix * vec4(position,1.0); gl_Position = p.xyww; }",
      fragmentShader: `uniform vec3 uC[8]; uniform float uP[8]; varying vec3 vDir;
        void main(){ float t = clamp(vDir.y, 0.0, 1.0); vec3 c = uC[0];
          for (int i = 0; i < 7; i++) { float a = uP[i], b = uP[i+1]; if (t >= a && t <= b && b > a) c = mix(uC[i], uC[i+1], (t-a)/(b-a)); if (t > b) c = uC[i+1]; }
          gl_FragColor = vec4(c, 1.0);
          #include <colorspace_fragment>
        }`,
    });
    const m = new THREE.Mesh(new THREE.SphereGeometry(3000, 48, 24), mat);
    m.frustumCulled = false; m.renderOrder = -1;
    return m;
  }

  // Blender's window material, rebuilt as a shader: a grid of windows on every wall,
  // lit at random at night, dark glass by day. The settings come with the scene file.
  function patchWindows(mat, win) {
    const night = win.mode === "night";
    mat.onBeforeCompile = (sh) => {
      sh.uniforms.uCell = { value: new THREE.Vector3(win.cellW, win.cellH, win.mortar) };
      sh.uniforms.uLit = { value: new THREE.Color(win.lit || "#ffffff") };
      sh.uniforms.uPane = { value: new THREE.Color(win.pane || "#000000") };
      sh.uniforms.uDensity = { value: win.density || 0 };
      sh.uniforms.uStrength = { value: (win.strength || 0) * 0.26 };
      sh.vertexShader = sh.vertexShader
        .replace("#include <common>", "#include <common>\nvarying vec3 vWPos; varying vec3 vWNrm;")
        .replace("#include <fog_vertex>", "#include <fog_vertex>\nvWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;\nvWNrm = normalize(transpose(inverse(mat3(modelMatrix))) * objectNormal);");
      sh.fragmentShader = sh.fragmentShader
        .replace("#include <common>", `#include <common>
          uniform vec3 uCell; uniform vec3 uLit; uniform vec3 uPane; uniform float uDensity; uniform float uStrength;
          varying vec3 vWPos; varying vec3 vWNrm;
          float h21(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }`)
        .replace("#include <color_fragment>", `#include <color_fragment>
          float wu = vWPos.x - vWPos.z, wv = vWPos.y;
          vec2 cell = vec2(floor(wu / uCell.x), floor(wv / uCell.y));
          vec2 f = vec2(wu - cell.x * uCell.x, wv - cell.y * uCell.y);
          float mh = uCell.z * 0.5;
          float isWin = step(mh, f.x) * step(f.x, uCell.x - mh) * step(mh, f.y) * step(f.y, uCell.y - mh);
          isWin *= step(abs(normalize(vWNrm).y), 0.5);
          ${night
            ? `float shift = (h21(floor(vWPos.xz / 4.5)) - 0.5) * 0.35;
               float lit = step(1.0 - uDensity + shift, h21(cell + floor(vWPos.xz / 4.5) * 17.0));
               float winLit = isWin * lit;
               diffuseColor.rgb *= mix(1.0, 0.7, isWin * (1.0 - lit));`
            : `diffuseColor.rgb = mix(diffuseColor.rgb, uPane, isWin);`}`)
        .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 0.18, isWin);")
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>\n${night ? "totalEmissiveRadiance += uLit * uStrength * winLit;" : ""}`);
    };
    mat.customProgramCacheKey = () => "win-" + win.mode;
    mat.needsUpdate = true;
  }

  const cache = new Map();
  async function buildCity(c, onProgress) {
    const buf = await fetchScene(c.scene.model, onProgress);
    const gltf = await new Promise((res, rej) => loader.parse(buf, "", res, rej));
    const sc = c.scene, scene = new THREE.Scene();
    scene.add(makeSky(sc.sky));
    const envScene = new THREE.Scene(); envScene.add(makeSky(sc.sky));
    scene.environment = pmrem.fromScene(envScene, 0, 1, 5000).texture; scene.environmentIntensity = 0.9;
    scene.fog = new THREE.FogExp2(new THREE.Color(sc.fog.color), sc.fog.density);
    for (const l of sc.lights || []) {
      const d = new THREE.DirectionalLight(new THREE.Color(l.color), l.intensity);
      d.position.copy(v3(l.from).normalize().multiplyScalar(200)); scene.add(d);
    }
    if (sc.hemi) scene.add(new THREE.HemisphereLight(new THREE.Color(sc.hemi.sky), new THREE.Color(sc.hemi.ground), sc.hemi.intensity));
    let water = null; const aurora = [];
    gltf.scene.traverse((o) => {
      if (!o.isMesh) return;
      for (const m of [].concat(o.material)) {
        const n = m.name || "";
        if (m.userData?.win) { try { patchWindows(m, JSON.parse(m.userData.win)); } catch (e) {} }
        if (/fuji|cloud|moon|star|pink sun|plume|ridge|fuego|acatenango|aurora|esja|pale sun|contrail|plane$|mist|crescent|peach clouds|alps/i.test(n)) m.fog = false;
        if (/aurora|mist/i.test(n)) {   // glowing curtains and pond mist: unlit, and they add light instead of covering what is behind them
          const glow = new THREE.MeshBasicMaterial({ color: m.emissive.clone().multiplyScalar(m.emissiveIntensity), transparent: true,
            depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, fog: false, name: n });
          glow.userData.base = glow.color.clone(); glow.userData.phase = aurora.length * 1.7;
          aurora.push(glow); o.material = glow; continue;
        }
        if (/^(tokyo )?water$/i.test(n) || /manzanares|lake atitlan|faxafloi|waikiki water|huangpu water|saone water/i.test(n)) {
          water = o; m.roughness = Math.max(m.roughness, 0.42); m.metalness = 0;
          if ("specularIntensity" in m) m.specularIntensity = 0.12;
        }
        if (m.emissive && m.emissive.getHex() !== 0 && m.emissiveIntensity > 0) {
          m.toneMapped = false; m.emissiveIntensity = Math.min(m.emissiveIntensity * 0.55, 5);
        }
      }
    });
    scene.add(gltf.scene);
    let mirror = null;
    if (water && quality >= 2) {
      mirror = new Reflector(new THREE.PlaneGeometry(sc.mirror || 600, sc.mirror || 600), {
        textureWidth: Math.round(innerWidth * 0.5), textureHeight: Math.round(innerHeight * 0.5),
        color: new THREE.Color(0x8f9bb8), clipBias: 0.003,
      });
      mirror.rotation.x = -Math.PI / 2; mirror.position.y = -0.12; scene.add(mirror);
      const wm = [].concat(water.material)[0];
      wm.transparent = true; wm.opacity = sc.waterOpacity ?? 0.62; wm.depthWrite = false; water.renderOrder = 1;
    }
    let mixer = null;
    if (gltf.animations?.length) {
      mixer = new THREE.AnimationMixer(gltf.scene);
      gltf.animations.forEach((clip) => { const a = mixer.clipAction(clip); a.setLoop(THREE.LoopPingPong); a.play(); });
    }
    return { id: c.id, data: c, scene, mixer, mirror, aurora };
  }
  async function getCity(c, onProgress) {
    if (!cache.has(c.id)) cache.set(c.id, buildCity(c, onProgress));
    return cache.get(c.id);
  }

  // ---------- post effects for the night cities ----------
  let composer = null;
  function buildPost() {
    composer = null;
    if (mode !== "city" || quality < 2 || !city) return;
    const b = city.data.scene.bloom || { strength: 0.45, radius: 0.45, threshold: 0.95 };
    composer = new EffectComposer(renderer);
    composer.addPass(new RenderPass(city.scene, camera));
    composer.addPass(new UnrealBloomPass(new THREE.Vector2(256, 256), b.strength, b.radius, b.threshold));
    composer.addPass(new OutputPass());
    resize();
  }

  // ---------- camera framing ----------
  function resize() {
    const w = stage.clientWidth, h = stage.clientHeight;
    renderer.setPixelRatio(dpr); renderer.setSize(w, h, false);
    composer?.setPixelRatio(dpr); composer?.setSize(w, h);
    const side = w > 760 ? panel : 0, fullW = w + side;
    let fullH = h;
    if (mode === "city" && city) {
      const hfov = THREE.MathUtils.degToRad(city.data.scene.camera.hfov || 69);
      let vfov = 2 * Math.atan(Math.tan(hfov / 2) / (fullW / h));
      camera.fov = THREE.MathUtils.radToDeg(Math.min(vfov, THREE.MathUtils.degToRad(62)));
      camera.near = 0.5; camera.far = 6000;
    } else {
      // the globe sits low in the frame (its top under the city name), so render a taller frame and show its top part
      const k = fullW / h < 1 ? 1.3 : 1.5, base = THREE.MathUtils.degToRad(fullW / h < 1 ? 46 : 32);
      fullH = h * k;
      camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(base / 2) * k));
      camera.near = 0.02; camera.far = 80;
    }
    camera.aspect = fullW / fullH;
    camera.setViewOffset(fullW, fullH, side, 0, w, h);
    camera.updateProjectionMatrix();
    if (city?.mirror) city.mirror.getRenderTarget().setSize(Math.round(w * dpr * 0.5), Math.round(h * dpr * 0.5));
  }
  new ResizeObserver(resize).observe(stage);

  function tween(dur, step) {
    return new Promise((done) => {
      if (reduceMotion) dur = Math.min(dur, 0.2);
      tweens.push({ t: 0, dur, step, done });
    });
  }

  // globe camera: always looks at the centre, orbits on a sphere of radius dist
  function globeDir() { return camera.position.clone().normalize(); }
  async function flyGlobe(lat, lon, dist, dur = 1.4, withPlane = false) {
    const from = globeDir(), to = latLonToVec(lat, lon).normalize();
    const d0 = camera.position.length();
    const q = new THREE.Quaternion().setFromUnitVectors(from, to), q0 = new THREE.Quaternion();
    controls.autoRotate = false;
    await tween(dur, (t) => {
      const e = ease(t), qt = q0.clone().slerp(q, e);
      const lift = Math.sin(Math.PI * e) * Math.max(0.6, from.angleTo(to) * 1.25);   // arc outward mid-flight, higher for long hops
      camera.position.copy(from.clone().applyQuaternion(qt).multiplyScalar(THREE.MathUtils.lerp(d0, dist, e) + lift));
      camera.lookAt(0, 0, 0);
      if (withPlane) placePlane(e);
    });
  }

  function useGlobe(lat, lon, dist) {
    mode = "globe"; composer = null;
    controls.target.set(0, 0, 0);
    controls.minAzimuthAngle = -Infinity; controls.maxAzimuthAngle = Infinity;
    controls.minDistance = 1.35; controls.maxDistance = 8; controls.enableZoom = true;
    controls.minPolarAngle = 0.15; controls.maxPolarAngle = Math.PI - 0.15;
    controls.rotateSpeed = 0.45; controls.autoRotateSpeed = 0.35;
    if (lat != null) camera.position.copy(latLonToVec(lat, lon).normalize().multiplyScalar(dist));
    camera.lookAt(0, 0, 0);
    resize();
  }

  let cityMax = 420, cityFloor = 2;
  async function enterCity(c, onProgress, onLoaded) {
    const entry = await getCity(c, onProgress);
    city = entry; mode = "city";
    const cam = c.scene.camera, arrive = v3(cam.position), target = v3(cam.target);
    // keep the camera in the part of the model that was built to be seen: a little further out than the
    // arrival shot at most, and only so far around the sides or overhead that the model's edges stay out of view
    const off = arrive.clone().sub(target), d0 = off.length();
    const az = Math.atan2(off.x, off.z), pol = Math.acos(THREE.MathUtils.clamp(off.y / d0, -1, 1));
    const orb = c.scene.orbit || {};
    cityMax = d0 * (orb.zoomOut || 1.8);
    controls.minDistance = 6; controls.maxDistance = cityMax; controls.enableZoom = true; controls.rotateSpeed = 0.6;
    controls.minAzimuthAngle = az - 1.4; controls.maxAzimuthAngle = az + 1.4;
    controls.minPolarAngle = Math.max(0.5, pol - (orb.up || 0.75));
    controls.maxPolarAngle = pol + 0.02;          // never lower than the arrival shot, which sits just above the water
    cityFloor = Math.min(arrive.y, 3);
    controls.autoRotate = false;
    resize(); buildPost();
    // start high above and behind the arrival point, then glide down to it
    const start = arrive.clone().add(new THREE.Vector3(0, 70, 70));
    camera.position.copy(start); controls.target.copy(target.clone().add(new THREE.Vector3(0, -10, 0)));
    const t0 = controls.target.clone();
    onLoaded?.();
    await tween(2.2, (t) => {
      const e = ease(t);
      camera.position.lerpVectors(start, arrive, e);
      controls.target.lerpVectors(t0, target, e);
      camera.lookAt(controls.target);
    });
  }

  async function moveCityCamera(pos, target, dur = 1.3) {
    const p0 = camera.position.clone(), t0 = controls.target.clone();
    await tween(dur, (t) => {
      const e = ease(t);
      camera.position.lerpVectors(p0, pos, e); controls.target.lerpVectors(t0, target, e);
      camera.lookAt(controls.target);
    });
  }

  function focusLandmark(lm) {
    const pin = v3(lm.pin);
    const target = new THREE.Vector3(pin.x, lm.lookY ?? pin.y * 0.62, pin.z);   // lookY: for things on a hill
    const dist = lm.viewDistance || Math.max(34, pin.y * 1.25);
    const away = v3(city.data.scene.camera.position).sub(target); away.y = 0; away.normalize();
    const pos = target.clone().add(away.multiplyScalar(dist)).add(new THREE.Vector3(0, dist * 0.22, 0));
    pos.y = Math.max(pos.y, 3);
    controls.maxDistance = Math.max(cityMax, dist * 1.1);
    return moveCityCamera(pos, target);
  }

  function resetView() {
    if (mode === "city") { controls.maxDistance = cityMax; return moveCityCamera(v3(city.data.scene.camera.position), v3(city.data.scene.camera.target)); }
    if (mode === "globe") return tween(0.8, ((d0) => (t) => { camera.position.setLength(THREE.MathUtils.lerp(d0, GD, ease(t))); camera.lookAt(0, 0, 0); })(camera.position.length()));
  }

  function zoom(factor) {
    const off = camera.position.clone().sub(controls.target);
    const len = THREE.MathUtils.clamp(off.length() * factor, controls.minDistance, controls.maxDistance);
    const p0 = camera.position.clone(), p1 = controls.target.clone().add(off.setLength(len));
    return tween(0.45, (t) => { camera.position.lerpVectors(p0, p1, ease(t)); camera.lookAt(controls.target); });
  }

  // intro: the globe rises from the bottom of the screen as you scroll
  function setIntro(p) {
    introP = p;
    if (mode !== "intro") return;
    const e = ease(Math.min(1, Math.max(0, p)));
    const dist = THREE.MathUtils.lerp(9.5, GD, e);
    const dir = latLonToVec(THREE.MathUtils.lerp(10, 32, e), -100 + p * 60 + Math.min(introT, 20) * 0.5).normalize();
    camera.position.copy(dir.multiplyScalar(dist));
    camera.lookAt(0, THREE.MathUtils.lerp(1.35, 0, e), 0);
  }

  // screen position of a 3D point, for the HTML pins
  const tmp = new THREE.Vector3(), camDir = new THREE.Vector3();
  function project(point, onGlobe) {
    tmp.copy(point);
    if (onGlobe) {
      camDir.copy(camera.position).normalize();
      if (tmp.clone().normalize().dot(camDir) < 0.25) return null;
    }
    tmp.project(camera);
    if (tmp.z > 1 || tmp.z < -1) return null;
    const w = stage.clientWidth, h = stage.clientHeight;
    return { x: (tmp.x * 0.5 + 0.5) * w, y: (-tmp.y * 0.5 + 0.5) * h };
  }

  // drop the expensive effects if the frame rate falls
  let frames = 0, acc = 0;
  function adapt(dt) {
    if (mode !== "city") return;
    acc += dt; frames++;
    if (acc < 2) return;
    const fps = frames / acc; acc = 0; frames = 0;
    if (fps < 32 && quality > 1) {
      quality = 1; dpr = Math.min(dpr, 1.25);
      for (const e of cache.values()) e.then?.((en) => { if (en.mirror) { en.scene.remove(en.mirror); en.mirror = null; } });
      if (city?.mirror) { city.scene.remove(city.mirror); city.mirror = null; }
      buildPost();
    }
  }

  controls.addEventListener("start", () => { controls.autoRotate = false; hooks.onUserMove?.(); });

  function frame() {
    requestAnimationFrame(frame);
    if (document.hidden) return;
    const dt = Math.min(clock.getDelta(), 0.1);
    let busy = false;
    for (let i = tweens.length - 1; i >= 0; i--) {
      const tw = tweens[i]; tw.t += dt; const t = Math.min(1, tw.t / tw.dur);
      tw.step(t); busy = true;
      if (t >= 1) { tweens.splice(i, 1); tw.done(); }
    }
    controls.enabled = mode !== "intro" && !busy;
    if (mode === "intro") { introT += dt; setIntro(introP); }
    else if (!busy) {
      controls.update();
      // zooming out while looking up would sink the camera under the water or the ground
      if (mode === "city" && camera.position.y < cityFloor) { camera.position.y = cityFloor; camera.lookAt(controls.target); }
    }
    if (mode === "city") {
      city.mixer?.update(dt);
      if (city.aurora.length && !reduceMotion) {   // the aurora breathes, each band on its own beat
        const t = clock.elapsedTime;
        for (const m of city.aurora) m.color.copy(m.userData.base).multiplyScalar(0.7 + 0.3 * Math.sin(t * 0.6 + m.userData.phase) * Math.sin(t * 0.23 + m.userData.phase * 0.5));
      }
      if (composer) composer.render(dt); else renderer.render(city.scene, camera);
    } else {
      // keep the sun just over the viewer's left shoulder so the side facing you is lit, with dusk on the right edge
      const f = camera.position.clone().normalize(), up = new THREE.Vector3(0, 1, 0);
      const right = new THREE.Vector3().crossVectors(up, f).normalize();
      sun.position.copy(f.multiplyScalar(1.5).addScaledVector(right, -0.7).addScaledVector(up, 0.6).multiplyScalar(10));
      renderer.render(globeScene, camera);
    }
    hooks.onFrame?.();
    adapt(dt);
  }
  resize(); setIntro(0); frame();

  return {
    get mode() { return mode; },
    setPanel(px) { panel = px; resize(); },
    setIntro,
    useGlobe, flyGlobe, enterCity, focusLandmark, resetView, zoom, setRoutes,
    highlight(id) { for (const [k, s] of cityGlows) s.scale.setScalar(k === id ? 0.13 : 0.07); },
    preload: (c) => getCity(c),
    project,
    cityPoint: (c) => latLonToVec(c.lat, c.lon, 1.03).applyMatrix4(globeRoot.matrixWorld),
    setAutoRotate(on) { controls.autoRotate = on && !reduceMotion; },
    v3,
  };
}
