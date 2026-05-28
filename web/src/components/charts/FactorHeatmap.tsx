import React from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  xLabels: string[];
  yLabels: string[];
  data: number[][]; // [x, y, value]
}

const FactorHeatmap: React.FC<Props> = ({ xLabels, yLabels, data }) => {
  const option = {
    tooltip: { position: 'top' },
    grid: { top: 10, right: 80, bottom: 60, left: 100 },
    xAxis: { type: 'category', data: xLabels, splitArea: { show: true }, axisLabel: { fontSize: 10, rotate: 30 } },
    yAxis: { type: 'category', data: yLabels, splitArea: { show: true }, axisLabel: { fontSize: 10 } },
    visualMap: { min: -0.05, max: 0.05, calculable: true, orient: 'vertical', right: 0, top: 'center',
      inRange: { color: ['#313695', '#4575b4', '#74add1', '#abd9e9', '#fee090', '#fdae61', '#f46d43', '#d73027', '#a50026'] } },
    series: [{
      type: 'heatmap',
      data,
      label: { show: false },
      emphasis: { itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0,0,0,0.5)' } },
    }],
  };
  return <ReactECharts option={option} style={{ height: 360 }} />;
};

export default FactorHeatmap;