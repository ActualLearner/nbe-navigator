import re
from psycopg_pool import AsyncConnectionPool
from langchain_postgres import PGVectorStore
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, AIMessage, BaseMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import RunnableLambda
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
        """Async factory — the only correct way to instantiate RagChatBot."""
        vector_store = await get_vector_store()
        pool = await get_pool()
        llm = ChatGroq(model=model_name, temperature=temperature)
        return cls(pool, vector_store, llm)

    @staticmethod
    def build_history(messages: list) -> list[BaseMessage]:
        """Convert a queryset of ChatMessage rows into LangChain message objects.

        Called by the view before passing history into ask().
        """
        result = []
        for msg in messages:
            if msg.role == "human":
                result.append(HumanMessage(content=msg.content))
            else:
                result.append(AIMessage(content=msg.content))
        return result

    def _build_chain(self, is_new_session: bool = False):
        """Build the RAG chain. No longer scoped to a connection or session —
        history is injected directly as a list of messages."""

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
        _safe_retriever = (
            RunnableLambda(lambda x: x.content if hasattr(x, "content") else str(x))
            | self.retriever
        )

        history_aware_retriever = create_history_aware_retriever(
            self.llm, _safe_retriever, rephrase_prompt
        )

        system_message = (
            "You are 'Higg AI', a legal copilot for Ethiopian FinTechs. "
            "Answer ONLY using the context below.\n\nContext: {context}"
        )

        if is_new_session:
            system_message += (
                "\n\nAt the very end of your response, on a new line, add a 4-7 word title "
                "for this conversation inside <n></n> tags.\n\n"
                "The title must include specific keywords or phrases from the user's message. "
                "Preserve important wording instead of generalizing.\n\n"
                "Avoid generic summaries. Do not rewrite into broad topics—keep it tied to the "
                "exact phrasing and details of this request.\n\n"
                "Reflect the user's intent (e.g. debugging, setup, comparison).\n\n"
                "Include at least one concrete technical term, number, or constraint from the user's message.\n\n"
                "Example: <n>Docker ECS Exit Code 137 Crash</n>"
            )

        qa_prompt = ChatPromptTemplate.from_messages(
            [
                ("system", system_message),
                MessagesPlaceholder("chat_history"),
                ("human", "{input}"),
            ]
        )

        question_answer_chain = create_stuff_documents_chain(self.llm, qa_prompt)

        return create_retrieval_chain(history_aware_retriever, question_answer_chain)

    async def ask(
        self, question: str, history: list[BaseMessage]
    ) -> tuple[str, str | None]:
        """Run the RAG chain with the given question and pre-fetched history.

        Args:
            question: The user's current message.
            history: LangChain message objects built via build_history().

        Returns:
            The AI's answer string.
        """
        is_new_session = len(history) == 0
        chain = self._build_chain(is_new_session)
        response = await chain.ainvoke(
            {"input": question, "chat_history": history},
        )

        answer: str = response["answer"]

        session_name: str | None = None
        if is_new_session:
            match = re.search(r"<n>(.*?)</n>", answer, re.IGNORECASE)
            if match:
                session_name = match.group(1).strip()
                answer = re.sub(
                    r"\s*<n>.*?</n>", "", answer, flags=re.IGNORECASE
                ).strip()

        return answer, session_name
