import axios from 'axios';

const api = axios.create({ baseURL: '/api/v1' });

// Factors
export const fetchFactors = () => api.get('/factors').then(r => r.data);
export const fetchFactorCategories = () => api.get('/factors/categories').then(r => r.data);
export const fetchFactor = (id: string) => api.get(`/factors/${id}`).then(r => r.data);
export const runFactorAnalysis = (data: Record<string, unknown>) =>
  api.post('/factors/analysis', data).then(r => r.data);
export const runFactorQuantileTest = (data: Record<string, unknown>) =>
  api.post('/factors/quantile-test', data).then(r => r.data);

// Strategies
export const fetchTemplates = () => api.get('/strategies/templates').then(r => r.data);
export const fetchTemplate = (id: string) => api.get(`/strategies/templates/${id}`).then(r => r.data);
export const composeStrategy = (data: {
  name: string;
  factor_weights: Record<string, number>;
  logic_tree?: unknown;
  exit_logic_tree?: unknown;
  family?: string;
  top_n?: number;
  rebalance?: string;
}) =>
  api.post('/strategies/compose', data).then(r => r.data);
export const fetchSavedStrategies = () => api.get('/strategies/saved').then(r => r.data);
export const fetchSavedStrategy = (id: string) => api.get(`/strategies/saved/${id}`).then(r => r.data);

// Backtest
export const runBacktest = (data: Record<string, unknown>) => api.post('/backtest/run', data).then(r => r.data);
export const fetchResults = () => api.get('/backtest/results').then(r => r.data);
export const fetchResult = (id: string) => api.get(`/backtest/results/${id}`).then(r => r.data);
export const compareStrategies = (data: Record<string, unknown>) => api.post('/backtest/compare', data).then(r => r.data);
export const runWalkforwardTest = (data: Record<string, unknown>) => api.post('/backtest/walkforward', data).then(r => r.data);

// Reports
export const generateReport = (data: Record<string, unknown>) => api.post('/reports/generate', data).then(r => r.data);
export const downloadReport = (id: string, format = 'html') => `/api/v1/reports/${id}/download?format=${format}`;
export const viewReport = (id: string) => `/api/v1/reports/${id}/view`;

// Data
export const fetchIndices = () => api.get('/data/indices').then(r => r.data);
export const fetchDataSourceStatus = () => api.get('/data/source/status').then(r => r.data);
export const fetchMarketOverview = () => api.get('/data/market/overview').then(r => r.data);
export const fetchInstrumentStatus = () => api.get('/data/instruments/status').then(r => r.data);
export const searchInstruments = (q: string, asset_type = 'all') => api.get('/data/instruments/search', { params: { q, asset_type } }).then(r => r.data);
export const searchStocks = (q: string) => api.get('/data/stocks/search', { params: { q } }).then(r => r.data);
export const searchFutures = (q = '') => api.get('/data/futures/search', { params: { q } }).then(r => r.data);
export const fetchStockProfile = (symbol: string, start?: string, end?: string, data_source = 'auto') =>
  api.get(`/data/stocks/${symbol}/profile`, { params: { start, end, data_source } }).then(r => r.data);
export const fetchStockQuote = (symbol: string, start?: string, end?: string, data_source = 'auto') =>
  api.get(`/data/stocks/${symbol}/quote`, { params: { start, end, data_source } }).then(r => r.data);
export const fetchPrices = (symbols: string, start?: string, end?: string, data_source = 'auto', include_indicators = false, period = 'day', adjust = 'qfq') =>
  api.get('/data/prices', { params: { symbols, start, end, data_source, include_indicators, period, adjust } }).then(r => r.data);
export const fetchIndexConstituents = (code: string) => api.get(`/data/index/${code}/constituents`).then(r => r.data);
export const fetchIndexPrices = (code: string, start?: string, end?: string, period = 'day', mode = 'index', data_source = 'auto', adjust = 'qfq') =>
  api.get(`/data/index/${code}/prices`, { params: { start, end, period, mode, data_source, adjust } }).then(r => r.data);
