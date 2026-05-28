import React, { useEffect, useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { Card, Tabs, Select, DatePicker, Button, Collapse, InputNumber, Typography, message, Tag, Space, AutoComplete, Spin, Radio, Alert } from 'antd';
import { RocketOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { fetchIndices, fetchSavedStrategies, searchInstruments, runBacktest } from '../../api';

const { Title, Text } = Typography;
const { RangePicker } = DatePicker;

type Mode = 'stock' | 'index' | 'future';

const displayInstrument = (row: any) => {
  const typeLabel = row.asset_type === 'future' ? '期货' : row.asset_type === 'index' ? '指数' : row.market || '股票';
  return row.display_name || `${row.name || row.symbol} ${row.symbol} · ${typeLabel}`;
};

const Backtest: React.FC = () => {
  const navigate = useNavigate();
  const locState = (useLocation().state || {}) as any;
  const [msg, msgCtx] = message.useMessage();

  const [mode, setMode] = useState<Mode>('stock');
  const [indices, setIndices] = useState<any[]>([]);
  const [selectedIndex, setSelectedIndex] = useState('');
  const [indexMode, setIndexMode] = useState<'constituents' | 'index'>('constituents');
  const [instrumentInput, setInstrumentInput] = useState('');
  const [symbols, setSymbols] = useState<string[]>([]);
  const [instrumentOptions, setInstrumentOptions] = useState<{ value: string; label: string }[]>([]);
  const [strategies, setStrategies] = useState<any[]>([]);
  const [selectedStrategy, setSelectedStrategy] = useState('');
  const [factorWeights, setFactorWeights] = useState<Record<string, number> | null>(locState.factorWeights || null);
  const [logicTree, setLogicTree] = useState<Record<string, unknown> | null>(locState.logicTree || null);
  const [exitLogicTree, setExitLogicTree] = useState<Record<string, unknown> | null>(locState.exitLogicTree || null);
  const [strategyName, setStrategyName] = useState(locState.strategyName || '');
  const [dateRange, setDateRange] = useState<[dayjs.Dayjs | null, dayjs.Dayjs | null] | null>(null);
  const [dataSource, setDataSource] = useState('auto');
  const [initialCash, setInitialCash] = useState(1000000);
  const [commission, setCommission] = useState(0.0003);
  const [stampTax, setStampTax] = useState(0.0005);
  const [slippage, setSlippage] = useState(0.0005);
  const [rebalance, setRebalance] = useState('monthly');
  const [topN, setTopN] = useState(30);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetchIndices().then(setIndices);
    fetchSavedStrategies().then(setStrategies);
  }, []);

  useEffect(() => {
    if (locState.factorWeights) setFactorWeights(locState.factorWeights);
    if (locState.logicTree) setLogicTree(locState.logicTree);
    if (locState.exitLogicTree) setExitLogicTree(locState.exitLogicTree);
    if (locState.strategyName) setStrategyName(locState.strategyName);
  }, [locState]);

  const handleSearchInstrument = (q: string) => {
    setInstrumentInput(q);
    if (q.trim().length >= 1) {
      searchInstruments(q, mode).then((results: any[]) => {
        setInstrumentOptions(results.map(r => ({ value: r.symbol, label: displayInstrument(r) })));
      }).catch(() => undefined);
    }
  };

  const addSymbol = (value?: string) => {
    const s = (value || instrumentInput).trim();
    if (s && !symbols.includes(s)) setSymbols([...symbols, s]);
    setInstrumentInput('');
  };

  const removeSymbol = (s: string) => setSymbols(symbols.filter(x => x !== s));

  const handleRun = async () => {
    if (mode === 'stock' && symbols.length === 0) { msg.warning('请添加至少一个股票代码'); return; }
    if (mode === 'index' && !selectedIndex) { msg.warning('请选择一个指数'); return; }
    if (mode === 'future' && symbols.length === 0) { msg.warning('请添加至少一个期货标的'); return; }

    setLoading(true);
    try {
      const req: Record<string, unknown> = {
        mode,
        asset_type: mode,
        strategy_id: selectedStrategy || '',
        factor_weights: factorWeights,
        logic_tree: logicTree,
        exit_logic_tree: exitLogicTree,
        strategy_name: strategyName || 'Web 回测',
        data_source: dataSource,
        initial_cash: initialCash,
        commission_rate: commission,
        stamp_tax_rate: stampTax,
        slippage_rate: slippage,
        rebalance,
        top_n: topN,
        use_demo_data: dataSource === 'demo',
      };
      if (mode === 'stock') req.symbols = symbols;
      if (mode === 'future') {
        req.symbols = symbols;
        req.future = symbols[0];
      }
      if (mode === 'index') {
        req.index = selectedIndex;
        req.index_mode = indexMode;
      }
      if (dateRange && dateRange[0]) {
        req.start_date = dateRange[0].format('YYYY-MM-DD');
        req.end_date = dateRange[1]?.format('YYYY-MM-DD');
      }

      const result = await runBacktest(req);
      msg.success('回测完成');
      navigate(`/report/${result.run_id || result.strategy_id}`, { state: { result } });
    } catch (e: any) {
      msg.error('回测失败：' + (e.response?.data?.detail || e.message || '未知错误'));
    } finally {
      setLoading(false);
    }
  };

  const poolSelector = (placeholder: string) => (
    <div>
      <Space.Compact style={{ width: 460, maxWidth: '100%' }}>
        <AutoComplete
          options={instrumentOptions}
          onSearch={handleSearchInstrument}
          onSelect={value => addSymbol(value)}
          value={instrumentInput}
          onChange={setInstrumentInput}
          placeholder={placeholder}
          style={{ width: '100%' }}
        />
        <Button onClick={() => addSymbol()}>添加</Button>
      </Space.Compact>
      <div style={{ marginTop: 10 }}>
        {symbols.map(s => <Tag key={s} closable onClose={() => removeSymbol(s)}>{s}</Tag>)}
      </div>
    </div>
  );

  return (
    <div>
      {msgCtx}
      <Title level={4}>回测分析</Title>
      <Spin spinning={loading} tip="回测运行中...">
        <Card>
          <Tabs activeKey={mode} onChange={k => { setMode(k as Mode); setSymbols([]); setInstrumentInput(''); }} items={[
            {
              key: 'stock',
              label: '个股模式',
              children: poolSelector('输入股票代码、名称或拼音'),
            },
            {
              key: 'index',
              label: '指数模式',
              children: (
                <Space direction="vertical" style={{ width: '100%' }}>
                  <Select value={selectedIndex} onChange={setSelectedIndex} placeholder="选择指数" style={{ width: 360 }}
                    options={indices.map(i => ({ value: i.code, label: `${i.name} (${i.code})` }))} />
                  <Radio.Group value={indexMode} onChange={e => setIndexMode(e.target.value)}>
                    <Radio.Button value="constituents">成分股票池回测</Radio.Button>
                    <Radio.Button value="index">指数本身择时回测</Radio.Button>
                  </Radio.Group>
                </Space>
              ),
            },
            {
              key: 'future',
              label: '期货模式',
              children: (
                <Space direction="vertical" style={{ width: '100%' }}>
                  {poolSelector('输入本地期货标的，例如 IFM0')}
                  <Alert type="info" showIcon message="期货首版仅支持本地可识别并可解析的东方财富缓存文件；不可解析时会返回明确原因。" />
                </Space>
              ),
            },
          ]} />

          <div style={{ marginTop: 16 }}>
            <label>数据源：</label>
            <Select value={dataSource} onChange={setDataSource} style={{ width: '100%', marginTop: 4 }}
              options={[
                { value: 'auto', label: '东方财富本地优先（推荐）' },
                { value: 'local_dfcf', label: '仅东方财富本地数据' },
                { value: 'akshare', label: 'AKShare 网络数据' },
                { value: 'demo', label: '演示数据' },
              ]} />
          </div>

          <div style={{ marginTop: 16 }}>
            <label>选择已保存策略：</label>
            <Select value={selectedStrategy} onChange={setSelectedStrategy} allowClear placeholder="可选，留空使用上方因子权重" style={{ width: '100%', marginTop: 4 }}
              options={strategies.map(s => ({ value: s.strategy_id, label: `${s.name} (${s.strategy_id})` }))} />
          </div>

          {(factorWeights || logicTree || exitLogicTree) && (
            <div style={{ marginTop: 12 }}>
              {factorWeights && <Tag color="blue">来自构建器：{Object.keys(factorWeights).length} 个评分因子</Tag>}
              {logicTree && <Tag color="green">包含入选逻辑</Tag>}
              {exitLogicTree && <Tag color="orange">包含出场逻辑</Tag>}
            </div>
          )}

          <div style={{ marginTop: 16 }}>
            <label>日期范围：</label>
            <RangePicker style={{ width: '100%', marginTop: 4 }} onChange={v => setDateRange(v)} />
          </div>

          <Collapse style={{ marginTop: 16 }} items={[{
            key: 'advanced',
            label: '高级参数',
            children: (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(180px, 1fr))', gap: 12 }}>
                <div><label>初始资金：</label><InputNumber value={initialCash} onChange={v => setInitialCash(v || 1000000)} style={{ width: '100%' }} step={100000} /></div>
                <div><label>佣金率：</label><InputNumber value={commission} onChange={v => setCommission(v || 0.0003)} style={{ width: '100%' }} step={0.0001} /></div>
                <div><label>印花税：</label><InputNumber value={stampTax} onChange={v => setStampTax(v || 0.0005)} style={{ width: '100%' }} step={0.0001} /></div>
                <div><label>滑点：</label><InputNumber value={slippage} onChange={v => setSlippage(v || 0.0005)} style={{ width: '100%' }} step={0.0001} /></div>
                <div><label>调仓频率：</label>
                  <Select value={rebalance} onChange={setRebalance} style={{ width: '100%' }} options={[
                    { value: 'daily', label: '每日' }, { value: 'weekly', label: '每周' }, { value: 'monthly', label: '每月' },
                  ]} />
                </div>
                <div><label>持仓数量：</label><InputNumber min={1} max={200} value={topN} onChange={v => setTopN(v || 30)} style={{ width: '100%' }} /></div>
              </div>
            ),
          }]} />

          <div style={{ marginTop: 24, textAlign: 'center' }}>
            <Button type="primary" size="large" icon={<RocketOutlined />} onClick={handleRun} loading={loading}>
              开始回测
            </Button>
          </div>
        </Card>
      </Spin>
    </div>
  );
};

export default Backtest;
