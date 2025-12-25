"""
Unit tests for vector store and embeddings.
"""

import pytest


class TestVectorStore:
    """Tests for VectorStore."""

    def test_vector_store_initialization(self) -> None:
        """Test vector store initialization."""
        from services.storage.vector_store import VectorStore

        store = VectorStore(embedding_dimension=384)
        assert store.embedding_dimension == 384

    def test_vector_store_default_dimension(self) -> None:
        """Test vector store uses default dimension from settings."""
        from services.storage.vector_store import VectorStore
        from config import settings

        store = VectorStore()
        assert store.embedding_dimension == settings.embedding_dimension


class TestEmbeddingProvider:
    """Tests for embedding providers."""

    def test_mock_provider_initialization(self) -> None:
        """Test mock embedding provider initialization."""
        from services.storage.embeddings import MockEmbeddingProvider

        provider = MockEmbeddingProvider(dimension=384)
        assert provider.dimension == 384

    def test_mock_provider_embed_text(self) -> None:
        """Test mock provider text embedding."""
        from services.storage.embeddings import MockEmbeddingProvider

        provider = MockEmbeddingProvider(dimension=384)
        embedding = provider.embed_text("test text")
        
        assert len(embedding) == 384
        assert all(isinstance(x, float) for x in embedding)

    def test_mock_provider_deterministic(self) -> None:
        """Test that mock provider produces deterministic embeddings."""
        from services.storage.embeddings import MockEmbeddingProvider

        provider = MockEmbeddingProvider(dimension=384)
        
        emb1 = provider.embed_text("test text")
        emb2 = provider.embed_text("test text")
        
        assert emb1 == emb2

    def test_mock_provider_different_texts(self) -> None:
        """Test that different texts produce different embeddings."""
        from services.storage.embeddings import MockEmbeddingProvider

        provider = MockEmbeddingProvider(dimension=384)
        
        emb1 = provider.embed_text("text one")
        emb2 = provider.embed_text("text two")
        
        assert emb1 != emb2

    def test_mock_provider_embed_texts_batch(self) -> None:
        """Test batch embedding."""
        from services.storage.embeddings import MockEmbeddingProvider

        provider = MockEmbeddingProvider(dimension=384)
        texts = ["text one", "text two", "text three"]
        
        embeddings = provider.embed_texts(texts)
        
        assert len(embeddings) == 3
        assert all(len(emb) == 384 for emb in embeddings)


class TestEmbeddingService:
    """Tests for EmbeddingService."""

    def test_service_with_mock_provider(self) -> None:
        """Test embedding service with mock provider."""
        from services.storage.embeddings import EmbeddingService, MockEmbeddingProvider

        provider = MockEmbeddingProvider(dimension=384)
        service = EmbeddingService(provider=provider)
        
        assert service.dimension == 384

    def test_service_embed_text(self) -> None:
        """Test embedding service text embedding."""
        from services.storage.embeddings import get_embedding_service

        service = get_embedding_service(use_mock=True)
        embedding = service.embed_text("test text")
        
        assert len(embedding) > 0

    def test_service_embed_texts(self) -> None:
        """Test embedding service batch embedding."""
        from services.storage.embeddings import get_embedding_service

        service = get_embedding_service(use_mock=True)
        embeddings = service.embed_texts(["text 1", "text 2"])
        
        assert len(embeddings) == 2

    def test_service_embed_query(self) -> None:
        """Test embedding service query embedding."""
        from services.storage.embeddings import get_embedding_service

        service = get_embedding_service(use_mock=True)
        embedding = service.embed_query("search query")
        
        assert len(embedding) > 0


class TestSentenceTransformerEmbeddings:
    """Tests for SentenceTransformer embeddings (requires model)."""

    def test_provider_initialization(self) -> None:
        """Test sentence transformer provider initialization."""
        from services.storage.embeddings import SentenceTransformerEmbeddings

        provider = SentenceTransformerEmbeddings()
        assert provider.model_name is not None
        assert provider.device in ["cpu", "cuda"]

    # Note: Full embedding tests require the model to be downloaded
    # These tests are marked as integration tests

