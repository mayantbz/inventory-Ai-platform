import { Button, Card, Form, Input, InputNumber, Statistic, Typography, message, Row, Col } from 'antd';
import { useState } from 'react';
import { api } from '../api/client';
import type { AnalysisResult } from '../types/domain';

type Props = {
  datasetId?: number;
  analysis?: AnalysisResult;
  onSimulationDone: () => Promise<void>;
};

export function SimulationPage({ datasetId, analysis, onSimulationDone }: Props) {
  const [result, setResult] = useState<any>();
  const [loading, setLoading] = useState(false);

  const firstShortage = analysis?.shortages?.[0];

  const run = async (values: any) => {
    if (!datasetId) {
      message.warning('请先上传并分析数据');
      return;
    }
    setLoading(true);
    try {
      const { data } = await api.post('/api/simulations/run', {
        dataset_id: datasetId,
        shortage_material_code: values.shortage_material_code,
        substitute_material_code: values.substitute_material_code,
        substitute_qty: values.substitute_qty,
      });
      setResult(data);
      await onSimulationDone();
      message.success('模拟完成');
    } catch (error: any) {
      message.error(error.response?.data?.detail || '模拟失败');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="page-content">
      <Typography.Title level={3}>模拟推演</Typography.Title>
      <Card title="替代料模拟">
        <Form layout="vertical" onFinish={run} initialValues={{ shortage_material_code: firstShortage?.material_code, substitute_material_code: 'M-2001', substitute_qty: 50 }}>
          <Form.Item label="缺料物料编码" name="shortage_material_code" rules={[{ required: true }]}>
            <Input placeholder="例如 M-1001" />
          </Form.Item>
          <Form.Item label="替代物料编码" name="substitute_material_code" rules={[{ required: true }]}>
            <Input placeholder="例如 M-2001" />
          </Form.Item>
          <Form.Item label="可替代数量" name="substitute_qty" rules={[{ required: true }]}>
            <InputNumber min={1} style={{ width: '100%' }} />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={loading}>
            运行模拟
          </Button>
        </Form>
      </Card>
      {result && (
        <Card title="模拟前后对比" className="section-card">
          <Row gutter={[12, 12]}>
            <Metric title="齐套率变化" before={result.before.kit_rate} after={result.after.kit_rate} percent />
            <Metric title="可交付订单率变化" before={result.before.delivery_fulfillment_rate} after={result.after.delivery_fulfillment_rate} percent />
            <Metric title="高风险物料变化" before={result.before.high_risk_material_count} after={result.after.high_risk_material_count} />
            <Metric title="缺料物料变化" before={result.before.shortage_material_count} after={result.after.shortage_material_count} />
          </Row>
        </Card>
      )}
    </div>
  );
}

function Metric({ title, before, after, percent = false }: { title: string; before: number; after: number; percent?: boolean }) {
  const format = (value: number) => (percent ? `${Math.round(value * 100)}%` : value);
  return (
    <Col xs={24} md={12} xl={6}>
      <Card>
        <Statistic title={title} value={`${format(before)} → ${format(after)}`} />
      </Card>
    </Col>
  );
}

