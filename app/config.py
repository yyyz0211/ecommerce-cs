"""应用配置 -- 手动加载 .env，避免环境变量冲突"""

import os
from typing import Optional

from dotenv import load_dotenv

# 先加载 .env 文件（不 override 已有环境变量）
load_dotenv(".env", override=True)


class Settings:
    # --- 数据库 ---
    DATABASE_URL: str = os.getenv("DATABASE_URL", "mysql+aiomysql://root@localhost:3306/ecommerce_cs")
    EVAL_DATABASE_URL: Optional[str] = os.getenv("EVAL_DATABASE_URL")

    # --- JWT ---
    SECRET_KEY: str = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

    # --- LLM ---
    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY")
    OPENAI_BASE_URL: Optional[str] = os.getenv("OPENAI_BASE_URL")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini")

    # --- Agent Runtime ---
    AGENT_RUNTIME: str = os.getenv("AGENT_RUNTIME", "legacy")
    AGENT_CHECKPOINT_BACKEND: str = os.getenv("AGENT_CHECKPOINT_BACKEND", "mysql")
    AGENT_STORE_BACKEND: str = os.getenv("AGENT_STORE_BACKEND", "mysql")
    AGENT_SUMMARY_TRIGGER_MESSAGES: int = int(os.getenv("AGENT_SUMMARY_TRIGGER_MESSAGES", "30"))
    AGENT_SUMMARY_KEEP_MESSAGES: int = int(os.getenv("AGENT_SUMMARY_KEEP_MESSAGES", "20"))

    # --- Answer Evaluation / LLM Judge ---
    ANSWER_JUDGE_MODEL: str = os.getenv("ANSWER_JUDGE_MODEL", LLM_MODEL)
    ANSWER_JUDGE_API_KEY: Optional[str] = os.getenv("ANSWER_JUDGE_API_KEY", OPENAI_API_KEY)
    ANSWER_JUDGE_BASE_URL: Optional[str] = os.getenv("ANSWER_JUDGE_BASE_URL", OPENAI_BASE_URL)
    ANSWER_JUDGE_TIMEOUT_SECONDS: float = float(os.getenv("ANSWER_JUDGE_TIMEOUT_SECONDS", "60"))
    ANSWER_JUDGE_MAX_RETRIES: int = int(os.getenv("ANSWER_JUDGE_MAX_RETRIES", "2"))

    # --- RAG / Query Rewrite ---
    RAG_QUERY_REWRITE_ENABLED: bool = os.getenv("RAG_QUERY_REWRITE_ENABLED", "true").lower() in {"1", "true", "yes", "on"}
    RAG_QUERY_REWRITE_MODEL: str = os.getenv("RAG_QUERY_REWRITE_MODEL", LLM_MODEL)
    RAG_QUERY_REWRITE_API_KEY: Optional[str] = os.getenv("RAG_QUERY_REWRITE_API_KEY", OPENAI_API_KEY)
    RAG_QUERY_REWRITE_BASE_URL: Optional[str] = os.getenv("RAG_QUERY_REWRITE_BASE_URL", OPENAI_BASE_URL)
    RAG_QUERY_REWRITE_TIMEOUT_SECONDS: float = float(os.getenv("RAG_QUERY_REWRITE_TIMEOUT_SECONDS", "8"))

    # --- RAG / Embedding ---
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    EMBEDDING_API_KEY: Optional[str] = os.getenv("EMBEDDING_API_KEY", OPENAI_API_KEY)
    EMBEDDING_BASE_URL: Optional[str] = os.getenv("EMBEDDING_BASE_URL", OPENAI_BASE_URL)
    CHROMA_PERSIST_DIR: str = os.getenv("CHROMA_PERSIST_DIR", "data/chroma")
    CHROMA_COLLECTION: str = os.getenv("CHROMA_COLLECTION", "jd_faq_chunks")
    CHROMA_CHUNK_COLLECTION: str = os.getenv("CHROMA_CHUNK_COLLECTION", CHROMA_COLLECTION)
    CHROMA_DOC_COLLECTION: str = os.getenv("CHROMA_DOC_COLLECTION", "jd_faq_docs")
    BM25_INDEX_PATH: str = os.getenv("BM25_INDEX_PATH", "data/jd_faq_bm25.pkl")
    KEYWORD_VOCAB_PATH: str = os.getenv("KEYWORD_VOCAB_PATH", "data/jd_faq_keyword_vocab.json")
    RERANK_MODEL: str = os.getenv("RERANK_MODEL", "gte-rerank-v2")
    RERANK_API_KEY: Optional[str] = os.getenv("RERANK_API_KEY", EMBEDDING_API_KEY)
    RERANK_ENDPOINT: str = os.getenv(
        "RERANK_ENDPOINT",
        "https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank",
    )
    RERANK_TIMEOUT_SECONDS: float = float(os.getenv("RERANK_TIMEOUT_SECONDS", "30"))

    # --- RAG / Observability ---
    LANGSMITH_TRACING: bool = os.getenv("LANGSMITH_TRACING", "false").lower() in {"1", "true", "yes", "on"}
    LANGSMITH_API_KEY: Optional[str] = os.getenv("LANGSMITH_API_KEY")
    LANGSMITH_PROJECT: str = os.getenv("LANGSMITH_PROJECT", "my-project-rag")

    # ── 摘要压缩专用配置（默认复用主链路，可单独配以隔离速率配额）──
    LLM_SUMMARY_MODEL: str = os.getenv("LLM_SUMMARY_MODEL", LLM_MODEL)
    LLM_SUMMARY_API_KEY: Optional[str] = os.getenv("LLM_SUMMARY_API_KEY", OPENAI_API_KEY)
    LLM_SUMMARY_BASE_URL: Optional[str] = os.getenv("LLM_SUMMARY_BASE_URL", OPENAI_BASE_URL)


settings = Settings()
