import type { ChartSlotConfig, DashboardTheme, ChartFormatOptions } from "../types";
import { formatValueWithScale, type NumberScaleMode } from "../utils/formatters";

interface ChartPreviewRendererProps {
  chart: ChartSlotConfig;
  theme: DashboardTheme;
  formatOptions?: ChartFormatOptions;
  numberScale?: NumberScaleMode;
  onSegmentClick?: (column: string, value: any) => void;
  activeFilterValue?: any;
  interactive?: boolean;
}

export function ChartPreviewRenderer({
  chart,
  theme,
  formatOptions,
  numberScale = "full",
  onSegmentClick,
  activeFilterValue,
  interactive = false,
}: ChartPreviewRendererProps) {
  const data = chart.preview_data || [];
  const chartType = (chart.chosen_type || chart.recommended_type || "bar").toLowerCase();
  const effectiveScale: NumberScaleMode = numberScale || (chart.format_options?.number_scale as NumberScaleMode) || (formatOptions?.number_scale as NumberScaleMode) || "full";
  const colors = theme.palette.chartColors || [
    "#6366f1",
    "#38bdf8",
    "#10b981",
    "#f59e0b",
    "#ec4899",
    "#8b5cf6",
    "#14b8a6",
    "#f97316",
  ];

  const format: ChartFormatOptions = {
    show_data_labels: true,
    show_x_axis: true,
    show_y_axis: true,
    show_gridlines: true,
    show_legend: true,
    show_tooltips: true,
    show_annotations: false,
    ...chart.format_options,
    ...formatOptions,
  };

  const xField = chart.field_mappings?.x_axis || chart.selected_fields?.[0] || "";

  if (data.length === 0) {
    return (
      <div
        style={{
          height: "200px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          background: "rgba(0,0,0,0.18)",
          borderRadius: "var(--radius-md)",
          color: theme.palette.textSecondary,
          fontSize: "0.85rem",
          padding: "1rem",
          textAlign: "center",
        }}
      >
        <span>No preview data available for selected fields.</span>
      </div>
    );
  }

  const svgWidth = 500;
  const svgHeight = 250;

  // Derive normalized 1D dataset for single-dimension charts (pie, donut, treemap, column, bar, line, area, funnel, pareto)
  const isGroupedData = data.some((d) => d.series !== undefined && d.series !== "");
  let effective1DData: any[] = data;
  if (isGroupedData && !["stacked_100_column", "stacked_100_bar", "clustered_column", "clustered_bar", "heatmap"].includes(chartType)) {
    // If there is an event series (e.g. Yes/Leavers for Attrition), project that series
    const eventItems = data.filter((d) => {
      const s = String(d.series || "").trim().toLowerCase();
      return s === "yes" || s === "exited" || s === "churn" || s === "left" || s === "1" || s === "true" || Boolean(d.is_event);
    });
    if (eventItems.length > 0) {
      effective1DData = eventItems.map((d) => ({
        category: String(d.category),
        value: Number(d.value) || 0,
        pct: Number(d.pct) || 0,
      }));
    } else {
      // Aggregate sum per category
      const catTotals: Record<string, number> = {};
      data.forEach((d) => {
        const c = String(d.category);
        catTotals[c] = (catTotals[c] || 0) + (Number(d.value) || 0);
      });
      const grandTotal = Object.values(catTotals).reduce((a, b) => a + b, 0) || 1;
      effective1DData = Object.entries(catTotals).map(([cat, val]) => ({
        category: cat,
        value: val,
        pct: Math.round((val / grandTotal) * 100),
      }));
    }
  }

  // =========================================================================
  // 1. 100% STACKED COLUMN & 100% STACKED BAR
  // =========================================================================
  if (chartType === "stacked_100_column" || chartType === "stacked_100_bar") {
    // Group items by category
    const categoriesMap: Record<string, Array<{ series: string; value: number; pct: number; is_event?: boolean }>> = {};
    const seriesSet = new Set<string>();

    data.forEach((d) => {
      const cat = String(d.category);
      const ser = String(d.series || "Default");
      seriesSet.add(ser);
      if (!categoriesMap[cat]) categoriesMap[cat] = [];
      categoriesMap[cat].push({
        series: ser,
        value: Number(d.value) || 0,
        pct: Number(d.pct) || 0,
        is_event: Boolean(d.is_event),
      });
    });

    const categories = Object.keys(categoriesMap).slice(0, 8);
    const seriesList = Array.from(seriesSet);
    const seriesColorMap: Record<string, string> = {};
    seriesList.forEach((ser, idx) => {
      const serLower = ser.toLowerCase();
      if (serLower === "yes" || serLower === "exited" || serLower === "churn" || serLower === "left") {
        seriesColorMap[ser] = "#ef4444"; // Vibrant rose/red for leavers
      } else if (serLower === "no" || serLower === "active" || serLower === "stayed" || serLower === "current") {
        seriesColorMap[ser] = "#3b82f6"; // Confident blue for retained
      } else {
        seriesColorMap[ser] = colors[idx % colors.length];
      }
    });

    if (chartType === "stacked_100_column") {
      const padLeft = 45;
      const padBottom = 40;
      const padTop = 30;
      const padRight = 20;
      const plotW = svgWidth - padLeft - padRight;
      const plotH = svgHeight - padTop - padBottom;
      const colWidth = Math.min(42, Math.floor(plotW / (categories.length * 1.4)));
      const step = plotW / categories.length;

      return (
        <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
          {/* Legend */}
          {format.show_legend && (
            <g transform={`translate(${padLeft}, 12)`}>
              {seriesList.map((ser, sIdx) => (
                <g key={sIdx} transform={`translate(${sIdx * 110}, 0)`}>
                  <rect width="12" height="12" rx="3" fill={seriesColorMap[ser]} />
                  <text x="18" y="10" fill={theme.palette.textSecondary} fontSize="11" fontFamily="var(--font-sans)">
                    {ser}
                  </text>
                </g>
              ))}
            </g>
          )}

          {/* 100% Reference Line */}
          {format.show_gridlines && (
            <line
              x1={padLeft}
              y1={padTop}
              x2={svgWidth - padRight}
              y2={padTop}
              stroke="var(--border-subtle)"
              strokeDasharray="3 3"
            />
          )}
          {format.show_y_axis && (
            <>
              <text x={padLeft - 8} y={padTop + 4} textAnchor="end" fill="var(--text-muted)" fontSize="10">
                100%
              </text>
              <text x={padLeft - 8} y={padTop + plotH + 4} textAnchor="end" fill="var(--text-muted)" fontSize="10">
                0%
              </text>
            </>
          )}

          {/* Columns */}
          {categories.map((cat, cIdx) => {
            const segments = categoriesMap[cat] || [];
            const colX = padLeft + cIdx * step + (step - colWidth) / 2;
            let currentBottom = padTop + plotH;
            const isSelected = activeFilterValue && activeFilterValue === cat;
            const opacity = activeFilterValue ? (isSelected ? 1 : 0.3) : 0.95;

            return (
              <g
                key={cIdx}
                onClick={() => interactive && onSegmentClick && onSegmentClick(xField, cat)}
                style={{ cursor: interactive ? "pointer" : "default" }}
              >
                {segments.map((seg, sIdx) => {
                  const segH = Math.max(2, (seg.pct / 100) * plotH);
                  const segY = currentBottom - segH;
                  currentBottom = segY;
                  const color = seriesColorMap[seg.series] || colors[sIdx % colors.length];

                  return (
                    <g key={sIdx}>
                      <rect
                        x={colX}
                        y={segY}
                        width={colWidth}
                        height={segH}
                        fill={color}
                        opacity={opacity}
                        stroke="var(--bg-card)"
                        strokeWidth="1.5"
                      >
                        {format.show_tooltips && (
                          <title>{`${cat} — ${seg.series}: ${seg.value.toLocaleString()} (${seg.pct}%)`}</title>
                        )}
                      </rect>
                      {format.show_data_labels && segH >= 16 && (
                        <text
                          x={colX + colWidth / 2}
                          y={segY + segH / 2 + 3}
                          textAnchor="middle"
                          fill="#FFFFFF"
                          fontSize="9"
                          fontFamily="var(--font-mono)"
                          fontWeight="600"
                        >
                          {seg.pct}%
                        </text>
                      )}
                    </g>
                  );
                })}

                {/* X Category Label */}
                {format.show_x_axis && (
                  <text
                    x={colX + colWidth / 2}
                    y={padTop + plotH + 16}
                    textAnchor="middle"
                    fill={isSelected ? theme.palette.textPrimary : theme.palette.textSecondary}
                    fontSize="10"
                    fontFamily="var(--font-sans)"
                    fontWeight={isSelected ? 700 : 400}
                  >
                    {cat.length > 8 ? `${cat.slice(0, 7)}…` : cat}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      );
    } else {
      // Horizontal 100% Stacked Bar
      const padLeft = 95;
      const padRight = 30;
      const padTop = 30;
      const barH = 16;
      const gap = 8;
      const plotW = svgWidth - padLeft - padRight;

      return (
        <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
          {/* Legend */}
          {format.show_legend && (
            <g transform={`translate(${padLeft}, 12)`}>
              {seriesList.map((ser, sIdx) => (
                <g key={sIdx} transform={`translate(${sIdx * 110}, 0)`}>
                  <rect width="10" height="10" rx="2" fill={seriesColorMap[ser]} />
                  <text x="16" y="9" fill={theme.palette.textSecondary} fontSize="11" fontFamily="var(--font-sans)">
                    {ser}
                  </text>
                </g>
              ))}
            </g>
          )}

          {categories.slice(0, 6).map((cat, cIdx) => {
            const segments = categoriesMap[cat] || [];
            const y = padTop + cIdx * (barH + gap);
            let currentLeft = padLeft;
            const isSelected = activeFilterValue && activeFilterValue === cat;
            const opacity = activeFilterValue ? (isSelected ? 1 : 0.3) : 0.95;

            return (
              <g
                key={cIdx}
                onClick={() => interactive && onSegmentClick && onSegmentClick(xField, cat)}
                style={{ cursor: interactive ? "pointer" : "default" }}
              >
                <text
                  x={padLeft - 8}
                  y={y + barH / 2 + 4}
                  textAnchor="end"
                  fill={isSelected ? theme.palette.textPrimary : theme.palette.textSecondary}
                  fontSize="11"
                  fontFamily="var(--font-sans)"
                >
                  {cat.length > 12 ? `${cat.slice(0, 11)}…` : cat}
                </text>

                {segments.map((seg, sIdx) => {
                  const segW = Math.max(2, (seg.pct / 100) * plotW);
                  const segX = currentLeft;
                  currentLeft += segW;
                  const color = seriesColorMap[seg.series] || colors[sIdx % colors.length];

                  return (
                    <rect
                      key={sIdx}
                      x={segX}
                      y={y}
                      width={segW}
                      height={barH}
                      fill={color}
                      opacity={opacity}
                      stroke="var(--bg-card)"
                      strokeWidth="1.5"
                    >
                      <title>{`${cat} — ${seg.series}: ${seg.value.toLocaleString()} (${seg.pct}%)`}</title>
                    </rect>
                  );
                })}
              </g>
            );
          })}
        </svg>
      );
    }
  }

  // =========================================================================
  // 2. CLUSTERED COLUMN & CLUSTERED BAR
  // =========================================================================
  if (chartType === "clustered_column") {
    const categoriesMap: Record<string, Array<{ series: string; value: number }>> = {};
    const seriesSet = new Set<string>();

    data.forEach((d) => {
      const cat = String(d.category);
      const ser = String(d.series || "Series 1");
      seriesSet.add(ser);
      if (!categoriesMap[cat]) categoriesMap[cat] = [];
      categoriesMap[cat].push({ series: ser, value: Number(d.value) || 0 });
    });

    const categories = Object.keys(categoriesMap).slice(0, 6);
    const seriesList = Array.from(seriesSet);
    const maxVal = Math.max(...data.map((d) => Number(d.value) || 0), 1);

    const padLeft = 45;
    const padBottom = 35;
    const padTop = 30;
    const padRight = 20;
    const plotW = svgWidth - padLeft - padRight;
    const plotH = svgHeight - padTop - padBottom;
    const groupW = plotW / (categories.length || 1);
    const subBarW = Math.min(22, Math.max(8, (groupW * 0.75) / (seriesList.length || 1)));

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        {/* Legend */}
        {format.show_legend && (
          <g transform={`translate(${padLeft}, 12)`}>
            {seriesList.map((ser, sIdx) => (
              <g key={sIdx} transform={`translate(${sIdx * 110}, 0)`}>
                <rect width="10" height="10" rx="2" fill={colors[sIdx % colors.length]} />
                <text x="16" y="9" fill={theme.palette.textSecondary} fontSize="11" fontFamily="var(--font-sans)">
                  {ser}
                </text>
              </g>
            ))}
          </g>
        )}

        {/* Baseline & Grid */}
        {format.show_gridlines && (
          <line x1={padLeft} y1={padTop} x2={svgWidth - padRight} y2={padTop} stroke="var(--border-subtle)" strokeDasharray="3 3" />
        )}
        <line x1={padLeft} y1={padTop + plotH} x2={svgWidth - padRight} y2={padTop + plotH} stroke="var(--border-subtle)" />

        {categories.map((cat, cIdx) => {
          const catItems = categoriesMap[cat] || [];
          const groupX = padLeft + cIdx * groupW + (groupW - subBarW * seriesList.length) / 2;

          return (
            <g key={cIdx}>
              {seriesList.map((ser, sIdx) => {
                const item = catItems.find((i) => i.series === ser);
                const val = item ? item.value : 0;
                const barH = Math.max(3, (val / maxVal) * plotH);
                const barX = groupX + sIdx * subBarW;
                const barY = padTop + plotH - barH;
                const color = colors[sIdx % colors.length];

                return (
                  <g key={sIdx}>
                    <rect
                      x={barX}
                      y={barY}
                      width={subBarW - 2}
                      height={barH}
                      rx="3"
                      fill={color}
                    >
                      {format.show_tooltips && <title>{`${cat} [${ser}]: ${formatValueWithScale(val, effectiveScale)}`}</title>}
                    </rect>
                    {format.show_data_labels && (
                      <text
                        x={barX + (subBarW - 2) / 2}
                        y={barY - 3}
                        textAnchor="middle"
                        fill={theme.palette.textPrimary}
                        fontSize="9"
                        fontFamily="var(--font-mono)"
                        fontWeight="600"
                      >
                        {formatValueWithScale(val, effectiveScale)}
                      </text>
                    )}
                  </g>
                );
              })}

              {format.show_x_axis && (
                <text
                  x={padLeft + cIdx * groupW + groupW / 2}
                  y={padTop + plotH + 16}
                  textAnchor="middle"
                  fill={theme.palette.textSecondary}
                  fontSize="10"
                >
                  {cat.length > 8 ? `${cat.slice(0, 7)}…` : cat}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    );
  }

  if (chartType === "clustered_bar") {
    const categoriesMap: Record<string, Array<{ series: string; value: number }>> = {};
    const seriesSet = new Set<string>();

    data.forEach((d) => {
      const cat = String(d.category);
      const ser = String(d.series || "Series 1");
      seriesSet.add(ser);
      if (!categoriesMap[cat]) categoriesMap[cat] = [];
      categoriesMap[cat].push({ series: ser, value: Number(d.value) || 0 });
    });

    const categories = Object.keys(categoriesMap).slice(0, 5);
    const seriesList = Array.from(seriesSet);
    const maxVal = Math.max(...data.map((d) => Number(d.value) || 0), 1);

    const padLeft = 90;
    const padBottom = 20;
    const padTop = 30;
    const padRight = 35;
    const plotW = svgWidth - padLeft - padRight;
    const plotH = svgHeight - padTop - padBottom;
    const groupH = plotH / (categories.length || 1);
    const subBarH = Math.min(14, Math.max(6, (groupH * 0.7) / (seriesList.length || 1)));

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        {/* Legend */}
        {format.show_legend && (
          <g transform={`translate(${padLeft}, 12)`}>
            {seriesList.map((ser, sIdx) => (
              <g key={sIdx} transform={`translate(${sIdx * 110}, 0)`}>
                <rect width="10" height="10" rx="2" fill={colors[sIdx % colors.length]} />
                <text x="16" y="9" fill={theme.palette.textSecondary} fontSize="11" fontFamily="var(--font-sans)">
                  {ser}
                </text>
              </g>
            ))}
          </g>
        )}

        {/* Y Axis line */}
        <line x1={padLeft} y1={padTop} x2={padLeft} y2={padTop + plotH} stroke="var(--border-subtle)" />

        {categories.map((cat, cIdx) => {
          const catItems = categoriesMap[cat] || [];
          const groupY = padTop + cIdx * groupH + (groupH - subBarH * seriesList.length) / 2;

          return (
            <g key={cIdx}>
              {format.show_y_axis && (
                <text
                  x={padLeft - 8}
                  y={groupY + (subBarH * seriesList.length) / 2 + 4}
                  textAnchor="end"
                  fill={theme.palette.textSecondary}
                  fontSize="10"
                >
                  {cat.length > 11 ? `${cat.slice(0, 10)}…` : cat}
                </text>
              )}

              {seriesList.map((ser, sIdx) => {
                const item = catItems.find((i) => i.series === ser);
                const val = item ? item.value : 0;
                const barW = Math.max(4, (val / maxVal) * plotW);
                const barY = groupY + sIdx * subBarH;
                const color = colors[sIdx % colors.length];

                return (
                  <g key={sIdx}>
                    <rect
                      x={padLeft}
                      y={barY}
                      width={barW}
                      height={subBarH - 2}
                      rx="2"
                      fill={color}
                    >
                      {format.show_tooltips && <title>{`${cat} [${ser}]: ${formatValueWithScale(val, effectiveScale)}`}</title>}
                    </rect>
                    {format.show_data_labels && (
                      <text
                        x={padLeft + barW + 4}
                        y={barY + (subBarH - 2) / 2 + 3}
                        fill={theme.palette.textPrimary}
                        fontSize="9"
                        fontFamily="var(--font-mono)"
                        fontWeight="600"
                      >
                        {formatValueWithScale(val, effectiveScale)}
                      </text>
                    )}
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
    );
  }

  // =========================================================================
  // 3. HEATMAP (2D Category Matrix)
  // =========================================================================
  if (chartType === "heatmap") {
    const xCats = Array.from(new Set(data.map((d) => String(d.x_category || d.category)))).slice(0, 6);
    const yCats = Array.from(new Set(data.map((d) => String(d.y_category || d.series || "")))).slice(0, 5);

    const padLeft = 85;
    const padTop = 32;
    const cellW = Math.min(65, Math.floor((svgWidth - padLeft - 20) / (xCats.length || 1)));
    const cellH = Math.min(32, Math.floor((svgHeight - padTop - 25) / (yCats.length || 1)));

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        {/* X Category Headers */}
        {xCats.map((xc, i) => (
          <text
            key={i}
            x={padLeft + i * cellW + cellW / 2}
            y={padTop - 8}
            textAnchor="middle"
            fill={theme.palette.textSecondary}
            fontSize="10"
            fontWeight="600"
          >
            {xc.length > 7 ? `${xc.slice(0, 6)}…` : xc}
          </text>
        ))}

        {/* Rows and Cells */}
        {yCats.map((yc, rIdx) => {
          const y = padTop + rIdx * cellH;
          return (
            <g key={rIdx}>
              <text
                x={padLeft - 8}
                y={y + cellH / 2 + 4}
                textAnchor="end"
                fill={theme.palette.textSecondary}
                fontSize="10"
              >
                {yc.length > 10 ? `${yc.slice(0, 9)}…` : yc}
              </text>

              {xCats.map((xc, cIdx) => {
                const item = data.find(
                  (d) =>
                    String(d.x_category || d.category) === xc &&
                    String(d.y_category || d.series || "") === yc
                );
                const val = item ? Number(item.value) || 0 : 0;
                const intensity = item ? Number(item.intensity) || Math.min(1, val / 100) : 0.1;
                const x = padLeft + cIdx * cellW;

                return (
                  <g key={cIdx}>
                    <rect
                      x={x + 1}
                      y={y + 1}
                      width={cellW - 2}
                      height={cellH - 2}
                      rx="3"
                      fill={theme.palette.primary}
                      fillOpacity={Math.max(0.18, Math.min(0.92, intensity))}
                      stroke="var(--bg-card)"
                      strokeWidth="1"
                    >
                      <title>{`${yc} × ${xc}: ${val}% turnover`}</title>
                    </rect>
                    <text
                      x={x + cellW / 2}
                      y={y + cellH / 2 + 4}
                      textAnchor="middle"
                      fill={intensity > 0.5 ? "#FFFFFF" : theme.palette.textPrimary}
                      fontSize="10"
                      fontFamily="var(--font-mono)"
                      fontWeight="600"
                    >
                      {val}%
                    </text>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
    );
  }

  // =========================================================================
  // 4. SCATTER PLOT
  // =========================================================================
  if (chartType === "scatter") {
    const padLeft = 45;
    const padRight = 25;
    const padTop = 25;
    const padBottom = 35;
    const plotW = svgWidth - padLeft - padRight;
    const plotH = svgHeight - padTop - padBottom;

    const xVals = data.map((d) => Number(d.x) || 0);
    const yVals = data.map((d) => Number(d.y) || 0);
    const minX = Math.min(...xVals, 0);
    const maxX = Math.max(...xVals, 1);
    const minY = Math.min(...yVals, 0);
    const maxY = Math.max(...yVals, 1);

    const xRange = maxX - minX || 1;
    const yRange = maxY - minY || 1;

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        {/* Grid and Axes */}
        <line x1={padLeft} y1={padTop + plotH} x2={svgWidth - padRight} y2={padTop + plotH} stroke="var(--border-subtle)" />
        <line x1={padLeft} y1={padTop} x2={padLeft} y2={padTop + plotH} stroke="var(--border-subtle)" />

        {/* Labels */}
        <text x={padLeft} y={padTop - 6} fill="var(--text-muted)" fontSize="9">
          Y: {chart.field_mappings?.y_axis || "Measure"}
        </text>
        <text x={svgWidth - padRight} y={padTop + plotH + 20} textAnchor="end" fill="var(--text-muted)" fontSize="9">
          X: {chart.field_mappings?.x_axis || "Dimension"}
        </text>

        {/* Points */}
        {data.map((pt, i) => {
          const x = padLeft + ((Number(pt.x) - minX) / xRange) * plotW;
          const y = padTop + plotH - ((Number(pt.y) - minY) / yRange) * plotH;

          return (
            <circle
              key={i}
              cx={x}
              cy={y}
              r="4.5"
              fill={theme.palette.primary}
              fillOpacity="0.8"
              stroke="#FFFFFF"
              strokeWidth="1.5"
            >
              <title>{`(${pt.x}, ${pt.y}) ${pt.label ? `— ${pt.label}` : ""}`}</title>
            </circle>
          );
        })}
      </svg>
    );
  }

  // =========================================================================
  // 5. HISTOGRAM (Binned Distribution)
  // =========================================================================
  if (chartType === "histogram") {
    const padLeft = 45;
    const padRight = 20;
    const padTop = 25;
    const padBottom = 35;
    const plotW = svgWidth - padLeft - padRight;
    const plotH = svgHeight - padTop - padBottom;
    const maxVal = Math.max(...data.map((d) => Number(d.value) || 0), 1);
    const colW = plotW / data.length;

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        <line x1={padLeft} y1={padTop + plotH} x2={svgWidth - padRight} y2={padTop + plotH} stroke="var(--border-subtle)" />
        {data.map((d, i) => {
          const val = Number(d.value) || 0;
          const barH = Math.max(3, (val / maxVal) * plotH);
          const x = padLeft + i * colW;
          const y = padTop + plotH - barH;

          return (
            <g key={i}>
              <rect
                x={x + 1}
                y={y}
                width={colW - 2}
                height={barH}
                fill={theme.palette.primary}
                rx="2"
              >
                <title>{`${d.category}: ${formatValueWithScale(val, effectiveScale)} records`}</title>
              </rect>
              <text x={x + colW / 2} y={y - 4} textAnchor="middle" fill={theme.palette.textPrimary} fontSize="9" fontWeight="600">
                {formatValueWithScale(val, effectiveScale)}
              </text>
              <text x={x + colW / 2} y={padTop + plotH + 16} textAnchor="middle" fill={theme.palette.textSecondary} fontSize="9">
                {String(d.category)}
              </text>
            </g>
          );
        })}
      </svg>
    );
  }

  // =========================================================================
  // 6. PARETO CHART (Descending Bars + Cumulative 80/20 Line)
  // =========================================================================
  if (chartType === "pareto") {
    const padLeft = 45;
    const padRight = 45;
    const padTop = 25;
    const padBottom = 35;
    const plotW = svgWidth - padLeft - padRight;
    const plotH = svgHeight - padTop - padBottom;
    const maxVal = Math.max(...data.map((d) => Number(d.value) || 0), 1);
    const colW = (plotW / data.length) * 0.65;
    const step = plotW / data.length;

    // Line points for cumulative %
    const linePoints = data.map((d, i) => {
      const x = padLeft + i * step + step / 2;
      const y = padTop + plotH - ((Number(d.cumulative_pct) || 0) / 100) * plotH;
      return `${x},${y}`;
    }).join(" ");

    const y80 = padTop + plotH - (80 / 100) * plotH;

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        {/* 80% Benchmark Line */}
        <line x1={padLeft} y1={y80} x2={svgWidth - padRight} y2={y80} stroke="#f59e0b" strokeDasharray="3 3" />
        <text x={svgWidth - padRight + 4} y={y80 + 3} fill="#f59e0b" fontSize="9" fontWeight="600">
          80%
        </text>

        {/* Bars */}
        {data.map((d, i) => {
          const val = Number(d.value) || 0;
          const barH = Math.max(3, (val / maxVal) * plotH);
          const x = padLeft + i * step + (step - colW) / 2;
          const y = padTop + plotH - barH;

          return (
            <g key={i}>
              <rect x={x} y={y} width={colW} height={barH} rx="3" fill={theme.palette.primary} opacity="0.85">
                <title>{`${d.category}: ${formatValueWithScale(val, effectiveScale)} (${d.cumulative_pct}% cumulative)`}</title>
              </rect>
              <text x={x + colW / 2} y={padTop + plotH + 16} textAnchor="middle" fill={theme.palette.textSecondary} fontSize="10">
                {String(d.category).slice(0, 7)}
              </text>
            </g>
          );
        })}

        {/* Cumulative Percentage Polyline */}
        <polyline fill="none" stroke="#f59e0b" strokeWidth="2.5" points={linePoints} />
        {data.map((d, i) => {
          const x = padLeft + i * step + step / 2;
          const y = padTop + plotH - ((Number(d.cumulative_pct) || 0) / 100) * plotH;
          return (
            <circle key={i} cx={x} cy={y} r="3.5" fill="#f59e0b" stroke="var(--bg-card)" strokeWidth="1.5">
              <title>{`${d.category}: ${d.cumulative_pct}% cumulative`}</title>
            </circle>
          );
        })}
      </svg>
    );
  }

  // =========================================================================
  // 7. FUNNEL CHART
  // =========================================================================
  if (chartType === "funnel") {
    const padTop = 15;
    const barH = 22;
    const gap = 10;
    const maxW = 320;
    const maxVal = Math.max(...data.map((d) => Number(d.value) || 0), 1);

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        {data.slice(0, 5).map((d, i) => {
          const val = Number(d.value) || 0;
          const w = Math.max(40, (val / maxVal) * maxW);
          const y = padTop + i * (barH + gap);
          const x = 110 + (maxW - w) / 2;
          const color = colors[i % colors.length];

          return (
            <g key={i}>
              <text x="100" y={y + barH / 2 + 4} textAnchor="end" fill={theme.palette.textSecondary} fontSize="11">
                {String(d.category).slice(0, 12)}
              </text>
              <rect x={x} y={y} width={w} height={barH} rx="4" fill={color} opacity="0.9">
                <title>{`${d.category}: ${formatValueWithScale(val, effectiveScale)} (${d.conversion_pct || 100}%)`}</title>
              </rect>
              <text x={x + w / 2} y={y + barH / 2 + 4} textAnchor="middle" fill="#FFFFFF" fontSize="10" fontWeight="600">
                {formatValueWithScale(val, effectiveScale)}
              </text>
              <text x={120 + maxW} y={y + barH / 2 + 4} fill={theme.palette.textSecondary} fontSize="10">
                {d.conversion_pct ? `${d.conversion_pct}%` : ""}
              </text>
            </g>
          );
        })}
      </svg>
    );
  }

  // =========================================================================
  // 8. TABLE / MATRIX VIEW
  // =========================================================================
  if (chartType === "table") {
    const cols = Object.keys(data[0] || {}).slice(0, 4);

    return (
      <div style={{ height: "200px", overflowY: "auto", fontSize: "0.8rem" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left" }}>
          <thead>
            <tr style={{ borderBottom: `1px solid ${theme.palette.border}`, color: theme.palette.textSecondary }}>
              {cols.map((col) => (
                <th key={col} style={{ padding: "0.4rem 0.6rem", fontWeight: 600 }}>
                  {col.replace("_", " ").toUpperCase()}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.slice(0, 6).map((row, rIdx) => (
              <tr
                key={rIdx}
                style={{
                  borderBottom: "1px solid rgba(255,255,255,0.04)",
                  background: rIdx % 2 === 0 ? "rgba(0,0,0,0.1)" : "transparent",
                }}
              >
                {cols.map((col) => (
                  <td key={col} style={{ padding: "0.35rem 0.6rem", color: theme.palette.textPrimary }}>
                    {String(row[col])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  // =========================================================================
  // 9. TREEMAP (Hierarchical / Area-Proportional Tile Map)
  // =========================================================================
  if (chartType === "treemap") {
    const total = effective1DData.reduce((sum, d) => sum + (Number(d.value) || 0), 0) || 1;
    const sorted = [...effective1DData].sort((a, b) => (Number(b.value) || 0) - (Number(a.value) || 0)).slice(0, 8);

    const padX = 15;
    const padY = 15;
    const totalW = svgWidth - 30;
    const totalH = svgHeight - 30;

    const cells: Array<{
      category: string;
      value: number;
      pct: number;
      x: number;
      y: number;
      w: number;
      h: number;
      color: string;
      isSelected: boolean;
      opacity: number;
    }> = [];

    let remainingX = padX;
    let remainingY = padY;
    let remainingW = totalW;
    let remainingH = totalH;
    let currentTotal = total;

    sorted.forEach((d, idx) => {
      const val = Number(d.value) || 0;
      const pct = Math.round((val / total) * 100);
      const isSelected = activeFilterValue && activeFilterValue === d.category;
      const opacity = activeFilterValue ? (isSelected ? 1 : 0.35) : 0.92;
      const color = colors[idx % colors.length];

      if (idx === sorted.length - 1) {
        cells.push({
          category: String(d.category),
          value: val,
          pct,
          x: remainingX,
          y: remainingY,
          w: Math.max(20, remainingW),
          h: Math.max(20, remainingH),
          color,
          isSelected,
          opacity,
        });
        return;
      }

      const ratio = val / (currentTotal || 1);
      currentTotal -= val;

      if (remainingW >= remainingH) {
        const cellW = Math.max(35, Math.min(remainingW - 30, Math.round(remainingW * Math.min(0.85, Math.max(0.2, ratio)))));
        cells.push({
          category: String(d.category),
          value: val,
          pct,
          x: remainingX,
          y: remainingY,
          w: cellW,
          h: remainingH,
          color,
          isSelected,
          opacity,
        });
        remainingX += cellW + 2;
        remainingW = Math.max(20, remainingW - cellW - 2);
      } else {
        const cellH = Math.max(25, Math.min(remainingH - 25, Math.round(remainingH * Math.min(0.85, Math.max(0.2, ratio)))));
        cells.push({
          category: String(d.category),
          value: val,
          pct,
          x: remainingX,
          y: remainingY,
          w: remainingW,
          h: cellH,
          color,
          isSelected,
          opacity,
        });
        remainingY += cellH + 2;
        remainingH = Math.max(20, remainingH - cellH - 2);
      }
    });

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        {cells.map((cell, cIdx) => (
          <g
            key={cIdx}
            onClick={() => interactive && onSegmentClick && onSegmentClick(xField, cell.category)}
            style={{ cursor: interactive ? "pointer" : "default" }}
          >
            <rect
              x={cell.x}
              y={cell.y}
              width={cell.w}
              height={cell.h}
              rx="4"
              fill={cell.color}
              opacity={cell.opacity}
              stroke={cell.isSelected ? "#FFFFFF" : "var(--bg-card)"}
              strokeWidth={cell.isSelected ? 2.5 : 1}
              style={{ transition: "all 0.2s ease" }}
            >
              {format.show_tooltips && (
                <title>{`${cell.category}: ${formatValueWithScale(cell.value, effectiveScale)} (${cell.pct}%)`}</title>
              )}
            </rect>
            {cell.w >= 45 && cell.h >= 24 && (
              <text
                x={cell.x + 8}
                y={cell.y + 16}
                fill="#FFFFFF"
                fontSize={cell.w > 90 ? "11" : "10"}
                fontWeight="700"
                fontFamily="var(--font-sans)"
              >
                {cell.category.length > Math.floor(cell.w / 8)
                  ? `${cell.category.slice(0, Math.floor(cell.w / 8) - 1)}…`
                  : cell.category}
              </text>
            )}
            {format.show_data_labels && cell.w >= 50 && cell.h >= 38 && (
              <text
                x={cell.x + 8}
                y={cell.y + 32}
                fill="rgba(255,255,255,0.85)"
                fontSize="10"
                fontFamily="var(--font-mono)"
                fontWeight="600"
              >
                {formatValueWithScale(cell.value, effectiveScale)} ({cell.pct}%)
              </text>
            )}
          </g>
        ))}
      </svg>
    );
  }

  // =========================================================================
  // 10. DONUT & PIE CHARTS
  // =========================================================================
  if (chartType === "donut" || chartType === "pie") {
    const showLegend = format.show_legend !== false;
    const radius = showLegend ? 68 : 80;
    const innerRadius = chartType === "donut" ? (showLegend ? 40 : 48) : 0;
    const cx = showLegend ? 115 : svgWidth / 2;
    const cy = 105;
    const total = effective1DData.reduce((sum, d) => sum + (Number(d.value) || 0), 0) || 1;

    let accumulatedAngle = 0;
    const slices = effective1DData.slice(0, 6).map((d, i) => {
      const val = Number(d.value) || 0;
      const angle = (val / total) * 360;
      const startAngle = accumulatedAngle;
      const endAngle = accumulatedAngle + angle;
      accumulatedAngle = endAngle;

      const startRad = ((startAngle - 90) * Math.PI) / 180;
      const endRad = ((endAngle - 90) * Math.PI) / 180;

      const x1 = cx + radius * Math.cos(startRad);
      const y1 = cy + radius * Math.sin(startRad);
      const x2 = cx + radius * Math.cos(endRad);
      const y2 = cy + radius * Math.sin(endRad);

      const ix1 = cx + innerRadius * Math.cos(endRad);
      const iy1 = cy + innerRadius * Math.sin(endRad);
      const ix2 = cx + innerRadius * Math.cos(startRad);
      const iy2 = cy + innerRadius * Math.sin(startRad);

      const largeArc = angle > 180 ? 1 : 0;
      const pathData =
        innerRadius > 0
          ? `M ${x1} ${y1} A ${radius} ${radius} 0 ${largeArc} 1 ${x2} ${y2} L ${ix1} ${iy1} A ${innerRadius} ${innerRadius} 0 ${largeArc} 0 ${ix2} ${iy2} Z`
          : `M ${cx} ${cy} L ${x1} ${y1} A ${radius} ${radius} 0 ${largeArc} 1 ${x2} ${y2} Z`;

      const isSelected = activeFilterValue && activeFilterValue === d.category;
      const opacity = activeFilterValue ? (isSelected ? 1 : 0.3) : 0.95;

      return {
        category: d.category,
        val,
        color: colors[i % colors.length],
        pathData,
        pct: Math.round((val / total) * 100),
        startAngle,
        endAngle,
        isSelected,
        opacity,
      };
    });

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        <g>
          {slices.map((s, idx) => (
            <path
              key={idx}
              d={s.pathData}
              fill={s.color}
              stroke="var(--bg-card)"
              strokeWidth="2"
              opacity={s.opacity}
              onClick={() => interactive && onSegmentClick && onSegmentClick(xField, s.category)}
              style={{ cursor: interactive ? "pointer" : "default" }}
            >
              {format.show_tooltips && (
                <title>{`${s.category}: ${formatValueWithScale(s.val, effectiveScale)} (${s.pct}%)`}</title>
              )}
            </path>
          ))}
          {chartType === "donut" && (
            <text x={cx} y={cy + 4} textAnchor="middle" fill={theme.palette.textPrimary} fontSize="12" fontWeight="700">
              {formatValueWithScale(total, effectiveScale)}
            </text>
          )}

          {/* Centroid Data Labels on Slices */}
          {format.show_data_labels &&
            slices
              .filter((s) => s.pct >= 4)
              .map((s, idx) => {
                const midRad = (((s.startAngle + s.endAngle) / 2 - 90) * Math.PI) / 180;
                const labelRadius = innerRadius > 0 ? (radius + innerRadius) / 2 : radius * 0.65;
                const lx = cx + labelRadius * Math.cos(midRad);
                const ly = cy + labelRadius * Math.sin(midRad);
                return (
                  <text
                    key={`slice-lbl-${idx}`}
                    x={lx}
                    y={ly + 3}
                    textAnchor="middle"
                    fill="#FFFFFF"
                    fontSize={s.pct >= 12 ? "10" : "9"}
                    fontFamily="var(--font-mono)"
                    fontWeight="700"
                    style={{ textShadow: "0 1px 3px rgba(0,0,0,0.9)", pointerEvents: "none" }}
                  >
                    {s.pct}%
                  </text>
                );
              })}
        </g>

        {/* Legend */}
        {showLegend && (
          <g transform="translate(235, 25)">
            {slices.map((s, idx) => (
              <g
                key={idx}
                transform={`translate(0, ${idx * 26})`}
                onClick={() => interactive && onSegmentClick && onSegmentClick(xField, s.category)}
                style={{ cursor: interactive ? "pointer" : "default" }}
              >
                <rect width="12" height="12" rx="3" fill={s.color} />
                <text x="20" y="10" fill={s.isSelected ? theme.palette.textPrimary : theme.palette.textSecondary} fontSize="11" fontWeight={s.isSelected ? 700 : 400}>
                  {String(s.category).slice(0, 16)} {format.show_data_labels ? `(${s.pct}%)` : ""}
                </text>
              </g>
            ))}
          </g>
        )}
      </svg>
    );
  }

  // =========================================================================
  // 11. LINE & AREA CHARTS
  // =========================================================================
  if (chartType === "line" || chartType === "area") {
    const padLeft = 45;
    const padRight = 30;
    const padTop = 20;
    const padBottom = 35;
    const plotW = svgWidth - padLeft - padRight;
    const plotH = svgHeight - padTop - padBottom;
    const maxVal = Math.max(...data.map((d) => Number(d.value) || 0), 1);
    const stepX = data.length > 1 ? plotW / (data.length - 1) : plotW / 2;

    const points = data.map((d, i) => {
      const x = padLeft + i * stepX;
      const y = padTop + plotH - (Number(d.value) / maxVal) * plotH;
      return { x, y, val: d.value, category: d.category };
    });

    const polylinePoints = points.map((p) => `${p.x},${p.y}`).join(" ");
    const areaPoints = `${padLeft},${padTop + plotH} ${polylinePoints} ${padLeft + (points.length - 1) * stepX},${padTop + plotH}`;

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        {format.show_gridlines && (
          <>
            <line x1={padLeft} y1={padTop + plotH} x2={svgWidth - padRight} y2={padTop + plotH} stroke="var(--border-subtle)" />
            <line x1={padLeft} y1={padTop} x2={svgWidth - padRight} y2={padTop} stroke="var(--border-subtle)" strokeDasharray="3 3" />
          </>
        )}

        {chartType === "area" && <polygon points={areaPoints} fill={colors[0]} fillOpacity="0.25" />}
        <polyline fill="none" stroke={colors[0]} strokeWidth="3" points={polylinePoints} />

        {points.map((p, idx) => (
          <g key={idx}>
            <circle cx={p.x} cy={p.y} r="4.5" fill="var(--bg-card)" stroke={colors[0]} strokeWidth="2.5">
              {format.show_tooltips && <title>{`${p.category}: ${formatValueWithScale(Number(p.val) || 0, effectiveScale)}`}</title>}
            </circle>
            {format.show_data_labels && (
              <text x={p.x} y={p.y - 8} textAnchor="middle" fill={theme.palette.textPrimary} fontSize="10" fontFamily="var(--font-mono)" fontWeight="600">
                {formatValueWithScale(Number(p.val) || 0, effectiveScale)}
              </text>
            )}
            {format.show_x_axis && (
              <text x={p.x} y={padTop + plotH + 16} textAnchor="middle" fill="var(--text-muted)" fontSize="10">
                {String(p.category).slice(0, 8)}
              </text>
            )}
          </g>
        ))}
      </svg>
    );
  }

  // =========================================================================
  // 12. VERTICAL COLUMN CHART
  // =========================================================================
  if (chartType === "column") {
    const padLeft = 45;
    const padRight = 20;
    const padTop = 25;
    const padBottom = 35;
    const plotW = svgWidth - padLeft - padRight;
    const plotH = svgHeight - padTop - padBottom;
    const maxVal = Math.max(...data.map((d) => Number(d.value) || 0), 1);
    const colW = Math.min(38, Math.floor((plotW / data.length) * 0.7));
    const step = plotW / data.length;

    return (
      <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
        {format.show_gridlines && (
          <line x1={padLeft} y1={padTop + plotH} x2={svgWidth - padRight} y2={padTop + plotH} stroke="var(--border-subtle)" />
        )}

        {data.slice(0, 8).map((d, i) => {
          const val = Number(d.value) || 0;
          const barH = Math.max(3, (val / maxVal) * plotH);
          const x = padLeft + i * step + (step - colW) / 2;
          const y = padTop + plotH - barH;
          const isSelected = activeFilterValue && activeFilterValue === d.category;
          const opacity = activeFilterValue ? (isSelected ? 1 : 0.3) : 0.95;
          const color = colors[i % colors.length];

          return (
            <g
              key={i}
              onClick={() => interactive && onSegmentClick && onSegmentClick(xField, d.category)}
              style={{ cursor: interactive ? "pointer" : "default" }}
            >
              <rect x={x} y={y} width={colW} height={barH} rx="3" fill={color} opacity={opacity}>
                {format.show_tooltips && <title>{`${d.category}: ${formatValueWithScale(val, effectiveScale)}`}</title>}
              </rect>
              {format.show_data_labels && (
                <text x={x + colW / 2} y={y - 4} textAnchor="middle" fill={theme.palette.textPrimary} fontSize="10" fontFamily="var(--font-mono)" fontWeight="600">
                  {formatValueWithScale(val, effectiveScale)}
                </text>
              )}
              {format.show_x_axis && (
                <text x={x + colW / 2} y={padTop + plotH + 16} textAnchor="middle" fill={theme.palette.textSecondary} fontSize="10">
                  {String(d.category).length > 8 ? `${String(d.category).slice(0, 7)}…` : String(d.category)}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    );
  }

  // =========================================================================
  // 13. HORIZONTAL BAR CHART (Standard Fallback)
  // =========================================================================
  const maxVal = Math.max(...data.map((d) => Number(d.value) || 0), 1);
  const barHeight = Math.min(22, Math.max(16, 120 / (data.length || 1)));

  return (
    <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} style={{ width: "100%", height: "250px", overflow: "visible" }}>
      {data.slice(0, 7).map((d, i) => {
        const val = Number(d.value) || 0;
        const barW = Math.max(8, (val / maxVal) * (svgWidth - 190));
        const y = 18 + i * (barHeight + 9);
        const color = colors[i % colors.length];
        const isSelected = activeFilterValue && activeFilterValue === d.category;
        const opacity = activeFilterValue ? (isSelected ? 1 : 0.3) : 0.95;

        return (
          <g
            key={i}
            onClick={() => interactive && onSegmentClick && onSegmentClick(xField, d.category)}
            style={{ cursor: interactive ? "pointer" : "default" }}
          >
            {format.show_x_axis && (
              <text
                x="115"
                y={y + barHeight / 2 + 4}
                textAnchor="end"
                fill={isSelected ? theme.palette.textPrimary : theme.palette.textSecondary}
                fontSize="11"
                fontFamily="var(--font-sans)"
                fontWeight={isSelected ? 700 : 400}
              >
                {String(d.category).slice(0, 14)}
              </text>
            )}
            <rect x="125" y={y} width={barW} height={barHeight} rx="4" fill={color} opacity={opacity}>
              {format.show_tooltips && <title>{`${d.category}: ${formatValueWithScale(val, effectiveScale)}`}</title>}
            </rect>
            {format.show_data_labels && (
              <text
                x={135 + barW}
                y={y + barHeight / 2 + 4}
                fill="var(--text-primary)"
                fontSize="11"
                fontFamily="var(--font-mono)"
                fontWeight="500"
              >
                {formatValueWithScale(val, effectiveScale)}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
