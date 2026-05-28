import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  orders: Array<{ date: string; symbol: string; side: string; target_weight_delta: number }>;
}

const HoldingPeriodDist: React.FC<Props> = ({ orders }) => {
  const { symbols, counts } = useMemo(() => {
    const buyMap: Record<string, string> = {};
    const durations: Record<string, number> = {};
    orders.forEach(o => {
      if (o.side === 'buy') {
        buyMap[o.symbol] = o.date;
      } else if (o.side === 'sell' && buyMap[o.symbol]) {
        const days = Math.round((new Date(o.date).getTime() - new Date(buyMap[o.symbol]).getTime()) / 86400000);
        const bucket = `${Math.floor(days / 10) * 10}-${Math.floor(days / 10) * 10 + 9}`;
        durations[bucket] = (durations[bucket] || 0) + 1;
        delete buyMap[o.symbol];
      }
    });
    const sorted = Object.entries(durations).sort(([a], [b]) => a.localeCompare(b));
    return { symbols: sorted.map(([k]) => `${k}天`), counts: sorted.map(([, v]) => v) };
  }, [orders]);

  if (symbols.length === 0) return <div style={{ textAlign: 'center', padding: 40, color: '#999' }}>暂无持仓周期数据</div>;

  const option = {
    tooltip: { trigger: 'axis' },
    grid: { top: 20, right: 20, bottom: 30, left: 60 },
    xAxis: { type: 'category', data: symbols, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value' },
    series: [{ type: 'bar', data: counts, itemStyle: { color: '#0f3460' } }],
  };
  return <ReactECharts option={option} style={{ height: 280 }} />;
};

export default HoldingPeriodDist;