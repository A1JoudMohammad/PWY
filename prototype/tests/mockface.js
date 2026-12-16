/* Synthetic face for tests. Sets globalThis.__faceBuild(person, opts) -> 478 landmarks (normalised picture coordinates). */
(() => {
  let seed = 5; const rnd = () => (seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296;
  const gauss = () => Math.sqrt(-2 * Math.log(rnd() || 1e-9)) * Math.cos(2 * Math.PI * rnd());
  const BASE = { 33:[-.12,-.06],133:[-.05,-.055],362:[.05,-.055],263:[.12,-.06],159:[-.085,-.075],386:[.085,-.075],105:[-.09,-.105],334:[.09,-.105],
    70:[-.13,-.10],300:[.13,-.10],168:[0,-.06],6:[0,-.035],1:[0,.05],2:[0,.065],129:[-.04,.06],358:[.04,.06],0:[0,.10],13:[0,.11],14:[0,.112],17:[0,.13],
    61:[-.055,.11],291:[.055,.11],152:[0,.20],10:[0,-.2],234:[-.19,-.02],454:[.19,-.02],172:[-.12,.14],397:[.12,.14] };
  /* person: multipliers for [eyes, nose, mouth, face width, face height, jaw] around 1 */
  const PEOPLE = { ana: [1,1,1,1,1,1], sara: [1.05, .95, 1.05, .96, 1.04, .95] };
  globalThis.__faceBuild = (person, o = {}) => {
    const m = PEOPLE[person], k = o.size ?? 1.2, W = o.W ?? 640, H = o.H ?? 480, noise = o.noise ?? 0.0007;
    const lm = Array.from({ length: 478 }, () => ({ x: .5, y: .5, z: 0 }));
    const eyes = new Set([33,133,362,263,159,386]), nose = new Set([129,358,1,2,6]), mouth = new Set([61,291,0,13,14,17]);
    for (const [i, [ux, uy]] of Object.entries(BASE)) {
      const id = +i; let x = ux, y = uy;
      if (eyes.has(id)) x *= m[0]; if (nose.has(id)) x *= m[1]; if (mouth.has(id)) x *= m[2];
      if ([234,454].includes(id)) x *= m[3]; if ([10,152].includes(id)) y *= m[4]; if ([172,397].includes(id)) x *= m[5];
      if (o.yaw) x += o.yaw * (id === 1 || id === 2 ? 1 : 0.15);
      if (o.smile && [61,291].includes(id)) y -= 0.02; if (o.open && id === 14) y += 0.05;
      const roll = o.roll || 0, rx = x * Math.cos(roll) - y * Math.sin(roll), ry = x * Math.sin(roll) + y * Math.cos(roll);
      lm[id] = { x: .5 + (o.dx ?? 0) + rx * k * H / W + noise * gauss(), y: (o.cy ?? .5) + ry * k + noise * gauss(), z: noise * gauss() };
    }
    return lm;
  };
})();
