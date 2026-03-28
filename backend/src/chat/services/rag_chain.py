import psycopg
from psycopg_pool import AsyncConnectionPool
from langchain_postgres import PGVectorStore, PostgresChatMessageHistory
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import RunnableLambda
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain_classic.chains import (
    create_history_aware_retriever,
    create_retrieval_chain,
)
from langchain_classic.chains.combine_documents import create_stuff_documents_chain

from core.vector_store import get_vector_store
from core.db_pool import get_pool


class RagChatBot:
    """Async RAG service. Always instantiate via `await RagChatBot.create()`."""

    def __init__(
        self,
        pool: AsyncConnectionPool,
        vector_store: PGVectorStore,
        llm: ChatGroq,
    ):
        # No async operations here all async setup is done in create().
        self.pool = pool
        self.vector_store = vector_store
        self.retriever = vector_store.as_retriever(search_kwargs={"k": 5})
        self.llm = llm

    @classmethod
    async def create(
        cls,
        model_name: str = "llama-3.3-70b-versatile",
        temperature: float = 0.2,
    ) -> "RagChatBot":
        """Async factory — the only correct way to instantiate RagChatBot.

        We need a classmethod factory because __init__ cannot be async,
        but PGVectorStore.create() and acreate_tables() must be awaited.
        """
        vector_store = await get_vector_store()
        pool = await get_pool()

        # Create chat history table once at startup
        async with pool.connection() as conn:
            await PostgresChatMessageHistory.acreate_tables(
                conn, "chat_message_history"
            )

        llm = ChatGroq(model=model_name, temperature=temperature)
        return cls(pool, vector_store, llm)

    def _build_chain(self, conn: psycopg.AsyncConnection):
        """Build the RAG chain with a connection scoped to one request.

        The chain is rebuilt per-request so the history factory closure
        captures a fresh connection each time. The chain itself is cheap
        to build — it's just assembling prompt templates and LLM references,
        no I/O.
        """
        # prompt to create a history aware prompt
        rephrase_prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "Given a chat history and the latest user question, "
                    "formulate a standalone question. Do NOT answer it, just rewrite it.",
                ),
                MessagesPlaceholder("chat_history"),
                ("human", "{input}"),
            ]
        )

        # Coerce AIMessage → str before the retriever embeds the query.
        # create_history_aware_retriever can pass an AIMessage (not a plain
        # string) to the retriever when rephrasing. Google's embedding API
        # rejects anything that isn't a string, causing a 500.
        _safe_retriever = (
            RunnableLambda(lambda x: x.content if hasattr(x, "content") else str(x))
            | self.retriever
        )

        # this history_aware_retriever will send the repharase prompt to the llm,
        # then take the response and run it through our retriever
        history_aware_retriever = create_history_aware_retriever(
            self.llm, _safe_retriever, rephrase_prompt
        )

        # system prompt
        qa_prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are 'Higg AI', a legal copilot for Ethiopian FinTechs. "
                    "Answer ONLY using the context below.\n\nContext: {context}",
                ),
                MessagesPlaceholder("chat_history"),
                ("human", "{input}"),
            ]
        )

        # chain to query the llm for a answer
        question_answer_chain = create_stuff_documents_chain(self.llm, qa_prompt)

        # chain to use the history_aware_retriever to get the history-aware prompt,
        # then send it to an llm using qa chain & get the response.
        rag_chain = create_retrieval_chain(
            history_aware_retriever, question_answer_chain
        )

        # The factory closure captures `conn` — this connection is owned by
        # ask() and will be returned to the pool in ask()'s finally block.
        def _get_session_history(session_id: str) -> PostgresChatMessageHistory:
            return PostgresChatMessageHistory(
                "chat_message_history",
                session_id,
                async_connection=conn,
            )

        return RunnableWithMessageHistory(
            rag_chain,
            _get_session_history,
            input_messages_key="input",
            history_messages_key="chat_history",
            output_messages_key="answer",
        )

    async def ask(self, question: str, session_id: str) -> str:
        conn = await self.pool.getconn()
        await conn.set_autocommit(True)
        try:
            chain = self._build_chain(conn)
            response = await chain.ainvoke(
                {"input": question},
                config={"configurable": {"session_id": session_id}},
            )
            return response
        except Exception:
            import traceback

            traceback.print_exc()
            raise
        finally:
            await self.pool.putconn(conn)
