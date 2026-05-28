import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  equityCurve: Array<{ date: string; net_return: number }>;
}

const MonthlyReturnHeatmap: React.FC<Props> = ({ equityCurve }) => {
  const { years, months, data } = useMemo(() => {
    const byMonth: Record<string, number> = {};
    equityCurve.forEach(p => {
      const d = new Date(p.date);
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
      if (!byMonth[key]) byMonth[key] = 0;
      byMonth[key] += p.net_return;
    });
    const yearSet = new Set<string>();
    const monthSet = new Set<string>();
    const heatmapData: Array<[number, number, number]> = [];
    const keys = Object.keys(byMonth).sort();
    keys.forEach(k => {
      const [y, m] = k.split('-');
      yearSet.add(y);
      monthSet.add(m);
    });
    const yearArr = Array.from(yearSet).sort();
    const monthArr = Array.from(monthSet).sort();
    keys.forEach(k => {
      const [y, m] = k.split('-');
      heatmapData.push([monthArr.indexOf(m), yearArr.indexOf(y), parseFloat((byMonth[k] * 100).toFixed(2))]);
    });
    return { years: yearArr, months: monthArr.map(m => `${m}月`), data: heatmapData };
  }, [equityCurve]);

  const option = {
    tooltip: { position: 'top', formatter: (p: any) => `${years[p.data[1]]}年${months[p.data[0]]}: ${p.data[2].toFixed(2)}%` },
    grid: { top: 10, right: 60, bottom: 40, left: 60 },
    xAxis: { type: 'category', data: months, splitArea: { show: true } },
    yAxis: { type: 'category', data: years, splitArea: { show: true } },
    visualMap: { min: -10, max: 10, calculable: true, orient: 'vertical', right: 0, top: 'center',
      inRange: { color: ['#313695', '#4575b4', '#abd9e9', '#fee090', '#fdae61', '#d73027', '#a50026'] } },
    series: [{ type: 'heatmap', data, label: { show: true, formatter: (p: any) => `${p.data[2].toFixed(1)}%`, fontSize: 10 } }],
  };
  return <ReactECharts option={option} style={{ height: 300 }} />;
};

export default MonthlyReturnHeatmap;