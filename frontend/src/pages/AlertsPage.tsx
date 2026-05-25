import { Card, Table, Tag, Typography } from 'antd';
import type { AlertItem } from '../types/domain';

type Props = {
  alerts: AlertItem[];
};

const riskColor: Record<string, string> = { high: 'red', medium: 'orange', low: 'green' };
const typeName: Record<string, string> = {
  shortage: '缺料预警',
  safety_stock: '安全库存',
  supplier_risk: '供应风险',
  delivery_risk: '交付风险',
};

export function AlertsPage({ alerts }: Props) {
  return (
    <div className="page-content">
      <Typography.Title level={3}>预警中心</Typography.Title>
      <Card>
        <Table
          rowKey={(row) => `${row.alert_type}-${row.target_code}-${row.title}`}
          dataSource={alerts}
          pagination={{ pageSize: 10 }}
          columns={[
            { title: '类型', dataIndex: 'alert_type', render: (value: string) => typeName[value] || value },
            { title: '等级', dataIndex: 'risk_level', render: (risk: string) => <Tag color={riskColor[risk]}>{risk}</Tag> },
            { title: '对象', dataIndex: 'target_code' },
            { title: '标题', dataIndex: 'title' },
            { title: '原因', dataIndex: 'reason' },
            { title: '建议动作', dataIndex: 'suggestion' },
          ]}
        />
      </Card>
    </div>
  );
}
