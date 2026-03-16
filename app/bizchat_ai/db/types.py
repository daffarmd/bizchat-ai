from sqlalchemy import JSON
from pgvector.sqlalchemy import Vector

EMBEDDING_DIMENSIONS = 3072
EmbeddingType = Vector(EMBEDDING_DIMENSIONS).with_variant(JSON(), "sqlite")

