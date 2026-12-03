"""
FORTRESS — Simulation / Judge Mode (no hardware required)

Runs the full FORTRESS flow end to end with NO camera, microphone, Wi-Fi or
sensors — so the system can be demonstrated anywhere, and so a demo never dies
on stage when a device fails. Every step is driven in software and narrated by
the real NEXUS brain (nexus_brain.py), exactly as it would be live.

    python fortress_simulation.py            # the normal successful unlock
    python fortress_simulation.py --intruder # an intrusion + data backup
    python fortress_simulation.py --all      # both, plus vibration + anomalies

Nothing here touches disk, the network or any key. It is safe to run as a
backup demo if the live hardware demo fails.
"""

import sys
import time

try:
    from config import CONFIG
except Exception:
    class _C:
        PIN = "2580"
        DEMO_CARD_ID = "FRT-V001"
        DEMO_CARD_OWNER = "VISHNU VARDHAN"
        MAX_LAYER_FAILURES = 3
        SIMULATION_STEP_SECONDS = 1.2
        SEQUENCE_SYMBOLS = "?@#&*%$!+=<>~^"
        SEQUENCE_LENGTH = 6
    CONFIG = _C()

from nexus_brain import NexusBrain


# A simulated FORTRESS state, same shape the HUD uses.
SIM_STATE = {
    "FACE VERIFICATION": "PENDING",
    "PALM VERIFICATION": "LOCKED",
    "PHONE PIN": "LOCKED",
    "CARD VERIFICATION": "LOCKED",
    "VAULT": "LOCKED",
}

BRAIN = NexusBrain(state_provider=lambda: SIM_STATE, use_online=False)

PACE = getattr(CONFIG, "SIMULATION_STEP_SECONDS", 1.0)


def line(text=""):
    print(text)


def step(title):
    line()
    line("=" * 62)
    line(f"  {title}")
    line("=" * 62)
    time.sleep(PACE * 0.4)


def nexus(layer, result, extra=""):
    """Narrate like the live HUD, and log for anomaly detection."""
    BRAIN.note_access(layer, result)
    print("   NEXUS >", BRAIN.narrate(layer, result, extra))
    time.sleep(PACE * 0.5)


def ask(q):
    print(f"   YOU   > {q}")
    print(f"   NEXUS > {BRAIN.ask_offline(q)}")
    time.sleep(PACE * 0.4)


# ------------------------------------------------------------------
# Scenario 1: the authorized owner unlocks the vault
# ------------------------------------------------------------------

def scenario_success():
    step("SCENARIO 1 — AUTHORIZED ACCESS")
    ask("NEXUS, what's the status?")

    print("\n-- Layer 1: FACE --")
    SIM_STATE["FACE VERIFICATION"] = "SCANNING"
    nexus("FACE", "SCANNING")
    SIM_STATE["FACE VERIFICATION"] = "PASSED"
    SIM_STATE["PALM VERIFICATION"] = "READY"
    nexus("FACE", "VERIFIED")

    print("\n-- Layer 2: PALM --")
    SIM_STATE["PALM VERIFICATION"] = "SCANNING"
    nexus("PALM", "SCANNING")
    SIM_STATE["PALM VERIFICATION"] = "PASSED"
    SIM_STATE["PHONE PIN"] = "READY"
    nexus("PALM", "VERIFIED")

    print("\n-- Layer 3: PHONE PIN --")
    print(f"   (owner enters {CONFIG.PIN})")
    SIM_STATE["PHONE PIN"] = "PASSED"
    SIM_STATE["CARD VERIFICATION"] = "PENDING"
    nexus("PHONE PIN", "VERIFIED")

    print("\n-- Layer 4: CARD (QR) --")
    SIM_STATE["CARD VERIFICATION"] = "SCANNING"
    nexus("CARD", "SCANNING")
    print(f"   (card {CONFIG.DEMO_CARD_ID} matched enrolled list)")
    SIM_STATE["CARD VERIFICATION"] = "PASSED"
    nexus("CARD", "VERIFIED")

    print("\n-- Hidden layer: MEMORY GHOST --")
    import random
    seq = "".join(random.choice(CONFIG.SEQUENCE_SYMBOLS) for _ in range(CONFIG.SEQUENCE_LENGTH))
    print(f"   Laptop flashes for 3s:  {'  '.join(seq)}")
    print("   Phone shows 6 empty boxes. The owner does NOT type them.")
    print('   Owner says the secret phrase out loud.')
    SIM_STATE["VAULT"] = "AUTHORIZED"
    nexus("VAULT", "AUTHORIZED")
    ask("Is the vault open?")


# ------------------------------------------------------------------
# Scenario 2: an intruder is detected and data is backed up
# ------------------------------------------------------------------

def scenario_intruder():
    step("SCENARIO 2 — INTRUDER DETECTED")
    # Reset to a point where the intruder is at the PIN (or trying faces).
    SIM_STATE.update({"FACE VERIFICATION": "PASSED", "PALM VERIFICATION": "PASSED",
                      "PHONE PIN": "READY", "CARD VERIFICATION": "LOCKED", "VAULT": "LOCKED"})
    print("   Face and palm passed; intruder now guesses the PIN.\n")

    for attempt in range(1, CONFIG.MAX_LAYER_FAILURES + 1):
        wrong = ["1111", "4321", "9999"][(attempt - 1) % 3]
        print(f"   Attempt {attempt}: PIN {wrong}")
        SIM_STATE["PHONE PIN"] = "FAILED"
        nexus("PHONE PIN", "FAILED", "wrong PIN")
        if attempt >= CONFIG.MAX_LAYER_FAILURES:
            print()
            print("   >>> THREAT: repeated PHONE PIN failures")
            nexus("BACKUP", "BACKED UP")
            print("       protected_data zipped -> fortress_backups/")
            print("       originals moved to the Recycle Bin")
            print("       alert emailed to the owner (if configured)")
            print("       the phone still shows only 'INVALID PHONE PIN'")

    print("\n-- NEXUS anomaly brain --")
    for note in BRAIN.anomalies():
        print("   !", note)


# ------------------------------------------------------------------
# Scenario 3: physical tamper (vibration) + explainable denials
# ------------------------------------------------------------------

def scenario_extras():
    step("SCENARIO 3 — PHYSICAL TAMPER + EXPLAINABLE DENIALS")
    print("-- Vibration sensor detects forced entry --")
    nexus("VIBRATION", "THREAT", "level 870")
    print("       full intrusion response triggered (backup + lockdown)\n")

    print("-- NEXUS explains exactly why a layer was denied --")
    print("   ", BRAIN.explain_denial("FACE VERIFICATION", "spoof"))
    print("   ", BRAIN.explain_denial("PALM VERIFICATION", "mismatch"))
    print("   ", BRAIN.explain_denial("PHONE PIN", "wrong"))

    print("\n-- NEXUS answers questions offline (no internet, no key) --")
    for q in ["what can you do?", "how do you reason about a problem?",
              "which layer is next?"]:
        ask(q)


def banner():
    line("#" * 62)
    line("#  FORTRESS — SIMULATION / JUDGE MODE  (no hardware needed)   #")
    line("#  " + BRAIN.status().ljust(56) + "#")
    line("#" * 62)


def main():
    args = set(a.lower() for a in sys.argv[1:])
    banner()
    if "--intruder" in args:
        scenario_intruder()
    elif "--all" in args:
        scenario_success()
        scenario_intruder()
        scenario_extras()
    else:
        scenario_success()
    line()
    line("Simulation complete. The same flow runs live with the real")
    line("camera, sensors and phone — this mode needs none of them.")


if __name__ == "__main__":
    main()
