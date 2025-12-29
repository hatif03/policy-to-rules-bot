"""
Contextual compression service for filtering irrelevant content.
Based on RAG_Techniques-main contextual compression approach.
"""

from typing import Any

from langchain.retrievers.document_compressors import LLMChainExtractor
from langchain_core.documents import Document

from config import get_logger
from services.llm.factory import get_llm_provider
from services.document.chunker import DocumentChunk

logger = get_logger(__name__)


class ContextualCompressor:
    """
    Contextual compression service using LLM to filter irrelevant content.
    
    Uses an LLM to extract only the relevant parts of chunks based on a query,
    reducing noise and improving the quality of retrieved context.
    """

    def __init__(
        self,
        llm_provider: Any | None = None,
    ) -> None:
        """
        Initialize the contextual compressor.

        Args:
            llm_provider: LLM provider instance (if None, will get from factory)
        """
        self.llm_provider = llm_provider
        self._compressor: LLMChainExtractor | None = None

    def _get_compressor(self) -> LLMChainExtractor:
        """Get or create the LLM chain extractor."""
        if self._compressor is None:
            if self.llm_provider is None:
                self.llm_provider = get_llm_provider()
            
            # Create a LangChain-compatible LLM wrapper
            from langchain_core.language_models import BaseLanguageModel
            
            # For now, we'll use a simple approach
            # In a full implementation, we'd wrap our LLM provider
            # For this implementation, we'll create a basic compressor
            # that uses our LLM provider's completion method
            
            logger.info("Initializing contextual compressor")
            
            # Create a custom compressor that uses our LLM provider
            class CustomLLMExtractor:
                """Custom extractor using our LLM provider."""
                
                def __init__(self, llm_provider: Any):
                    self.llm_provider = llm_provider
                
                async def acompress_documents(
                    self,
                    documents: list[Document],
                    query: str,
                ) -> list[Document]:
                    """Compress documents based on query."""
                    compressed = []
                    for doc in documents:
                        compressed_content = await self._extract_relevant(
                            doc.page_content,
                            query,
                        )
                        if compressed_content:
                            compressed.append(
                                Document(
                                    page_content=compressed_content,
                                    metadata=doc.metadata,
                                )
                            )
                    return compressed
                
                async def _extract_relevant(
                    self,
                    content: str,
                    query: str,
                ) -> str:
                    """Extract relevant parts of content for query."""
                    prompt = f"""Given the following query and document, extract only the parts of the document that are relevant to the query.

Query: {query}

Document:
{content}

Extract only the relevant parts. If nothing is relevant, return an empty string."""
                    
                    try:
                        from services.llm.provider import LLMMessage
                        
                        messages = [
                            LLMMessage(role="system", content="You are a helpful assistant that extracts relevant information from documents."),
                            LLMMessage(role="user", content=prompt),
                        ]
                        
                        response = await self.llm_provider.complete(
                            messages=messages,
                            temperature=0.0,
                            max_tokens=2000,
                        )
                        
                        return response.content.strip()
                    except Exception as e:
                        logger.warning(
                            "Compression failed for document",
                            error=str(e),
                        )
                        # Return original content if compression fails
                        return content
            
            self._compressor = CustomLLMExtractor(self.llm_provider)
            
        return self._compressor

    async def compress_chunks(
        self,
        query: str,
        chunks: list[DocumentChunk],
    ) -> list[DocumentChunk]:
        """
        Compress chunks to extract only query-relevant content.

        Args:
            query: Query text
            chunks: List of chunks to compress

        Returns:
            List of compressed chunks (may be fewer than input)
        """
        if not chunks:
            return []

        try:
            compressor = self._get_compressor()
            
            # Convert chunks to LangChain documents
            langchain_docs = [
                Document(
                    page_content=chunk.content,
                    metadata={
                        "chunk_index": chunk.chunk_index,
                        "chunk_type": chunk.chunk_type,
                        **chunk.metadata,
                    },
                )
                for chunk in chunks
            ]
            
            # Compress documents
            compressed_docs = await compressor.acompress_documents(
                langchain_docs,
                query,
            )
            
            # Convert back to DocumentChunk objects
            compressed_chunks: list[DocumentChunk] = []
            for doc in compressed_docs:
                # Find original chunk by index
                original_chunk = next(
                    (c for c in chunks if c.chunk_index == doc.metadata.get("chunk_index")),
                    None,
                )
                
                if original_chunk and doc.page_content.strip():
                    # Create compressed chunk with same anchor but new content
                    compressed_chunk = DocumentChunk(
                        content=doc.page_content,
                        anchor=original_chunk.anchor,
                        chunk_index=original_chunk.chunk_index,
                        chunk_type=original_chunk.chunk_type,
                        token_count=self._estimate_tokens(doc.page_content),
                        metadata={
                            **original_chunk.metadata,
                            "compressed": True,
                            "original_length": len(original_chunk.content),
                            "compressed_length": len(doc.page_content),
                        },
                    )
                    compressed_chunks.append(compressed_chunk)
            
            logger.debug(
                "Chunks compressed",
                query_length=len(query),
                original_chunks=len(chunks),
                compressed_chunks=len(compressed_chunks),
                compression_ratio=round(
                    sum(len(c.content) for c in compressed_chunks) / 
                    sum(len(c.content) for c in chunks) if chunks else 1.0,
                    2
                ),
            )
            
            return compressed_chunks
            
        except Exception as e:
            logger.exception(
                "Compression failed, returning original chunks",
                error=str(e),
            )
            return chunks

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count."""
        return len(text) // 4



