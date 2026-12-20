import { type PointerEvent, useEffect, useRef, useState } from "react";

import { axisTicks } from "@/lib/chart";
import { formatCents, formatEuros } from "@/lib/money";

type Point = { label: string; cents: number | null };

const HEIGHT = 240;
const TOP = 12;
const BOTTOM = 28;
const LEFT = 60;
const RIGHT = 28;

// Half the widest tooltip, so that it never leaves the chart.
const TOOLTIP_HALF = 80;

// Below this, labels would touch: show one in two, one in three…
const LABEL_WIDTH = 44;

/** Cents over time, drawn in real pixels so that text keeps its size on a phone. */
export function LineChart({ points }: { points: Point[] }) {
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [hovered, setHovered] = useState<number | null>(null);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    if (frame.current) {
      observer.observe(frame.current);
    }

    return () => observer.disconnect();
  }, []);

  const known = points.flatMap((point, index) =>
    point.cents === null ? [] : [{ ...point, index, cents: point.cents }],
  );
  const ticks = axisTicks(Math.max(0, ...known.map((point) => point.cents)));
  const top = ticks[ticks.length - 1];

  // Screen positions, in whole pixels.
  const gap = (width - LEFT - RIGHT) / (points.length - 1);
  const base = HEIGHT - BOTTOM;
  const x = (index: number) => Math.round(LEFT + index * gap);
  const y = (cents: number) => Math.round(base - ((base - TOP) * cents) / top);

  const line = known.map((point) => `${x(point.index)},${y(point.cents)}`).join(" ");
  const labelEvery = Math.max(1, Math.ceil(LABEL_WIDTH / gap));
  const last = known[known.length - 1];
  const active = known.find((point) => point.index === hovered);

  const inside = (position: number) =>
    Math.min(Math.max(position, TOOLTIP_HALF), width - TOOLTIP_HALF);

  // The nearest point wins: nobody has to aim at a dot.
  function follow(event: PointerEvent<SVGSVGElement>) {
    const position = event.clientX - event.currentTarget.getBoundingClientRect().left;
    setHovered(Math.round((position - LEFT) / gap));
  }

  return (
    <div ref={frame} className="chart">
      {width > 0 && (
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          aria-label="Pourboires confirmés dans le temps. Les chiffres sont dans le tableau qui suit."
          onPointerMove={follow}
          onPointerDown={follow}
          onPointerLeave={() => setHovered(null)}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line className="grid" x1={LEFT} x2={width - RIGHT} y1={y(tick)} y2={y(tick)} />
              <text x={LEFT - 10} y={y(tick)} dy="0.35em" textAnchor="end">
                {formatEuros(tick)}
              </text>
            </g>
          ))}

          {points.map(
            (point, index) =>
              index % labelEvery === 0 && (
                <text key={point.label} x={x(index)} y={HEIGHT - 6} textAnchor="middle">
                  {point.label}
                </text>
              ),
          )}

          {active && (
            <line className="crosshair" x1={x(active.index)} x2={x(active.index)} y1={TOP} y2={base} />
          )}

          {last && (
            <>
              <polygon
                className="area"
                points={`${x(known[0].index)},${base} ${line} ${x(last.index)},${base}`}
              />
              <polyline className="line" points={line} />
              {known.map((point) => (
                <circle
                  key={point.label}
                  className="dot"
                  cx={x(point.index)}
                  cy={y(point.cents)}
                  r={point === active ? 6 : 4}
                />
              ))}
            </>
          )}
        </svg>
      )}

      {active && (
        <p className="tooltip" style={{ left: inside(x(active.index)), top: y(active.cents) }}>
          <strong>{formatCents(active.cents)}</strong> {active.label}
        </p>
      )}
    </div>
  );
}
