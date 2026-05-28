import React from 'react';
import ReactECharts from 'echarts-for-react';

interface Props {
  factors: Record<string, number>;
}

const FactorExposureRadar: React.FC<Props> = ({ factors }) => {
  const entries = Object.entries(factors);
  const indicator = entries.map(([k]) => ({ name: k, max: 1 }));
  const values = entries.map(([, v]) => Math.abs(v));

  const option = {
    tooltip: {},
    radar: { indicator, shape: 'circle', splitNumber: 4, axisName: { fontSize: 10 } },
    series: [{
      type: 'radar',
      data: [{ value: values, name: '因子权重', areaStyle: { opacity: 0.3 } }],
    }],
  };
  return <ReactECharts option={option} style={{ height: 320 }} />;
};

export default FactorExposureRadar;