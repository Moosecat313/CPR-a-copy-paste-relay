"""One turn token for a two-way relay between windows "a" and "b": the two directions can never both fire, and a reply is
never read while the app's own copy of the message CPR just sent is still appearing (cooldown + echo check)."""
import time


class TurnError(Exception):
    pass


class TurnGate:
    """Whose turn it is. turn = None: either side may go first; otherwise the role whose reply CPR is waiting for."""

    def __init__(self, cooldown_s=1.5, clock=time.monotonic):
        self.cooldown_s = cooldown_s
        self.clock = clock
        self.turn = None
        self._sent = {}   # role -> dict(at=float, digest=str, sig=None or str)
        self.busy = False

    def begin(self, src, dest):
        """Start a transfer from src to dest. TurnError if one is running, it is not src's turn, or src == dest."""
        if self.busy:
            raise TurnError("a transfer is already running")
        if self.turn not in (None, src):
            raise TurnError(f"not {src}'s turn: CPR is waiting for {self.turn}")
        if src == dest:
            raise TurnError("source and target are the same")
        self.busy = True

    def end(self):
        self.busy = False

    def sent(self, dest, digest, sig=None):
        """CPR sent a message into dest: remember when and what, and wait for dest's reply."""
        self._sent[dest] = dict(at=self.clock(), digest=digest, sig=sig)
        self.turn = dest

    def rebase(self, role, sig):
        """The window's text signature once CPR's own message is on screen (the baseline a reply must differ from)."""
        if role in self._sent:
            self._sent[role]["sig"] = sig

    def cooling(self, role):
        """Seconds still to wait before role may be read after a send (0.0 if never sent or cooled down)."""
        if role not in self._sent:
            return 0.0
        return max(0.0, self._sent[role]["at"] + self.cooldown_s - self.clock())

    def is_echo(self, role, digest):
        """True when digest is the text CPR last sent INTO role: CPR's own message, not a reply."""
        return digest is not None and role in self._sent and digest == self._sent[role]["digest"]

    def reply_seen(self, role, state, sig, digest=None):
        """Has role answered since CPR's last send into it?"""
        if self.cooling(role) > 0:
            return False
        if state == "busy":
            return True
        if role not in self._sent:
            return False
        return sig is not None and sig != self._sent[role]["sig"] and not self.is_echo(role, digest)

    def release(self, role):
        """After role's reply was relayed on, either side may go again."""
        if self.turn == role:
            self.turn = None

    def describe(self):
        return f"turn={self.turn} busy={self.busy}"
