import React from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  dates: string[];
  strategyValues: number[];
  benchmarkValues?: number[];
}

const EquityCurve: React.FC<Props> = ({ dates, strategyValues, benchmarkValues }) => {
  const series: any[] = [
    {
      name: '策略净值',
      type: 'line',
      data: strategyValues,
      smooth: true,
      lineStyle: { width: 2, color: '#0f3460' },
      areaStyle: { color: 'rgba(15,52,96,0.08)' },
    },
  ];
  if (benchmarkValues && benchmarkValues.length > 0) {
    series.push({
      name: '基准净值',
      type: 'line',
      data: benchmarkValues,
      smooth: true,
      lineStyle: { width: 2, color: '#e94560', type: 'dashed' },
    });
  }

  const option = {
    tooltip: { trigger: 'axis' },
    legend: { data: ['策略净值', ...(benchmarkValues ? ['基准净值'] : [])], top: 0 },
    grid: { top: 40, right: 20, bottom: 30, left: 60 },
    xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value', scale: true, axisLabel: { fontSize: 10 } },
    series,
  };

  return <ReactECharts option={option} style={{ height: 360 }} />;
};

export default EquityCurve;