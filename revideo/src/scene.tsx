import { makeScene2D, Rect, Txt, Circle, Line, Img, blur } from "@revideo/2d";
import { all, createRef, useScene, waitFor, tween } from "@revideo/core";

type XY = [number, number];
const clamp = (n: number) => Math.max(0, Math.min(1, n));
const smooth = (n: number) => { const t = clamp(n); return t * t * (3 - 2 * t); };
const lerp = (a: number, b: number, p: number) => a + (b - a) * p;
const between = (a: XY, b: XY, p: number): XY => [lerp(a[0], b[0], p), lerp(a[1], b[1], p)];

export default makeScene2D("cinetra-motion", function* (view) {
  const data = useScene().variables.get("spec", {} as any)();
  const { scene, style, visual_plan: plan } = data;
  const w = style.width,
    h = style.height;
  view.fill(style.background);
  if (plan) {
    const labels: string[] = plan.labels;
    const accent = style.accent, ink = style.foreground;
    const updates: ((p: number) => void)[] = [];
    // Sparse labels sit outside the artwork; narration stays in the audio track.
    const text = (value: string, x: number, y: number, width: number, size = h * .043) => {
      const node = new Txt({text: value, position: [x, y], width,
        fontFamily: style.font, fontSize: Math.min(size, width * 3.3 / Math.max(value.length, 4),
          width / (.65 * Math.max(...value.split(/\s+/).map(word => word.length), 1))),
        lineHeight: "120%", textWrap: true, textAlign: "center", fill: ink});
      view.add(node); return node;
    };
    const circle = (position: XY, size: number, fill = accent, opacity = 1) => {
      const node = new Circle({position, size, fill, opacity}); view.add(node); return node;
    };
    const path = (points: XY[], opacity = .35, color = accent, width = h * .004) => {
      const node = new Line({points, stroke: color, lineWidth: width, opacity,
        lineCap: "round", lineJoin: "round"}); view.add(node); return node;
    };

    if (plan.kind === "image" || plan.kind === "illustration" || plan.kind === "cutout") {
      // Only Python-decoded local PNGs are accepted; never fetch a user URL.
      if (!data.asset || !/^data:image\/png;base64,[A-Za-z0-9+/=]+$/.test(data.asset.src)) {
        throw new Error("A real embedded raster is required for image scenes");
      }
      const asset = data.asset;
      const isCutout = plan.kind === "cutout";
      const aspect = asset.width / asset.height;
      const coverWidth = Math.max(w, h * aspect);
      if (!isCutout) {
        const back = new Img({src: asset.src, width: coverWidth * 1.1, opacity: .22,
          filters: [blur(h * .045)]});
        view.add(back);
        updates.push(p => {back.scale(1 + .045 * p); back.position.x(w * (.018 - .035 * p));});
      } else {
        const halo = new Circle({size: h * .71, fill: accent, opacity: .065, x: w * .07, y: h * .035});
        view.add(halo);
        const orbit = new Circle({size: h * .83, stroke: accent, lineWidth: h * .0015,
          opacity: .16, x: w * .07, y: h * .035});
        view.add(orbit);
        updates.push(p => halo.scale(1 + .055 * Math.sin(p * Math.PI * 2)));
      }
      const maxHeight = h * (isCutout ? .64 : .82);
      // Landscape photographs/illustrations fill the frame. Portrait originals
      // remain uncropped over a blurred extension, preserving the whole subject.
      const width = !isCutout && aspect >= 1.4 ? coverWidth * 1.025
        : Math.min(w * (isCutout ? .7 : .88), maxHeight * aspect);
      const subject = new Img({src: asset.src, width, y: h * .035});
      view.add(subject);
      updates.push(p => {
        const enter = smooth(p / .14);
        subject.opacity(enter);
        subject.scale(lerp(.92, 1.045, p) * lerp(.94, 1, enter));
        subject.position.x(isCutout ? lerp(-w * .09, w * .07, smooth(p)) : w * .018 * Math.sin(p * Math.PI));
        subject.position.y(h * .035 + (isCutout ? h * .018 * Math.sin(p * Math.PI * 2) : 0));
        if (isCutout) subject.rotation(lerp(-3, 3, smooth(p)));
      });
      // Labels name the whole illustration, never an unverified detail inside it.
      labels.slice(0, 4).forEach((label, index, list) => {
        const card = new Rect({position: [0, h * .345], width: w * .78, height: h * .095,
          radius: h * .016, fill: style.background, opacity: 0});
        const caption = new Txt({text: label, width: w * .7, fontFamily: style.font,
          fontSize: Math.min(h * .046, w * 1.1 / Math.max(label.length, 4)),
          fill: ink, textAlign: "center", textWrap: true});
        card.add(caption); view.add(card);
        updates.push(p => {
          const segment = p * list.length - index;
          card.opacity(smooth(segment / .12) * (1 - smooth((segment - .86) / .14)));
          card.position.y(h * (.36 - .015 * smooth(segment / .12)));
        });
      });
    } else if (plan.kind === "network") {
      const count = labels.length;
      const columns = count <= 3 ? count : 3;
      const slots: XY[] = labels.map((_, i) => {
        const column = count <= 3 ? i : i % 3;
        const rows = count <= 3 ? 1 : Math.ceil((count - column) / 3);
        const row = count <= 3 ? 0 : Math.floor(i / 3);
        return [lerp(-w * .33, w * .33, column / (columns - 1)), (row - (rows - 1) / 2) * h * .29 + h * .015];
      });
      const edges: [number, number][] = [];
      slots.forEach((a, i) => slots.forEach((b, j) => {
        const left = count <= 3 ? i : i % 3;
        const right = count <= 3 ? j : j % 3;
        if (right === left + 1) edges.push([i, j]);
      }));
      edges.forEach(([i, j], index) => {
        const a = slots[i], b = slots[j];
        const line = path([a, b], .25);
        updates.push(p => line.end(smooth((p - .05 * (i % columns)) / .3)));
        for (let packet = 0; packet < 2; packet++) {
          const dot = circle(a, h * .013, ink, 0);
          updates.push(p => {
            const t = (p * (plan.focus === "flow" ? 3.6 : 2.3) + packet * .5 + index * .137) % 1;
            dot.position(between(a, b, t));
            dot.opacity(smooth(p / .18) * Math.sin(t * Math.PI) * .95);
          });
        }
      });
      slots.forEach((position, index) => {
        const glow = circle(position, h * .16, accent, .075);
        const ring = new Circle({position, size: h * .116, fill: style.background,
          stroke: accent, lineWidth: h * .005}); view.add(ring);
        const core = circle(position, h * .039, accent);
        const label = text(labels[index], position[0], position[1] + h * .107, w * .245, h * .041);
        updates.push(p => {
          const activation = .5 + .5 * Math.sin((p * 2.5 - (index % columns) * .22) * Math.PI * 2);
          const reveal = smooth((p - index * .024) / .18);
          ring.scale(lerp(.72, 1, reveal)); ring.opacity(reveal);
          core.scale(.75 + activation * .6); core.opacity(reveal);
          glow.scale(.85 + .27 * activation); glow.opacity(reveal * (.05 + .09 * activation));
          label.opacity(reveal);
        });
      });
    } else if (plan.kind === "process") {
      const count = labels.length;
      const span = w * .73;
      const slots: XY[] = labels.map((_, i) => [lerp(-span / 2, span / 2, i / (count - 1)), h * .025]);
      const diameter = Math.min(h * .21, span / count * .65);
      path([slots[0], slots[count - 1]], .2, ink, h * .003);
      const fill = path([slots[0], slots[count - 1]], .8, accent, h * .005);
      updates.push(p => fill.end(smooth(p)));
      slots.forEach((position, i) => {
        const gear = new Rect({position, size: diameter, radius: diameter * .22,
          fill: style.background, stroke: accent, lineWidth: h * .004, rotation: 45}); view.add(gear);
        const dot = circle(position, diameter * .25, accent);
        const label = text(labels[i], position[0], h * .245, span / count * 1.1, h * .04);
        const order = text(String(i + 1).padStart(2, "0"), position[0], -h * .22, diameter * 1.1, h * .026);
        order.fill(accent); order.opacity(.6);
        updates.push(p => {
          const local = p * count - i;
          const active = Math.exp(-Math.pow(local - .65, 2) / .2);
          gear.rotation(45 + smooth(local) * 90);
          gear.scale(.88 + .12 * smooth((p - i * .027) / .18) + .09 * active);
          gear.lineWidth(h * (.003 + active * .004));
          dot.scale(.7 + active * .7); label.opacity(.48 + .52 * smooth(local + .2));
        });
      });
      const unit = new Rect({size: diameter * .34, radius: diameter * .17, fill: ink,
        shadowColor: accent, shadowBlur: h * .025}); view.add(unit);
      updates.push(p => {
        const travel = smooth(p);
        unit.position(between(slots[0], slots[count - 1], travel));
        unit.rotation(travel * 180);
        unit.radius(diameter * (.17 - .13 * travel));
        unit.opacity(smooth(p / .08) * (1 - smooth((p - .94) / .06)));
      });
    } else if (plan.kind === "comparison") {
      const count = labels.length;
      const columns = Math.min(count, 3), rows = Math.ceil(count / columns);
      const cell = w * .86 / columns;
      labels.forEach((label, index) => {
        const column = index % columns, row = Math.floor(index / columns);
        const x = (column - (columns - 1) / 2) * cell;
        const y = (row - (rows - 1) / 2) * h * .35;
        const scale = rows > 1 ? .62 : 1;
        if (column) path([[x - cell / 2, y - h * .19 * scale], [x - cell / 2, y + h * .22 * scale]], .14, ink);
        text(label, x, y + h * .2 * scale, cell * .88, h * .039);
        // Identical populations avoid implying unapproved numerical differences.
        for (let i = 0; i < 9; i++) {
          const row = Math.floor(i / 3), column = i % 3;
          const spacing = Math.min(cell * .17, h * .085 * scale);
          const node = new Rect({size: spacing * .55, radius: spacing * .16,
            fill: index % 2 ? ink : accent}); view.add(node);
          updates.push(p => {
            const organize = smooth((p - .1) / .48);
            const theta = i / 9 * Math.PI * 2 + p * .45;
            const loose: XY = [x + Math.cos(theta) * spacing * 1.22, y + Math.sin(theta) * spacing * 1.22 - h * .015];
            const ordered: XY = [x + (column - 1) * spacing, y + (row - 1) * spacing - h * .015];
            const phase = (p * 1.9 - index / count + 2) % 1;
            const emphasis = .5 + .5 * Math.sin(phase * Math.PI * 2);
            node.position(between(loose, ordered, organize));
            node.rotation(lerp(30 + i * 12, 0, organize));
            node.scale((.72 + .28 * smooth(p / .13)) * (1 + emphasis * .12));
            node.opacity(.5 + emphasis * .5);
          });
        }
        const underline = path([[x - cell * .32, y + h * .29 * scale], [x + cell * .32, y + h * .29 * scale]], .8);
        updates.push(p => underline.end(smooth((p * count - index) / .6)));
      });
    } else if (plan.kind === "kinetic") {
      const words = labels.length ? labels : [scene.title];
      words.slice(0, 6).forEach((label: string, index: number, list: string[]) => {
        const node = text(label, 0, 0, w * .8, h * .105);
        const underline = path([[-w * .23, h * .12], [w * .23, h * .12]], .8);
        updates.push(p => {
          const local = p * list.length - index;
          const enter = smooth(local / .18), exit = smooth((local - .8) / .2);
          node.opacity(enter * (1 - exit));
          node.position([lerp(-w * .09, 0, enter) + exit * w * .09, h * -.015]);
          node.scale(lerp(.94, 1.035, clamp(local)));
          underline.end(smooth(local / .6)); underline.opacity(enter * (1 - exit));
        });
      });
    } else {
      throw new Error("Unsupported trusted motion recipe");
    }

    const header = new Rect({width: w, height: h * .145, y: -h * .4275,
      fill: style.background, opacity: .93}); view.add(header);
    text(scene.title, 0, -h * .402, w * .87, h * .042);
    if (plan.kind === "illustration") {
      const disclosure = text("AI illustration", w * .35, h * .445, w * .25, h * .025);
      disclosure.opacity(.82);
    }
    path([[-w * .43, -h * .332], [-w * .33, -h * .332]], .9, accent, h * .004);
    const phases = Math.max(2, plan.actions.length);
    for (let i = 0; i < phases; i++) {
      const marker = circle([w * .37 + i * w * .025, -h * .331], h * .007, accent, .25);
      updates.push(p => marker.opacity(p >= i / phases ? .9 : .2));
    }
    // One clock drives every frame, with no reveal-then-static hold.
    yield* tween(scene.duration, p => updates.forEach(update => update(p)));
    return;
  }

  // Preserve the legacy template for existing short-animation approvals.
  const bar = createRef<Rect>();
  const dot = createRef<Circle>();
  view.add(
    <>
      <Txt
        text="CINETRA / MOTION"
        y={-h * 0.31}
        fontFamily={style.font}
        fontSize={h * 0.035}
        fill={style.accent}
      />
      <Txt
        text={scene.title}
        y={-h * 0.12}
        width={w * 0.84}
        textWrap={true}
        textAlign="center"
        fontFamily={style.font}
        fontSize={Math.min(h * 0.085, (w * 1.25) / scene.title.length)}
        fill={style.foreground}
      />
      <Rect
        width={w * 0.7}
        height={4}
        y={h * 0.16}
        fill={style.foreground}
        opacity={0.15}
      />
      <Rect ref={bar} width={0} height={4} y={h * 0.16} fill={style.accent} />
      <Circle
        ref={dot}
        size={h * 0.055}
        x={-w * 0.35}
        y={h * 0.16}
        fill={style.accent}
      />
      <Txt
        text="ONE STYLE. MANY RENDERERS."
        y={h * 0.32}
        fontFamily={style.font}
        fontSize={h * 0.03}
        fill={style.foreground}
      />
    </>,
  );
  yield* all(
    bar().width(w * 0.7, scene.duration - 0.5),
    dot().position.x(w * 0.35, scene.duration - 0.5),
  );
  yield* waitFor(0.5);
});
