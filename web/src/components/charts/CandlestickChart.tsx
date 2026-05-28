import React from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  dates: string[];
  ohlc: number[][]; // [open, close, low, high]
  buySignals?: Array<{ dateIdx: number; price: number }>;
  sellSignals?: Array<{ dateIdx: number; price: number }>;
}

const CandlestickChart: React.FC<Props> = ({ dates, ohlc, buySignals = [], sellSignals = [] }) => {
  const markPoints: any[] = [
    ...buySignals.map(s => ({
      coord: [s.dateIdx, s.price],
      symbol: 'triangle',
      symbolSize: 12,
      itemStyle: { color: '#ef5350' },
      label: { show: false },
    })),
    ...sellSignals.map(s => ({
      coord: [s.dateIdx, s.price],
      symbol: 'triangle',
      symbolSize: 12,
      symbolRotate: 180,
      itemStyle: { color: '#26a69a' },
      label: { show: false },
    })),
  ];

  const option = {
    tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
    grid: { top: 20, right: 20, bottom: 30, left: 60 },
    xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value', scale: true, axisLabel: { fontSize: 10 } },
    series: [{
      type: 'candlestick',
      data: ohlc,
      itemStyle: {
        color: '#ef5350', color0: '#26a69a',
        borderColor: '#ef5350', borderColor0: '#26a69a',
      },
      markPoint: markPoints.length > 0 ? { data: markPoints } : undefined,
    }],
  };
  return <ReactECharts option={option} style={{ height: 400 }} />;
};

export default CandlestickChart;