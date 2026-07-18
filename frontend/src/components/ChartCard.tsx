import {
  CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { chartPalette, useTheme } from '../theme/ThemeProvider';
import { useFormatters } from '../hooks/useFormatters';

export interface ChartPoint {
  timestamp: string;
  value: number | null;
}

interface Props {
  title: string;
  unit: string;
  data: ChartPoint[];
  seriesIndex?: number;
  domain?: [number | 'auto', number | 'auto'];
}

export function ChartCard({ title, unit, data, seriesIndex = 0, domain }: Props) {
  const { theme } = useTheme();
  const palette = chartPalette(theme);
  const { formatTime } = useFormatters();
  const color = palette.series[seriesIndex % palette.series.length];

  return (
    <div className="card" role="img" aria-label={`${title} (${unit})`}>
      <h3>
        {title} <span className="muted small">({unit})</span>
      </h3>
      <div style={{ width: '100%', height: 180 }}>
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
            <CartesianGrid stroke={palette.grid} strokeDasharray="3 3" />
            <XAxis
              dataKey="timestamp"
              tickFormatter={formatTime}
              stroke={palette.axis}
              tick={{ fill: palette.axis, fontSize: 11 }}
              minTickGap={40}
            />
            <YAxis
              stroke={palette.axis}
              tick={{ fill: palette.axis, fontSize: 11 }}
              domain={domain ?? ['auto', 'auto']}
              width={70}
            />
            <Tooltip
              labelFormatter={(v) => formatTime(String(v))}
              formatter={(value) => [`${value} ${unit}`, title]}
              contentStyle={{
                background: palette.tooltipBg,
                border: `1px solid ${palette.tooltipBorder}`,
                borderRadius: 8,
                color: palette.tooltipText,
              }}
              labelStyle={{ color: palette.tooltipText }}
            />
            <Line
              type="monotone"
              dataKey="value"
              stroke={color}
              strokeWidth={2}
              dot={false}
              isAnimationActive={false}
              connectNulls
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
