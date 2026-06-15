import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { debugRag } from '../api';

function formatScore(value) {
  if (value === null || value === undefined) return '-';
  return Number(value).toFixed(4);
}

function StageTable({ title, items, scoreLabel }) {
  return (
    <section className="rag-debug-section">
      <div className="rag-debug-section-head">
        <h2>{title}</h2>
        <span>{items.length} 条</span>
      </div>
      <div className="rag-debug-table-wrap">
        <table className="rag-debug-table">
          <thead>
            <tr>
              <th>Rank</th>
              <th>分类</th>
              <th>标题</th>
              <th>{scoreLabel}</th>
              <th>来源</th>
              <th>片段</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td colSpan="6" className="rag-debug-empty">暂无结果</td>
              </tr>
            ) : items.map(item => (
              <tr key={`${title}-${item.rank}-${item.id}`}>
                <td>{item.rank}</td>
                <td>{item.category}</td>
                <td>
                  <a href={item.url} target="_blank" rel="noreferrer">{item.title}</a>
                  <div className="rag-debug-meta">{item.id}</div>
                </td>
                <td>{formatScore(scoreLabel === 'Dense' ? item.dense_score : item.final_score)}</td>
                <td>{item.sources?.join('+') || '-'}</td>
                <td>{item.content_preview}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function RagDebug() {
  const navigate = useNavigate();
  const [query, setQuery] = useState('生鲜商品可以拒收吗？');
  const [topK, setTopK] = useState(3);
  const [denseTopK, setDenseTopK] = useState(20);
  const [trace, setTrace] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e) {
    e.preventDefault();
    const text = query.trim();
    if (!text || loading) return;
    setLoading(true);
    setError('');
    try {
      const data = await debugRag(text, { topK, denseTopK });
      setTrace(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const timings = trace?.timings_ms || {};
  const analysis = trace?.analysis || {};
  const stages = trace?.stages || { dense_chunk: [], reranked: [], selected: [] };

  return (
    <div className="rag-debug-page">
      <header className="rag-debug-header">
        <div>
          <h1>RAG Trace</h1>
          <p>V8a Dense Chunk + 模型重排</p>
        </div>
        <button className="btn btn-secondary btn-sm" onClick={() => navigate('/chat')}>返回对话</button>
      </header>

      <form className="rag-debug-query" onSubmit={handleSubmit}>
        <textarea
          value={query}
          onChange={e => setQuery(e.target.value)}
          placeholder="输入要调试的用户问题"
          rows={3}
        />
        <div className="rag-debug-controls">
          <label>
            最终 TopK
            <input type="number" min="1" max="10" value={topK} onChange={e => setTopK(Number(e.target.value))} />
          </label>
          <label>
            召回 TopK
            <input type="number" min="1" max="50" value={denseTopK} onChange={e => setDenseTopK(Number(e.target.value))} />
          </label>
          <button className="btn btn-primary" type="submit" disabled={loading || !query.trim()}>
            {loading ? '检索中...' : '运行 Trace'}
          </button>
        </div>
      </form>

      {error && <div className="error-msg">{error}</div>}

      {trace && (
        <>
          <section className="rag-debug-summary">
            <div>
              <span>Primary Query</span>
              <strong>{analysis.primary_query || '-'}</strong>
            </div>
            <div>
              <span>分类</span>
              <strong>{analysis.category || '-'}</strong>
            </div>
            <div>
              <span>关键词</span>
              <strong>{analysis.keywords?.join(' / ') || '-'}</strong>
            </div>
            <div>
              <span>Total</span>
              <strong>{formatScore(timings.total)} ms</strong>
            </div>
          </section>

          <section className="rag-debug-timings">
            {Object.entries(timings).map(([name, value]) => (
              <div key={name}>
                <span>{name}</span>
                <strong>{formatScore(value)} ms</strong>
              </div>
            ))}
          </section>

          <StageTable title="Dense Chunk 首次召回" items={stages.dense_chunk} scoreLabel="Dense" />
          <StageTable title="模型重排结果" items={stages.reranked} scoreLabel="Final" />
          <StageTable title="最终证据" items={stages.selected} scoreLabel="Final" />
        </>
      )}
    </div>
  );
}
