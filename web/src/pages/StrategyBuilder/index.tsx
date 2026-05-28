import React, { useEffect, useMemo, useState } from 'react';
import {
  Button,
  Card,
  Col,
  Divider,
  Empty,
  Input,
  InputNumber,
  Row,
  Segmented,
  Select,
  Slider,
  Space,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd';
import { useNavigate } from 'react-router-dom';
import { BranchesOutlined, DeleteOutlined, FilterOutlined, PlusOutlined, RocketOutlined, SaveOutlined } from '@ant-design/icons';
import { composeStrategy, fetchFactors } from '../../api';

const { Text, Title } = Typography;

interface FactorItem {
  factor_id: string;
  name: string;
  category: string;
  description: string;
}

type LogicOperator = 'and' | 'or' | 'not';
type ConditionOperator =
  | 'gt'
  | 'gte'
  | 'lt'
  | 'lte'
  | 'eq'
  | 'between'
  | 'not_between'
  | 'top_pct'
  | 'bottom_pct'
  | 'rank_top_n'
  | 'rank_bottom_n'
  | 'factor_gt'
  | 'factor_gte'
  | 'factor_lt'
  | 'factor_lte'
  | 'cross_above'
  | 'cross_below'
  | 'is_finite';

interface ConditionNode {
  type: 'condition';
  factor: string;
  operator: ConditionOperator;
  value?: number;
  value2?: number;
  other_factor?: string;
}

interface GroupNode {
  type: 'group';
  operator: LogicOperator;
  children: LogicNode[];
}

type LogicNode = ConditionNode | GroupNode;

const operatorLabels: Record<ConditionOperator, string> = {
  gt: '>',
  gte: '>=',
  lt: '<',
  lte: '<=',
  eq: '=',
  between: '区间',
  not_between: '排除区间',
  top_pct: '前百分比',
  bottom_pct: '后百分比',
  rank_top_n: '排名前N',
  rank_bottom_n: '排名后N',
  factor_gt: '大于因子',
  factor_gte: '大于等于因子',
  factor_lt: '小于因子',
  factor_lte: '小于等于因子',
  cross_above: '上穿',
  cross_below: '下穿',
  is_finite: '有效值',
};

const factorCompareOps = new Set<ConditionOperator>(['factor_gt', 'factor_gte', 'factor_lt', 'factor_lte', 'cross_above', 'cross_below']);
const rangeOps = new Set<ConditionOperator>(['between', 'not_between']);
const noValueOps = new Set<ConditionOperator>(['is_finite']);

const emptyLogicTree = (): GroupNode => ({ type: 'group', operator: 'and', children: [] });

const StrategyBuilder: React.FC = () => {
  const navigate = useNavigate();
  const [allFactors, setAllFactors] = useState<FactorItem[]>([]);
  const [scoreFactors, setScoreFactors] = useState<Record<string, number>>({});
  const [logicTree, setLogicTree] = useState<GroupNode>(emptyLogicTree);
  const [exitLogicTree, setExitLogicTree] = useState<GroupNode>(emptyLogicTree);
  const [useExitRules, setUseExitRules] = useState(false);
  const [name, setName] = useState('');
  const [rebalance, setRebalance] = useState('monthly');
  const [topN, setTopN] = useState(30);
  const [msg, msgCtx] = message.useMessage();

  useEffect(() => {
    fetchFactors().then(setAllFactors);
  }, []);

  const factorMap = useMemo(() => new Map(allFactors.map(f => [f.factor_id, f])), [allFactors]);

  const categories = useMemo(() => {
    const grouped: Record<string, FactorItem[]> = {};
    allFactors.forEach(f => {
      if (!grouped[f.category]) grouped[f.category] = [];
      grouped[f.category].push(f);
    });
    return grouped;
  }, [allFactors]);

  const factorOptions = useMemo(
    () => allFactors.map(f => ({ value: f.factor_id, label: `${f.name} (${f.factor_id})` })),
    [allFactors]
  );

  const addScoreFactor = (id: string) => {
    setScoreFactors(prev => (prev[id] ? prev : { ...prev, [id]: 0.2 }));
  };

  const removeScoreFactor = (id: string) => {
    setScoreFactors(prev => {
      const next = { ...prev };
      delete next[id];
      return next;
    });
  };

  const setWeight = (id: string, weight: number) => {
    setScoreFactors(prev => ({ ...prev, [id]: weight }));
  };

  const addCondition = (factorId: string) => {
    setLogicTree(prev => ({
      ...prev,
      children: [...prev.children, { type: 'condition', factor: factorId, operator: 'gt', value: 0.5 }],
    }));
  };

  const addExitCondition = (factorId: string) => {
    setUseExitRules(true);
    setExitLogicTree(prev => ({
      ...prev,
      children: [...prev.children, { type: 'condition', factor: factorId, operator: 'lt', value: 0.4 }],
    }));
  };

  const totalWeight = Object.values(scoreFactors).reduce((sum, value) => sum + value, 0);
  const hasScore = Object.keys(scoreFactors).length > 0;
  const normalizedLogicTree = logicTree.children.length ? logicTree : null;
  const normalizedExitLogicTree = useExitRules && exitLogicTree.children.length ? exitLogicTree : null;

  const handleSave = async () => {
    if (!name.trim()) {
      msg.warning('请输入策略名称');
      return;
    }
    if (!hasScore) {
      msg.warning('请至少选择一个评分因子');
      return;
    }
    try {
      const result = await composeStrategy({
        name: name.trim(),
        factor_weights: scoreFactors,
        logic_tree: normalizedLogicTree,
        exit_logic_tree: normalizedExitLogicTree,
        top_n: topN,
        rebalance,
      });
      msg.success(`策略已创建: ${result.strategy_id}`);
    } catch (e: any) {
      msg.error('创建失败: ' + (e.message || '未知错误'));
    }
  };

  const handleBacktest = () => {
    if (!hasScore) {
      msg.warning('请至少选择一个评分因子');
      return;
    }
    navigate('/backtest', {
      state: {
        factorWeights: scoreFactors,
        logicTree: normalizedLogicTree,
        exitLogicTree: normalizedExitLogicTree,
        strategyName: name || '自定义逻辑策略',
      },
    });
  };

  const scoreSummary = Object.entries(scoreFactors)
    .map(([id, weight]) => `${weight.toFixed(2)} * ${factorMap.get(id)?.name || id}`)
    .join(' + ');

  return (
    <div>
      {msgCtx}
      <Title level={4}>策略构建器</Title>
      <Row gutter={16}>
        <Col span={11}>
          <Card title="因子选择" size="small" style={{ maxHeight: 760, overflow: 'auto' }}>
            {Object.entries(categories).map(([cat, items]) => (
              <div key={cat} style={{ marginBottom: 14 }}>
                <div style={{ fontWeight: 600, marginBottom: 6 }}>{cat} ({items.length})</div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {items.slice(0, 24).map(f => (
                    <Tooltip key={f.factor_id} title={f.description}>
                      <Tag style={{ cursor: 'default', padding: '2px 6px' }}>
                        <span style={{ marginRight: 6 }}>{f.name}</span>
                        <a onClick={() => addScoreFactor(f.factor_id)}>评分</a>
                        <Divider type="vertical" style={{ marginInline: 6 }} />
                        <a onClick={() => addCondition(f.factor_id)}>条件</a>
                      </Tag>
                    </Tooltip>
                  ))}
                  {items.length > 24 && <Tag>+{items.length - 24} more</Tag>}
                </div>
              </div>
            ))}
          </Card>
        </Col>
        <Col span={13}>
          <Card
            title="评分因子与权重"
            size="small"
            extra={<span style={{ fontSize: 12, color: totalWeight === 1 ? '#28a745' : '#dc3545' }}>权重合计: {totalWeight.toFixed(2)}</span>}
          >
            {!hasScore ? (
              <Empty description="从左侧点击“评分”添加排序因子" />
            ) : (
              <div>
                {Object.entries(scoreFactors).map(([id, weight]) => {
                  const info = factorMap.get(id);
                  return (
                    <div key={id} style={{ marginBottom: 12, padding: '8px 12px', background: '#f8f9fa', borderRadius: 6 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                        <span>{info?.name || id} <Tag>{info?.category}</Tag></span>
                        <Button type="text" danger size="small" icon={<DeleteOutlined />} onClick={() => removeScoreFactor(id)} />
                      </div>
                      <Slider min={0} max={1} step={0.05} value={weight} onChange={value => setWeight(id, value)} />
                      <InputNumber min={0} max={1} step={0.05} value={weight} onChange={value => value != null && setWeight(id, value)} size="small" style={{ width: 90 }} />
                    </div>
                  );
                })}
                <Text type="secondary">评分排序：{scoreSummary}</Text>
              </div>
            )}
          </Card>

          <Card title="入选逻辑规则" size="small" style={{ marginTop: 16 }} extra={<FilterOutlined />}>
            <LogicRuleBuilder
              root={logicTree}
              onChange={setLogicTree}
              factors={allFactors}
              factorOptions={factorOptions}
              emptyText="未设置入选条件时，将只按评分因子排序选股"
            />
          </Card>

          <Card
            title="出场逻辑规则"
            size="small"
            style={{ marginTop: 16 }}
            extra={<Segmented size="small" value={useExitRules ? 'on' : 'off'} options={[{ label: '关闭', value: 'off' }, { label: '启用', value: 'on' }]} onChange={value => setUseExitRules(value === 'on')} />}
          >
            {useExitRules ? (
              <LogicRuleBuilder
                root={exitLogicTree}
                onChange={setExitLogicTree}
                factors={allFactors}
                factorOptions={factorOptions}
                emptyText="添加出场条件后，调仓日触发条件的标的会被移出"
              />
            ) : (
              <Empty description="出场规则关闭，持仓仅随调仓重新排序变化" />
            )}
          </Card>

          <Card title="参数配置" size="small" style={{ marginTop: 16 }}>
            <div style={{ marginBottom: 12 }}>
              <label>策略名称：</label>
              <Input value={name} onChange={event => setName(event.target.value)} style={{ width: '100%' }} placeholder="输入策略名称" />
            </div>
            <Row gutter={16}>
              <Col span={12}>
                <label>调仓频率：</label>
                <Select value={rebalance} onChange={setRebalance} options={[
                  { value: 'daily', label: '每日' },
                  { value: 'weekly', label: '每周' },
                  { value: 'monthly', label: '每月' },
                ]} style={{ width: '100%' }} />
              </Col>
              <Col span={12}>
                <label>持仓数量：</label>
                <InputNumber min={1} max={200} value={topN} onChange={value => setTopN(value || 30)} style={{ width: '100%' }} />
              </Col>
            </Row>
          </Card>
          <Space style={{ marginTop: 16 }}>
            <Button type="primary" icon={<SaveOutlined />} onClick={handleSave}>保存策略</Button>
            <Button icon={<RocketOutlined />} onClick={handleBacktest}>直接回测</Button>
          </Space>
        </Col>
      </Row>
    </div>
  );
};

interface LogicRuleBuilderProps {
  root: GroupNode;
  onChange: (node: GroupNode) => void;
  factors: FactorItem[];
  factorOptions: Array<{ value: string; label: string }>;
  emptyText: string;
}

const LogicRuleBuilder: React.FC<LogicRuleBuilderProps> = ({ root, onChange, factors, factorOptions, emptyText }) => {
  const firstFactor = factors[0]?.factor_id || '';

  const updateRoot = (updater: (node: GroupNode) => GroupNode) => onChange(updater(root));

  const updateAtPath = (path: number[], updater: (node: LogicNode) => LogicNode) => {
    onChange(updateNode(root, path, updater) as GroupNode);
  };

  const removeAtPath = (path: number[]) => {
    onChange(removeNode(root, path) as GroupNode);
  };

  const addConditionAtPath = (path: number[]) => {
    const condition: ConditionNode = { type: 'condition', factor: firstFactor, operator: 'gt', value: 0.5 };
    updateAtPath(path, node => node.type === 'group' ? { ...node, children: [...node.children, condition] } : node);
  };

  const addGroupAtPath = (path: number[]) => {
    const group: GroupNode = { type: 'group', operator: 'and', children: [] };
    updateAtPath(path, node => node.type === 'group' ? { ...node, children: [...node.children, group] } : node);
  };

  return (
    <div>
      <div style={{ marginBottom: 8 }}>
        <Text type="secondary">{root.children.length ? describeLogic(root) : emptyText}</Text>
      </div>
      <RuleNode
        node={root}
        path={[]}
        factorOptions={factorOptions}
        onUpdate={updateAtPath}
        onRemove={removeAtPath}
        onAddCondition={addConditionAtPath}
        onAddGroup={addGroupAtPath}
        isRoot
        onRootOperatorChange={operator => updateRoot(node => ({ ...node, operator }))}
      />
    </div>
  );
};

interface RuleNodeProps {
  node: LogicNode;
  path: number[];
  factorOptions: Array<{ value: string; label: string }>;
  onUpdate: (path: number[], updater: (node: LogicNode) => LogicNode) => void;
  onRemove: (path: number[]) => void;
  onAddCondition: (path: number[]) => void;
  onAddGroup: (path: number[]) => void;
  isRoot?: boolean;
  onRootOperatorChange?: (operator: LogicOperator) => void;
}

const RuleNode: React.FC<RuleNodeProps> = props => {
  const { node, path, factorOptions, onUpdate, onRemove, onAddCondition, onAddGroup, isRoot, onRootOperatorChange } = props;
  if (node.type === 'condition') {
    const usesOtherFactor = factorCompareOps.has(node.operator);
    const usesRange = rangeOps.has(node.operator);
    const noValue = noValueOps.has(node.operator);
    return (
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8, padding: 8, background: '#fbfbfc', border: '1px solid #edf0f3', borderRadius: 6 }}>
        <Select
          showSearch
          value={node.factor}
          options={factorOptions}
          optionFilterProp="label"
          style={{ minWidth: 210 }}
          onChange={factor => onUpdate(path, current => ({ ...(current as ConditionNode), factor }))}
        />
        <Select
          value={node.operator}
          options={Object.entries(operatorLabels).map(([value, label]) => ({ value, label }))}
          style={{ width: 130 }}
          onChange={operator => onUpdate(path, current => ({ ...(current as ConditionNode), operator: operator as ConditionOperator }))}
        />
        {usesOtherFactor ? (
          <Select
            showSearch
            value={node.other_factor}
            options={factorOptions}
            optionFilterProp="label"
            placeholder="选择对比因子"
            style={{ minWidth: 210 }}
            onChange={other_factor => onUpdate(path, current => ({ ...(current as ConditionNode), other_factor }))}
          />
        ) : !noValue ? (
          <InputNumber
            value={node.value}
            step={0.05}
            style={{ width: 100 }}
            onChange={value => onUpdate(path, current => ({ ...(current as ConditionNode), value: Number(value ?? 0) }))}
          />
        ) : null}
        {usesRange && (
          <InputNumber
            value={node.value2}
            step={0.05}
            placeholder="上限"
            style={{ width: 100 }}
            onChange={value => onUpdate(path, current => ({ ...(current as ConditionNode), value2: Number(value ?? 0) }))}
          />
        )}
        <Button type="text" danger icon={<DeleteOutlined />} onClick={() => onRemove(path)} />
      </div>
    );
  }

  return (
    <div style={{ marginBottom: 10, padding: isRoot ? 0 : 10, border: isRoot ? 'none' : '1px solid #e8edf3', borderRadius: 8 }}>
      <Space style={{ marginBottom: 8 }}>
        <BranchesOutlined />
        <Segmented
          size="small"
          value={node.operator}
          options={[
            { value: 'and', label: 'AND' },
            { value: 'or', label: 'OR' },
            { value: 'not', label: 'NOT' },
          ]}
          onChange={value => {
            const operator = value as LogicOperator;
            if (isRoot && onRootOperatorChange) onRootOperatorChange(operator);
            else onUpdate(path, current => ({ ...(current as GroupNode), operator }));
          }}
        />
        <Button size="small" icon={<PlusOutlined />} onClick={() => onAddCondition(path)}>条件</Button>
        <Button size="small" icon={<BranchesOutlined />} onClick={() => onAddGroup(path)}>子组</Button>
        {!isRoot && <Button size="small" type="text" danger icon={<DeleteOutlined />} onClick={() => onRemove(path)} />}
      </Space>
      {node.children.length === 0 ? (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无条件" />
      ) : (
        node.children.map((child, index) => (
          <RuleNode
            key={index}
            node={child}
            path={[...path, index]}
            factorOptions={factorOptions}
            onUpdate={onUpdate}
            onRemove={onRemove}
            onAddCondition={onAddCondition}
            onAddGroup={onAddGroup}
          />
        ))
      )}
    </div>
  );
};

function updateNode(node: LogicNode, path: number[], updater: (node: LogicNode) => LogicNode): LogicNode {
  if (path.length === 0) return updater(node);
  if (node.type !== 'group') return node;
  const [head, ...rest] = path;
  return {
    ...node,
    children: node.children.map((child, index) => index === head ? updateNode(child, rest, updater) : child),
  };
}

function removeNode(node: LogicNode, path: number[]): LogicNode {
  if (path.length === 0) return node;
  if (node.type !== 'group') return node;
  const [head, ...rest] = path;
  if (rest.length === 0) {
    return { ...node, children: node.children.filter((_, index) => index !== head) };
  }
  return {
    ...node,
    children: node.children.map((child, index) => index === head ? removeNode(child, rest) : child),
  };
}

function describeLogic(node: LogicNode): string {
  if (node.type === 'condition') {
    const op = operatorLabels[node.operator] || node.operator;
    if (factorCompareOps.has(node.operator)) return `${node.factor} ${op} ${node.other_factor || node.value || ''}`;
    if (rangeOps.has(node.operator)) return `${node.factor} ${op} [${node.value ?? ''}, ${node.value2 ?? ''}]`;
    if (noValueOps.has(node.operator)) return `${node.factor} ${op}`;
    return `${node.factor} ${op} ${node.value ?? ''}`;
  }
  const joiner = node.operator === 'and' ? ' 且 ' : node.operator === 'or' ? ' 或 ' : ' 非 ';
  if (node.operator === 'not') return `非(${node.children[0] ? describeLogic(node.children[0]) : ''})`;
  return node.children.map(describeLogic).join(joiner);
}

export default StrategyBuilder;
