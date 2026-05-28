import React from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  dates: string[];
  drawdown: number[];
}

const DrawdownChart: React.FC<Props> = ({ dates, drawdown }) => {
  const option = {
    tooltip: { trigger: 'axis', formatter: (params: any) => `${params[0].axisValue}<br/>回撤: ${(params[0].value * 100).toFixed(2)}%` },
    grid: { top: 20, right: 20, bottom: 30, left: 60 },
    xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value', axisLabel: { formatter: (v: number) => (v * 100).toFixed(0) + '%', fontSize: 10 } },
    series: [{
      type: 'line',
      data: drawdown,
      areaStyle: { color: 'rgba(220,53,69,0.25)' },
      lineStyle: { color: '#dc3545', width: 1 },
      itemStyle: { color: '#dc3545' },
      showSymbol: false,
    }],
  };
  return <ReactECharts option={option} style={{ height: 280 }} />;
};

export default DrawdownChart;