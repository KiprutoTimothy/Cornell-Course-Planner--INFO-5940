"""In-memory caches (LC-4)."""

from collections import OrderedDict


class LruCache[K, V]:
    """Least-recently-used cache bounded by ``capacity``."""

    def __init__(self, capacity: int) -> None:
        self._capacity = capacity
        self._items: OrderedDict[K, V] = OrderedDict()

    def get(self, key: K) -> V | None:
        """Return the value and mark it most recently used, or None if absent."""
        if key not in self._items:
            return None
        self._items.move_to_end(key)
        return self._items[key]

    def put(self, key: K, value: V) -> None:
        """Insert or update ``key``, evicting the least recently used entry if full."""
        self._items[key] = value
        self._items.move_to_end(key)
        while len(self._items) > self._capacity:
            self._items.popitem(last=False)

    def clear(self) -> None:
        """Remove all entries."""
        self._items.clear()

    def __len__(self) -> int:
        return len(self._items)


class SessionCache[V]:
    """Per-session key/value store; sessions never see each other's entries."""

    def __init__(self) -> None:
        self._sessions: dict[str, dict[str, V]] = {}

    def get(self, session_id: str, key: str) -> V | None:
        """Return the session's value for ``key``, or None."""
        return self._sessions.get(session_id, {}).get(key)

    def put(self, session_id: str, key: str, value: V) -> None:
        """Store ``value`` under ``key`` for the session."""
        self._sessions.setdefault(session_id, {})[key] = value

    def clear_session(self, session_id: str) -> None:
        """Drop everything stored for one session."""
        self._sessions.pop(session_id, None)

    def clear(self) -> None:
        """Drop all sessions."""
        self._sessions.clear()
