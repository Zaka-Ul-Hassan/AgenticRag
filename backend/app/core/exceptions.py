"""Application-level errors shared across service and API boundaries.
Provider failures are raised here so routes can translate them consistently.
"""


class LLMProviderError(Exception):
    """Raised when a configured model provider cannot complete a request."""


class QdrantConfigurationError(Exception):
    """Raised when required Qdrant connection or collection settings are missing."""


class RerankingConfigurationError(Exception):
    """Raised when the reranker is missing required configuration."""


class RerankingProviderError(Exception):
    """Raised when OpenRouter cannot complete or validate a rerank request."""


class DocumentExtractionError(Exception):
    """Raised when an uploaded document cannot be safely extracted."""


class UnsupportedDocumentTypeError(DocumentExtractionError):
    """Raised when a requested document type is not supported for extraction."""
