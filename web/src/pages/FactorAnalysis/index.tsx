import React, { useState, useMemo, useCallback } from 'react';
import { Card, Select, Button, Row, Col, Spin, Typography, Tag, Table, Divider, message, Empty, InputNumber, Space, AutoComplete, DatePicker, Tabs, Radio, Alert } from 'antd';
import { ExperimentOutlined, BarChartOutlined } from '@ant-design/icons';
import ReactEChartsCore from 'echarts-for-react/lib/core';
import * as echarts from 'echarts/core';
import { BarChart, LineChart } from 'echarts/charts';
import { TitleComponent, TooltipComponent, GridComponent, LegendComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import dayjs from 'dayjs';
import { fetchFactors, fetchIndices, runFactorAnalysis, runFactorQuantileTest, searchInstruments } from '../../api';

echarts.use([BarChart, LineChart, TitleComponent, TooltipComponent, GridComponent, LegendComponent, CanvasRenderer]);

const { Title, Text } = Typography;
const { RangePicker } = DatePicker;
type Mode = 'stock' | 'index' | 'future';

const FactorAnalysis: React.FC = () => {
  const [factors, setFactors] = useState<any[]>([]);
  const [indices, setIndices] = useState<any[]>([]);
  const [selectedFactors, setSelectedFactors] = useState<string[]>([]);
  const [analysisResults, setAnalysisResults] = useState<any[]>([]);
  const [quantileResults, setQuantileResults] = useState<any[]>([]);
  const [loadingAnalysis, setLoadingAnalysis] = useState(false);
  const [loadingQuantile, setLoadingQuantile] = useState(false);
  const [fwdDays, setFwdDays] = useState(60);
  const [mode, setMode] = useState<Mode>('stock');
  const [dataSource, setDataSource] = useState('auto');
  const [symbols, setSymbols] = useState<string[]>(['600000', '000001', '300750', '601318', '000002', '000003']);
  const [instrumentInput, setInstrumentInput] = useState('');
  const [instrumentOptions, setInstrumentOptions] = useState<{ value: string; label: string }[]>([]);
  const [selectedIndex, setSelectedIndex] = useState('000300');
  const [indexMode, setIndexMode] = useState<'constituents' | 'index'>('constituents');
  const [dateRange, setDateRange] = useState<[dayjs.Dayjs | null, dayjs.Dayjs | null] | null>(null);
  const [msg, msgCtx] = message.useMessage();

  React.useEffect(() => {
    fetchFactors().then(setFactors);
    fetchIndices().then(setIndices);
  }, []);

  const factorOptions = useMemo(() =>
    factors.map((f: any) => ({ value: f.factor_id, label: f.name + ' (' + f.factor_id + ')' })),
    [factors]
  );

  const requestPayload = () => {
    const payload: Record<string, unknown> = {
      factor_ids: selectedFactors,
      max_forward_days: fwdDays,
      mode,
      asset_type: mode,
      data_source: dataSource,
      symbols: mode === 'index' ? [] : symbols,
      index: mode === 'index' ? selectedIndex : '',
      future: mode === 'future' ? symbols[0] || '' : '',
      index_mode: indexMode,
    };
    if (dateRange?.[0]) {
      payload.start_date = dateRange[0].format('YYYY-MM-DD');
      payload.end_date = dateRange[1]?.format('YYYY-MM-DD');
    }
    return payload;
  };

  const handleSearchInstrument = (q: string) => {
    setInstrumentInput(q);
    if (!q.trim()) return;
    searchInstruments(q, mode).then((rows: any[]) => {
      setInstrumentOptions(rows.map(row => ({
        value: row.symbol,
        label: row.display_name || `${row.name || row.symbol} ${row.symbol}`,
      })));
    }).catch(() => undefined);
  };

  const addSymbol = (value?: string) => {
    const symbol = (value || instrumentInput).trim();
    if (symbol && !symbols.includes(symbol)) setSymbols([...symbols, symbol]);
    setInstrumentInput('');
  };

  const handleAnalysis = useCallback(async () => {
    if (selectedFactors.length === 0) { msg.warning('请先选择因子'); return; }
    setLoadingAnalysis(true);
    try {
      const results = await runFactorAnalysis(requestPayload());
      setAnalysisResults(results);
      if (results?.[0]?.error) msg.warning(results[0].error);
      else msg.success('IC 分析完成');
    } catch (e: any) {
      msg.error('分析失败：' + (e.response?.data?.detail || e.message || '未知错误'));
    } finally {
      setLoadingAnalysis(false);
    }
  }, [selectedFactors, fwdDays, mode, dataSource, symbols, selectedIndex, indexMode, dateRange]);

  const handleQuantile = useCallback(async () => {
    if (selectedFactors.length === 0) { msg.warning('请先选择因子'); return; }
    setLoadingQuantile(true);
    try {
      const results = await runFactorQuantileTest(requestPayload());
      setQuantileResults(results);
      if (results?.[0]?.error) msg.warning(results[0].error);
      else msg.success('分层测试完成');
    } catch (e: any) {
      msg.error('分层测试失败：' + (e.response?.data?.detail || e.message || '未知错误'));
    } finally {
      setLoadingQuantile(false);
    }
  }, [selectedFactors, fwdDays, mode, dataSource, symbols, selectedIndex, indexMode, dateRange]);

  const validAnalysis = analysisResults.filter((item: any) => !item.error);
  const validQuantile = quantileResults.filter((item: any) => !item.error);

  const icBarOption = useMemo(() => {
    if (validAnalysis.length === 0) return {};
    return {
      title: { text: '因子 IC 对比', left: 'center', textStyle: { fontSize: 14 } },
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, data: ['Mean IC', 'IC_IR', 'IC 正比率'] },
      xAxis: { type: 'category', data: validAnalysis.map((r: any) => r.factor_id), axisLabel: { rotate: 30 } },
      yAxis: [{ type: 'value', name: 'IC' }, { type: 'value', name: '比率' }],
      series: [
        { name: 'Mean IC', type: 'bar', data: validAnalysis.map((r: any) => Number((r.mean_ic || 0).toFixed(4))), itemStyle: { color: '#5470c6' } },
        { name: 'IC_IR', type: 'bar', data: validAnalysis.map((r: any) => Number((r.ic_ir || 0).toFixed(4))), itemStyle: { color: '#91cc75' } },
        { name: 'IC 正比率', type: 'bar', yAxisIndex: 1, data: validAnalysis.map((r: any) => Number((r.ic_positive_ratio || 0).toFixed(4))), itemStyle: { color: '#fac858' } },
      ],
      grid: { bottom: 60 },
    };
  }, [validAnalysis]);

  const icDecayOption = useMemo(() => {
    if (validAnalysis.length === 0) return {};
    const days = [1, 5, 10, 20, 40, 60];
    return {
      title: { text: 'IC 衰减曲线', left: 'center', textStyle: { fontSize: 14 } },
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, data: validAnalysis.map((r: any) => r.factor_id) },
      xAxis: { type: 'category', data: days.map(String), name: '前向天数' },
      yAxis: { type: 'value', name: 'IC' },
      series: validAnalysis.map((r: any) => ({
        name: r.factor_id,
        type: 'line',
        data: days.map(d => {
          const item = (r.decay || []).find((x: any) => x.forward_days === d);
          return item ? Number((item.ic || 0).toFixed(4)) : null;
        }),
        smooth: true,
      })),
      grid: { bottom: 40 },
    };
  }, [validAnalysis]);

  const acColumns = [
    { title: '因子', dataIndex: 'factor_id', key: 'fid' },
    { title: 'Lag-1', key: 'lag1', render: (_: any, r: any) => ((r.autocorrelation || {}).lag_1 || 0).toFixed(4) },
    { title: 'Lag-5', key: 'lag5', render: (_: any, r: any) => ((r.autocorrelation || {}).lag_5 || 0).toFixed(4) },
    { title: 'Lag-20', key: 'lag20', render: (_: any, r: any) => ((r.autocorrelation || {}).lag_20 || 0).toFixed(4) },
    { title: 'Mean IC', key: 'ic', render: (_: any, r: any) => <Text style={{ color: r.mean_ic > 0 ? '#d9363e' : '#008f5d' }}>{(r.mean_ic || 0).toFixed(4)}</Text> },
    { title: 'IC_IR', key: 'icir', render: (_: any, r: any) => <Text style={{ color: r.ic_ir > 0 ? '#d9363e' : '#008f5d' }}>{(r.ic_ir || 0).toFixed(4)}</Text> },
  ];

  const quantileBarOption = useMemo(() => {
    if (validQuantile.length === 0) return {};
    const qs = ['Q1', 'Q2', 'Q3', 'Q4', 'Q5'];
    return {
      title: { text: '因子分层测试：分组收益', left: 'center', textStyle: { fontSize: 14 } },
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, data: validQuantile.map((r: any) => r.factor_id) },
      xAxis: { type: 'category', data: qs },
      yAxis: { type: 'value', name: '平均收益' },
      series: validQuantile.map((r: any) => ({
        name: r.factor_id,
        type: 'bar',
        data: qs.map(q => Number(((r.quantile_returns || {})[q] || 0).toFixed(6))),
      })),
      grid: { bottom: 40 },
    };
  }, [validQuantile]);

  const quantileColumns = [
    { title: '因子', dataIndex: 'factor_id', key: 'fid' },
    ...['Q1', 'Q2', 'Q3', 'Q4', 'Q5'].map(q => ({ title: q, key: q, render: (_: any, r: any) => (((r.quantile_returns || {})[q] || 0) * 100).toFixed(4) + '%' })),
    { title: '多空差', key: 'ls', render: (_: any, r: any) => <Text style={{ color: r.long_short_spread > 0 ? '#d9363e' : '#008f5d' }}>{((r.long_short_spread || 0) * 100).toFixed(4)}%</Text> },
    { title: '单调性', key: 'mono', render: (_: any, r: any) => r.monotonic ? <Tag color="green">单调</Tag> : <Tag color="orange">非单调</Tag> },
  ];

  const selector = (
    <Tabs activeKey={mode} onChange={k => { setMode(k as Mode); setSymbols(k === 'stock' ? ['600000', '000001', '300750', '601318', '000002', '000003'] : []); }} items={[
      {
        key: 'stock',
        label: '股票池',
        children: (
          <>
            <Space.Compact style={{ width: 460, maxWidth: '100%' }}>
              <AutoComplete options={instrumentOptions} value={instrumentInput} onChange={setInstrumentInput} onSearch={handleSearchInstrument} onSelect={value => addSymbol(value)} placeholder="输入股票代码、名称或拼音" style={{ width: '100%' }} />
              <Button onClick={() => addSymbol()}>添加</Button>
            </Space.Compact>
            <div style={{ marginTop: 10 }}>{symbols.map(s => <Tag key={s} closable onClose={() => setSymbols(symbols.filter(x => x !== s))}>{s}</Tag>)}</div>
          </>
        ),
      },
      {
        key: 'index',
        label: '指数',
        children: (
          <Space wrap>
            <Select value={selectedIndex} onChange={setSelectedIndex} style={{ width: 300 }} options={indices.map(i => ({ value: i.code, label: `${i.name} (${i.code})` }))} />
            <Radio.Group value={indexMode} onChange={e => setIndexMode(e.target.value)}>
              <Radio.Button value="constituents">成分股票池</Radio.Button>
              <Radio.Button value="index">指数本身</Radio.Button>
            </Radio.Group>
          </Space>
        ),
      },
      {
        key: 'future',
        label: '期货',
        children: (
          <Space direction="vertical" style={{ width: '100%' }}>
            <Space.Compact style={{ width: 460, maxWidth: '100%' }}>
              <AutoComplete options={instrumentOptions} value={instrumentInput} onChange={setInstrumentInput} onSearch={handleSearchInstrument} onSelect={value => addSymbol(value)} placeholder="输入期货标的，例如 IFM0" style={{ width: '100%' }} />
              <Button onClick={() => addSymbol()}>添加</Button>
            </Space.Compact>
            <div>{symbols.map(s => <Tag key={s} closable onClose={() => setSymbols(symbols.filter(x => x !== s))}>{s}</Tag>)}</div>
            <Alert type="info" showIcon message="期货首版仅对可解析的本地缓存文件计算技术因子。" />
          </Space>
        ),
      },
    ]} />
  );

  return (
    <div>
      {msgCtx}
      <Title level={4}>因子研究工作台</Title>
      <Card style={{ marginBottom: 16 }}>
        <Space direction="vertical" style={{ width: '100%' }} size={14}>
          <div>
            <Text strong>选择因子（支持多选）：</Text>
            <Select mode="multiple" placeholder="搜索并选择因子" value={selectedFactors} onChange={setSelectedFactors} options={factorOptions} style={{ width: '100%', marginTop: 8 }} maxTagCount={10} showSearch filterOption={(input: string, option: any) => (option?.label ?? '').toLowerCase().includes(input.toLowerCase())} />
          </div>
          <Row gutter={[12, 12]}>
            <Col xs={24} md={8}>
              <Text>数据源：</Text>
              <Select value={dataSource} onChange={setDataSource} style={{ width: '100%', marginTop: 6 }} options={[
                { value: 'auto', label: '东方财富本地优先' },
                { value: 'local_dfcf', label: '仅东方财富本地数据' },
                { value: 'akshare', label: 'AKShare 网络数据' },
                { value: 'demo', label: '演示数据' },
              ]} />
            </Col>
            <Col xs={24} md={8}>
              <Text>IC 前向天数：</Text>
              <InputNumber min={10} max={120} value={fwdDays} onChange={(v: number | null) => setFwdDays(v ?? 60)} style={{ width: '100%', marginTop: 6 }} />
            </Col>
            <Col xs={24} md={8}>
              <Text>日期范围：</Text>
              <RangePicker value={dateRange} onChange={setDateRange} style={{ width: '100%', marginTop: 6 }} />
            </Col>
          </Row>
          {selector}
          <Space>
            <Button type="primary" icon={<BarChartOutlined />} onClick={handleAnalysis} loading={loadingAnalysis}>IC 分析</Button>
            <Button icon={<ExperimentOutlined />} onClick={handleQuantile} loading={loadingQuantile}>分层测试</Button>
          </Space>
        </Space>
      </Card>

      {loadingAnalysis && <Spin tip="IC 分析中..." style={{ display: 'block', margin: '40px auto' }} />}
      {validAnalysis.length > 0 && (
        <>
          <Divider orientation="left">IC 分析结果</Divider>
          <Row gutter={[16, 16]}>
            <Col span={12}><Card size="small" title="IC 对比柱状图"><ReactEChartsCore echarts={echarts} option={icBarOption} style={{ height: 320 }} /></Card></Col>
            <Col span={12}><Card size="small" title="IC 衰减曲线"><ReactEChartsCore echarts={echarts} option={icDecayOption} style={{ height: 320 }} /></Card></Col>
          </Row>
          <Card size="small" title="因子自相关与 IC 汇总" style={{ marginTop: 16 }}>
            <Table columns={acColumns} dataSource={validAnalysis} rowKey="factor_id" size="small" pagination={false} />
          </Card>
        </>
      )}
      {loadingQuantile && <Spin tip="分层测试中..." style={{ display: 'block', margin: '40px auto' }} />}
      {validQuantile.length > 0 && (
        <>
          <Divider orientation="left">因子分层测试结果</Divider>
          <Card size="small" title="分组收益柱状图" style={{ marginBottom: 16 }}><ReactEChartsCore echarts={echarts} option={quantileBarOption} style={{ height: 350 }} /></Card>
          <Card size="small" title="分层测试详情"><Table columns={quantileColumns} dataSource={validQuantile} rowKey="factor_id" size="small" pagination={false} /></Card>
        </>
      )}
      {validAnalysis.length === 0 && validQuantile.length === 0 && !loadingAnalysis && !loadingQuantile && <Empty description="选择因子和标的范围后点击分析按钮" style={{ marginTop: 60 }} />}
    </div>
  );
};

export default FactorAnalysis;
