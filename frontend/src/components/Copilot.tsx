import { SendOutlined } from '@ant-design/icons';
import { Button, Input, List, Space, Tag, Typography, message as antdMessage } from 'antd';
import { useState } from 'react';
import { api } from '../api/client';

type ChatMessage = {
  role: 'user' | 'assistant';
  content: string;
};

type Props = {
  datasetId?: number;
  page: string;
  filters?: Record<string, unknown>;
};

const suggestedQuestions = ['当前风险最高的物料是什么？', '哪些订单最可能无法按期交付？', '我应该优先处理哪些缺料？'];

export function Copilot({ datasetId, page, filters = {} }: Props) {
  const [sessionId, setSessionId] = useState<string>();
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  const send = async (text: string) => {
    if (!datasetId) {
      antdMessage.warning('请先上传并分析数据');
      return;
    }
    if (!text.trim()) return;
    setLoading(true);
    setInput('');
    setMessages((items) => [...items, { role: 'user', content: text }]);
    try {
      const { data } = await api.post('/api/ai/chat', {
        dataset_id: datasetId,
        session_id: sessionId,
        page_context: { page, filters },
        message: text,
      });
      setSessionId(data.session_id);
      setMessages((items) => [...items, { role: 'assistant', content: data.answer }]);
    } catch (error: any) {
      antdMessage.error(error.response?.data?.detail || 'AI Copilot 请求失败');
    } finally {
      setLoading(false);
    }
  };

  return (
    <aside className="copilot">
      <div className="copilot-header">
        <Typography.Title level={4}>AI Copilot</Typography.Title>
        <Tag color={datasetId ? 'blue' : 'default'}>{datasetId ? `Dataset ${datasetId}` : '未加载'}</Tag>
      </div>
      <Space wrap className="suggestions">
        {suggestedQuestions.map((question) => (
          <Button key={question} size="small" onClick={() => send(question)}>
            {question}
          </Button>
        ))}
      </Space>
      <List
        className="chat-list"
        dataSource={messages}
        locale={{ emptyText: '上传并分析数据后，可以直接询问风险、原因和建议。' }}
        renderItem={(item) => (
          <List.Item className={`chat-message ${item.role}`}>
            <Typography.Paragraph>{item.content}</Typography.Paragraph>
          </List.Item>
        )}
      />
      <Input.TextArea
        value={input}
        onChange={(event) => setInput(event.target.value)}
        onPressEnter={(event) => {
          if (!event.shiftKey) {
            event.preventDefault();
            send(input);
          }
        }}
        placeholder="问问当前分析结果..."
        autoSize={{ minRows: 2, maxRows: 4 }}
      />
      <Button type="primary" icon={<SendOutlined />} block loading={loading} onClick={() => send(input)}>
        发送
      </Button>
    </aside>
  );
}

