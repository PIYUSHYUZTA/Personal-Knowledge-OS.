"""
Technical Reasoning Engine for PKOS.
Replaces dual-persona AURA with a single, high-performance technical reasoning system.

This is a unified engine optimized for:
- Computer Science fundamentals
- Software engineering best practices
- System architecture analysis
- Performance optimization recommendations
- Security vulnerability identification
"""

from typing import Optional, List, Tuple
from uuid import UUID
from sqlalchemy.orm import Session
import logging
import os

from app.models import ConversationHistory, PersonaType, User
from app.schemas import SearchResult
from app.services.knowledge_service import KnowledgeService
from app.services.parent_retrieval import ParentDocumentRetriever
from app.services.llm_factory import LLMFactory
import asyncio

logger = logging.getLogger(__name__)


class TechnicalReasoningContext:
    """Context for technical reasoning."""

    def __init__(self, query: str, retrieved_results: List[SearchResult]):
        self.query = query
        self.retrieved_results = retrieved_results
        self.context = None
        self.key_concerns = []
        self.recommended_approach = None
        self.identified_domains = []


class TechnicalReasoningEngine:
    """
    High-performance technical reasoning engine for computer science queries.

    Optimized for:
    - Accurate, precise answers
    - Complete technical details
    - Best practice recommendations
    - Clear architectural guidance
    """

    # Technical reasoning rules and patterns
    TECHNICAL_DOMAINS = {
        "database": [
            "database",
            "query optimization",
            "indexing strategies",
            "normalization",
            "transaction management",
            "sql",
        ],
        "system_design": [
            "scalability",
            "load balancing",
            "caching",
            "replication",
            "partitioning",
        ],
        "security": [
            "security",
            "encryption",
            "authentication",
            "authorization",
            "injection attacks",
            "sql injection",
            "xss",
            "csrf",
        ],
        "performance": [
            "performance",
            "optimize",
            "latency",
            "throughput",
            "memory usage",
            "cpu optimization",
            "profiling",
        ],
        "architecture": [
            "microservices",
            "monolith",
            "serverless",
            "event-driven",
            "middleware",
        ],
    }

    @staticmethod
    def analyze_query(
        db: Session,
        user_id: UUID,
        query: str,
        retrieved_results: List[SearchResult],
    ) -> TechnicalReasoningContext:
        """
        Analyze a technical query and prepare reasoning context.

        Args:
            db: Database session
            user_id: User ID
            query: Technical question
            retrieved_results: Semantically similar chunks from knowledge base

        Returns:
            TechnicalReasoningContext with analysis
        """
        context = TechnicalReasoningContext(query, retrieved_results)

        # Identify technical domain
        query_lower = query.lower()
        context.identified_domains = []

        for domain, keywords in TechnicalReasoningEngine.TECHNICAL_DOMAINS.items():
            if any(keyword in query_lower for keyword in keywords):
                context.identified_domains.append(domain)

        # Determine if query requires live context from knowledge base
        context.requires_knowledge_base = len(retrieved_results) > 0

        # Identify key concerns from query
        if "why" in query_lower:
            context.key_concerns.append("explanation")
        if "how" in query_lower:
            context.key_concerns.append("implementation")
        if "best" in query_lower or "optimal" in query_lower or "optimize" in query_lower:
            context.key_concerns.append("optimization")
        if "secure" in query_lower or "security" in query_lower:
            context.key_concerns.append("security")
        if "performance" in query_lower or "optimize" in query_lower or "latency" in query_lower:
            context.key_concerns.append("performance")

        logger.info(
            f"Analyzed query: domains={context.identified_domains}, concerns={context.key_concerns}"
        )

        return context

    @staticmethod
    def _llm_enabled() -> bool:
        """An LLM writes the answers only if the user has switched that on."""
        return os.getenv("AURA_ENABLE_LLM_RESPONSES", "false").lower() == "true"

    @staticmethod
    def generate_technical_response(
        context: TechnicalReasoningContext,
        parent_context: Optional[str] = None,
    ) -> Tuple[str, float]:
        """
        Answer a question from the user's notes.

        The answer quotes the matching passages. With AURA_ENABLE_LLM_RESPONSES=true, an
        LLM writes it instead, and the passages are quoted only if the LLM fails.

        Args:
            context: TechnicalReasoningContext from analysis
            parent_context: Matching passages with the text around them, for the LLM

        Returns:
            (answer, confidence). The confidence is the similarity of the best passage,
            or 0 if nothing matches.
        """
        results = context.retrieved_results
        confidence = round(max((r.similarity_score for r in results), default=0.0), 2)

        if TechnicalReasoningEngine._llm_enabled():
            try:
                return TechnicalReasoningEngine._ask_llm(context, parent_context), confidence
            except Exception:
                logger.exception("The LLM gave no answer, quoting the passages instead")

        return TechnicalReasoningEngine._quote_passages(context.query, results), confidence

    @staticmethod
    def _quote_passages(question: str, results: List[SearchResult]) -> str:
        """
        Show the strong matches word for word, with their file names. If none of them seems to
        answer the question, show only the closest passage, with a warning.
        """
        if not results:
            return (
                "I found nothing about this in your notes. "
                "Try other words, or upload a document about it."
            )

        strong = []
        if KnowledgeService.has_answer(question, results):
            strong = [r for r in results if KnowledgeService.is_strong_match(r.similarity_score)]

        if strong:
            parts = ["## From your notes"]
        else:
            parts = [
                "## No clear match in your notes",
                "This passage comes closest, but it may not answer your question.",
            ]

        for result in strong[:3] or results[:1]:
            quote = "\n".join(f"> {line}".rstrip() for line in result.chunk_text.splitlines())
            parts.append(
                f"**{result.file_name}** (similarity {result.similarity_score:.2f})\n\n{quote}"
            )

        return "\n\n".join(parts)

    @staticmethod
    def _ask_llm(
        context: TechnicalReasoningContext,
        parent_context: Optional[str] = None,
    ) -> str:
        """Let the configured LLM write the answer from the matching passages."""
        # Structured prompt for architectural rigor
        system_prompt = (
            "You are AURA (Architectural Unified Reasoning Assistant), a high-end technical expert. "
            "Provide precise, rigorous analysis based ONLY on the provided context. "
            "If the answer is not in the context, use your internal knowledge to provide a general "
            "architectural best practice but clearly state it is not in the user's knowledge base. "
            "Focus on: Scalability, Security, Performance, and Clean Architecture."
        )

        prompt = (
            f"USER QUERY: {context.query}\n\n"
            f"TECHNICAL CONTEXT:\n{parent_context or context.retrieved_results}\n\n"
            "INSTRUCTIONS:\n"
            "1. Analyze the query against the provided context.\n"
            "2. Identify key architectural concerns.\n"
            "3. Propose an optimal technical approach.\n"
            "4. Highlight any security or performance tradeoffs.\n"
            "5. If context is missing, provide industry-standard best practices.\n"
            "\nRESPONSE STRUCTURE:\n"
            "## Technical Analysis\n[Your analysis]\n"
            "### Architectural Approach\n[Details]\n"
            "### Performance & Security\n[Tradeoffs]\n"
        )

        # Inform LLM if grounding context is missing
        if not context.retrieved_results:
            logger.info("No knowledge base context found; generating general technical response via LLM")
            system_prompt += " NOTE: No specific user documents were found. Provide a general technical answer but acknowledge that it is not grounded in the user's specific knowledge base."

        provider = LLMFactory.get_provider()
        try:
            asyncio.get_running_loop()
            raise RuntimeError("Synchronous technical response called from an active event loop")
        except RuntimeError as loop_error:
            if "active event loop" in str(loop_error):
                raise

        llm_response = asyncio.run(provider.generate(
            prompt=prompt,
            system_prompt=system_prompt
        ))
        return llm_response.get("content", str(llm_response))

    @staticmethod
    def save_technical_interaction(
        db: Session,
        user_id: UUID,
        user_query: str,
        reasoning_response: str,
        retrieved_sources: List[SearchResult],
        confidence_score: float,
    ) -> bool:
        """
        Save technical reasoning interaction to conversation history.

        Args:
            db: Database session
            user_id: User ID
            user_query: Original query
            reasoning_response: Generated response
            retrieved_sources: Sources used
            confidence_score: Confidence in response

        Returns:
            True if saved successfully
        """
        try:
            from app.models import AuraState

            # Get or create AURA state (keeping for backward compatibility)
            aura_state = (
                db.query(AuraState).filter(AuraState.user_id == user_id).first()
            )

            if not aura_state:
                aura_state = AuraState(user_id=user_id)
                db.add(aura_state)
                db.flush()

            # Create conversation record
            conversation = ConversationHistory(
                aura_state_id=aura_state.id,
                user_id=user_id,
                user_message=user_query,
                aura_response=reasoning_response,
                persona_used=PersonaType.TECHNICAL,
                retrieved_knowledge_ids=[str(r.chunk_id) for r in retrieved_sources],
                confidence_score=confidence_score,
            )

            db.add(conversation)
            db.commit()

            logger.info("Saved technical interaction to conversation history")
            return True

        except Exception as e:
            logger.error(f"Error saving interaction: {e}")
            db.rollback()
            return False

    @staticmethod
    def process_technical_query(
        db: Session,
        user_id: UUID,
        query: str,
        use_parent_context: bool = True,
        context_range: int = 2,
    ) -> Tuple[str, float]:
        """
        End-to-end technical query processing pipeline.

        Args:
            db: Database session
            user_id: User ID
            query: Technical question
            use_parent_context: Whether to retrieve parent document context
            context_range: Context range for parent retrieval

        Returns:
            (response, confidence)
        """
        try:
            # Step 1: Semantic search
            from app.models import KnowledgeSource

            has_sources = db.query(KnowledgeSource.id).filter(KnowledgeSource.user_id == user_id).first()
            retrieved_results = []
            if has_sources:
                retrieved_results = KnowledgeService.semantic_search(
                    db, user_id, query, top_k=5
                )

            # Step 2: Analyze query and retrieve context
            context = TechnicalReasoningEngine.analyze_query(
                db, user_id, query, retrieved_results
            )

            # Only an LLM needs the text around the passages
            parent_context = None
            if (
                use_parent_context
                and retrieved_results
                and TechnicalReasoningEngine._llm_enabled()
            ):
                results_with_context = ParentDocumentRetriever.semantic_search_with_parent_context(
                    db, user_id, query, context_range=context_range
                )

                if results_with_context:
                    parent_context = ParentDocumentRetriever.build_rag_context(
                        results_with_context
                    )

            # Step 3: Generate technical response
            response, confidence = TechnicalReasoningEngine.generate_technical_response(
                context, parent_context
            )

            # Step 4: Save interaction
            TechnicalReasoningEngine.save_technical_interaction(
                db, user_id, query, response, retrieved_results, confidence
            )

            return response, confidence

        except Exception as e:
            logger.error(f"Error processing technical query: {e}")
            return "Error processing your query. Please try again.", 0.0
