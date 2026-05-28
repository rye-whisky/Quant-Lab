import React from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  dates: string[];
  rollingSharpe: number[];
}

const RollingSharpe: React.FC<Props> = ({ dates, rollingSharpe }) => {
  const option = {
    tooltip: { trigger: 'axis' },
    grid: { top: 30, right: 20, bottom: 30, left: 60 },
    legend: { data: ['滚动夏普 (60日)'], top: 0 },
    xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value', axisLabel: { fontSize: 10 } },
    series: [{
      name: '滚动夏普 (60日)',
      type: 'line',
      data: rollingSharpe,
      lineStyle: { color: '#0f3460', width: 1.5 },
      showSymbol: false,
      markLine: {
        silent: true,
        data: [{ yAxis: 0, lineStyle: { color: '#999', type: 'dashed' } }],
      },
    }],
  };
  return <ReactECharts option={option} style={{ height: 260 }} />;
};

export default RollingSharpe;