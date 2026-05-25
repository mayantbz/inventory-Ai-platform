import { Card, Col, Row, Table, Tag, Typography } from 'antd';
import ReactECharts from 'echarts-for-react';
import type { AnalysisResult, Shortage } from '../types/domain';

type Props = {
  analysis?: AnalysisResult;
};

const riskColor: Record<string, string> = { high: 'red', medium: 'orange', low: 'green' };

export function Dashboard({ analysis }: Props) {
  if (!analysis) {
    return (
      <div className="page-content">
        <Typography.Title level={3}>主驾驶舱</Typography.Title>
        <Card>请先上传 Excel 并点击开始分析。</Card>
      </div>
    );
  }

  const summary = analysis.summary;
  const shortageChart = {
    tooltip: {},
    grid: { left: 120, right: 20, top: 24, bottom: 24 },
    xAxis: { type: 'value' },
    yAxis: { type: 'category', data: analysis.shortages.slice(0, 8).map((item) => item.material_name).reverse() },
    series: [{ type: 'bar', data: analysis.shortages.slice(0, 8).map((item) => item.shortage_qty).reverse(), itemStyle: { color: '#dc2626' } }],
  };
  const capacityChart = {
    tooltip: {},
    legend: {},
    xAxis: { type: 'category', data: analysis.capacity_analysis.map((item) => item.product_name) },
    yAxis: { type: 'value' },
    series: [
      { name: '订单需求', type: 'bar', data: analysis.capacity_analysis.map((item) => item.order_qty) },
      { name: '可生产', type: 'bar', data: analysis.capacity_analysis.map((item) => item.producible_qty) },
    ],
  };
  const kitChart = {
    tooltip: {},
    series: [
      {
        type: 'pie',
        radius: ['45%', '70%'],
        data: [
          { name: '齐套', value: analysis.kit_analysis.filter((item) => item.is_kitted).length },
          { name: '不齐套', value: analysis.kit_analysis.filter((item) => !item.is_kitted).length },
        ],
      },
    ],
  };
  const supplierChart = {
    tooltip: {},
    xAxis: { type: 'category', data: analysis.supplier_risks.map((item) => item.supplier) },
    yAxis: { type: 'value' },
    series: [{ type: 'bar', data: analysis.supplier_risks.map((item) => item.high_risk_material_count), itemStyle: { color: '#f97316' } }],
  };

  return (
    <div className="page-content">
      <Typography.Title level={3}>主驾驶舱</Typography.Title>
      <Row gutter={[12, 12]}>
        <Kpi title="库存健康度" value={summary.inventory_health_score} suffix="分" />
        <Kpi title="齐套率" value={`${Math.round(summary.kit_rate * 100)}%`} />
        <Kpi title="缺料物料数" value={summary.shortage_material_count} />
        <Kpi title="可交付订单率" value={`${Math.round(summary.delivery_fulfillment_rate * 100)}%`} />
        <Kpi title="高风险物料" value={summary.high_risk_material_count} />
      </Row>
      <Row gutter={[12, 12]} className="charts-grid">
        <ChartCard title="缺料 TOP 排行" option={shortageChart} />
        <ChartCard title="车型/产品可生产量" option={capacityChart} />
        <ChartCard title="订单齐套分布" option={kitChart} />
        <ChartCard title="供应商风险分析" option={supplierChart} />
      </Row>
      <Card title="缺料明细" className="section-card">
        <Table
          rowKey="material_code"
          size="small"
          dataSource={analysis.shortages}
          pagination={{ pageSize: 6 }}
          columns={[
            { title: '物料编码', dataIndex: 'material_code' },
            { title: '物料名称', dataIndex: 'material_name' },
            { title: '需求', dataIndex: 'required_qty', sorter: (a: Shortage, b: Shortage) => a.required_qty - b.required_qty },
            { title: '可用', dataIndex: 'available_qty' },
            { title: '缺口', dataIndex: 'shortage_qty', sorter: (a: Shortage, b: Shortage) => a.shortage_qty - b.shortage_qty },
            { title: '影响订单', dataIndex: 'affected_orders', render: (orders: string[]) => orders.join(', ') },
            { title: '风险', dataIndex: 'risk_level', render: (risk: string) => <Tag color={riskColor[risk]}>{risk}</Tag> },
          ]}
        />
      </Card>
      <Card title="订单齐套表" className="section-card">
        <Table
          rowKey="order_id"
          size="small"
          dataSource={analysis.kit_analysis}
          pagination={{ pageSize: 6 }}
          columns={[
            { title: '订单编号', dataIndex: 'order_id' },
            { title: '客户', dataIndex: 'customer' },
            { title: '产品', dataIndex: 'product_name' },
            { title: '数量', dataIndex: 'order_qty' },
            { title: '齐套状态', dataIndex: 'is_kitted', render: (value: boolean) => <Tag color={value ? 'green' : 'red'}>{value ? '齐套' : '不齐套'}</Tag> },
            { title: '缺失物料数', dataIndex: 'missing_material_count' },
            { title: '风险', dataIndex: 'risk_level', render: (risk: string) => <Tag color={riskColor[risk]}>{risk}</Tag> },
          ]}
        />
      </Card>
    </div>
  );
}

function Kpi({ title, value, suffix }: { title: string; value: string | number; suffix?: string }) {
  return (
    <Col xs={24} sm={12} lg={8} xl={4}>
      <Card className="kpi-card">
        <Typography.Text type="secondary">{title}</Typography.Text>
        <div className="kpi-value">
          {value}
          {suffix && <span>{suffix}</span>}
        </div>
      </Card>
    </Col>
  );
}

function ChartCard({ title, option }: { title: string; option: any }) {
  return (
    <Col xs={24} xl={12}>
      <Card title={title}>
        <ReactECharts option={option} style={{ height: 280 }} />
      </Card>
    </Col>
  );
}
