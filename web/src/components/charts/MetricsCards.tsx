import React from 'react';
import { Row, Col, Card, Statistic } from 'antd';
import { ArrowUpOutlined, ArrowDownOutlined } from '@ant-design/icons';

interface Props {
  metrics: Record<string, number>;
}

const MetricsCards: React.FC<Props> = ({ metrics }) => {
  const fmt = (v: number, pct = true) => pct ? `${(v * 100).toFixed(2)}%` : v.toFixed(4);
  const items = [
    { title: '年化收益', value: metrics.annual_return ?? 0, pct: true },
    { title: '夏普比率', value: metrics.sharpe ?? 0, pct: false },
    { title: '最大回撤', value: metrics.max_drawdown ?? 0, pct: true, invert: true },
    { title: '平均换手率', value: metrics.avg_turnover ?? 0, pct: true },
    { title: 'Rank IC', value: metrics.rank_ic ?? 0, pct: false },
    { title: '发现分数', value: metrics.discovery_score ?? 0, pct: false },
  ];

  return (
    <Row gutter={[16, 16]}>
      {items.map(item => {
        const positive = item.invert ? item.value >= 0 : item.value > 0;
        return (
          <Col xs={12} sm={8} md={4} key={item.title}>
            <Card size="small" bordered>
              <Statistic
                title={item.title}
                value={item.pct ? Math.abs(item.value * 100) : Math.abs(item.value)}
                precision={item.pct ? 2 : 4}
                suffix={item.pct ? '%' : ''}
                valueStyle={{ color: positive ? '#28a745' : '#dc3545', fontSize: 20 }}
                prefix={item.value >= 0 ? (item.invert ? <ArrowUpOutlined /> : <ArrowUpOutlined />) : <ArrowDownOutlined />}
              />
            </Card>
          </Col>
        );
      })}
    </Row>
  );
};

export default MetricsCards;