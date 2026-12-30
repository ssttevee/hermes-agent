"""In-memory reference policy for #180128. Not a runtime permission boundary."""
from dataclasses import dataclass, field
from threading import Lock


@dataclass(frozen=True, eq=False)
class Ticket:
    surface: str
    revision: tuple
    observe: bool


@dataclass(frozen=True, eq=False)
class Grant:
    surface: str
    holder: str
    generation: int
    epoch: int
    private: bool


@dataclass
class Resource:
    generation: int = 0
    epoch: int = 0
    grant: Grant | None = None
    paused: bool = False
    private_pause: bool = False
    pending: set[Ticket] = field(default_factory=set)

    def advance(self):
        self.epoch += 1
        self.pending.clear()


class Authority:
    def __init__(self):
        self.lock = Lock()
        self.routes = {}
        self.resources = {}

    def bind(self, surface, profile, *path):
        # Trusted fixture setup; profiles are provenance, NOT physical identity.
        if not path or not all(path) or not profile or surface in self.routes:
            raise ValueError('invalid route')
        self.routes[surface] = (profile, path)
        self.resources.setdefault(path, Resource())

    def _path(self, surface):
        return self.routes[surface][1]

    def _overlap(self, surface):
        path = self._path(surface)
        for other, state in self.resources.items():
            if path[:len(other)] == other or other[:len(path)] == path:
                yield other, state

    def _revision(self, surface):
        return tuple((p, r.generation, r.epoch) for p, r in self._overlap(surface))

    def _allowed(self, surface, observe=False):
        for _, r in self._overlap(surface):
            if r.paused and (not observe or r.private_pause):
                return False
            if r.grant and (not observe or r.grant.private):
                return False
        return True

    def take(self, surface, holder, private=False):
        with self.lock:
            if not holder or surface not in self.routes or not self._allowed(surface):
                return None
            r = self.resources[self._path(surface)]
            r.advance()
            r.grant = Grant(surface, holder, r.generation, r.epoch, private)
            return r.grant

    def _release(self, grant, interrupted):
        with self.lock:
            if not isinstance(grant, Grant) or grant.surface not in self.routes:
                return False
            r = self.resources[self._path(grant.surface)]
            if r.grant is not grant:
                return False
            r.grant = None
            r.advance()
            if interrupted:
                r.paused = True
                r.private_pause = grant.private
            return not interrupted and self._allowed(grant.surface)

    def done(self, grant):
        return self._release(grant, False)

    def interrupt(self, grant, reason):
        if reason not in ('disconnect', 'timeout'):
            raise ValueError(reason)
        return self._release(grant, True)

    def pause(self, surface):
        with self.lock:
            r = self.resources[self._path(surface)]
            r.paused = True
            r.advance()

    def resume(self, surface):
        # Explicit trusted recovery only. Never clears another resource's hold.
        with self.lock:
            r = self.resources[self._path(surface)]
            r.paused = r.private_pause = False
            r.advance()

    def replace(self, surface):
        with self.lock:
            prefix = self._path(surface)
            for path, r in self.resources.items():
                if path[:len(prefix)] == prefix:
                    r.generation += 1
                    r.grant = None
                    r.advance()

    def prepare(self, surface, observe=False):
        with self.lock:
            if surface not in self.routes or not self._allowed(surface, observe):
                return None
            ticket = Ticket(surface, self._revision(surface), observe)
            self.resources[self._path(surface)].pending.add(ticket)
            return ticket

    def dispatch(self, ticket, sink):
        # The sink is a synchronous test recorder, never device or network I/O.
        with self.lock:
            if not isinstance(ticket, Ticket) or ticket.surface not in self.routes:
                return False
            pending = self.resources[self._path(ticket.surface)].pending
            if ticket not in pending:
                return False
            pending.remove(ticket)
            if ticket.revision != self._revision(ticket.surface) or not self._allowed(ticket.surface, ticket.observe):
                return False
            sink(ticket.surface)
            return True
