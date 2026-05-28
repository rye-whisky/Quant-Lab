import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  equityCurve: Array<{ date: string; net_return: number }>;
}

const YearlyReturnBar: React.FC<Props> = ({ equityCurve }) => {
  const { years, returns } = useMemo(() => {
    const byYear: Record<string, number> = {};
    equityCurve.forEach(p => {
      const y = new Date(p.date).getFullYear().toString();
      if (!byYear[y]) byYear[y] = 0;
      byYear[y] += p.net_return;
    });
    const sorted = Object.entries(byYear).sort(([a], [b]) => a.localeCompare(b));
    return {
      years: sorted.map(([y]) => y),
      returns: sorted.map(([, r]) => parseFloat((r * 100).toFixed(2))),
    };
  }, [equityCurve]);

  const option = {
    tooltip: { trigger: 'axis', formatter: (p: any) => `${p[0].axisValue}年: ${p[0].value.toFixed(2)}%` },
    grid: { top: 20, right: 20, bottom: 30, left: 60 },
    xAxis: { type: 'category', data: years },
    yAxis: { type: 'value', axisLabel: { formatter: (v: number) => `${v}%` } },
    series: [{
      type: 'bar',
      data: returns.map((v, i) => ({
        value: v,
        itemStyle: { color: v >= 0 ? '#ef5350' : '#26a69a' },
      })),
      barMaxWidth: 50,
    }],
  };
  return <ReactECharts option={option} style={{ height: 280 }} />;
};

export default YearlyReturnBar;