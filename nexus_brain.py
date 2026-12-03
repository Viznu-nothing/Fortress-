"""
NEXUS BRAIN — FORTRESS's own AI (offline-first, online-optional)

Why this exists
---------------
NEXUS used to depend on a cloud model (Gemini). On demo day the shared AI
servers get busy, keys get rejected, Wi-Fi drops — and the assistant dies on
stage. This module makes NEXUS *our own* intelligence:

  * OFFLINE brain (always on, no key, no internet): answers from the live
    FORTRESS state and the NEXUS knowledge files, explains every denial,
    narrates the defense live, and flags anomalies in the access log.
  * ONLINE brain (optional): if (and only if) a provider is configured, it is
    used for richer open conversation. If it is missing, slow, rate-limited or
    rejected, NEXUS silently falls back to the offline brain. It never blocks.

Public API
----------
    brain = NexusBrain(state_provider=lambda: state, events_provider=lambda: events)
    brain.ask("what's the status?")        -> str   (online if available, else offline)
    brain.ask_offline("...")               -> str   (force the local brain)
    brain.narrate(layer, result, extra)    -> str   (one line of live narration)
    brain.explain_denial(layer, reason)    -> str   (why a layer failed)
    brain.note_access(layer, result)       -> None  (feed the anomaly log)
    brain.anomalies()                      -> list[str]

No third-party packages are required for the offline brain. The online brain
uses whatever is installed (google-genai, openai, or a local Ollama server);
all imports are lazy and optional.

Run `python nexus_brain.py` for a short offline self-test.
"""

import os
import re
import glob
import time
import math
from datetime import datetime

CURRENT_FOLDER = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------------------
# Knowledge: load every NEXUS_KNOWLEDGE*.txt once, split into passages.
# ------------------------------------------------------------------

def load_knowledge_passages():
    """Return a list of (heading, text) passages from the knowledge files."""
    passages = []
    for folder in (CURRENT_FOLDER, os.path.join(CURRENT_FOLDER, "NEXUS")):
        for path in sorted(glob.glob(os.path.join(folder, "NEXUS_KNOWLEDGE*.txt"))):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    raw = f.read()
            except Exception:
                continue
            heading = os.path.basename(path)
            for block in re.split(r"\n\s*\n", raw):
                block = block.strip()
                if not block:
                    continue
                first = block.splitlines()[0].strip()
                if first.startswith("#"):
                    heading = first.lstrip("#").strip()
                passages.append((heading, block))
        if passages:
            break
    return passages


_WORD = re.compile(r"[a-z0-9]+")


def _tokens(text):
    return _WORD.findall(text.lower())


_STOP = set(_tokens(
    "the a an and or of to is are be it this that what which how why when who "
    "do does can could should would will with for from in on at as if not no yes "
    "i you we they me my your our their nexus fortress please tell show"
))


# ------------------------------------------------------------------
# Offline brain
# ------------------------------------------------------------------

class OfflineBrain:
    """Rule + retrieval answering over live state and the knowledge files.

    Deterministic, instant, and always available. This is the real security
    answer layer: it never claims a stage passed unless the live state says so.
    """

    LAYER_ALIASES = {
        "face": "FACE VERIFICATION",
        "palm": "PALM VERIFICATION",
        "pin": "PHONE PIN",
        "password": "PHONE PIN",
        "phone": "PHONE PIN",
        "card": "CARD VERIFICATION",
        "qr": "CARD VERIFICATION",
    }

    DENIAL_REASONS = {
        ("FACE VERIFICATION", "spoof"): "a photo or screen was detected instead of a live face",
        ("FACE VERIFICATION", "mismatch"): "the live face did not match the enrolled identity",
        ("FACE VERIFICATION", "two faces"): "more than one face was in view",
        ("FACE VERIFICATION", "cancelled"): "the scan was cancelled before a result",
        ("PALM VERIFICATION", "mismatch"): "the palm lines did not match the enrolled palm",
        ("PALM VERIFICATION", "cancelled"): "the palm scan was cancelled before a result",
        ("PHONE PIN", "wrong"): "the PIN entered did not match",
        ("CARD VERIFICATION", "mismatch"): "the card could not be verified",
    }

    def __init__(self, state_provider=None, events_provider=None):
        self._state_provider = state_provider or (lambda: {})
        self._events_provider = events_provider or (lambda: [])
        self.passages = load_knowledge_passages()
        # Precompute token sets for retrieval.
        self._passage_tokens = [set(_tokens(text)) - _STOP for _, text in self.passages]

    # -- helpers -----------------------------------------------------

    def _state(self):
        try:
            return dict(self._state_provider() or {})
        except Exception:
            return {}

    @staticmethod
    def _is_done(value):
        return str(value).upper() in ("PASSED", "VERIFIED", "AUTHORIZED")

    def _layer_states(self, state):
        return [
            ("face", "FACE VERIFICATION", state.get("FACE VERIFICATION", state.get("face", "LOCKED"))),
            ("palm", "PALM VERIFICATION", state.get("PALM VERIFICATION", state.get("palm", "LOCKED"))),
            ("phone PIN", "PHONE PIN", state.get("PHONE PIN", state.get("password", "LOCKED"))),
            ("card", "CARD VERIFICATION", state.get("CARD VERIFICATION", state.get("security_code", "LOCKED"))),
        ]

    # -- retrieval over the knowledge ------------------------------

    def recall(self, query, top_k=1):
        """Best knowledge passage(s) for a query, or [] if nothing is relevant."""
        q = set(_tokens(query)) - _STOP
        if not q or not self.passages:
            return []
        scored = []
        for i, toks in enumerate(self._passage_tokens):
            if not toks:
                continue
            overlap = len(q & toks)
            if overlap:
                # Favour passages that cover more of the query, lightly
                # normalised by passage length so long modules don't dominate.
                score = overlap / (1.0 + math.log(1 + len(toks)))
                scored.append((score, i))
        scored.sort(reverse=True)
        return [self.passages[i] for _, i in scored[:top_k]]

    def _knowledge_sentence(self, query):
        hits = self.recall(query, top_k=1)
        if not hits:
            return None
        _, text = hits[0]
        # Return the sentence in the passage that best matches the query.
        q = set(_tokens(query)) - _STOP
        sentences = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text))
        best, best_score = None, 0
        for s in sentences:
            score = len(q & (set(_tokens(s)) - _STOP))
            if score > best_score and len(s) > 20:
                best, best_score = s, score
        return (best or sentences[0]).strip() if sentences else None

    # -- the main offline answer -----------------------------------

    def answer(self, message):
        msg = (message or "").lower().strip()
        state = self._state()
        layers = self._layer_states(state)
        vault = str(state.get("VAULT", state.get("vault", "LOCKED"))).upper()

        if not msg:
            return "NEXUS online. Ask about the FORTRESS status or any verification layer."

        # Greetings / identity
        if any(w in msg for w in ("hello", "hi ", "hey", "good morning", "good evening", "good afternoon")) or msg in ("hi", "hey"):
            return "NEXUS online. FORTRESS security intelligence system active."
        if any(p in msg for p in ("who are you", "what are you", "your name", "what is nexus")):
            return ("I am NEXUS, the intelligence layer of FORTRESS. I monitor four verification "
                    "layers and the vault, explain every decision, and run fully on this device.")
        if "help" in msg or "what can you" in msg:
            return ("Ask me the current status, how any layer is doing (face, palm, PIN, card), "
                    "whether the vault is open, or why access was denied.")

        # Vault / access
        if any(w in msg for w in ("vault", "unlock", "access", "open", "authorise", "authorize")):
            if vault == "AUTHORIZED":
                return "The vault is authorized. All verification layers have passed."
            pending = [name for _, name, s in layers if not self._is_done(s)]
            if not pending:
                return "All four layers are verified. The vault is awaiting final authorization."
            short = {"FACE VERIFICATION": "face", "PALM VERIFICATION": "palm",
                     "PHONE PIN": "the phone PIN", "CARD VERIFICATION": "the card"}[pending[0]]
            return f"The vault is locked. {short.capitalize()} verification is still required."

        # Why denied / failed
        if any(w in msg for w in ("denied", "fail", "failed", "rejected", "blocked")) or "why" in msg:
            failed = [(name, s) for _, name, s in layers if str(s).upper() in ("FAILED", "DENIED")]
            if failed:
                name, _ = failed[0]
                return self.explain_denial(name)
            # A denial question with nothing failed: say so plainly.
            if any(w in msg for w in ("denied", "fail", "failed", "rejected", "blocked")):
                return "No verification layer is currently failed. The system is secure."
            # A bare "why ...": answer from knowledge if possible.
            sentence = self._knowledge_sentence(message)
            if sentence:
                return sentence
            return "No verification layer is currently failed. The system is secure."

        # Status / progress / what's next
        if any(w in msg for w in ("status", "state", "progress", "next", "stage", "left", "remaining", "pending", "where")):
            done = [name for _, name, s in layers if self._is_done(s)]
            pending = [(label, name, s) for label, name, s in layers if not self._is_done(s)]
            if not pending:
                tail = "Vault authorized." if vault == "AUTHORIZED" else "Awaiting final authorization."
                return "All four layers are verified. " + tail
            nxt = pending[0]
            done_text = ", ".join(n.split()[0].lower() for n in done) if done else "none"
            return f"Completed: {done_text}. Next step: {nxt[0]} verification ({nxt[2]})."

        # Specific layer
        for alias, name in self.LAYER_ALIASES.items():
            if re.search(rf"\b{alias}\b", msg):
                value = next((s for _, n, s in layers if n == name), "LOCKED")
                return f"{name.title()} is {value}."

        # Fall back to knowledge retrieval for general questions.
        sentence = self._knowledge_sentence(message)
        if sentence:
            return sentence

        return ("I can report the FORTRESS status and the verification layers, and explain any "
                "denial. For that question I have no confirmed information.")

    # -- explainable denials ---------------------------------------

    def explain_denial(self, layer_name, reason_key=None):
        """A clear, specific reason a layer was denied."""
        layer_name = layer_name.upper()
        if reason_key:
            text = self.DENIAL_REASONS.get((layer_name, reason_key.lower()))
            if text:
                return f"{layer_name.title()} was denied: {text}."
        # Fall back to the most informative known reason for that layer.
        for (ln, _), text in self.DENIAL_REASONS.items():
            if ln == layer_name:
                return f"{layer_name.title()} was denied: {text}."
        return f"{layer_name.title()} was denied."

    # -- live threat narration -------------------------------------

    def narrate(self, layer, result, extra=""):
        """One spoken line describing a security event as it happens."""
        layer = (layer or "").upper()
        result = (result or "").upper()
        label = {
            "FACE": "Face", "FACE VERIFICATION": "Face",
            "PALM": "Palm", "PALM VERIFICATION": "Palm",
            "PHONE PIN": "Phone PIN", "PIN": "Phone PIN", "PASSWORD": "Phone PIN",
            "CARD": "Card", "CARD VERIFICATION": "Card", "QR": "Card",
            "VIBRATION": "Vibration sensor", "VAULT": "Vault",
            "SEQUENCE": "Final sequence", "BACKUP": "Data backup",
        }.get(layer, layer.title())

        if result in ("VERIFIED", "PASSED", "SUCCESS", "OK"):
            return f"{label} verified."
        if result in ("SCANNING", "ACTIVE", "STARTED"):
            return f"{label} scanning."
        if result in ("FAILED", "DENIED", "MISMATCH"):
            tail = f" ({extra})" if extra else ""
            return f"{label} not recognised{tail}. Holding secure."
        if result in ("THREAT", "INTRUSION"):
            tail = f" ({extra})" if extra else ""
            return f"Threat detected{tail}. Locking down and backing up."
        if result in ("AUTHORIZED",):
            return "All layers cleared. Access authorized."
        if result in ("BACKED UP", "BACKUP"):
            return "Protected data secured and backed up."
        tail = f" {extra}" if extra else ""
        return f"{label}: {result.title()}.{tail}".strip()

    # -- simple anomaly detection ----------------------------------

    def analyse_log(self, log):
        """Flag unusual patterns in an access log.

        log: list of dicts like {"time": datetime|str, "layer": str, "result": str}.
        Returns a list of short human-readable anomaly notes (possibly empty).
        No training, no libraries — just robust, explainable heuristics.
        """
        notes = []
        if not log:
            return notes

        def hour_of(entry):
            t = entry.get("time")
            if isinstance(t, datetime):
                return t.hour
            if isinstance(t, str):
                m = re.match(r"(\d{1,2}):", t.strip())
                if m:
                    return int(m.group(1)) % 24
            return None

        # 1) Access at an unusual hour (midnight..5am) relative to history.
        last = log[-1]
        h = hour_of(last)
        if h is not None and 0 <= h <= 5:
            notes.append(f"Access attempt at {h:02d}:00 — outside normal hours.")

        # 2) A burst of failures in the recent window.
        recent = log[-8:]
        fails = sum(1 for e in recent if str(e.get("result", "")).upper() in ("FAILED", "DENIED", "MISMATCH"))
        if fails >= 3:
            notes.append(f"{fails} failed attempts in the last {len(recent)} events — possible intrusion.")

        # 3) Same layer failing repeatedly in a row.
        streak_layer, streak = None, 0
        best_layer, best = None, 0
        for e in log:
            if str(e.get("result", "")).upper() in ("FAILED", "DENIED", "MISMATCH"):
                if e.get("layer") == streak_layer:
                    streak += 1
                else:
                    streak_layer, streak = e.get("layer"), 1
                if streak > best:
                    best_layer, best = streak_layer, streak
            else:
                streak_layer, streak = None, 0
        if best >= 3 and best_layer:
            notes.append(f"{best_layer} failed {best} times in a row — being targeted.")

        return notes


# ------------------------------------------------------------------
# Online brain (optional): auto-detects a provider, never required.
# ------------------------------------------------------------------

class OnlineBrain:
    """Thin wrapper over whatever online model is configured. Optional.

    Detects, in order: Ollama (local, free), then a Gemini key, then an
    OpenAI key. ask() raises if nothing is configured or the call fails, so
    the NexusBrain can fall back to offline.
    """

    def __init__(self):
        self.backend = None
        self._model = None

    def available(self):
        return self.detect() is not None

    def detect(self):
        if self.backend:
            return self.backend
        # 1) Local Ollama (no key, private, immune to shared-server load).
        if self._ollama_models():
            self.backend = "ollama"
            return self.backend
        # 2) Gemini key file / env.
        if self._read_key(("gemini_key.txt", "GEMINI_API_KEY.txt"),
                          ("GEMINI_API_KEY", "GOOGLE_API_KEY"), r"AIza[0-9A-Za-z_\-]{35}"):
            self.backend = "gemini"
            return self.backend
        # 3) OpenAI key file / env.
        if self._read_key(("openai_key.txt",), ("OPENAI_API_KEY",), r"sk-[A-Za-z0-9_\-]{20,}"):
            self.backend = "openai"
            return self.backend
        return None

    # -- key / server discovery ------------------------------------

    @staticmethod
    def _read_key(filenames, env_names, pattern):
        for name in filenames:
            path = os.path.join(CURRENT_FOLDER, name)
            if os.path.isfile(path):
                try:
                    raw = open(path, "r", encoding="utf-8-sig").read()
                except Exception:
                    continue
                m = re.search(pattern, raw)
                if m:
                    return m.group(0)
        for env in env_names:
            v = os.environ.get(env)
            if v:
                m = re.search(pattern, v)
                if m:
                    return m.group(0)
        return None

    def _ollama_url(self):
        return (os.environ.get("OLLAMA_URL") or "http://localhost:11434").rstrip("/")

    def _ollama_models(self):
        try:
            import requests
            r = requests.get(self._ollama_url() + "/api/tags", timeout=2)
            r.raise_for_status()
            return [m.get("name") for m in r.json().get("models", []) if m.get("name")]
        except Exception:
            return []

    # -- the call --------------------------------------------------

    def ask(self, prompt, max_tokens=300, timeout=30):
        backend = self.detect()
        if backend == "ollama":
            return self._ask_ollama(prompt, max_tokens, timeout)
        if backend == "gemini":
            return self._ask_gemini(prompt, max_tokens, timeout)
        if backend == "openai":
            return self._ask_openai(prompt, max_tokens, timeout)
        raise RuntimeError("no online model configured")

    def _ask_ollama(self, prompt, max_tokens, timeout):
        import requests
        models = self._ollama_models()
        if not self._model:
            self._model = next((m for m in models if "llama" in m.lower()), models[0])
        r = requests.post(self._ollama_url() + "/api/generate",
                          json={"model": self._model, "prompt": prompt, "stream": False,
                                "options": {"num_predict": max_tokens, "temperature": 0.4}},
                          timeout=timeout)
        r.raise_for_status()
        return (r.json().get("response") or "").strip()

    def _ask_gemini(self, prompt, max_tokens, timeout):
        from google import genai
        from google.genai import types as gt
        key = self._read_key(("gemini_key.txt", "GEMINI_API_KEY.txt"),
                             ("GEMINI_API_KEY", "GOOGLE_API_KEY"), r"AIza[0-9A-Za-z_\-]{35}")
        client = genai.Client(api_key=key)
        for model in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"):
            try:
                resp = client.models.generate_content(
                    model=model, contents=prompt,
                    config=gt.GenerateContentConfig(max_output_tokens=max_tokens, temperature=0.4))
                return (resp.text or "").strip()
            except Exception:
                continue
        raise RuntimeError("gemini call failed")

    def _ask_openai(self, prompt, max_tokens, timeout):
        import requests
        key = self._read_key(("openai_key.txt",), ("OPENAI_API_KEY",), r"sk-[A-Za-z0-9_\-]{20,}")
        r = requests.post("https://api.openai.com/v1/chat/completions",
                          headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                          json={"model": "gpt-4o-mini",
                                "messages": [{"role": "user", "content": prompt}],
                                "max_tokens": max_tokens, "temperature": 0.4},
                          timeout=timeout)
        r.raise_for_status()
        return (r.json()["choices"][0]["message"]["content"] or "").strip()


# ------------------------------------------------------------------
# NexusBrain: offline-first, online-optional, with a shared log.
# ------------------------------------------------------------------

class NexusBrain:
    def __init__(self, state_provider=None, events_provider=None,
                 knowledge_text="", use_online=True):
        self.offline = OfflineBrain(state_provider, events_provider)
        self.online = OnlineBrain() if use_online else None
        self.knowledge_text = knowledge_text or "\n\n".join(t for _, t in self.offline.passages)
        self.access_log = []          # list of {"time", "layer", "result"}
        self._online_ok = None        # None=unknown, True/False=last result

    # -- conversation ----------------------------------------------

    def ask(self, message):
        """Answer a question. Uses the online model when available, otherwise
        the offline brain. Security facts always come from live state."""
        # Status / layer / vault / why questions are answered from live state
        # even when online — NEXUS must never hallucinate a security result.
        offline_answer = self.offline.answer(message)
        if self._is_factual_security_question(message):
            return offline_answer

        if self.online is not None:
            try:
                prompt = self._build_prompt(message)
                answer = self.online.ask(prompt)
                if answer:
                    self._online_ok = True
                    return answer
            except Exception as exc:
                self._online_ok = False
                print("NEXUS online brain unavailable:", type(exc).__name__, exc)
        return offline_answer

    def ask_offline(self, message):
        return self.offline.answer(message)

    @staticmethod
    def _is_factual_security_question(message):
        msg = (message or "").lower()
        keys = ("status", "state", "progress", "next", "vault", "unlock", "access",
                "denied", "why", "fail", "face", "palm", "pin", "card", "qr", "layer")
        return any(k in msg for k in keys)

    def _build_prompt(self, message):
        state = self.offline._state()
        layers = self.offline._layer_states(state)
        live = "\n".join(f"{name}: {s}" for _, name, s in layers)
        live += f"\nVAULT: {state.get('VAULT', state.get('vault', 'LOCKED'))}"
        recall = self.offline.recall(message, top_k=2)
        context = "\n\n".join(t for _, t in recall)
        return (
            "You are NEXUS, the on-device intelligence of the FORTRESS security system.\n"
            "Answer in 1-3 short sentences. Be precise and professional. Never claim a "
            "verification layer passed unless the LIVE STATE below says so.\n\n"
            f"LIVE FORTRESS STATE:\n{live}\n\n"
            f"RELEVANT KNOWLEDGE:\n{context}\n\n"
            f"QUESTION: {message}\n\nNEXUS:"
        )

    # -- narration + explanations ----------------------------------

    def narrate(self, layer, result, extra=""):
        return self.offline.narrate(layer, result, extra)

    def explain_denial(self, layer, reason_key=None):
        return self.offline.explain_denial(layer, reason_key)

    # -- anomaly log -----------------------------------------------

    def note_access(self, layer, result, when=None):
        self.access_log.append({"time": when or datetime.now(), "layer": layer, "result": result})
        if len(self.access_log) > 500:
            self.access_log = self.access_log[-500:]

    def anomalies(self):
        return self.offline.analyse_log(self.access_log)

    def status(self):
        """One-line description of which brain is active."""
        if self.online is None:
            return "NEXUS AI: offline brain only."
        backend = None
        try:
            backend = self.online.detect()
        except Exception:
            backend = None
        if backend:
            return f"NEXUS AI: offline brain + online ({backend}) when reachable."
        return "NEXUS AI: offline brain (no online model configured)."


# ------------------------------------------------------------------
# Self-test (offline only — no network, no keys needed)
# ------------------------------------------------------------------

if __name__ == "__main__":
    demo_state = {
        "FACE VERIFICATION": "PASSED",
        "PALM VERIFICATION": "PASSED",
        "PHONE PIN": "PENDING",
        "CARD VERIFICATION": "LOCKED",
        "VAULT": "LOCKED",
    }
    brain = NexusBrain(state_provider=lambda: demo_state, use_online=False)
    print("=" * 64)
    print(brain.status())
    print("Knowledge passages loaded:", len(brain.offline.passages))
    print("=" * 64)

    for q in ["hello", "what's the status?", "is the vault open?", "how is the palm?",
              "why was it denied?", "what is nexus?", "how do you reason about a problem?"]:
        print(f"Q: {q}")
        print(f"A: {brain.ask_offline(q)}\n")

    print("-- live narration --")
    print(" ", brain.narrate("FACE", "VERIFIED"))
    print(" ", brain.narrate("PALM", "FAILED", "no match"))
    print(" ", brain.narrate("VIBRATION", "THREAT", "level 870"))
    print(" ", brain.narrate("VAULT", "AUTHORIZED"))

    print("\n-- explainable denial --")
    print(" ", brain.explain_denial("FACE VERIFICATION", "spoof"))
    print(" ", brain.explain_denial("PHONE PIN", "wrong"))

    print("\n-- anomaly detection --")
    brain.note_access("FACE VERIFICATION", "FAILED", "03:11:00")
    brain.note_access("FACE VERIFICATION", "FAILED", "03:11:20")
    brain.note_access("FACE VERIFICATION", "FAILED", "03:11:40")
    for note in brain.anomalies():
        print("  !", note)
