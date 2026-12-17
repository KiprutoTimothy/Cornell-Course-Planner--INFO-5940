"""fastembed adapter (C6): plain lists of floats for Chroma's `upsert` and `query`.

fastembed's `embed` yields numpy arrays from a generator; Chroma needs a sized list.
"""


class FastEmbedder:
    def __init__(self, model_name: str) -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name=model_name)

    def embed(self, documents: list[str]) -> list[list[float]]:
        return [[float(x) for x in vector] for vector in self._model.embed(documents)]
