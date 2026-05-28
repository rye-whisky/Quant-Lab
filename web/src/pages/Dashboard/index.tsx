import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Card, Table, Button, Row, Col, Statistic, Tag, Typography } from 'antd';
import { ArrowUpOutlined, RocketOutlined, ExperimentOutlined } from '@ant-design/icons';
import { fetchResults } from '../../api';

const { Title } = Typography;

const Dashboard: React.FC = () => {
  const navigate = useNavigate();
  const [results, setResults] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    fetchResults().then(data => { setResults(data); setLoading(false); }).catch(() => setLoading(false));
  }, []);

  const best = results.length > 0 ? results[0] : null;
  const columns = [
    { title: '策略ID', dataIndex: 'strategy_id', key: 'id', ellipsis: true, width: 140 },
    { title: '策略名称', dataIndex: 'strategy_name', key: 'name', ellipsis: true },
    { title: '模式', dataIndex: 'mode', key: 'mode', width: 80, render: (v: string) => <Tag>{v === 'index' ? '指数' : '个股'}</Tag> },
    { title: '年化收益', dataIndex: 'annual_return', key: 'ar', width: 110, render: (v: number) => <span style={{ color: v > 0 ? '#28a745' : '#dc3545' }}>{(v * 100).toFixed(2)}%</span> },
    { title: '夏普比率', dataIndex: 'sharpe', key: 'sharpe', width: 100, render: (v: number) => v.toFixed(4) },
    { title: '最大回撤', dataIndex: 'max_drawdown', key: 'md', width: 110, render: (v: number) => <span style={{ color: '#dc3545' }}>{(v * 100).toFixed(2)}%</span> },
    { title: '发现分数', dataIndex: 'discovery_score', key: 'ds', width: 100, render: (v: number) => v.toFixed(4), sorter: (a: any, b: any) => a.discovery_score - b.discovery_score },
    { title: '运行时间', dataIndex: 'run_date', key: 'rd', width: 160, ellipsis: true },
    { title: '操作', key: 'action', width: 90, render: (_: any, row: any) => <Button size="small" onClick={() => navigate(`/report/${row.run_id}`)}>查看</Button> },
  ];

  return (
    <div>
      <Title level={4}>策略排行榜</Title>

      {best && (
        <Row gutter={16} style={{ marginBottom: 24 }}>
          <Col span={6}><Card><Statistic title="最佳策略年化收益" value={best.annual_return * 100} precision={2} suffix="%" valueStyle={{ color: '#28a745' }} prefix={<ArrowUpOutlined />} /></Card></Col>
          <Col span={6}><Card><Statistic title="最佳策略夏普比率" value={best.sharpe} precision={4} /></Card></Col>
          <Col span={6}><Card><Statistic title="最佳策略最大回撤" value={best.max_drawdown * 100} precision={2} suffix="%" valueStyle={{ color: '#dc3545' }} /></Card></Col>
          <Col span={6}><Card><Statistic title="回测总数" value={results.length} /></Card></Col>
        </Row>
      )}

      <div style={{ marginBottom: 16 }}>
        <Button type="primary" icon={<ExperimentOutlined />} onClick={() => navigate('/strategy-builder')} style={{ marginRight: 12 }}>构建策略</Button>
        <Button icon={<RocketOutlined />} onClick={() => navigate('/backtest')}>开始回测</Button>
      </div>

      <Table
        columns={columns}
        dataSource={results}
        rowKey="strategy_id"
        loading={loading}
        pagination={{ pageSize: 15 }}
        size="small"
      />
    </div>
  );
};

export default Dashboard;
