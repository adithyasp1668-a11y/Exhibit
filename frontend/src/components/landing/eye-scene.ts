import * as THREE from "three";

// Logo-space outline traced from the supplied 1600 × 592 lockup.
function logoShape(commands: (path: THREE.Shape) => void) {
  const path = new THREE.Shape();
  commands(path);
  const geometry = new THREE.ExtrudeGeometry(path, {
    depth: 13,
    bevelEnabled: true,
    bevelSegments: 2,
    steps: 1,
    bevelSize: 2,
    bevelThickness: 2,
    curveSegments: 14,
  });
  geometry.translate(-323, -307, 0);
  geometry.scale(0.413, -0.413, 0.413);
  geometry.computeVertexNormals();
  return geometry;
}
function outline(p: THREE.Shape) {
  p.moveTo(120, 154);
  p.bezierCurveTo(130, 150, 210, 158, 230, 160);
  p.bezierCurveTo(270, 166, 284, 224, 338, 227);
  p.bezierCurveTo(390, 228, 414, 169, 450, 160);
  p.lineTo(566, 151);
  p.quadraticCurveTo(581, 148, 574, 167);
  p.bezierCurveTo(550, 214, 487, 276, 486, 311);
  p.bezierCurveTo(485, 349, 534, 386, 567, 402);
  p.quadraticCurveTo(572, 405, 566, 414);
  p.lineTo(540, 458);
  p.quadraticCurveTo(537, 465, 527, 464);
  p.lineTo(440, 462);
  p.bezierCurveTo(395, 461, 383, 392, 318, 390);
  p.bezierCurveTo(256, 388, 240, 458, 192, 461);
  p.lineTo(77, 463);
  p.quadraticCurveTo(65, 464, 73, 448);
  p.bezierCurveTo(104, 389, 171, 346, 170, 312);
  p.bezierCurveTo(170, 278, 111, 249, 81, 236);
  p.quadraticCurveTo(77, 234, 82, 225);
  p.lineTo(114, 161);
  p.closePath();
}
function eyeWhite(p: THREE.Shape) {
  p.moveTo(210, 337);
  p.bezierCurveTo(248, 264, 395, 214, 460, 276);
  p.bezierCurveTo(422, 346, 294, 400, 212, 345);
  p.quadraticCurveTo(206, 343, 210, 337);
  p.closePath();
}
const ease = (n: number) => n * n * (3 - 2 * n);
const phase = (t: number, start: number, end: number) =>
  Math.max(0, Math.min(1, (t - start) / (end - start)));
const arc = (n: number) => 4 * n * (1 - n);

export function playEye(
  canvas: HTMLCanvasElement,
  ready: () => void,
  finish: () => void,
) {
  const renderer = new THREE.WebGLRenderer({
    canvas,
    alpha: true,
    antialias: true,
    powerPreference: "low-power",
  });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.6));
  renderer.setClearColor(0, 0);
  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(0, 1000, 420, 0, 0.1, 1500);
  camera.position.z = 850;
  scene.add(new THREE.AmbientLight(0xffffff, 2));
  const key = new THREE.DirectionalLight(0xfff3e3, 2.3);
  key.position.set(-180, 460, 540);
  scene.add(key);
  const actor = new THREE.Group();
  const orange = new THREE.MeshStandardMaterial({
    color: 0xff3b00,
    roughness: 0.45,
    side: THREE.DoubleSide,
  });
  const cream = new THREE.MeshStandardMaterial({
    color: 0xf5efe3,
    roughness: 0.62,
    side: THREE.DoubleSide,
  });
  const ink = new THREE.MeshStandardMaterial({
    color: 0x191919,
    roughness: 0.46,
  });
  const body = new THREE.Mesh(logoShape(outline), orange);
  const white = new THREE.Mesh(logoShape(eyeWhite), cream);
  white.position.z = 4;
  const pupil = new THREE.Mesh(new THREE.SphereGeometry(1, 20, 12), ink);
  pupil.scale.set(15, 15, 5);
  pupil.position.z = 16;
  actor.add(body, white, pupil);
  scene.add(actor);
  const paper = document.createElement("canvas");
  paper.width = 128;
  paper.height = 64;
  const ctx = paper.getContext("2d")!;
  ctx.scale(2, 1);
  const falloff = ctx.createRadialGradient(32, 32, 1, 32, 32, 31);
  falloff.addColorStop(0, "rgba(38,27,19,.6)");
  falloff.addColorStop(0.5, "rgba(38,27,19,.22)");
  falloff.addColorStop(1, "rgba(38,27,19,0)");
  ctx.fillStyle = falloff;
  ctx.fillRect(0, 0, 64, 64);
  const texture = new THREE.CanvasTexture(paper);
  const shadow = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: texture,
      transparent: true,
      depthWrite: false,
    }),
  );
  scene.add(shadow);
  const resize = () => {
    const width = canvas.clientWidth;
    const height = Math.max(1, canvas.clientHeight);
    const visibleWidth = (width / height) * 420;
    camera.left = (1000 - visibleWidth) / 2;
    camera.right = camera.left + visibleWidth;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
  };
  resize();
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  let frame = 0,
    stopped = false;
  const start = performance.now();
  function draw(now: number) {
    if (stopped) return;
    const t = (now - start) / 1000;
    const arrival = phase(t, 0, 0.67),
      hop = phase(t, 0.67, 0.97),
      study = phase(t, 0.97, 1.52),
      crouch = phase(t, 1.5, 1.72),
      leap = phase(t, 1.72, 2.26),
      settle = phase(t, 2.26, 2.5);
    const startX = camera.left - 110;
    const inspectX = Math.max(-74, camera.left + 105);
    const x = startX + (inspectX - 40 - startX) * arrival + 40 * hop + (331 - inspectX) * ease(leap);
    const height = 98 * arc(arrival) + 34 * arc(hop) + 159 * arc(leap);
    const impact = Math.sin(Math.PI * settle) * Math.exp(-3 * settle);
    const squeeze = 0.2 * Math.sin(Math.PI * crouch) + 0.18 * impact;
    const stretch = 0.08 * arc(leap);
    actor.scale.set(1 + squeeze - stretch, 1 - squeeze + stretch, 1);
    actor.position.set(x, 76 + 65 * actor.scale.y + height, 24);
    actor.rotation.z =
      0.17 * arc(arrival) -
      0.1 * arc(hop) +
      0.12 * Math.sin(Math.PI * study) -
      0.12 * arc(leap);
    actor.rotation.y = 0.26 * Math.sin(Math.PI * study) - 0.2 * arc(leap);
    pupil.position.x = 18 + 12 * Math.sin(Math.PI * study) + 4 * ease(leap);
    pupil.position.y = 8 + 5 * arc(leap);
    pupil.scale.y = 15 * (1 - 0.91 * arc(phase(t, 1.19, 1.3)));
    shadow.position.set(x, 74, -2);
    shadow.scale.set(175 + height * 0.4, 17 + height * 0.04, 1);
    shadow.material.opacity = 0.62 - height / 420;
    renderer.render(scene, camera);
    if (t < 2.52) frame = requestAnimationFrame(draw);
    else finish();
  }
  draw(start);
  ready();
  return () => {
    stopped = true;
    cancelAnimationFrame(frame);
    observer.disconnect();
    for (const mesh of [body, white, pupil]) {
      mesh.geometry.dispose();
      mesh.material.dispose();
    }
    shadow.material.dispose();
    texture.dispose();
    renderer.dispose();
    renderer.forceContextLoss();
  };
}
