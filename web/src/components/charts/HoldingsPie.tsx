import React from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  holdings: Array<{ symbol: string; target_weight: number }>;
}

const HoldingsPie: React.FC<Props> = ({ holdings }) => {
  const data = holdings.map(h => ({ name: h.symbol, value: parseFloat(h.target_weight.toFixed(4)) }));
  const option = {
    tooltip: { trigger: 'item', formatter: '{b}: {d}%' },
    series: [{
      type: 'pie',
      radius: ['40%', '70%'],
      data,
      label: { formatter: '{b}\n{d}%', fontSize: 11 },
      emphasis: { itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0,0,0,0.3)' } },
    }],
  };
  return <ReactECharts option={option} style={{ height: 320 }} />;
};

export default HoldingsPie;