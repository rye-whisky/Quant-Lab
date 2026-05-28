import React, { useEffect, useState, useMemo } from 'react';
import { Input, Tree, Card, Row, Col, Tag, Descriptions, Typography, Empty, Spin } from 'antd';
import { SearchOutlined } from '@ant-design/icons';
import { fetchFactors, fetchFactorCategories } from '../../api';

const { Title, Text } = Typography;

interface FactorInfo {
  factor_id: string; name: string; category: string; description: string;
  formula: string; inputs: string[]; window: number | null; direction: string; risk_notes: string;
}

const FactorLibrary: React.FC = () => {
  const [factors, setFactors] = useState<FactorInfo[]>([]);
  const [categories, setCategories] = useState<any[]>([]);
  const [selected, setSelected] = useState<FactorInfo | null>(null);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([fetchFactors(), fetchFactorCategories()]).then(([f, c]) => {
      setFactors(f);
      setCategories(c);
      setLoading(false);
    });
  }, []);

  const filtered = useMemo(() => {
    if (!search) return factors;
    const q = search.toLowerCase();
    return factors.filter(f => f.factor_id.toLowerCase().includes(q) || f.name.includes(q) || f.description.includes(q));
  }, [factors, search]);

  const treeData = useMemo(() => {
    const grouped: Record<string, FactorInfo[]> = {};
    filtered.forEach(f => {
      if (!grouped[f.category]) grouped[f.category] = [];
      grouped[f.category].push(f);
    });
    return Object.entries(grouped).map(([cat, items]) => ({
      title: `${cat} (${items.length})`,
      key: cat,
      children: items.map(item => ({ title: `${item.name} (${item.factor_id})`, key: item.factor_id, isLeaf: true })),
    }));
  }, [filtered]);

  const categoryMap = useMemo(() => {
    const m: Record<string, string> = {};
    categories.forEach(c => { m[c.key] = c.label; });
    return m;
  }, [categories]);

  const onSelect = (keys: React.Key[]) => {
    if (keys.length > 0) {
      const f = factors.find(f => f.factor_id === keys[0]);
      setSelected(f || null);
    }
  };

  if (loading) return <Spin size="large" style={{ display: 'block', margin: '80px auto' }} />;

  return (
    <div>
      <Title level={4}>因子库</Title>
      <Input placeholder="搜索因子..." prefix={<SearchOutlined />} value={search} onChange={e => setSearch(e.target.value)} style={{ marginBottom: 16 }} allowClear />
      <Row gutter={16}>
        <Col span={8}>
          <Card size="small" style={{ maxHeight: 600, overflow: 'auto' }}>
            <Tree treeData={treeData} defaultExpandAll showLine onSelect={onSelect} />
          </Card>
        </Col>
        <Col span={16}>
          {selected ? (
            <Card title={selected.name} extra={<Tag color="blue">{categoryMap[selected.category] || selected.category}</Tag>}>
              <Descriptions column={1} size="small" bordered>
                <Descriptions.Item label="因子ID">{selected.factor_id}</Descriptions.Item>
                <Descriptions.Item label="公式"><Text code>{selected.formula}</Text></Descriptions.Item>
                <Descriptions.Item label="描述">{selected.description}</Descriptions.Item>
                <Descriptions.Item label="输入字段">{selected.inputs.join(', ')}</Descriptions.Item>
                <Descriptions.Item label="窗口期">{selected.window ?? 'N/A'}</Descriptions.Item>
                <Descriptions.Item label="方向"><Tag color={selected.direction === 'higher' ? 'green' : 'red'}>{selected.direction === 'higher' ? '越高越好' : '越低越好'}</Tag></Descriptions.Item>
                {selected.risk_notes && <Descriptions.Item label="风险提示"><Text type="warning">{selected.risk_notes}</Text></Descriptions.Item>}
              </Descriptions>
            </Card>
          ) : (
            <Empty description="从左侧选择一个因子查看详情" />
          )}
        </Col>
      </Row>
      <div style={{ marginTop: 16, color: '#999', fontSize: 12 }}>共 {factors.length} 个因子</div>
    </div>
  );
};

export default FactorLibrary;