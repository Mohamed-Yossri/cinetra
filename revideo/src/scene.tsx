import { makeScene2D, Rect, Txt, Circle } from "@revideo/2d";
import { all, createRef, useScene, waitFor } from "@revideo/core";

export default makeScene2D("cinetra-motion", function* (view) {
  const data = useScene().variables.get("spec", {} as any)();
  const { scene, style } = data;
  const w = style.width,
    h = style.height;
  const bar = createRef<Rect>();
  const dot = createRef<Circle>();
  view.fill(style.background);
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
