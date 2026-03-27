import os
import psycopg2
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_postgres import PGVectorStore, PostgresChatMessageHistory
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain_classic.chains import (
    create_history_aware_retriever,
    create_retrieval_chain,
)
from langchain_classic.chains.combine_documents import create_stuff_documents_chain


class RagChatBot:
    """Service class to handle RAG Logic."""

    def __init__(self, model_name="llama-3.3-70b-versatile", temperature=0.2):
        self.embeddings = GoogleGenerativeAIEmbeddings(
            model="models/text-embedding-004"
        )
        self.db_url = os.environ.get("DATABASE_URL")
        self.conn = psycopg2.connect(self.db_url)
        print(self.conn)

        self.vector_store = PGVectorStore(
            embeddings=self.embeddings,
            collection_name="nbe_directives_v2",
            connection=self.db_url,
            use_jsonb=True,
        )
        self.retriever = self.vector_store.as_retriever(search_kwargs={"k": 5})

        self.llm = ChatGroq(model=model_name, temperature=temperature)

        self.chain = self._build_chain()

    def _get_session_history(self, session_id: str):
        """Fetches/Saves history directly to Postgres automatically."""
        return PostgresChatMessageHistory(
            "chat_message_history",
            session_id,
            sync_connection=self.conn,
        )

    def _build_chain(self):
        """Constructs the History-Aware RAG Pipeline."""

        # reformulate prompt
        rephrase_prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "Given a chat history and the latest user question, formulate a standalone question. Do NOT answer it, just rewrite it.",
                ),
                MessagesPlaceholder("chat_history"),
                ("human", "{input}"),
            ]
        )

        # This intercepts the user's question, rewrites it using history, THEN searches pgvector
        history_aware_retriever = create_history_aware_retriever(
            self.llm, self.retriever, rephrase_prompt
        )

        qa_prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are 'Higg AI', a legal copilot for Ethiopian FinTechs. Answer ONLY using the context below.\n\nContext: {context}",
                ),
                MessagesPlaceholder("chat_history"),
                ("human", "{input}"),
            ]
        )
        question_answer_chain = create_stuff_documents_chain(self.llm, qa_prompt)

        rag_chain = create_retrieval_chain(
            history_aware_retriever, question_answer_chain
        )

        return RunnableWithMessageHistory(
            rag_chain,
            self._get_session_history,
            input_messages_key="input",
            history_messages_key="chat_history",
            output_messages_key="answer",
        )

    def ask(self, question: str, session_id: str) -> str:
        """The main entry point for the Django View."""
        try:
            response = self.chain.invoke(
                {"input": question}, config={"configurable": {"session_id": session_id}}
            )
            return response
        except Exception as e:
            print(e)
            raise e

    def close(self):
        if self.conn:
            self.conn.close()
