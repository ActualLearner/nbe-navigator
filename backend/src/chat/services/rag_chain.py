import re
from langchain_postgres import PGVectorStore
from langchain_groq import ChatGroq
from langchain_core.messages import BaseMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import RunnableLambda
from langchain_classic.chains import (
    create_history_aware_retriever,
    create_retrieval_chain,
)
from langchain_classic.chains.combine_documents import create_stuff_documents_chain

from core.vector_store import get_vector_store


class RagChatBot:
    """Async RAG service. Always instantiate via `await RagChatBot.create()`."""

    def __init__(self, vector_store: PGVectorStore, llm: ChatGroq):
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
        llm = ChatGroq(model=model_name, temperature=temperature)
        return cls(vector_store, llm)

    def _build_chain(self, is_new_session: bool = False):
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
        chain = self._build_chain(is_new_session=len(history) == 0)
        response = await chain.ainvoke({"input": question, "chat_history": history})

        answer: str = response["answer"]
        session_name: str | None = None

        if len(history) == 0:
            match = re.search(r"<n>(.*?)</n>", answer, re.IGNORECASE)
            if match:
                session_name = match.group(1).strip()
                answer = re.sub(
                    r"\s*<n>.*?</n>", "", answer, flags=re.IGNORECASE
                ).strip()

        return answer, session_name
