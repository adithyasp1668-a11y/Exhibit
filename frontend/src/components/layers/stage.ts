import * as THREE from "three";
import { FEATURES } from "./content";

/** Where the page is. The object eases towards whatever this asks for. */
export type Pose = {
  spread: number; // 0 closed, 1 fully separated
  active: number; // the layer in focus, or -1
  lift: number; // camera height, in radians
  distance: number;
  shift: number; // sideways, as a share of the canvas width
  flip: number; // 1 shows the engraved back
};

const COUNT = FEATURES.length;
const CLOSED = 0.33;
const OPEN = 1.02;
const INTRO = 3.3;
const clamp = (v: number) => Math.min(1, Math.max(0, v));
const smooth = (v: number) => v * v * (3 - 2 * v);
const settle = (v: number) => 1 - Math.pow(1 - clamp(v), 4);

/** A small studio of soft lights, for the metal to reflect. */
function studio(renderer: THREE.WebGLRenderer) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0.62, 0.57, 0.53);
  const panel = (w: number, h: number, at: [number, number, number], power: number, tint = 0xfff3e6) => {
    const mesh = new THREE.Mesh(
      new THREE.PlaneGeometry(w, h),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(tint).multiplyScalar(power), side: THREE.DoubleSide }),
    );
    mesh.position.set(...at);
    mesh.lookAt(0, 0, 0);
    scene.add(mesh);
  };
  panel(10, 5, [0, 8, 2], 3.4);
  panel(2.6, 9, [-8, 3, 2], 5);
  panel(1.4, 9, [8, 2, -3], 3.4, 0xffd9b8);
  panel(9, 3, [0, 3, 9], 1.5);
  panel(3, 9, [-6, 1, 7], 0.12);
  panel(4, 9, [7, 0, 6], 0.1);
  panel(8, 5, [3, 1.5, -9], 0.05);
  const generator = new THREE.PMREMGenerator(renderer);
  const target = generator.fromScene(scene, 0.02);
  generator.dispose();
  scene.traverse((o) => {
    if (o instanceof THREE.Mesh) {
      o.geometry.dispose();
      o.material.dispose();
    }
  });
  return target;
}

function drawn(width: number, height: number, draw: (g: CanvasRenderingContext2D) => void) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  draw(canvas.getContext("2d")!);
  const texture = new THREE.CanvasTexture(canvas);
  texture.anisotropy = 8;
  return texture;
}

/** The circular brushing on the back, which makes light sweep round it like a record. */
function turned() {
  return drawn(512, 512, (g) => {
    const image = g.createImageData(512, 512);
    for (let i = 0; i < 512 * 512; i++) {
      const a = Math.atan2(256 - Math.floor(i / 512), (i % 512) - 256) + Math.PI / 2;
      image.data.set([Math.cos(a) * 127 + 128, Math.sin(a) * 127 + 128, 255, 255], i * 4);
    }
    g.putImageData(image, 0, 0);
  });
}

const ring = (inner: number, outer: number, height: number, bevel = 0.025) =>
  new THREE.LatheGeometry(
    [
      [inner, 0],
      [outer - bevel, 0],
      [outer, bevel],
      [outer, height - bevel],
      [outer - bevel, height],
      [inner + bevel, height],
      [inner, height - bevel],
      [inner, 0],
    ].map(([x, y]) => new THREE.Vector2(x, y)),
    160,
  ).toNonIndexed();

export function createStage(canvas: HTMLCanvasElement, font: string, still: boolean) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = 1.1;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;

  const scene = new THREE.Scene();
  const light = studio(renderer);
  scene.environment = light.texture;
  const camera = new THREE.PerspectiveCamera(26, 1, 0.1, 80);
  const sun = new THREE.DirectionalLight(0xfff6ee, 1.6);
  sun.position.set(-5, 12, 5);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -4.5, right: 4.5, top: 4.5, bottom: -4.5, near: 1, far: 26 });
  sun.shadow.bias = -0.0005;
  sun.shadow.normalBias = 0.02;
  sun.shadow.radius = 5;
  scene.add(sun);

  const copper = new THREE.MeshPhysicalMaterial({ color: 0xeaa37c, metalness: 1, roughness: 0.32 });
  const bright = new THREE.MeshPhysicalMaterial({ color: 0xf0ad88, metalness: 1, roughness: 0.16 });
  const glass = new THREE.MeshPhysicalMaterial({
    color: 0xf0a566,
    roughness: 0.06,
    transparent: true,
    opacity: 0.42,
    depthWrite: false,
    clearcoat: 1,
  });
  const graphite = new THREE.MeshPhysicalMaterial({ color: 0x2b2522, metalness: 0.6, roughness: 0.4 });
  const brushing = turned();
  brushing.colorSpace = THREE.NoColorSpace;
  const back = new THREE.MeshPhysicalMaterial({ color: 0xeaa37c, metalness: 1, roughness: 0.36, anisotropy: 0.85, anisotropyMap: brushing });

  const body = new THREE.Group();
  scene.add(body);

  const mesh = (geometry: THREE.BufferGeometry, material: THREE.Material, parent: THREE.Object3D, y = 0, shadow = true) => {
    const m = new THREE.Mesh(geometry, material);
    m.position.y = y;
    m.castShadow = shadow;
    m.receiveShadow = true;
    parent.add(m);
    return m;
  };
  const flat = (geometry: THREE.BufferGeometry) => geometry.rotateX(-Math.PI / 2);

  // What sits on each sheet of glass: one quiet drawing per feature.
  const inlays: ((g: THREE.Group) => void)[] = [
    (g) =>
      [[1.36, 5.4], [1, 3.7], [0.64, 2]].forEach(([r, length], i) =>
        mesh(flat(new THREE.TorusGeometry(r, 0.055, 16, 180, length)), i ? copper : bright, g, 0.2),
      ),
    (g) => {
      for (let i = 0; i < 72; i++) {
        const length = 0.22 + ((i * 37) % 11) * 0.05;
        const bar = mesh(new THREE.BoxGeometry(length, 0.035, 0.03), copper, g, 0.18);
        const a = (i / 72) * Math.PI * 2;
        bar.position.x = Math.cos(a) * (1.5 - length / 2);
        bar.position.z = Math.sin(a) * (1.5 - length / 2);
        bar.rotation.y = -a;
      }
    },
    (g) => {
      const raised = new Set([4, 13, 22, 31]);
      let n = 0;
      [0.5, 0.9, 1.3].forEach((r, k) => {
        const total = 6 + k * 7;
        for (let i = 0; i < total; i++, n++) {
          const h = raised.has(n) ? 0.34 : 0.06;
          const pin = mesh(new THREE.CylinderGeometry(0.075, 0.075, h, 28), raised.has(n) ? bright : graphite, g, 0.15 + h / 2);
          pin.position.x = Math.cos((i / total) * Math.PI * 2) * r;
          pin.position.z = Math.sin((i / total) * Math.PI * 2) * r;
        }
      });
    },
    (g) => mesh(flat(new THREE.TorusGeometry(1.05, 0.13, 32, 200, Math.PI * 1.72)), bright, g, 0.25),
    (g) => {
      mesh(ring(0.86, 1, 0.09, 0.02), bright, g, 0.15);
      mesh(new THREE.CylinderGeometry(0.68, 0.72, 0.2, 128), copper, g, 0.24);
    },
    (g) => {
      const points = Array.from({ length: 400 }, (_, i) => {
        const t = i / 400;
        const r = 1.12 + Math.sin(t * Math.PI * 60) * 0.26 * Math.exp(-Math.pow((t - 0.22) / 0.1, 2));
        return new THREE.Vector3(Math.cos(t * Math.PI * 2) * r, 0, Math.sin(t * Math.PI * 2) * r);
      });
      mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points, true), 1400, 0.035, 12, true), bright, g, 0.19);
    },
  ];

  const edge = new THREE.Color(0xff3b00);
  const layers = FEATURES.map((feature, i) => {
    const group = new THREE.Group();
    body.add(group);
    mesh(ring(1.74, 2, 0.27), copper, group);
    if (i < COUNT - 1) mesh(ring(1.78, 1.955, 0.08, 0.01), graphite, group, -0.08);
    const pane = mesh(new THREE.CylinderGeometry(1.75, 1.75, 0.09, 128), glass, group, 0.1, false);
    pane.renderOrder = COUNT - i;
    inlays[i](group);

    const words = drawn(8192, 128, (g) => {
      g.font = `500 74px ${font}`;
      g.fillStyle = "#3f1d0e";
      g.textBaseline = "middle";
      g.textAlign = "center";
      g.letterSpacing = "3px";
      for (let k = 0; k < 4; k++) g.fillText(feature.name, 1024 + k * 2048, 66);
    });
    words.colorSpace = THREE.SRGBColorSpace;
    const label = mesh(
      new THREE.CylinderGeometry(2.004, 2.004, 0.2, 200, 1, true),
      new THREE.MeshBasicMaterial({ map: words, transparent: true, depthWrite: false }),
      group,
      0.135,
      false,
    );
    label.renderOrder = 20;
    const line = new THREE.MeshBasicMaterial({ color: edge, transparent: true, opacity: 0, toneMapped: false });
    const glow = mesh(flat(new THREE.TorusGeometry(2.006, 0.014, 10, 240)), line, group, 0.012, false);
    glow.receiveShadow = false;
    group.rotation.y = i * 1.1;
    return { group, line, pull: 0 };
  });

  const cap = mesh(new THREE.CircleGeometry(1.985, 200).rotateX(Math.PI / 2), back, layers[COUNT - 1].group, -0.004, false);
  cap.receiveShadow = false;

  const shade = new THREE.MeshBasicMaterial({
    map: drawn(256, 256, (g) => {
      const fade = g.createRadialGradient(128, 128, 10, 128, 128, 128);
      fade.addColorStop(0, "rgba(60,34,20,.42)");
      fade.addColorStop(0.5, "rgba(60,34,20,.16)");
      fade.addColorStop(1, "rgba(60,34,20,0)");
      g.fillStyle = fade;
      g.fillRect(0, 0, 256, 256);
    }),
    transparent: true,
    depthWrite: false,
  });
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(8.4, 8.4).rotateX(-Math.PI / 2), shade);
  ground.renderOrder = -1;
  scene.add(ground);

  const now: Pose = { spread: 0, active: -1, lift: 0.4, distance: 12, shift: 0.2, flip: 0 };
  const pointer = { x: 0, y: 0, sx: 0, sy: 0 };
  let width = 1;
  let height = 1;
  let clock = still ? INTRO : 0;
  let focus = 0;

  const resize = () => {
    width = window.innerWidth;
    height = window.innerHeight;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
  };
  resize();

  return {
    resize,
    point(x: number, y: number) {
      pointer.x = x;
      pointer.y = y;
    },
    finishIntro() {
      clock = Math.max(clock, INTRO);
    },
    introDone: () => clock >= INTRO,
    /** The intro runs on real time, so a slow computer drops frames and not the pace. */
    advance(seconds: number) {
      clock += seconds;
    },
    /** Draws one frame. `jump` skips the easing, for moves nobody can see. */
    frame(goal: Pose, dt: number, jump = false) {
      const ease = jump ? 1 : 1 - Math.exp(-dt * 5.5);
      for (const key of ["spread", "lift", "distance", "shift", "flip"] as const) now[key] += (goal[key] - now[key]) * ease;
      pointer.sx += (pointer.x - pointer.sx) * (1 - Math.exp(-dt * 4));
      pointer.sy += (pointer.y - pointer.sy) * (1 - Math.exp(-dt * 4));

      const gap = CLOSED + (OPEN - CLOSED) * now.spread;
      focus += ((goal.active < 0 ? 0 : ((COUNT - 1) / 2 - goal.active) * gap * 0.22) - focus) * ease;
      layers.forEach((layer, i) => {
        const wanted = goal.active === i ? 1 : 0;
        layer.pull += (wanted - layer.pull) * ease;
        // Coming in: the bottom layer lands first, the top one last.
        const at = (clock - 0.15 - (COUNT - 1 - i) * 0.27) / 1.05;
        const drop = (1 - settle(at)) * 7;
        const landed = still ? 0 : Math.max(0, 1 - Math.abs(at - 0.72) * 2.6);
        layer.group.position.y = ((COUNT - 1) / 2 - i) * gap - 0.13 + drop;
        layer.group.position.x = -layer.pull * 0.34 * now.spread;
        layer.line.opacity = Math.max(layer.pull, clock < INTRO ? landed : 0);
        if (!still) layer.group.rotation.y += dt * (i % 2 ? -0.05 : 0.05) * (1 - now.flip);
      });

      body.rotation.x = -now.flip * Math.PI + pointer.sy * 0.05;
      body.rotation.z = -pointer.sx * 0.05;
      scene.environmentRotation.y = pointer.sx * 0.7;

      const arrive = smooth(clamp((clock - 1.7) / 1.5));
      const lift = 0.13 + (now.lift - 0.13) * arrive;
      const fit = Math.max(1, 1.55 / camera.aspect);
      const distance = (11.4 + (now.distance - 11.4) * arrive) * fit;
      camera.position.set(0, focus + Math.sin(lift) * distance, Math.cos(lift) * distance);
      camera.lookAt(0, focus, 0);
      // During the intro the object sits a little high, to leave room for the name.
      camera.setViewOffset(width, height, -now.shift * arrive * width, (1 - arrive) * height * 0.07, width, height);

      ground.position.y = -((COUNT - 1) / 2) * gap - 0.75;
      shade.opacity = clamp((clock - 0.4) / 0.8) * (1 - clamp(now.flip * 2)) * (1 - now.spread * 0.35);
      renderer.render(scene, camera);
    },
    dispose() {
      scene.traverse((o) => {
        if (!(o instanceof THREE.Mesh)) return;
        o.geometry.dispose();
        const material = o.material as THREE.MeshBasicMaterial;
        material.map?.dispose();
        material.dispose();
      });
      brushing.dispose();
      light.dispose();
      renderer.dispose();
    },
  };
}

export { clamp, smooth };
