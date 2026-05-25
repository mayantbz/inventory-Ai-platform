import { BarChartOutlined, CheckCircleFilled, CloudUploadOutlined, FileSearchOutlined, PlayCircleOutlined, SendOutlined } from '@ant-design/icons';
import { Alert, Button, Card, Col, Empty, Input, List, Row, Space, Spin, Statistic, Table, Tag, Typography, Upload, message } from 'antd';
import type { UploadProps } from 'antd';
import { useMemo, useState } from 'react';
import ReactECharts from 'echarts-for-react';
import { api } from './api/client';
import type { AnalysisResult, Shortage } from './types/domain';

type ChatMessage = {
  role: 'user' | 'assistant';
  content: string;
};

const baseQuestions = ['当前风险最高的物料是什么？', '哪些车型当前齐套风险最高？', '我应该优先处理哪些缺料？', 'PC库存和RDC库存对齐套有什么影响？'];
const riskColor: Record<string, string> = { high: 'red', medium: 'orange', low: 'green' };

export default function App() {
  const [fileList, setFileList] = useState<any[]>([]);
  const [datasetId, setDatasetId] = useState<number>();
  const [validation, setValidation] = useState<any>();
  const [analysis, setAnalysis] = useState<AnalysisResult>();
  const [uploading, setUploading] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [sessionId, setSessionId] = useState<string>();
  const [question, setQuestion] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  const uploadProps: UploadProps = {
    name: 'files',
    multiple: true,
    accept: '.xlsx',
    fileList,
    beforeUpload: (file) => {
      setFileList((items) => [...items, file]);
      return false;
    },
    onRemove: (file) => {
      setFileList((items) => items.filter((item) => item.uid !== file.uid));
    },
  };

  const suggestedQuestions = useMemo(() => {
    if (!analysis) return baseQuestions;
    const topMaterial = analysis.shortages[0]?.material_name;
    const topProduct = analysis.capacity_analysis.find((item) => item.gap_qty > 0)?.product_name;
    return [
      topMaterial ? `${topMaterial} 为什么风险最高？` : baseQuestions[0],
      topProduct ? `${topProduct} 当前还能生产多少？` : baseQuestions[1],
      '如果优先处理前 3 个缺料，齐套率会改善吗？',
      '请给我一份今天的供应链风险处理建议。',
    ];
  }, [analysis]);

  const upload = async () => {
    if (!fileList.length) {
      message.warning('请先选择 Excel 文件');
      return;
    }
    setUploading(true);
    setAnalysis(undefined);
    setMessages([]);
    const form = new FormData();
    fileList.forEach((file) => form.append('files', file as File));
    try {
      const { data } = await api.post('/api/datasets/upload', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setDatasetId(data.dataset_id);
      setValidation(data.validation);
      if (data.validation?.ok) {
        message.success('识别完成，可以开始分析');
      } else {
        message.warning(`数据包不完整：缺少 ${data.validation?.missing?.join('、') || '必要数据'}`);
      }
    } catch (error: any) {
      message.error(error.response?.data?.detail || '上传失败');
    } finally {
      setUploading(false);
    }
  };

  const analyze = async () => {
    if (!datasetId) {
      message.warning('请先上传并识别数据');
      return;
    }
    setAnalyzing(true);
    try {
      const { data } = await api.post(`/api/datasets/${datasetId}/analyze`);
      setAnalysis(data.result);
      message.success('分析完成');
    } catch (error: any) {
      message.error(error.response?.data?.detail || '分析失败');
    } finally {
      setAnalyzing(false);
    }
  };

  const ask = async (text: string) => {
    if (!datasetId || !analysis) {
      message.warning('请先完成分析');
      return;
    }
    if (!text.trim()) return;
    setChatLoading(true);
    setQuestion('');
    setMessages((items) => [...items, { role: 'user', content: text }]);
    try {
      const { data } = await api.post('/api/ai/chat', {
        dataset_id: datasetId,
        session_id: sessionId,
        page_context: { page: 'single_workspace', filters: {} },
        message: text,
      });
      setSessionId(data.session_id);
      setMessages((items) => [...items, { role: 'assistant', content: data.answer }]);
    } catch (error: any) {
      message.error(error.response?.data?.detail || 'AI 问答失败');
    } finally {
      setChatLoading(false);
    }
  };

  return (
    <main className="workspace-shell">
      <section className="hero-section">
        <div className="hero-kicker">AI Native 库存与产能辅助决策平台</div>
        <Typography.Title className="hero-title">上传业务数据，自动完成库存与齐套风险分析</Typography.Title>
        <Typography.Paragraph className="hero-subtitle">
          支持 car、bom、pc、rdc 等业务 Excel，系统会自动识别字段、完成标准化映射，并生成可追问的供应链风险问题。
        </Typography.Paragraph>
      </section>

      <section className="workspace-grid">
        <Card className="task-card">
          <div className="task-card-header">
            <div>
              <Typography.Title level={3}>数据任务</Typography.Title>
              <Typography.Text type="secondary">最小数据包：整车产量 + BOM清单 + PC/线边库存 + RDC库存</Typography.Text>
            </div>
            {datasetId && <Tag color="blue">Dataset {datasetId}</Tag>}
          </div>

          <Upload.Dragger {...uploadProps} className="blue-uploader">
            <p className="ant-upload-drag-icon">
              <CloudUploadOutlined />
            </p>
            <p className="ant-upload-text">点击或拖拽上传 Excel 表格</p>
            <p className="ant-upload-hint">建议一次选择 car.xlsx、bom.xlsx、pc.xlsx、rdc.xlsx。文件名和 Sheet 名不必完全固定，字段相近即可自动识别。</p>
          </Upload.Dragger>

          <div className="primary-actions">
            <Button type="primary" size="large" icon={<FileSearchOutlined />} loading={uploading} disabled={!fileList.length} onClick={upload}>
              上传并识别
            </Button>
            <Button type="primary" size="large" icon={<PlayCircleOutlined />} loading={analyzing} disabled={!datasetId || validation?.ok === false} onClick={analyze}>
              {analyzing ? '分析中...' : '开始分析'}
            </Button>
          </div>

          {validation && (
            <div className="recognition-panel">
              {validation.ok ? (
                <Alert type="success" showIcon message="业务数据包完整，可以开始分析。" />
              ) : (
                <Alert type="warning" showIcon message={`缺少：${validation.missing?.join('、')}`} />
              )}
              <List
                size="small"
                dataSource={validation.detected || []}
                renderItem={(item: any) => (
                  <List.Item>
                    <Space wrap>
                      <Tag color={item.kind === 'unknown' ? 'default' : 'blue'}>{item.kind}</Tag>
                      <span>{String(item.file).replace(/^[a-f0-9]+_/, '')}</span>
                      <Typography.Text type="secondary">{item.sheet}</Typography.Text>
                    </Space>
                  </List.Item>
                )}
              />
            </div>
          )}
        </Card>

        <Card className="question-card">
          <div className="task-card-header">
            <div>
              <Typography.Title level={3}>推荐问题</Typography.Title>
              <Typography.Text type="secondary">分析完成后，点击问题即可让 AI 基于当前结果解释原因和建议。</Typography.Text>
            </div>
            {analysis && <CheckCircleFilled className="ready-icon" />}
          </div>
          <Space wrap className="question-list">
            {suggestedQuestions.map((item) => (
              <Button key={item} className="question-chip" disabled={!analysis} onClick={() => ask(item)}>
                {item}
              </Button>
            ))}
          </Space>
          <Input.TextArea
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder={analysis ? '也可以输入自己的问题，例如：哪些物料最影响交付？' : '完成分析后可提问'}
            autoSize={{ minRows: 3, maxRows: 5 }}
            disabled={!analysis}
          />
          <Button type="primary" icon={<SendOutlined />} loading={chatLoading} disabled={!analysis} onClick={() => ask(question)}>
            提问
          </Button>
          <div className="answer-panel">
            <Spin spinning={chatLoading}>
              {messages.length ? (
                <List
                  dataSource={messages}
                  renderItem={(item) => (
                    <List.Item className={`answer-message ${item.role}`}>
                      <Typography.Paragraph>{item.content}</Typography.Paragraph>
                    </List.Item>
                  )}
                />
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={analysis ? '点击一个问题开始追问。' : '完成分析后这里会展示 AI 回答。'} />
              )}
            </Spin>
          </div>
        </Card>
      </section>

      {analysis && <AnalysisBoard analysis={analysis} />}
    </main>
  );
}

function AnalysisBoard({ analysis }: { analysis: AnalysisResult }) {
  const summary = analysis.summary;
  const shortageChart = {
    tooltip: {},
    grid: { left: 120, right: 20, top: 24, bottom: 24 },
    xAxis: { type: 'value' },
    yAxis: { type: 'category', data: analysis.shortages.slice(0, 8).map((item) => item.material_name).reverse() },
    series: [{ type: 'bar', data: analysis.shortages.slice(0, 8).map((item) => item.shortage_qty).reverse(), itemStyle: { color: '#2563eb' } }],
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

  return (
    <section className="analysis-section">
      <div className="section-title-row">
        <div>
          <Typography.Title level={2}>分析结果</Typography.Title>
          <Typography.Text type="secondary">库存、缺料、齐套和产能风险的最小闭环结果。</Typography.Text>
        </div>
        <BarChartOutlined className="section-icon" />
      </div>
      <Row gutter={[14, 14]}>
        <Metric title="库存健康度" value={summary.inventory_health_score} suffix="分" />
        <Metric title="齐套率" value={`${Math.round(summary.kit_rate * 100)}%`} />
        <Metric title="缺料物料数" value={summary.shortage_material_count} />
        <Metric title="可交付订单率" value={`${Math.round(summary.delivery_fulfillment_rate * 100)}%`} />
      </Row>
      <Row gutter={[14, 14]} className="charts-grid">
        <Col xs={24} xl={12}>
          <Card title="缺料 TOP 排行">
            <ReactECharts option={shortageChart} style={{ height: 280 }} />
          </Card>
        </Col>
        <Col xs={24} xl={12}>
          <Card title="订单齐套分布">
            <ReactECharts option={kitChart} style={{ height: 280 }} />
          </Card>
        </Col>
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
            { title: '风险', dataIndex: 'risk_level', render: (risk: string) => <Tag color={riskColor[risk]}>{risk}</Tag> },
          ]}
        />
      </Card>
    </section>
  );
}

function Metric({ title, value, suffix }: { title: string; value: string | number; suffix?: string }) {
  return (
    <Col xs={24} sm={12} lg={6}>
      <Card className="metric-card">
        <Statistic title={title} value={value} suffix={suffix} />
      </Card>
    </Col>
  );
}
