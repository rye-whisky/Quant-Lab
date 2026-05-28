import React from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { Layout, Menu } from 'antd';
import {
  DashboardOutlined,
  ExperimentOutlined,
  BuildOutlined,
  LineChartOutlined,
  SwapOutlined,
  BarChartOutlined,
  DatabaseOutlined,
} from '@ant-design/icons';
import Dashboard from './pages/Dashboard';
import DataCenter from './pages/DataCenter';
import FactorLibrary from './pages/FactorLibrary';
import StrategyBuilder from './pages/StrategyBuilder';
import Backtest from './pages/Backtest';
import BacktestReport from './pages/BacktestReport';
import FactorAnalysis from './pages/FactorAnalysis';
import StrategyComparison from './pages/StrategyComparison';

const { Header, Content, Sider } = Layout;

const menuItems = [
  { key: '/', icon: <DashboardOutlined />, label: <Link to="/">首页</Link> },
  { key: '/data', icon: <DatabaseOutlined />, label: <Link to="/data">数据中心</Link> },
  { key: '/factors', icon: <ExperimentOutlined />, label: <Link to="/factors">因子库</Link> },
  { key: '/factor-analysis', icon: <BarChartOutlined />, label: <Link to="/factor-analysis">因子研究</Link> },
  { key: '/strategy-builder', icon: <BuildOutlined />, label: <Link to="/strategy-builder">构建策略</Link> },
  { key: '/backtest', icon: <LineChartOutlined />, label: <Link to="/backtest">回测分析</Link> },
  { key: '/strategy-compare', icon: <SwapOutlined />, label: <Link to="/strategy-compare">策略对比</Link> },
];

const App: React.FC = () => {
  const location = useLocation();

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider breakpoint="lg" collapsedWidth={80} theme="dark" style={{ background: '#1a1a2e' }}>
        <div style={{ height: 48, margin: 12, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <span style={{ color: '#fff', fontWeight: 700, fontSize: 16 }}>Quant Lab</span>
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[location.pathname]}
          items={menuItems}
          style={{ background: '#1a1a2e', borderRight: 0 }}
        />
      </Sider>
      <Layout>
        <Header style={{ background: '#fff', padding: '0 24px', borderBottom: '1px solid #f0f0f0', display: 'flex', alignItems: 'center' }}>
          <h2 style={{ margin: 0, color: '#1a1a2e' }}>AH Quant Lab · A股多因子量化研究平台</h2>
        </Header>
        <Content style={{ margin: 24, padding: 24, background: '#fff', borderRadius: 8, minHeight: 360 }}>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/data" element={<DataCenter />} />
            <Route path="/factors" element={<FactorLibrary />} />
            <Route path="/factor-analysis" element={<FactorAnalysis />} />
            <Route path="/strategy-builder" element={<StrategyBuilder />} />
            <Route path="/backtest" element={<Backtest />} />
            <Route path="/report/:id" element={<BacktestReport />} />
            <Route path="/strategy-compare" element={<StrategyComparison />} />
          </Routes>
        </Content>
      </Layout>
    </Layout>
  );
};

export default App;
