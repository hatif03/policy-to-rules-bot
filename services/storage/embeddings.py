"""
Embedding generation service using local models or API.
Supports multiple embedding providers for flexibility.
"""

from abc import ABC, abstractmethod
from typing import Any

from config import settings, get_logger

logger = get_logger(__name__)


class EmbeddingProvider(ABC):
    """Abstract base class for embedding providers."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Get the embedding dimension."""
        pass

    @abstractmethod
    def embed_text(self, text: str) -> list[float]:
        """
        Generate embedding for a single text.

        Args:
            text: Input text

        Returns:
            Embedding vector
        """
        pass

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """
        Generate embeddings for multiple texts.

        Args:
            texts: List of input texts

        Returns:
            List of embedding vectors
        """
        pass

    def embed_query(self, query: str) -> list[float]:
        """
        Generate embedding for a query (may use different model/prefix).

        Args:
            query: Query text

        Returns:
            Query embedding vector
        """
        # Default implementation uses the same as text embedding
        return self.embed_text(query)


class SentenceTransformerEmbeddings(EmbeddingProvider):
    """
    Embedding provider using sentence-transformers for local inference.
    Efficient and privacy-preserving as no data leaves the system.
    """

    def __init__(
        self,
        model_name: str | None = None,
        device: str = "cpu",
    ) -> None:
        """
        Initialize the sentence-transformers embedding provider.

        Args:
            model_name: Model name (defaults to settings)
            device: Device to run model on (cpu, cuda)
        """
        self.model_name = model_name or settings.embedding_model
        self.device = device
        self._model = None
        self._dimension: int | None = None

    def _load_model(self) -> Any:
        """Lazily load the model."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                logger.info(
                    "Loading embedding model",
                    model=self.model_name,
                    device=self.device,
                )
                self._model = SentenceTransformer(self.model_name, device=self.device)
                self._dimension = self._model.get_sentence_embedding_dimension()
                logger.info(
                    "Embedding model loaded",
                    model=self.model_name,
                    dimension=self._dimension,
                )
            except Exception as e:
                logger.error("Failed to load embedding model", error=str(e))
                raise

        return self._model

    @property
    def dimension(self) -> int:
        """Get the embedding dimension."""
        if self._dimension is None:
            self._load_model()
        return self._dimension or settings.embedding_dimension

    def embed_text(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        model = self._load_model()
        embedding = model.encode(text, convert_to_numpy=True)
        return embedding.tolist()

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts."""
        if not texts:
            return []

        model = self._load_model()
        embeddings = model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
        return [emb.tolist() for emb in embeddings]

    def is_available(self) -> bool:
        """Check if the embedding model is available."""
        try:
            self._load_model()
            return True
        except Exception:
            return False


class MockEmbeddingProvider(EmbeddingProvider):
    """
    Mock embedding provider for testing.
    Generates random embeddings of the correct dimension.
    """

    def __init__(self, dimension: int = 384) -> None:
        """Initialize mock provider with specified dimension."""
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_text(self, text: str) -> list[float]:
        """Generate a deterministic mock embedding based on text hash."""
        import hashlib

        # Use hash of text to create reproducible "embeddings"
        hash_bytes = hashlib.sha256(text.encode()).digest()
        # Create dimension-sized list from hash
        embedding = []
        for i in range(self._dimension):
            byte_idx = i % len(hash_bytes)
            # Normalize to [-1, 1] range
            value = (hash_bytes[byte_idx] - 128) / 128.0
            embedding.append(value)
        return embedding

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate mock embeddings for multiple texts."""
        return [self.embed_text(text) for text in texts]


class EmbeddingService:
    """
    High-level embedding service with provider management.
    """

    def __init__(self, provider: EmbeddingProvider | None = None) -> None:
        """
        Initialize the embedding service.

        Args:
            provider: Optional custom provider (defaults to SentenceTransformer)
        """
        self._provider = provider

    @property
    def provider(self) -> EmbeddingProvider:
        """Get the embedding provider."""
        if self._provider is None:
            # Default to sentence-transformers
            self._provider = SentenceTransformerEmbeddings()
        return self._provider

    @property
    def dimension(self) -> int:
        """Get the embedding dimension."""
        return self.provider.dimension

    def embed_text(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        return self.provider.embed_text(text)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts."""
        return self.provider.embed_texts(texts)

    def embed_query(self, query: str) -> list[float]:
        """Generate embedding for a query."""
        return self.provider.embed_query(query)

    def embed_chunks(
        self,
        chunks: list[Any],  # DocumentChunk
        batch_size: int = 32,
    ) -> list[list[float]]:
        """
        Generate embeddings for document chunks.

        Args:
            chunks: List of DocumentChunk objects
            batch_size: Batch size for processing

        Returns:
            List of embedding vectors
        """
        texts = [chunk.content for chunk in chunks]

        # Process in batches
        all_embeddings = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            embeddings = self.provider.embed_texts(batch)
            all_embeddings.extend(embeddings)

        return all_embeddings


# Global embedding service instance
_embedding_service: EmbeddingService | None = None


def get_embedding_service(use_mock: bool = False) -> EmbeddingService:
    """
    Get the global embedding service instance.

    Args:
        use_mock: If True, use mock provider for testing

    Returns:
        EmbeddingService instance
    """
    global _embedding_service

    if use_mock:
        return EmbeddingService(provider=MockEmbeddingProvider())

    if _embedding_service is None:
        _embedding_service = EmbeddingService()

    return _embedding_service

