import React from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  dates: string[];
  turnover: number[];
}

const TurnoverChart: React.FC<Props> = ({ dates, turnover }) => {
  const option = {
    tooltip: { trigger: 'axis' },
    grid: { top: 20, right: 20, bottom: 30, left: 60 },
    xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value', axisLabel: { formatter: (v: number) => (v * 100).toFixed(0) + '%', fontSize: 10 } },
    series: [{
      type: 'bar',
      data: turnover.map(v => parseFloat((v * 100).toFixed(2))),
      itemStyle: { color: '#533483' },
    }],
  };
  return <ReactECharts option={option} style={{ height: 260 }} />;
};

export default TurnoverChart;