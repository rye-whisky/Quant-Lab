import React, { useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { Button, Card, Col, Divider, Empty, Row, Table, Tag, Typography, message } from 'antd';
import { FilePdfOutlined, FileTextOutlined } from '@ant-design/icons';
import MetricsCards from '../../components/charts/MetricsCards';
import EquityCurve from '../../components/charts/EquityCurve';
import DrawdownChart from '../../components/charts/DrawdownChart';
import HoldingsPie from '../../components/charts/HoldingsPie';
import TurnoverChart from '../../components/charts/TurnoverChart';
import RollingSharpe from '../../components/charts/RollingSharpe';
import MonthlyReturnHeatmap from '../../components/charts/MonthlyReturnHeatmap';
import YearlyReturnBar from '../../components/charts/YearlyReturnBar';
import FactorExposureRadar from '../../components/charts/FactorExposureRadar';
import HoldingPeriodDist from '../../components/charts/HoldingPeriodDist';
import { fetchResult, generateReport } from '../../api';

const { Title, Text } = Typography;

const sourceLabel = (source?: string) => {
  if (source === 'local_dfcf') return '东方财富本地数据';
  if (source === 'akshare') return 'AKShare 网络数据';
  if (source === 'demo') return '演示数据';
  if (source === 'auto') return '自动选择';
  return source || '-';
};

const assetLabel = (asset?: string) => {
  if (asset === 'stock') return '股票';
  if (asset === 'index') return '指数';
  if (asset === 'future') return '期货';
  return asset || '-';
};

const BacktestReport: React.FC = () => {
  const { id } = useParams();
  const locState = (useLocation().state || {}) as any;
  const [result, setResult] = useState<any>(locState.result || null);
  const [loading, setLoading] = useState(!locState.result);
  const [msg, msgCtx] = message.useMessage();

  useEffect(() => {
    if (result || !id) return;
    setLoading(true);
    fetchResult(id)
      .then(data => setResult(data?.error ? null : data))
      .catch(() => setResult(null))
      .finally(() => setLoading(false));
  }, [id, result]);

  const curve = result?.equity_curve || [];
  const holdings = result?.holdings || [];
  const orders = result?.orders || [];
  const diagnostics = result?.diagnostics || {};
  const dataSource = diagnostics?.data_source || {};
  const factors = result?.factors || result?.strategy?.factors || {};

  const dates = useMemo(() => curve.map((p: any) => p.date), [curve]);
  const equityValues = useMemo(() => curve.map((p: any) => p.equity), [curve]);
  const netReturns = useMemo(() => curve.map((p: any) => p.net_return), [curve]);

  const drawdown = useMemo(() => {
    let peak = -Infinity;
    return equityValues.map((value: number) => {
      if (value > peak) peak = value;
      return peak > 0 ? value / peak - 1 : 0;
    });
  }, [equityValues]);

  const latestHoldings = useMemo(() => {
    if (!holdings.length) return [];
    const lastDate = holdings[holdings.length - 1]?.date;
    return holdings.filter((item: any) => item.date === lastDate);
  }, [holdings]);

  const turnoverData = useMemo(() => {
    const byDate: Record<string, number> = {};
    orders.forEach((order: any) => {
      byDate[order.date] = (byDate[order.date] || 0) + Math.abs(order.target_weight_delta);
    });
    const sorted = Object.entries(byDate).sort(([a], [b]) => a.localeCompare(b));
    return { dates: sorted.map(([date]) => date), turnover: sorted.map(([, value]) => value / 2) };
  }, [orders]);

  const rollingSharpe = useMemo(() => {
    const windowSize = 60;
    return netReturns.map((_: number, index: number) => {
      if (index < windowSize - 1) return NaN;
      const slice = netReturns.slice(index - windowSize + 1, index + 1);
      const mean = slice.reduce((a: number, b: number) => a + b, 0) / windowSize;
      const std = Math.sqrt(slice.reduce((a: number, b: number) => a + (b - mean) ** 2, 0) / windowSize);
      return std > 0 ? (mean * 252) / (std * Math.sqrt(252)) : 0;
    });
  }, [netReturns]);

  const advancedMetrics = useMemo(() => {
    const metrics = result?.metrics || {};
    const positive = netReturns.filter((value: number) => value > 0);
    const negative = netReturns.filter((value: number) => value < 0);
    const winRate = netReturns.length ? positive.length / netReturns.length : 0;
    const avgGain = positive.length ? positive.reduce((a: number, b: number) => a + b, 0) / positive.length : 0;
    const avgLoss = negative.length ? Math.abs(negative.reduce((a: number, b: number) => a + b, 0) / negative.length) : 0;
    const calmar = metrics.annual_return && Math.abs(metrics.max_drawdown) > 0.001 ? metrics.annual_return / Math.abs(metrics.max_drawdown) : 0;
    return [
      { title: 'Calmar 比率', value: (metrics.calmar_ratio ?? calmar).toFixed(4) },
      { title: 'Sortino 比率', value: (metrics.sortino_ratio ?? 0).toFixed(4) },
      { title: '日度胜率', value: `${((metrics.win_rate ?? winRate) * 100).toFixed(1)}%` },
      { title: '盈亏比', value: (metrics.profit_loss_ratio ?? (avgLoss > 0 ? avgGain / avgLoss : 0)).toFixed(2) },
      { title: '最大回撤天数', value: String(metrics.max_drawdown_duration ?? 0) },
      { title: '总收益', value: `${((metrics.total_return ?? 0) * 100).toFixed(2)}%` },
    ];
  }, [netReturns, result]);

  if (!result) {
    return (
      <div style={{ textAlign: 'center', padding: 80 }}>
        <Empty description={loading ? '正在加载回测结果...' : '没有找到回测结果，请先运行回测。'} />
        <Link to="/backtest"><Button type="primary" style={{ marginTop: 16 }}>去回测</Button></Link>
      </div>
    );
  }

  const handleExport = async (format: 'html' | 'pdf') => {
    try {
      const report = await generateReport({ backtest_result_id: result.run_id || id || result.strategy_id, format });
      if (!report.report_id) {
        msg.error('导出失败');
        return;
      }
      const url = format === 'html'
        ? `/api/v1/reports/${report.report_id}/view`
        : `/api/v1/reports/${report.report_id}/download?format=pdf`;
      window.open(url, '_blank');
    } catch {
      msg.error('导出失败');
    }
  };

  const orderColumns = [
    { title: '日期', dataIndex: 'date', key: 'date', width: 120, sorter: (a: any, b: any) => a.date.localeCompare(b.date) },
    { title: '标的', dataIndex: 'symbol', key: 'symbol', width: 100 },
    { title: '方向', dataIndex: 'side', key: 'side', width: 80, render: (value: string) => <Tag color={value === 'buy' ? 'red' : 'green'}>{value === 'buy' ? '买入' : '卖出'}</Tag> },
    { title: '权重变化', dataIndex: 'target_weight_delta', key: 'delta', width: 120, render: (value: number) => `${(value * 100).toFixed(2)}%`, sorter: (a: any, b: any) => Math.abs(a.target_weight_delta) - Math.abs(b.target_weight_delta) },
  ];

  return (
    <div>
      {msgCtx}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Title level={4}>回测报告 - {result.strategy_name || result.strategy_id}</Title>
        <div>
          <Button icon={<FileTextOutlined />} onClick={() => handleExport('html')} style={{ marginRight: 8 }}>导出 HTML</Button>
          <Button icon={<FilePdfOutlined />} onClick={() => handleExport('pdf')}>导出 PDF</Button>
        </div>
      </div>

      <MetricsCards metrics={result.metrics} />

      <Card size="small" style={{ marginTop: 16 }}>
        <Row gutter={[16, 8]}>
          <Col xs={24} md={6}><Text type="secondary">数据源：</Text><Tag color="blue">{sourceLabel(dataSource.data_source)}</Tag></Col>
          <Col xs={24} md={6}><Text type="secondary">资产类型：</Text>{assetLabel(dataSource.asset_type)}</Col>
          <Col xs={24} md={6}><Text type="secondary">样本区间：</Text>{dataSource.price_start || '-'} 至 {dataSource.price_end || '-'}</Col>
          <Col xs={24} md={6}><Text type="secondary">标的数量：</Text>{dataSource.symbol_count ?? '-'}</Col>
          <Col xs={24} md={6}><Text type="secondary">行情行数：</Text>{dataSource.row_count ?? '-'}</Col>
          <Col xs={24} md={18}><Text type="secondary">本地路径：</Text>{dataSource.dfcf_root || '-'}</Col>
        </Row>
      </Card>

      <Divider orientation="left">高级指标</Divider>
      <Row gutter={[16, 16]}>
        {advancedMetrics.map(item => (
          <Col xs={12} sm={8} md={4} key={item.title}>
            <Card size="small" bordered style={{ textAlign: 'center' }}>
              <div style={{ fontSize: 12, color: '#666' }}>{item.title}</div>
              <div style={{ fontSize: 20, fontWeight: 700, color: '#1a1a2e' }}>{item.value}</div>
            </Card>
          </Col>
        ))}
      </Row>

      <Divider orientation="left">净值曲线</Divider>
      <EquityCurve dates={dates} strategyValues={equityValues} />

      <Row gutter={16}>
        <Col span={12}><Divider orientation="left">回撤分析</Divider><DrawdownChart dates={dates} drawdown={drawdown} /></Col>
        <Col span={12}><Divider orientation="left">滚动夏普比率（60日）</Divider><RollingSharpe dates={dates} rollingSharpe={rollingSharpe} /></Col>
      </Row>

      <Divider orientation="left">年度收益</Divider>
      <YearlyReturnBar equityCurve={curve} />

      <Divider orientation="left">月度收益热力图</Divider>
      <MonthlyReturnHeatmap equityCurve={curve} />

      <Row gutter={16}>
        <Col span={12}><Divider orientation="left">持仓分布</Divider>{latestHoldings.length ? <HoldingsPie holdings={latestHoldings} /> : <Empty description="无持仓数据" />}</Col>
        <Col span={12}><Divider orientation="left">换手率</Divider><TurnoverChart dates={turnoverData.dates} turnover={turnoverData.turnover} /></Col>
      </Row>

      {Object.keys(factors).length > 0 && <><Divider orientation="left">因子暴露雷达图</Divider><FactorExposureRadar factors={factors} /></>}

      <Divider orientation="left">持仓周期分布</Divider>
      <HoldingPeriodDist orders={orders} />

      <Divider orientation="left">交易明细</Divider>
      <Table columns={orderColumns} dataSource={orders} rowKey={(row: any) => `${row.date}-${row.symbol}-${row.side}`} pagination={{ pageSize: 20 }} size="small" scroll={{ y: 400 }} />

      <div style={{ marginTop: 24, padding: 16, background: '#fff3cd', borderRadius: 6, fontSize: 13 }}>
        <strong>免责声明：</strong>本报告仅用于研究和模拟目的，不构成任何投资建议，不保证收益，不得作为实盘交易指令使用。
      </div>
    </div>
  );
};

export default BacktestReport;
