import React, { useState, useMemo, useEffect, useCallback } from 'react';
import { Card, Select, Button, Row, Col, Spin, Typography, Tag, Table, Divider, message, Space, Empty } from 'antd';
import { SwapOutlined } from '@ant-design/icons';
import ReactEChartsCore from 'echarts-for-react/lib/core';
import * as echarts from 'echarts/core';
import { LineChart } from 'echarts/charts';
import { TitleComponent, TooltipComponent, GridComponent, LegendComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { fetchSavedStrategies, compareStrategies } from '../../api';

echarts.use([LineChart, TitleComponent, TooltipComponent, GridComponent, LegendComponent, CanvasRenderer]);

const { Title, Text } = Typography;

const StrategyComparison: React.FC = () => {
  const [strategies, setStrategies] = useState<any[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [results, setResults] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [msg, msgCtx] = message.useMessage();

  useEffect(() => {
    fetchSavedStrategies().then(setStrategies);
  }, []);

  const strategyOptions = useMemo(() =>
    strategies.map((s: any) => ({ value: s.strategy_id, label: s.name + ' (' + s.strategy_id + ')' })),
    [strategies]
  );

  const handleCompare = useCallback(async () => {
    if (selectedIds.length < 2) { msg.warning('请至少选择 2 个策略'); return; }
    setLoading(true);
    try {
      const reqStrategies = selectedIds.map(id => ({ strategy_id: id }));
      const data = await compareStrategies({
        strategies: reqStrategies,
        use_demo_data: true,
        mode: 'stock',
      });
      setResults(data.comparisons || []);
      msg.success('对比完成');
    } catch (e: any) {
      msg.error('对比失败: ' + (e.message || ''));
    } finally {
      setLoading(false);
    }
  }, [selectedIds]);

  const equityOption = useMemo(() => {
    const valid = results.filter((r: any) => r.equity_curve && r.equity_curve.length > 0);
    if (valid.length === 0) return {};
    const allDates = valid[0]?.equity_curve?.map((p: any) => p.date) || [];
    return {
      title: { text: '净值曲线对比', left: 'center', textStyle: { fontSize: 14 } },
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, data: valid.map((r: any) => r.strategy_name || r.strategy_id) },
      xAxis: { type: 'category', data: allDates, axisLabel: { show: false } },
      yAxis: { type: 'value', name: '净值', scale: true },
      series: valid.map((r: any) => ({
        name: r.strategy_name || r.strategy_id,
        type: 'line',
        data: r.equity_curve.map((p: any) => Number(p.equity.toFixed(2))),
        smooth: true,
        showSymbol: false,
      })),
      grid: { bottom: 40, left: 60, right: 20 },
    };
  }, [results]);

  const metricColumns = [
    { title: '策略', dataIndex: 'strategy_name', key: 'name', width: 180 },
    { title: '年化收益', key: 'ar', width: 100, render: (_: any, r: any) => {
      const v = (r.metrics || {}).annual_return || 0;
      return <Text style={{ color: v > 0 ? '#28a745' : '#dc3545' }}>{(v * 100).toFixed(2)}%</Text>;
    }},
    { title: '夏普比率', key: 'sharpe', width: 90, render: (_: any, r: any) => ((r.metrics || {}).sharpe || 0).toFixed(4) },
    { title: '最大回撤', key: 'md', width: 100, render: (_: any, r: any) => {
      const v = (r.metrics || {}).max_drawdown || 0;
      return <Text style={{ color: '#dc3545' }}>{(v * 100).toFixed(2)}%</Text>;
    }},
    { title: 'Calmar', key: 'calmar', width: 80, render: (_: any, r: any) => ((r.metrics || {}).calmar_ratio || 0).toFixed(4) },
    { title: 'Sortino', key: 'sortino', width: 80, render: (_: any, r: any) => ((r.metrics || {}).sortino_ratio || 0).toFixed(4) },
    { title: '胜率', key: 'wr', width: 80, render: (_: any, r: any) => (((r.metrics || {}).win_rate || 0) * 100).toFixed(1) + '%' },
    { title: '盈亏比', key: 'plr', width: 80, render: (_: any, r: any) => ((r.metrics || {}).profit_loss_ratio || 0).toFixed(2) },
    { title: '总收益', key: 'tr', width: 100, render: (_: any, r: any) => {
      const v = (r.metrics || {}).total_return || 0;
      return <Text style={{ color: v > 0 ? '#28a745' : '#dc3545' }}>{(v * 100).toFixed(2)}%</Text>;
    }},
  ];

  const drawdownOption = useMemo(() => {
    const valid = results.filter((r: any) => r.equity_curve && r.equity_curve.length > 0);
    if (valid.length === 0) return {};
    return {
      title: { text: '回撤对比', left: 'center', textStyle: { fontSize: 14 } },
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, data: valid.map((r: any) => r.strategy_name || r.strategy_id) },
      xAxis: { type: 'category', data: valid[0]?.equity_curve?.map((p: any) => p.date) || [], axisLabel: { show: false } },
      yAxis: { type: 'value', name: '回撤', scale: true },
      series: valid.map((r: any) => {
        const eqValues = r.equity_curve.map((p: any) => p.equity);
        let peak = -Infinity;
        const dd = eqValues.map((v: number) => {
          if (v > peak) peak = v;
          return peak > 0 ? Number((v / peak - 1).toFixed(6)) : 0;
        });
        return {
          name: r.strategy_name || r.strategy_id,
          type: 'line',
          data: dd,
          areaStyle: { opacity: 0.15 },
          showSymbol: false,
        };
      }),
      grid: { bottom: 40, left: 60, right: 20 },
    };
  }, [results]);

  return (
    <div>
      {msgCtx}
      <Title level={4}>策略对比</Title>
      <Card style={{ marginBottom: 16 }}>
        <Space direction="vertical" style={{ width: '100%' }}>
          <Text strong>选择 2-4 个已保存策略进行对比：</Text>
          <Select
            mode="multiple"
            placeholder="搜索并选择策略..."
            value={selectedIds}
            onChange={setSelectedIds}
            options={strategyOptions}
            style={{ width: '100%' }}
            maxCount={4}
            showSearch
            filterOption={(input: string, option: any) => (option?.label ?? '').toLowerCase().includes(input.toLowerCase())}
          />
          <Button type="primary" icon={<SwapOutlined />} onClick={handleCompare} loading={loading} disabled={selectedIds.length < 2}>
            开始对比
          </Button>
        </Space>
      </Card>
      {loading && <Spin tip="正在运行对比回测..." style={{ display: 'block', margin: '40px auto' }} />}
      {results.length > 0 && (
        <>
          <Divider orientation="left">关键指标对比</Divider>
          <Table columns={metricColumns} dataSource={results} rowKey="strategy_id" size="small" pagination={false} style={{ marginBottom: 16 }} />
          <Row gutter={[16, 16]}>
            <Col span={12}>
              <Card size="small" title="净值曲线对比">
                <ReactEChartsCore echarts={echarts} option={equityOption} style={{ height: 320 }} />
              </Card>
            </Col>
            <Col span={12}>
              <Card size="small" title="回撤对比">
                <ReactEChartsCore echarts={echarts} option={drawdownOption} style={{ height: 320 }} />
              </Card>
            </Col>
          </Row>
          <Divider orientation="left">因子权重对比</Divider>
          <Row gutter={[16, 16]}>
            {results.map((r: any) => (
              <Col span={Math.max(6, Math.floor(24 / results.length))} key={r.strategy_id}>
                <Card size="small" title={r.strategy_name || r.strategy_id}>
                  {r.factors ? Object.entries(r.factors).map(([k, v]: [string, any]) => (
                    <div key={k} style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                      <Text type="secondary">{k}</Text>
                      <Text>{Number(v).toFixed(3)}</Text>
                    </div>
                  )) : <Empty description="无因子数据" image={Empty.PRESENTED_IMAGE_SIMPLE} />}
                </Card>
              </Col>
            ))}
          </Row>
        </>
      )}
      {results.length === 0 && !loading && (
        <Empty description="选择策略后点击对比按钮" style={{ marginTop: 60 }} />
      )}
    </div>
  );
};

export default StrategyComparison;