import React from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';

const Plot = createPlotlyComponent(Plotly);

export default function TrendChart({ trendData }) {
  if (!trendData || !trendData.points || trendData.points.length === 0) {
    return (
      <div className="py-gutter-xl text-center text-light-on-surface-variant font-body text-body-md">
        No dated test points available for this lab.
      </div>
    );
  }

  const { points, test_name, unit } = trendData;
  const dates = points.map((p) => p.date);
  const values = points.map((p) => p.value);

  const refLows = points.map((p) => p.ref_low).filter((v) => v !== null && v !== undefined);
  const refHighs = points.map((p) => p.ref_high).filter((v) => v !== null && v !== undefined);

  const minRefLow = refLows.length > 0 ? Math.min(...refLows) : null;
  const maxRefHigh = refHighs.length > 0 ? Math.max(...refHighs) : null;

  // Flag out of range points
  const markerColors = points.map((p) => {
    const isOut =
      (p.ref_low !== null && p.value < p.ref_low) ||
      (p.ref_high !== null && p.value > p.ref_high);
    return isOut ? '#BA1A1A' : '#00515E';
  });

  const markerSizes = points.map((p) => {
    const isOut =
      (p.ref_low !== null && p.value < p.ref_low) ||
      (p.ref_high !== null && p.value > p.ref_high);
    return isOut ? 11 : 8;
  });

  const shapes = [];
  if (minRefLow !== null && maxRefHigh !== null) {
    shapes.push({
      type: 'rect',
      xref: 'paper',
      yref: 'y',
      x0: 0,
      x1: 1,
      y0: minRefLow,
      y1: maxRefHigh,
      fillcolor: 'rgba(20, 108, 67, 0.12)',
      line: {
        width: 1,
        color: 'rgba(20, 108, 67, 0.35)',
        dash: 'dot',
      },
      layer: 'below',
    });
  }

  const data = [
    {
      x: dates,
      y: values,
      type: 'scatter',
      mode: 'lines+markers',
      line: {
        color: '#00515E',
        width: 2.5,
      },
      marker: {
        color: markerColors,
        size: markerSizes,
        symbol: 'circle',
      },
      hovertemplate: `<b>%{x}</b><br>Value: %{y} ${unit || ''}<extra></extra>`,
      name: test_name,
    },
  ];

  const layout = {
    autosize: true,
    height: 340,
    margin: { l: 50, r: 30, t: 30, b: 50 },
    paper_bgcolor: 'transparent',
    plot_bgcolor: 'transparent',
    xaxis: {
      title: { text: 'Date', font: { family: 'Source Sans 3', size: 12, color: '#3F484B' } },
      tickfont: { family: 'Source Code Pro', size: 11, color: '#181C1D' },
      gridcolor: '#ECEEEF',
      zerolinecolor: '#BEC8CB',
    },
    yaxis: {
      title: { text: unit ? `${test_name} (${unit})` : test_name, font: { family: 'Source Sans 3', size: 12, color: '#3F484B' } },
      tickfont: { family: 'Source Code Pro', size: 11, color: '#181C1D' },
      gridcolor: '#ECEEEF',
      zerolinecolor: '#BEC8CB',
    },
    shapes,
    showlegend: false,
  };

  return (
    <div className="w-full overflow-hidden">
      <Plot
        data={data}
        layout={layout}
        useResizeHandler
        style={{ width: '100%', height: '100%' }}
        config={{ displayModeBar: false, responsive: true }}
      />
    </div>
  );
}
