import React, { useEffect, useMemo, useState } from 'react';
import {
  AutoComplete,
  Button,
  Card,
  Col,
  Empty,
  Row,
  Segmented,
  Space,
  Spin,
  Statistic,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from 'antd';
import { ApiOutlined, BarChartOutlined, DatabaseOutlined, ReloadOutlined, SearchOutlined } from '@ant-design/icons';
import ReactECharts from 'echarts-for-react';
import {
  fetchDataSourceStatus,
  fetchIndexPrices,
  fetchInstrumentStatus,
  fetchMarketOverview,
  fetchPrices,
  fetchStockQuote,
  searchStocks,
} from '../../api';

const { Title, Text } = Typography;

type AssetType = 'stock' | 'index';
type Period = 'intraday' | 'five_day' | 'day' | 'week' | 'month';
type Adjust = 'qfq' | 'none' | 'hfq';
type Tone = 'up' | 'down' | 'neutral';

type PriceRow = {
  date: string;
  symbol: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  amount?: number | null;
  market?: string;
};

type IndicatorRow = {
  date: string;
  [key: string]: number | string | null | undefined;
};

type QuoteMetric = {
  label: string;
  value: string;
  tone?: Tone;
  derived?: boolean;
};

type QuoteGroup = {
  group: string;
  items: QuoteMetric[];
};

type QuotePayload = {
  symbol: string;
  name?: string;
  market?: string;
  display_name?: string;
  price?: number | null;
  change?: number | null;
  pct_change?: number | null;
  latest_trade_date?: string | null;
  source?: string;
  data_source?: string;
  summary?: QuoteMetric[];
  detail?: QuoteMetric[];
  overview?: QuoteGroup[];
};

type SearchOption = {
  value: string;
  label: string;
  assetType: AssetType;
  name: string;
  market: string;
  pinyin?: string;
};

const INDEX_OPTIONS: SearchOption[] = [
  { value: '000300', label: '沪深300 000300 · 指数', assetType: 'index', name: '沪深300', market: 'INDEX' },
  { value: '000905', label: '中证500 000905 · 指数', assetType: 'index', name: '中证500', market: 'INDEX' },
  { value: '000852', label: '中证1000 000852 · 指数', assetType: 'index', name: '中证1000', market: 'INDEX' },
  { value: '000016', label: '上证50 000016 · 指数', assetType: 'index', name: '上证50', market: 'INDEX' },
  { value: '399006', label: '创业板指 399006 · 指数', assetType: 'index', name: '创业板指', market: 'INDEX' },
  { value: '000688', label: '科创50 000688 · 指数', assetType: 'index', name: '科创50', market: 'INDEX' },
  { value: '000001', label: '上证指数 000001 · 指数', assetType: 'index', name: '上证指数', market: 'INDEX' },
  { value: '399001', label: '深证成指 399001 · 指数', assetType: 'index', name: '深证成指', market: 'INDEX' },
];

const PERIOD_OPTIONS = [
  { label: '分时', value: 'intraday' },
  { label: '五日', value: 'five_day' },
  { label: '日K', value: 'day' },
  { label: '周K', value: 'week' },
  { label: '月K', value: 'month' },
];

const ADJUST_OPTIONS = [
  { label: '前复权', value: 'qfq' },
  { label: '不复权', value: 'none' },
  { label: '后复权', value: 'hfq' },
];

const toneColor = (tone?: string) => {
  if (tone === 'up') return '#d9363e';
  if (tone === 'down') return '#008f5d';
  return '#303744';
};

const numberTone = (value?: number | null): Tone => {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'neutral';
  if (value > 0) return 'up';
  if (value < 0) return 'down';
  return 'neutral';
};

const asNumber = (value: unknown): number | null => {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
};

const fmt = (value?: number | null, digits = 2) =>
  typeof value === 'number' && Number.isFinite(value) ? value.toFixed(digits) : '-';

const pct = (value?: number | null) => {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '-';
  const prefix = value > 0 ? '+' : '';
  return `${prefix}${(value * 100).toFixed(2)}%`;
};

const unsignedPct = (value?: number | null) => {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '-';
  return `${(value * 100).toFixed(2)}%`;
};

const compactVolume = (value?: number | null) => {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '-';
  const hands = value / 100;
  if (Math.abs(hands) >= 100000000) return `${(hands / 100000000).toFixed(2)}亿手`;
  if (Math.abs(hands) >= 10000) return `${(hands / 10000).toFixed(2)}万手`;
  return `${hands.toFixed(0)}手`;
};

const compactAmount = (value?: number | null) => {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '-';
  if (Math.abs(value) >= 100000000) return `${(value / 100000000).toFixed(2)}亿`;
  if (Math.abs(value) >= 10000) return `${(value / 10000).toFixed(2)}万`;
  return `${value.toFixed(2)}元`;
};

const sourceName = (source?: string) => {
  if (source === 'tencent') return '腾讯展示行情';
  if (source === 'local_dfcf') return '本地东方财富数据';
  if (source === 'akshare') return 'AKShare';
  if (source === 'demo') return '演示数据';
  if (source === 'auto') return '自动选择';
  return source || '自动选择';
};

const periodLabel = (value: Period) => PERIOD_OPTIONS.find(item => item.value === value)?.label || '日K';
const adjustLabel = (value: Adjust) => ADJUST_OPTIONS.find(item => item.value === value)?.label || '前复权';

const formatStockOption = (row: any): SearchOption => {
  const market = row.market || '';
  const pinyin = row.pinyin || '';
  const display = row.display_name || `${row.name || row.symbol} ${row.symbol}${market ? ` · ${market}` : ''}${pinyin ? ` · ${pinyin}` : ''}`;
  return {
    value: row.symbol,
    label: display,
    assetType: 'stock',
    name: row.name || row.symbol,
    market,
    pinyin,
  };
};

const matchIndexOptions = (query: string) => {
  const q = query.trim().toUpperCase();
  if (!q) return INDEX_OPTIONS;
  return INDEX_OPTIONS.filter(item => item.value.includes(q) || item.name.toUpperCase().includes(q));
};

const formatAxisLabel = (value: string, period: Period) => {
  if (period === 'intraday') return value.slice(11, 16);
  if (period === 'five_day') return `${value.slice(5, 10)} ${value.slice(11, 16)}`;
  return value.slice(0, 10);
};

const metricGrid = (items: QuoteMetric[]) => (
  <div className="metric-table">
    {items.map(item => (
      <div className="metric-row" key={`${item.label}-${item.value}`}>
        <span>{item.label}</span>
        <strong style={{ color: toneColor(item.tone) }}>
          {item.value}
          {item.derived ? <em>估</em> : null}
        </strong>
      </div>
    ))}
  </div>
);

const DataCenter: React.FC = () => {
  const [msg, msgCtx] = message.useMessage();
  const [status, setStatus] = useState<any>(null);
  const [overview, setOverview] = useState<any>(null);
  const [instrumentStatus, setInstrumentStatus] = useState<any>(null);
  const [quote, setQuote] = useState<QuotePayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [chartLoading, setChartLoading] = useState(false);
  const [query, setQuery] = useState('600000');
  const [selectedSymbol, setSelectedSymbol] = useState('600000');
  const [selectedAsset, setSelectedAsset] = useState<AssetType>('stock');
  const [selectedName, setSelectedName] = useState('浦发银行');
  const [selectedMarket, setSelectedMarket] = useState('SH');
  const [period, setPeriod] = useState<Period>('day');
  const [adjust, setAdjust] = useState<Adjust>('qfq');
  const [options, setOptions] = useState<SearchOption[]>([]);
  const [prices, setPrices] = useState<PriceRow[]>([]);
  const [indicators, setIndicators] = useState<IndicatorRow[]>([]);

  const loadMeta = async () => {
    setLoading(true);
    try {
      const [source, market, instruments] = await Promise.all([
        fetchDataSourceStatus(),
        fetchMarketOverview(),
        fetchInstrumentStatus(),
      ]);
      setStatus(source);
      setOverview(market);
      setInstrumentStatus(instruments);
    } catch (e: any) {
      msg.error(`读取数据源状态失败：${e.message || '未知错误'}`);
    } finally {
      setLoading(false);
    }
  };

  const loadStock = async (symbol = selectedSymbol, assetType = selectedAsset, nextPeriod = period, nextAdjust = adjust) => {
    const cleanSymbol = symbol.trim();
    if (!cleanSymbol) return;
    const withIndicators = assetType === 'stock' && ['day', 'week', 'month'].includes(nextPeriod);
    setChartLoading(true);
    try {
      if (assetType === 'index') {
        const indexMeta = INDEX_OPTIONS.find(item => item.value === cleanSymbol || item.name === cleanSymbol);
        const target = indexMeta?.value || cleanSymbol;
        const priceResult = await fetchIndexPrices(target, undefined, undefined, nextPeriod, 'index', 'tencent', nextAdjust);
        const rows = priceResult.prices || priceResult.data || [];
        setQuote(null);
        setSelectedSymbol(target);
        setSelectedAsset('index');
        setSelectedName(indexMeta?.name || target);
        setSelectedMarket('指数');
        setQuery(target);
        setPrices(rows);
        setIndicators([]);
        if (!rows.length) msg.warning('暂无指数行情数据');
        return;
      }

      const [quoteResult, priceResult] = await Promise.all([
        fetchStockQuote(cleanSymbol, undefined, undefined, 'auto'),
        fetchPrices(cleanSymbol, undefined, undefined, 'tencent', withIndicators, nextPeriod, nextAdjust),
      ]);
      const rows = priceResult.prices || priceResult.data || [];
      setQuote(quoteResult);
      setSelectedSymbol(quoteResult.symbol || cleanSymbol);
      setSelectedAsset('stock');
      setSelectedName(quoteResult.name || quoteResult.symbol || cleanSymbol);
      setSelectedMarket(quoteResult.market || '');
      setQuery(quoteResult.symbol || cleanSymbol);
      setPrices(rows);
      setIndicators(priceResult.indicators || []);
      if (!rows.length) msg.warning('暂无行情数据');
    } catch (e: any) {
      msg.error(`读取行情失败：${e.message || '未知错误'}`);
    } finally {
      setChartLoading(false);
    }
  };

  useEffect(() => {
    loadMeta();
    loadStock('600000', 'stock', 'day');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSearch = (value: string) => {
    setQuery(value);
    if (value.trim().length < 1) {
      setOptions([]);
      return;
    }
    const indexMatches = matchIndexOptions(value);
    searchStocks(value)
      .then((rows: any[]) => {
        const stockOptions = rows.map(formatStockOption);
        setOptions([...stockOptions, ...indexMatches].slice(0, 20));
      })
      .catch(() => setOptions(indexMatches.slice(0, 20)));
  };

  const handleSelect = (value: string, option: any) => {
    const assetType = (option.assetType || 'stock') as AssetType;
    setSelectedAsset(assetType);
    setSelectedName(option.name || value);
    setSelectedMarket(option.market || '');
    loadStock(value, assetType, period, adjust);
  };

  const handlePeriodChange = (value: string | number) => {
    const nextPeriod = value as Period;
    setPeriod(nextPeriod);
    loadStock(selectedSymbol, selectedAsset, nextPeriod, adjust);
  };

  const handleAdjustChange = (value: string | number) => {
    const nextAdjust = value as Adjust;
    setAdjust(nextAdjust);
    loadStock(selectedSymbol, selectedAsset, period, nextAdjust);
  };

  const handleManualLoad = () => {
    const cleanQuery = query.trim();
    const exactIndex = INDEX_OPTIONS.find(item => item.name === cleanQuery || (selectedAsset === 'index' && item.value === cleanQuery));
    loadStock(exactIndex?.value || cleanQuery, exactIndex ? 'index' : 'stock', period, adjust);
  };

  const latest = prices.length ? prices[prices.length - 1] : null;
  const previous = prices.length > 1 ? prices[prices.length - 2] : null;
  const latestIndicator = indicators.length ? indicators[indicators.length - 1] : null;
  const pctChange = quote?.pct_change ?? (latest && previous ? latest.close / previous.close - 1 : null);
  const change = quote?.change ?? (latest && previous ? latest.close - previous.close : null);
  const quoteTone = numberTone(change);
  const amplitude = latest && previous ? (latest.high - latest.low) / previous.close : null;
  const mainPrice = quote?.price ?? latest?.close ?? null;
  const amount = latest?.amount ?? (latest ? latest.close * latest.volume : null);
  const stockTitle = quote?.display_name || `${selectedName || selectedSymbol} ${selectedSymbol} · ${selectedMarket}`;
  const isMinutePeriod = period === 'intraday' || period === 'five_day';

  const summaryMetrics = useMemo(() => {
    if (quote?.summary?.length && selectedAsset === 'stock') return quote.summary;
    return [
      { label: '今开', value: fmt(latest?.open), tone: numberTone(latest && previous ? latest.open - previous.close : 0) },
      { label: '最高价', value: fmt(latest?.high), tone: numberTone(latest && previous ? latest.high - previous.close : 0) },
      { label: '最低价', value: fmt(latest?.low), tone: numberTone(latest && previous ? latest.low - previous.close : 0) },
      { label: '昨收', value: fmt(previous?.close), tone: 'neutral' },
      { label: '成交量', value: compactVolume(latest?.volume), tone: 'neutral' },
      { label: '成交额', value: compactAmount(amount), tone: 'neutral' },
      { label: '换手率', value: '-', tone: 'neutral' },
      { label: '总市值', value: '-', tone: 'neutral' },
      { label: '流通市值', value: '-', tone: 'neutral' },
    ] as QuoteMetric[];
  }, [quote, selectedAsset, latest, previous, amount]);

  const fallbackTradingMetrics: QuoteMetric[] = [
    { label: '最新', value: fmt(mainPrice), tone: quoteTone },
    { label: '涨跌', value: change != null ? `${change > 0 ? '+' : ''}${fmt(change)}` : '-', tone: quoteTone },
    { label: '涨幅', value: pct(pctChange), tone: quoteTone },
    { label: '振幅', value: unsignedPct(amplitude), tone: 'neutral' },
    { label: '成交量', value: compactVolume(latest?.volume), tone: 'neutral' },
    { label: '成交额', value: compactAmount(amount), tone: 'neutral' },
    { label: '周期', value: periodLabel(period), tone: 'neutral' },
    { label: '交易状态', value: isMinutePeriod ? '分钟行情' : 'K线数据', tone: 'neutral' },
  ];

  const overviewTabs = useMemo(() => {
    const groups = quote?.overview?.length && selectedAsset === 'stock'
      ? quote.overview
      : [
          { group: '交易概况', items: fallbackTradingMetrics },
          { group: '估值与市值', items: [
            { label: '市盈率(动)', value: '-' },
            { label: '市盈率(TTM)', value: '-' },
            { label: '市净率', value: '-' },
            { label: '股息率', value: '-' },
            { label: '总市值', value: '-' },
            { label: '流通市值', value: '-' },
            { label: '总股本', value: '-' },
            { label: '流通股本', value: '-' },
          ] },
          { group: '基础资料', items: [
            { label: '名称', value: selectedName },
            { label: '代码', value: selectedSymbol },
            { label: '市场', value: selectedMarket },
            { label: '数据来源', value: '腾讯展示行情' },
            { label: '最新交易日', value: latest?.date || '-' },
          ] },
        ];

    return groups.map(group => ({
      key: group.group,
      label: group.group,
      children: metricGrid(group.items),
    }));
  }, [quote, selectedAsset, fallbackTradingMetrics, selectedName, selectedSymbol, selectedMarket, latest]);

  const technicalTabs = useMemo(() => [
    {
      key: 'trend',
      label: '技术指标',
      children: isMinutePeriod ? (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="分时周期暂不计算日线技术指标" />
      ) : metricGrid([
        { label: 'MA5', value: fmt(asNumber(latestIndicator?.ma5), 2) },
        { label: 'MA10', value: fmt(asNumber(latestIndicator?.ma10), 2) },
        { label: 'MA20', value: fmt(asNumber(latestIndicator?.ma20), 2) },
        { label: 'MA60', value: fmt(asNumber(latestIndicator?.ma60), 2) },
        { label: 'BOLL上轨', value: fmt(asNumber(latestIndicator?.boll_upper), 2) },
        { label: 'BOLL中轨', value: fmt(asNumber(latestIndicator?.boll_mid), 2) },
        { label: 'BOLL下轨', value: fmt(asNumber(latestIndicator?.boll_lower), 2) },
        { label: 'DIF', value: fmt(asNumber(latestIndicator?.dif), 4) },
        { label: 'DEA', value: fmt(asNumber(latestIndicator?.dea), 4) },
        { label: 'MACD柱', value: fmt(asNumber(latestIndicator?.macd_hist), 4) },
        { label: 'RSI6', value: fmt(asNumber(latestIndicator?.rsi6), 2) },
        { label: 'RSI14', value: fmt(asNumber(latestIndicator?.rsi14), 2) },
        { label: 'KDJ K', value: fmt(asNumber(latestIndicator?.kdj_k), 2) },
        { label: 'KDJ D', value: fmt(asNumber(latestIndicator?.kdj_d), 2) },
        { label: 'KDJ J', value: fmt(asNumber(latestIndicator?.kdj_j), 2) },
      ]),
    },
  ], [isMinutePeriod, latestIndicator]);

  const chartOption = useMemo(() => {
    const labels = prices.map(row => formatAxisLabel(row.date, period));
    const rawDates = prices.map(row => row.date);

    if (isMinutePeriod) {
      return {
        animation: false,
        tooltip: {
          trigger: 'axis',
          axisPointer: { type: 'cross' },
          borderWidth: 1,
          formatter: (params: any[]) => {
            const pricePoint = params.find(item => item.seriesName === '价格');
            const volumePoint = params.find(item => item.seriesName === '成交量');
            const index = pricePoint?.dataIndex ?? volumePoint?.dataIndex ?? 0;
            const row = prices[index];
            if (!row) return '';
            return [
              `时间：${row.date}`,
              `价格：${fmt(row.close)}`,
              `成交量：${compactVolume(row.volume)}`,
              `成交额：${compactAmount(row.amount ?? row.close * row.volume)}`,
            ].join('<br/>');
          },
        },
        legend: { data: ['价格', '成交量'], top: 2, textStyle: { fontSize: 12 } },
        grid: [
          { left: 58, right: 26, top: 48, height: 372 },
          { left: 58, right: 26, top: 452, height: 122 },
        ],
        xAxis: [
          { type: 'category', data: labels, boundaryGap: false, axisLabel: { fontSize: 11 } },
          { type: 'category', data: labels, gridIndex: 1, boundaryGap: false, axisLabel: { show: false } },
        ],
        yAxis: [
          { scale: true, axisLabel: { fontSize: 11 } },
          { gridIndex: 1, axisLabel: { fontSize: 11, formatter: (value: number) => compactVolume(value) } },
        ],
        dataZoom: [
          { type: 'inside', xAxisIndex: [0, 1], start: period === 'intraday' ? 0 : 60, end: 100 },
          { type: 'slider', xAxisIndex: [0, 1], bottom: 18, start: period === 'intraday' ? 0 : 60, end: 100, height: 28 },
        ],
        series: [
          {
            name: '价格',
            type: 'line',
            data: prices.map(row => row.close),
            showSymbol: false,
            smooth: true,
            lineStyle: { width: 1.8, color: '#d9363e' },
            areaStyle: { color: 'rgba(217,54,62,0.08)' },
          },
          {
            name: '成交量',
            type: 'bar',
            xAxisIndex: 1,
            yAxisIndex: 1,
            data: prices.map(row => row.volume),
            itemStyle: { color: '#7d8a9f' },
          },
        ],
      };
    }

    const indicatorByDate = new Map(indicators.map(row => [String(row.date).slice(0, 10), row]));
    const seriesFor = (key: string) => rawDates.map(date => {
      const value = indicatorByDate.get(String(date).slice(0, 10))?.[key];
      const number = asNumber(value);
      return number != null ? Number(number.toFixed(4)) : null;
    });

    return {
      animation: false,
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'cross' },
        borderWidth: 1,
        formatter: (params: any[]) => {
          const candle = params.find(item => item.seriesName === 'K线');
          const volume = params.find(item => item.seriesName === '成交量');
          const index = candle?.dataIndex ?? volume?.dataIndex ?? 0;
          const row = prices[index];
          if (!row) return '';
          const rows = [
            `日期：${row.date.slice(0, 10)}`,
            `开盘价：${fmt(row.open)}`,
            `收盘价：${fmt(row.close)}`,
            `最高价：${fmt(row.high)}`,
            `最低价：${fmt(row.low)}`,
            `成交量：${compactVolume(row.volume)}`,
            `成交额：${compactAmount(row.amount ?? row.close * row.volume)}`,
          ];
          params
            .filter(item => item.seriesType === 'line' && item.data != null)
            .slice(0, 8)
            .forEach(item => rows.push(`${item.seriesName}：${fmt(Number(item.data), 3)}`));
          return rows.join('<br/>');
        },
      },
      legend: {
        data: ['K线', '均线 MA5', '均线 MA10', '均线 MA20', '均线 MA60', 'BOLL上轨', 'BOLL中轨', 'BOLL下轨', '成交量', 'VOL_MA5', 'VOL_MA10'],
        top: 2,
        type: 'scroll',
        textStyle: { fontSize: 12 },
      },
      grid: [
        { left: 58, right: 26, top: 50, height: 360 },
        { left: 58, right: 26, top: 442, height: 132 },
      ],
      xAxis: [
        { type: 'category', data: labels, boundaryGap: true, axisLabel: { fontSize: 11 } },
        { type: 'category', data: labels, gridIndex: 1, boundaryGap: true, axisLabel: { show: false } },
      ],
      yAxis: [
        { scale: true, axisLabel: { fontSize: 11 } },
        { gridIndex: 1, axisLabel: { fontSize: 11, formatter: (value: number) => compactVolume(value) } },
      ],
      dataZoom: [
        { type: 'inside', xAxisIndex: [0, 1], start: 55, end: 100 },
        { type: 'slider', xAxisIndex: [0, 1], bottom: 18, start: 55, end: 100, height: 28 },
      ],
      series: [
        {
          name: 'K线',
          type: 'candlestick',
          data: prices.map(row => [row.open, row.close, row.low, row.high]),
          itemStyle: { color: '#d9363e', color0: '#008f5d', borderColor: '#d9363e', borderColor0: '#008f5d' },
        },
        ...[
          ['均线 MA5', 'ma5', '#d48b11'],
          ['均线 MA10', 'ma10', '#1677ff'],
          ['均线 MA20', 'ma20', '#8b5cf6'],
          ['均线 MA60', 'ma60', '#5d6b73'],
          ['BOLL上轨', 'boll_upper', '#c25d5d'],
          ['BOLL中轨', 'boll_mid', '#7c8c99'],
          ['BOLL下轨', 'boll_lower', '#1f9d75'],
        ].map(([name, key, color]) => ({
          name,
          type: 'line',
          data: seriesFor(key),
          showSymbol: false,
          smooth: true,
          lineStyle: { width: String(name).startsWith('BOLL') ? 1 : 1.5, color },
        })),
        {
          name: '成交量',
          type: 'bar',
          xAxisIndex: 1,
          yAxisIndex: 1,
          data: prices.map(row => row.volume),
          itemStyle: { color: '#6f7f95' },
        },
        ...[
          ['VOL_MA5', 'vol_ma5', '#d48b11'],
          ['VOL_MA10', 'vol_ma10', '#1677ff'],
        ].map(([name, key, color]) => ({
          name,
          type: 'line',
          xAxisIndex: 1,
          yAxisIndex: 1,
          data: seriesFor(key),
          showSymbol: false,
          lineStyle: { width: 1.2, color },
        })),
      ],
    };
  }, [prices, indicators, period, isMinutePeriod]);

  const fileColumns = [
    { title: '市场', dataIndex: 'market', width: 80 },
    { title: '代码数', dataIndex: 'code_count', width: 90 },
    { title: '日期偏移', dataIndex: 'date_shift', width: 90 },
    { title: '文件大小', dataIndex: 'file_size', width: 110, render: (value: number) => `${(value / 1024 / 1024).toFixed(1)} MB` },
    { title: '路径', dataIndex: 'path', ellipsis: true },
  ];

  const referenceColumns = [
    { title: '文件', dataIndex: 'name', width: 190 },
    { title: '状态', dataIndex: 'exists', width: 70, render: (value: boolean) => value ? <Tag color="green">存在</Tag> : <Tag>缺失</Tag> },
    { title: '用途', dataIndex: 'description', ellipsis: true },
    { title: '搜索', dataIndex: 'used_for_search', width: 70, render: (value: boolean) => value ? '参与' : '-' },
  ];

  return (
    <div className="data-center-terminal">
      {msgCtx}
      <style>{`
        .data-center-terminal { color: #202631; }
        .terminal-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 14px; }
        .terminal-shell { border: 1px solid #dfe5ef; border-radius: 6px; overflow: hidden; background: #fff; }
        .stock-header { display: grid; grid-template-columns: minmax(260px, 1fr) auto; gap: 16px; padding: 12px 14px; border-bottom: 1px solid #e8edf5; background: #f8fafc; }
        .stock-name-row { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; }
        .stock-price-row { display: flex; gap: 18px; align-items: baseline; justify-content: flex-end; flex-wrap: wrap; }
        .stock-price { font-size: 34px; line-height: 1; font-weight: 700; }
        .summary-strip { display: grid; grid-template-columns: repeat(9, minmax(86px, 1fr)); border-bottom: 1px solid #e8edf5; background: #fff; }
        .metric-box { min-height: 58px; padding: 8px 10px; border-right: 1px solid #edf1f6; }
        .metric-box span { display: block; color: #697386; font-size: 12px; }
        .metric-box strong { display: block; margin-top: 4px; font-size: 15px; font-weight: 650; }
        .chart-bar { display: flex; justify-content: space-between; gap: 12px; align-items: center; padding: 10px 12px; border-bottom: 1px solid #e8edf5; }
        .chart-area { padding: 10px 10px 14px; min-height: 650px; }
        .metric-table { display: grid; grid-template-columns: repeat(4, minmax(150px, 1fr)); border: 1px solid #edf1f6; border-bottom: 0; border-right: 0; }
        .metric-row { display: grid; grid-template-columns: minmax(76px, 0.9fr) minmax(78px, 1.1fr); align-items: center; min-height: 38px; padding: 7px 10px; border-right: 1px solid #edf1f6; border-bottom: 1px solid #edf1f6; }
        .metric-row span { color: #697386; font-size: 12px; }
        .metric-row strong { font-size: 14px; font-weight: 650; overflow-wrap: anywhere; }
        .metric-row em { margin-left: 4px; color: #8c8c8c; font-size: 11px; font-style: normal; font-weight: 400; }
        .research-note { margin-top: 12px; color: #7a8494; font-size: 12px; }
        @media (max-width: 1200px) {
          .summary-strip { grid-template-columns: repeat(3, minmax(110px, 1fr)); }
          .metric-table { grid-template-columns: repeat(2, minmax(150px, 1fr)); }
        }
        @media (max-width: 768px) {
          .terminal-toolbar, .chart-bar { align-items: stretch; flex-direction: column; }
          .stock-header { grid-template-columns: 1fr; }
          .stock-price-row { justify-content: flex-start; }
          .summary-strip { grid-template-columns: repeat(2, minmax(120px, 1fr)); }
          .metric-table { grid-template-columns: 1fr; }
        }
      `}</style>

      <div className="terminal-toolbar">
        <div>
          <Title level={4} style={{ margin: 0 }}>数据中心</Title>
          <Text type="secondary">本地主数据用于搜索与回测，右侧行情图使用腾讯展示行情，默认展示全部可用数据。</Text>
        </div>
        <Button icon={<ReloadOutlined />} onClick={loadMeta} loading={loading}>刷新状态</Button>
      </div>

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={7}>
          <Spin spinning={loading}>
            <Card size="small" title="数据源状态">
              <Row gutter={[12, 12]}>
                <Col span={12}>
                  <Statistic
                    title="本地数据源"
                    value={status?.available ? '可用' : '不可用'}
                    prefix={<DatabaseOutlined />}
                    valueStyle={{ color: status?.available ? '#008f5d' : '#d9363e', fontSize: 20 }}
                  />
                </Col>
                <Col span={12}>
                  <Statistic title="市场文件" value={overview?.market_count || status?.markets?.length || 0} suffix="个" prefix={<ApiOutlined />} />
                </Col>
                <Col span={12}>
                  <Statistic title="沪深代码数" value={overview?.code_count || 0} />
                </Col>
                <Col span={12}>
                  <Statistic title="样本交易日" value={overview?.latest_trade_date || '-'} />
                </Col>
              </Row>
              <Text type="secondary" style={{ display: 'block', marginTop: 10, fontSize: 12 }}>{status?.root || 'H:\\dfcf\\data'}</Text>
            </Card>

            <Card size="small" title="标的覆盖" style={{ marginTop: 12 }}>
              <Row gutter={[12, 12]}>
                <Col span={8}><Statistic title="股票" value={instrumentStatus?.stock?.count || 0} /></Col>
                <Col span={8}><Statistic title="指数" value={instrumentStatus?.index?.count || 0} /></Col>
                <Col span={8}><Statistic title="期货" value="暂不开发" valueStyle={{ fontSize: 16 }} /></Col>
              </Row>
            </Card>

            <Card size="small" title="本地 DayData 文件" style={{ marginTop: 12 }}>
              <Table columns={fileColumns} dataSource={status?.markets || []} rowKey="path" size="small" pagination={false} />
            </Card>

            <Card size="small" title="资料文件兼容" style={{ marginTop: 12 }}>
              <Table columns={referenceColumns} dataSource={status?.reference_files || []} rowKey="path" size="small" pagination={false} />
            </Card>
          </Spin>

          <Card size="small" title="股票 / 指数搜索" style={{ marginTop: 12 }}>
            <Space.Compact style={{ width: '100%' }}>
              <AutoComplete
                options={options}
                value={query}
                onSearch={handleSearch}
                onSelect={handleSelect}
                onChange={setQuery}
                placeholder="输入代码、名称或拼音，例如：中国平安 / ZGPA"
                style={{ width: '100%' }}
              />
              <Button type="primary" icon={<SearchOutlined />} onClick={handleManualLoad} loading={chartLoading} />
            </Space.Compact>
          </Card>
        </Col>

        <Col xs={24} xl={17}>
          <Spin spinning={chartLoading}>
            {prices.length ? (
              <div className="terminal-shell">
                <div className="stock-header">
                  <div>
                    <div className="stock-name-row">
                      <Title level={4} style={{ margin: 0 }}>{stockTitle}</Title>
                      <Tag color={selectedAsset === 'index' ? 'purple' : 'blue'}>{selectedAsset === 'index' ? '指数' : '股票'}</Tag>
                      <Tag color="default">{sourceName(quote?.source || quote?.data_source || 'tencent')}</Tag>
                      <Text type="secondary">最新交易时间：{quote?.latest_trade_date || latest?.date || '-'}</Text>
                    </div>
                    <Text type="secondary">展示行情与本地回测数据分开使用，数据仅用于研究和模拟分析。</Text>
                  </div>
                  <div className="stock-price-row">
                    <span className="stock-price" style={{ color: toneColor(quoteTone) }}>{fmt(mainPrice)}</span>
                    <Text strong style={{ color: toneColor(quoteTone), fontSize: 18 }}>{change != null && change > 0 ? '+' : ''}{fmt(change)}</Text>
                    <Text strong style={{ color: toneColor(quoteTone), fontSize: 18 }}>{pct(pctChange)}</Text>
                  </div>
                </div>

                <div className="summary-strip">
                  {summaryMetrics.map(item => (
                    <div className="metric-box" key={item.label}>
                      <span>{item.label}</span>
                      <strong style={{ color: toneColor(item.tone) }}>{item.value}</strong>
                    </div>
                  ))}
                </div>

                <div className="chart-bar">
                  <Space size={6} wrap>
                    <Segmented size="small" value={period} options={PERIOD_OPTIONS} onChange={handlePeriodChange} />
                    <Tag color="default">当前：{periodLabel(period)}</Tag>
                    {!isMinutePeriod ? (
                      <>
                        <Segmented size="small" value={adjust} options={ADJUST_OPTIONS} onChange={handleAdjustChange} />
                        <Tag color="default">复权：{adjustLabel(adjust)}</Tag>
                        <Tag color="default">K线收盘 {fmt(latest?.close)}</Tag>
                      </>
                    ) : (
                      <Tag color="default">分时不适用复权</Tag>
                    )}
                    {!isMinutePeriod && selectedAsset === 'stock' ? (
                      <>
                        <Tag color="default">均线 MA5 {fmt(asNumber(latestIndicator?.ma5), 2)}</Tag>
                        <Tag color="default">MA10 {fmt(asNumber(latestIndicator?.ma10), 2)}</Tag>
                        <Tag color="default">MA20 {fmt(asNumber(latestIndicator?.ma20), 2)}</Tag>
                      </>
                    ) : null}
                  </Space>
                  <Space size={12} wrap>
                    <Text type="secondary">成交量 {compactVolume(latest?.volume)}</Text>
                    <Text type="secondary">成交额 {compactAmount(amount)}</Text>
                    <Text type="secondary">振幅 {unsignedPct(amplitude)}</Text>
                  </Space>
                </div>

                <div className="chart-area">
                  <ReactECharts option={chartOption} style={{ height: 640 }} />
                </div>
              </div>
            ) : (
              <Card>
                <Empty description="暂无行情数据" />
              </Card>
            )}
          </Spin>

          <Card size="small" title={<Space><BarChartOutlined />最新指标</Space>} style={{ marginTop: 16 }}>
            <Tabs size="small" items={[...overviewTabs, ...technicalTabs]} />
          </Card>

          <div className="research-note">数据仅用于研究和模拟分析，不构成投资建议，不生成真实交易指令。</div>
        </Col>
      </Row>
    </div>
  );
};

export default DataCenter;
