import { InboxOutlined, PlayCircleOutlined } from '@ant-design/icons';
import { Alert, Button, Card, Descriptions, Space, Typography, Upload, message, List, Tag } from 'antd';
import type { UploadProps } from 'antd';
import { useState } from 'react';
import { api } from '../api/client';

type Props = {
  datasetId?: number;
  analyzing: boolean;
  onUploaded: (datasetId: number) => void;
  onAnalyzed: () => Promise<void>;
};

export function UploadPage({ datasetId, analyzing, onUploaded, onAnalyzed }: Props) {
  const [fileList, setFileList] = useState<any[]>([]);
  const [uploading, setUploading] = useState(false);
  const [validation, setValidation] = useState<any>();
  const [analysisNotice, setAnalysisNotice] = useState<string>();

  const props: UploadProps = {
    name: 'files',
    multiple: true,
    accept: '.xlsx',
    showUploadList: true,
    fileList,
    beforeUpload: (file) => {
      setFileList((items) => [...items, file]);
      return false;
    },
    onRemove: (file) => {
      setFileList((items) => items.filter((item) => item.uid !== file.uid));
    },
  };

  const upload = async () => {
    if (!fileList.length) {
      message.warning('请先选择 Excel 文件');
      return;
    }
    const form = new FormData();
    fileList.forEach((file) => form.append('files', file as File));
    setUploading(true);
    try {
      const { data } = await api.post('/api/datasets/upload', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setValidation(data.validation);
      if (data.validation?.ok) {
        onUploaded(data.dataset_id);
        message.success('上传完成，系统已自动识别业务表');
      } else {
        message.warning(`数据包不完整：缺少 ${data.validation?.missing?.join('、') || '必要数据'}`);
      }
    } catch (error: any) {
      message.error(error.response?.data?.detail || '上传失败');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="page-content">
      <Typography.Title level={3}>数据上传</Typography.Title>
      <Card>
        <Upload.Dragger {...props}>
          <p className="ant-upload-drag-icon">
            <InboxOutlined />
          </p>
          <p className="ant-upload-text">上传业务 Excel，可一次选择 bom、pc、rdc、car 多个文件</p>
          <p className="ant-upload-hint">系统会自动识别整车产量、BOM、PC/线边库存、RDC库存，并映射到标准分析模型。</p>
        </Upload.Dragger>
        <Button className="upload-action" type="primary" loading={uploading} disabled={!fileList.length} onClick={upload}>
          上传并识别
        </Button>
        {validation && (
          <Card size="small" className="section-card" title="识别结果">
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
                    <span>{item.file}</span>
                    <span>{item.sheet}</span>
                  </Space>
                </List.Item>
              )}
            />
          </Card>
        )}
      </Card>
      <Card className="section-card">
        <Space direction="vertical" size="middle">
          <Descriptions size="small" column={1}>
            <Descriptions.Item label="当前数据集">{datasetId ? `Dataset ${datasetId}` : '尚未上传'}</Descriptions.Item>
            <Descriptions.Item label="最小数据包">整车产量 + BOM清单 + PC/线边库存 + RDC库存</Descriptions.Item>
          </Descriptions>
          <Alert
            type="info"
            showIcon
            message="支持固定模板，也支持业务原始表：car.xlsx、bom.xlsx、pc.xlsx、rdc.xlsx。文件名和 Sheet 名不必完全固定，字段相近即可自动识别。"
          />
          {analysisNotice && <Alert type="info" showIcon message={analysisNotice} />}
          <Button
            type="primary"
            icon={<PlayCircleOutlined />}
            loading={analyzing}
            disabled={!datasetId}
            onClick={() => {
              setAnalysisNotice('分析请求已提交，正在计算 BOM 需求、库存缺口和齐套结果...');
              onAnalyzed().finally(() => setAnalysisNotice(undefined));
            }}
          >
            {analyzing ? '分析中...' : '开始分析'}
          </Button>
        </Space>
      </Card>
    </div>
  );
}
