import {
  cylinder,
  fitProjection,
  iso,
  pathOf,
  roundedPlan,
  slabOf,
  topTicks,
  type Flat,
  type Plan,
  type Point3,
  type Projection,
  type SolidPaths,
} from "@/components/iso/iso-kit";

export const VIEW_W = 760;
export const VIEW_H = 500;

// World coordinate system: x right-front (desk width), y left-front (depth), z up.
// Bench base centered around (0..180, 0..140, 0).
const BASE_PLAN: Plan = { x: -16, y: -16, w: 212, d: 176, r: 10 };
const DESK_TOP_Z = 56;
const DESK_H = 6;
const DESK_PLAN: Plan = { x: 8, y: 4, w: 158, d: 78, r: 5 };

const BOUNDING_POINTS: Point3[] = [
  [-20, -20, -6],
  [200, -20, -6],
  [-20, 164, -6],
  [200, 164, -6],
  [8, 4, 146],
  [166, 82, 146],
  [84, 128, 128],
];

export const PROJECTION: Projection = fitProjection(
  BOUNDING_POINTS,
  VIEW_W,
  VIEW_H,
  { pad: 34, azimuth: 42, elevation: 30 },
);

export const pt = (p: Point3): Flat => iso(p, PROJECTION);

function box(
  x: number,
  y: number,
  w: number,
  d: number,
  z: number,
  h: number,
  r = 1.5,
  bevel = 0.6,
): SolidPaths {
  return slabOf({ x, y, w, d, r }, z, h, PROJECTION, 6, bevel);
}

function cyl(
  cx: number,
  cy: number,
  r: number,
  z: number,
  h: number,
  steps = 20,
): SolidPaths {
  return cylinder(cx, cy, r, z, h, PROJECTION, steps);
}

// Compute CSS/SVG matrix that maps a 2D local rectangle (0..w, 0..h) onto a vertical isometric face
export function faceMatrix(
  origin: Point3,
  uVec: Point3,
  vVec: Point3,
): string {
  const o = pt(origin);
  const u = pt([origin[0] + uVec[0], origin[1] + uVec[1], origin[2] + uVec[2]]);
  const v = pt([origin[0] + vVec[0], origin[1] + vVec[1], origin[2] + vVec[2]]);
  const a = u[0] - o[0];
  const b = u[1] - o[1];
  const c = v[0] - o[0];
  const d = v[1] - o[1];
  const fmt = (n: number) => Math.round(n * 1000) / 1000;
  return `matrix(${fmt(a)} ${fmt(b)} ${fmt(c)} ${fmt(d)} ${fmt(o[0])} ${fmt(o[1])})`;
}

export interface DeskGeometry {
  baseFeet: SolidPaths[];
  basePlate: SolidPaths;
  baseGroove: string;
  baseScrews: Flat[];
  rulerTicks: { minor: string; major: string };
  chairMat: SolidPaths;
  deskLegs: SolidPaths[];
  deskFeet: SolidPaths[];
  rearBrace: SolidPaths;
  towerFeet: SolidPaths[];
  towerBody: SolidPaths;
  towerFrontVents: string[];
  towerPowerBtn: SolidPaths;
  towerLedPos: Flat[];
  deskTop: SolidPaths;
  deskMat: SolidPaths;
  deskScrews: Flat[];
  grommet: SolidPaths;
  monitorBase: SolidPaths;
  monitorNeck: SolidPaths;
  monitorCollar: SolidPaths;
  monitorBody: SolidPaths;
  monitorScreenTransform: string;
  sideArm: SolidPaths;
  sideMonitor: SolidPaths;
  sideScreenTransform: string;
  keyboardBase: SolidPaths;
  keycaps: SolidPaths[];
  enterKey: SolidPaths;
  mouseBody: SolidPaths;
  mugBody: SolidPaths;
  mugHandle: string;
  mugSteamOrigin: Flat;
  lampBase: SolidPaths;
  lampPost: SolidPaths;
  lampHead: SolidPaths;
  chairCasters: SolidPaths[];
  chairArms: SolidPaths[];
  chairHub: SolidPaths;
  chairColumn: SolidPaths;
  chairMech: SolidPaths;
  chairSeat: SolidPaths;
  chairSpine: SolidPaths;
  chairBack: SolidPaths;
  armrestBack: SolidPaths;
  armrestFront: SolidPaths;
  sreShoes: SolidPaths[];
  sreShins: SolidPaths[];
  sreThighs: SolidPaths[];
  sreTorso: SolidPaths;
  sreHoodCollar: SolidPaths;
  sreNeck: SolidPaths;
  sreHead: SolidPaths;
  sreHeadband: string;
  sreEarBack: SolidPaths;
  sreEarFront: SolidPaths;
  sreArmBack: SolidPaths;
  sreArmFront: SolidPaths;
  sreHandBack: SolidPaths;
  sreHandFront: SolidPaths;
  cablePower: Flat[];
  cableDisplay: Flat[];
}

export const SRE_GEO: DeskGeometry = (() => {
  // Base plate + 4 leveling feet + perimeter groove + corner screws + front ruler ticks
  const baseFeet = [
    [-8, -8],
    [180, -8],
    [-8, 144],
    [180, 144],
  ].map(([fx, fy]) => cyl(fx + 4, fy + 4, 5.5, -5, 5, 16));

  const basePlate = slabOf(BASE_PLAN, 0, 7, PROJECTION, 8, 1.1);
  const groovePlan = roundedPlan({ x: -10, y: -10, w: 200, d: 164, r: 7 }, 6);
  const baseGroove = pathOf(
    groovePlan.map(([x, y]) => pt([x, y, 7.05])),
    true,
  );
  const baseScrews: Flat[] = [
    [-4, -4],
    [184, -4],
    [-4, 148],
    [184, 148],
  ].map(([sx, sy]) => pt([sx, sy, 7.05]));

  const rulerTicks = topTicks(
    12,
    164,
    4,
    5,
    152,
    7.05,
    [2.2, 4.4],
    PROJECTION,
    "x",
  );

  const chairMat = slabOf({ x: 34, y: 82, w: 94, d: 68, r: 8 }, 7, 0.8, PROJECTION, 6, 0.2);

  // Desk legs + feet + rear brace
  const legCoords = [
    [14, 10],
    [154, 10],
    [14, 70],
    [154, 70],
  ];
  const deskFeet = legCoords.map(([lx, ly]) => box(lx - 1, ly - 1, 8, 8, 7, 2.5, 1, 0.3));
  const deskLegs = legCoords.map(([lx, ly]) => box(lx, ly, 6, 6, 9.5, 46.5, 0.8, 0.4));
  const rearBrace = box(20, 11, 134, 3.5, 22, 4, 0.6, 0.3);

  // Under-desk SRE workstation tower system
  const towerFeet = [
    [128, 22],
    [148, 22],
    [128, 62],
    [148, 62],
  ].map(([tx, ty]) => cyl(tx, ty, 2.6, 7, 2.5, 12));
  const towerBody = box(124, 16, 28, 52, 9.5, 43, 2.2, 0.7);
  const towerFrontVents: string[] = [];
  for (let i = 0; i < 6; i++) {
    const vz = 16 + i * 3.6;
    towerFrontVents.push(
      pathOf([pt([128, 68.1, vz]), pt([148, 68.1, vz])]),
    );
  }
  const towerPowerBtn = cyl(145.5, 68.2, 1.8, 46, 0.8, 14);
  const towerLedPos: Flat[] = [
    pt([130.5, 68.2, 46.5]),
    pt([134.5, 68.2, 46.5]),
    pt([138.5, 68.2, 46.5]),
  ];

  // Desk tabletop + desk mat + screws + cable grommet
  const deskTop = slabOf(DESK_PLAN, DESK_TOP_Z, DESK_H, PROJECTION, 8, 1);
  const zTop = DESK_TOP_Z + DESK_H; // 62
  const deskMat = slabOf({ x: 38, y: 36, w: 86, d: 38, r: 3 }, zTop, 0.8, PROJECTION, 6, 0.15);
  const deskScrews: Flat[] = [
    [15, 11],
    [158, 11],
    [15, 75],
    [158, 75],
  ].map(([sx, sy]) => pt([sx, sy, zTop + 0.05]));
  const grommet = cyl(82, 13, 5.5, zTop, 1.1, 18);

  // Main wide Exibit monitor facing the SRE (+Y direction)
  const monitorBase = box(60, 14, 44, 18, zTop, 2.4, 2.4, 0.5);
  const monitorNeck = box(78, 19, 8, 7, zTop + 2.4, 28, 1.2, 0.4);
  const monitorCollar = box(74, 21, 16, 6, zTop + 26, 6, 1.2, 0.4);
  const monitorBody = box(36, 24, 92, 6, zTop + 18, 52, 2.6, 0.7);
  // Screen local space: 84 x 44 units on the front face (y = 30.15)
  const monitorScreenTransform = faceMatrix(
    [40, 30.15, zTop + 66],
    [1, 0, 0],
    [0, 0, -1],
  );

  // Secondary vertical log monitor on the left
  const sideArm = box(28, 22, 10, 4, zTop + 34, 4, 0.8, 0.3);
  const sideMonitor = box(14, 20, 20, 5.5, zTop + 16, 48, 2, 0.5);
  const sideScreenTransform = faceMatrix(
    [16.5, 25.65, zTop + 60],
    [1, 0, 0],
    [0, 0, -1],
  );

  // Mechanical keyboard with individual keycaps (plus highlighted orange Enter key!)
  const kbZ = zTop + 0.8;
  const keyboardBase = box(54, 48, 44, 16, kbZ, 2.6, 1.5, 0.4);
  const keycaps: SolidPaths[] = [];
  for (let row = 0; row < 3; row++) {
    for (let col = 0; col < 10; col++) {
      if (row === 1 && col >= 8) continue; // room for Enter key
      keycaps.push(
        box(56.2 + col * 3.95, 50 + row * 4.4, 3.1, 3.3, kbZ + 2.6, 1.2, 0.4, 0.15),
      );
    }
  }
  const enterKey = box(56.2 + 8 * 3.95, 54.4, 7.1, 3.3, kbZ + 2.6, 1.35, 0.4, 0.15);

  // Ergonomic mouse beside keyboard
  const mouseBody = slabOf({ x: 106, y: 50, w: 9.5, d: 14, r: 4.5 }, kbZ, 3.2, PROJECTION, 6, 0.9);

  // Coffee mug on right side of desk
  const mugBody = cyl(142, 48, 5.2, zTop, 11.5, 18);
  const mugHandle = pathOf([
    pt([146.5, 48, zTop + 9]),
    pt([150.2, 48, zTop + 8.5]),
    pt([150.2, 48, zTop + 3.5]),
    pt([146.5, 48, zTop + 3]),
  ]);
  const mugSteamOrigin = pt([142, 48, zTop + 13]);

  // Minimalist desk lamp on far right back corner
  const lampBase = cyl(152, 20, 6.2, zTop, 2, 18);
  const lampPost = cyl(152, 20, 1.4, zTop + 2, 38, 12);
  const lampHead = box(142, 17, 15, 7, zTop + 38, 4.5, 1.8, 0.4);

  // Ergonomic swivel chair (positioned right in front of keyboard at x=78, y=106)
  const chX = 78;
  const chY = 104;
  const casterAngles = [0, 72, 144, 216, 288];
  const chairCasters: SolidPaths[] = [];
  const chairArms: SolidPaths[] = [];
  for (const ang of casterAngles) {
    const rad = (ang * Math.PI) / 180;
    const tx = chX + Math.cos(rad) * 20;
    const ty = chY + Math.sin(rad) * 20;
    chairCasters.push(cyl(tx, ty, 3, 7.8, 4, 14));
    chairArms.push(
      slabOf(
        {
          x: Math.min(chX, tx) - 2,
          y: Math.min(chY, ty) - 2,
          w: Math.abs(tx - chX) + 4,
          d: Math.abs(ty - chY) + 4,
          r: 1.8,
        },
        11.8,
        3.2,
        PROJECTION,
        4,
        0.4,
      ),
    );
  }
  const chairHub = cyl(chX, chY, 5.5, 11.2, 6, 18);
  const chairColumn = cyl(chX, chY, 2.8, 17.2, 20, 16);
  const chairMech = box(chX - 7, chY - 6, 14, 12, 36.2, 4.2, 1.4, 0.4);
  const chairSeat = slabOf({ x: chX - 18, y: chY - 17, w: 36, d: 34, r: 7 }, 40.4, 5.2, PROJECTION, 6, 1.2);
  const chairSpine = box(chX - 3, chY + 13, 6, 4.5, 42, 34, 1.2, 0.4);
  const chairBack = slabOf({ x: chX - 16, y: chY + 14, w: 32, d: 6.5, r: 3 }, 54, 34, PROJECTION, 6, 1);
  const armrestBack = box(chX - 22, chY - 8, 4.2, 18, 52, 2.6, 1, 0.3);
  const armrestFront = box(chX + 17.8, chY - 8, 4.2, 18, 52, 2.6, 1, 0.3);

  // Articulated SRE sitting on the chair & working at the keyboard!
  const sreShoes = [
    slabOf({ x: chX - 13, y: chY - 30, w: 9, d: 15, r: 3.5 }, 7.8, 5, PROJECTION, 6, 0.6),
    slabOf({ x: chX + 4, y: chY - 30, w: 9, d: 15, r: 3.5 }, 7.8, 5, PROJECTION, 6, 0.6),
  ];
  const sreShins = [
    box(chX - 12.5, chY - 21, 8, 8, 12.8, 29, 3, 0.5),
    box(chX + 4.5, chY - 21, 8, 8, 12.8, 29, 3, 0.5),
  ];
  const sreThighs = [
    slabOf({ x: chX - 14, y: chY - 21, w: 11, d: 28, r: 4.5 }, 44.5, 9, PROJECTION, 6, 0.8),
    slabOf({ x: chX + 3, y: chY - 21, w: 11, d: 28, r: 4.5 }, 44.5, 9, PROJECTION, 6, 0.8),
  ];
  const sreTorso = slabOf(
    { x: chX - 14.5, y: chY - 10, w: 29, d: 19, r: 7 },
    52,
    31,
    PROJECTION,
    6,
    1.5,
  );
  const sreHoodCollar = slabOf(
    { x: chX - 11, y: chY - 6, w: 22, d: 13, r: 5 },
    81.5,
    5,
    PROJECTION,
    6,
    0.8,
  );
  const sreNeck = cyl(chX, chY - 1, 4.4, 85, 6, 16);
  const sreHead = slabOf(
    { x: chX - 9.5, y: chY - 10.5, w: 19, d: 19, r: 7.5 },
    89.5,
    21,
    PROJECTION,
    8,
    1.8,
  );
  const sreHeadband = pathOf([
    pt([chX - 10.5, chY - 1, 100.5]),
    pt([chX - 7.5, chY - 1, 111.5]),
    pt([chX, chY - 1, 113.5]),
    pt([chX + 7.5, chY - 1, 111.5]),
    pt([chX + 10.5, chY - 1, 100.5]),
  ]);
  const sreEarBack = box(chX - 12.2, chY - 4, 3.2, 7.5, 95.5, 8.5, 1.4, 0.3);
  const sreEarFront = box(chX + 9, chY - 4, 3.2, 7.5, 95.5, 8.5, 1.4, 0.3);

  // Arms reaching forward cleanly onto the mechanical keyboard
  const sreArmBack = slabOf(
    { x: chX - 18.5, y: chY - 38, w: 8, d: 31, r: 3.5 },
    64,
    8,
    PROJECTION,
    6,
    0.7,
  );
  const sreArmFront = slabOf(
    { x: chX + 10.5, y: chY - 38, w: 8, d: 31, r: 3.5 },
    64,
    8,
    PROJECTION,
    6,
    0.7,
  );
  const sreHandBack = slabOf({ x: chX - 17, y: chY - 43, w: 7, d: 8.5, r: 3 }, 64.8, 3.8, PROJECTION, 6, 0.4);
  const sreHandFront = slabOf({ x: chX + 7, y: chY - 43, w: 7, d: 8.5, r: 3 }, 64.8, 3.8, PROJECTION, 6, 0.4);

  // Wires neatly connecting the tower to the desk grommet
  const cablePower: Flat[] = [
    pt([138, 16, 44]),
    pt([136, 9, 44]),
    pt([112, 9, 52]),
    pt([85, 13, 62.5]),
  ];
  const cableDisplay: Flat[] = [
    pt([132, 16, 38]),
    pt([126, 7, 38]),
    pt([104, 7, 48]),
    pt([81, 13, 62.5]),
  ];

  return {
    baseFeet,
    basePlate,
    baseGroove,
    baseScrews,
    rulerTicks,
    chairMat,
    deskLegs,
    deskFeet,
    rearBrace,
    towerFeet,
    towerBody,
    towerFrontVents,
    towerPowerBtn,
    towerLedPos,
    deskTop,
    deskMat,
    deskScrews,
    grommet,
    monitorBase,
    monitorNeck,
    monitorCollar,
    monitorBody,
    monitorScreenTransform,
    sideArm,
    sideMonitor,
    sideScreenTransform,
    keyboardBase,
    keycaps,
    enterKey,
    mouseBody,
    mugBody,
    mugHandle,
    mugSteamOrigin,
    lampBase,
    lampPost,
    lampHead,
    chairCasters,
    chairArms,
    chairHub,
    chairColumn,
    chairMech,
    chairSeat,
    chairSpine,
    chairBack,
    armrestBack,
    armrestFront,
    sreShoes,
    sreShins,
    sreThighs,
    sreTorso,
    sreHoodCollar,
    sreNeck,
    sreHead,
    sreHeadband,
    sreEarBack,
    sreEarFront,
    sreArmBack,
    sreArmFront,
    sreHandBack,
    sreHandFront,
    cablePower,
    cableDisplay,
  };
})();
