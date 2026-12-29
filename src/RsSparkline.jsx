import React from 'react';

export default function RsSparkline({
  data,
  ma10Data = null,
  dtlLine = null,
  status,
  isBlueDot = false,
  rsVsHigh = 0,
  width = 128,
  height = 36,
}) {
  if (!Array.isArray(data) || data.length < 2) return null;

  const validMa10 = Array.isArray(ma10Data) && ma10Data.length === data.length
    ? ma10Data.filter((v) => Number.isFinite(Number(v))).map(Number)
    : [];
  const allVals = [...data, ...validMa10];
  if (dtlLine && Number.isFinite(Number(dtlLine.y1)) && Number.isFinite(Number(dtlLine.y2))) {
    allVals.push(Number(dtlLine.y1), Number(dtlLine.y2));
  }

  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const span = maxVal - minVal || 0.0001;

  const padX = 4;
  const padY = 5;
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;

  const toX = (idx) => padX + (idx / (data.length - 1)) * innerW;
  const toY = (val) => padY + innerH - ((val - minVal) / span) * innerH;

  const points = data.map((val, i) => [toX(i), toY(val)]);

  const polylinePoints = points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const ma10Polyline = validMa10.length === data.length
    ? ma10Data.map((val, i) => `${toX(i).toFixed(1)},${toY(Number(val)).toFixed(1)}`).join(' ')
    : null;
  const firstPt = points[0];
  const lastPt = points[points.length - 1];
  const areaPath = `M ${firstPt[0].toFixed(1)},${(height - 2).toFixed(1)} L ${points
    .map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`)
    .join(' L ')} L ${lastPt[0].toFixed(1)},${(height - 2).toFixed(1)} Z`;

  let strokeColor = '#38bdf8'; // Default cyan
  let fillRgba = 'rgba(56, 189, 248, 0.14)';
  if (isBlueDot || rsVsHigh >= 98.5) {
    strokeColor = '#00E676'; // MarketSurge / IBD Blue-Green RS New High
    fillRgba = 'rgba(0, 230, 118, 0.16)';
  } else if (dtlLine) {
    strokeColor = '#fbbf24'; // Gold DTL Breakout
    fillRgba = 'rgba(251, 191, 36, 0.15)';
  } else if (status === 'c_and_h') {
    strokeColor = '#c084fc'; // Purple Cup & Handle
    fillRgba = 'rgba(192, 132, 252, 0.16)';
  } else if (status === 'cup') {
    strokeColor = '#f59e0b'; // Amber Cup
    fillRgba = 'rgba(245, 158, 11, 0.14)';
  }

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      style={{ display: 'block', overflow: 'visible', pointerEvents: 'none' }}
    >
      {/* 52W RS High Reference Line */}
      <line
        x1={padX}
        y1={padY}
        x2={width - padX}
        y2={padY}
        stroke="rgba(148, 163, 184, 0.22)"
        strokeWidth="1"
        strokeDasharray="2,2"
      />
      {/* Area Fill */}
      <path d={areaPath} fill={fillRgba} />
      {/* RS 10W (50d) Moving Average Overlay */}
      {ma10Polyline && (
        <polyline
          fill="none"
          stroke="#f59e0b"
          strokeWidth="1.2"
          strokeDasharray="3,2"
          strokeOpacity="0.85"
          points={ma10Polyline}
        />
      )}
      {/* RS Downtrend Line Breakout Overlay */}
      {dtlLine && Number.isFinite(Number(dtlLine.x1)) && Number.isFinite(Number(dtlLine.x2)) && (
        <line
          x1={toX(Math.max(0, Math.min(data.length - 1, Number(dtlLine.x1))))}
          y1={toY(Number(dtlLine.y1))}
          x2={toX(Math.max(0, Math.min(data.length - 1, Number(dtlLine.x2))))}
          y2={toY(Number(dtlLine.y2))}
          stroke="#fbbf24"
          strokeWidth="1.35"
          strokeDasharray="2,2"
        />
      )}
      {/* RS Line Curve */}
      <polyline
        fill="none"
        stroke={strokeColor}
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={polylinePoints}
      />
      {/* Endpoint / Blue Dot Marker */}
      {(isBlueDot || rsVsHigh >= 98.5) ? (
        <>
          <circle
            cx={lastPt[0]}
            cy={lastPt[1]}
            r="4.5"
            fill="rgba(56, 189, 248, 0.35)"
          />
          <circle
            cx={lastPt[0]}
            cy={lastPt[1]}
            r="2.8"
            fill="#00f2fe"
            stroke="#ffffff"
            strokeWidth="1"
          />
        </>
      ) : (
        <circle
          cx={lastPt[0]}
          cy={lastPt[1]}
          r="2.2"
          fill={strokeColor}
        />
      )}
    </svg>
  );
}
