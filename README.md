# FORTRESS — Security Intelligence System

A five-layer physical-access security system with an on-device AI (**NEXUS**).
Access to the vault requires passing every layer **in order**; an intruder is
detected, the protected data is backed up and hidden, and the owner is alerted.
NEXUS runs **fully offline** — no cloud, no API key — and narrates the defense
live.

> One-line pitch: *multi-factor physical security with a private, on-device AI,
> a hidden ordered layer (Memory Ghost), a duress path, and automatic data
> protection on intrusion.*

---

## Quick start

```bash
# 1. Set up (creates a venv and installs everything)
./setup.sh            # Windows: setup.bat

# 2. See the whole system work WITHOUT any hardware (safe backup demo)
python fortress_simulation.py            # authorized unlock
python fortress_simulation.py --intruder # intrusion + data backup
python fortress_simulation.py --all      # everything, narrated by NEXUS

# 3. Run the real system (needs a webcam, a phone on the same Wi-Fi)
python FORTRESS_PHONE_i_think_fina.py    # phone controller  (terminal 1)
python FORTRESS_NEXUS.py                 # laptop HUD + AI   (terminal 2)
# On the phone, open  http://<LAPTOP-WIFI-IP>:5001
```

All settings live in **`config.py`** (PIN, thresholds, ports, paths, secret
phrase). NEXUS's own AI is **`nexus_brain.py`** — offline-first, online-optional.

---

## Architecture

```
        ┌──────────────┐        Wi-Fi / HTTP        ┌───────────────────────────┐
        │   PHONE       │  ───────────────────────►  │  CONTROLLER (Flask :5001) │
        │  web UI       │   /face_request, /password │  FORTRESS_PHONE_*.py       │
        │  (buttons,    │ ◄───────────────────────   │  - holds the live state    │
        │   PIN, boxes) │        state JSON          │  - intrusion backup        │
        └──────────────┘                            │  - vibration endpoint      │
                                                     └────────────┬──────────────┘
                                                        127.0.0.1 │  polls /state
                                                                  ▼
   ┌──────────┐  ┌──────────┐  ┌──────────┐        ┌───────────────────────────┐
   │ Webcam    │  │ Mic/      │  │ Vibration │        │  LAPTOP HUD + NEXUS AI    │
   │ (face,    │─►│ Speaker   │─►│ sensor    │──HTTP─►│  FORTRESS_NEXUS.py         │
   │  palm,QR) │  │ (voice)   │  │ (ESP32)   │        │  - runs the scans          │
   └──────────┘  └──────────┘  └──────────┘        │  - nexus_brain (offline AI)│
                                                     │  - live narration          │
                                                     └───────────────────────────┘

   Verification order:  FACE ─► PALM ─► PHONE PIN ─► CARD(QR) ─► MEMORY GHOST ─► VAULT
```

- **Controller** (`FORTRESS_PHONE_i_think_fina.py`): Flask server, serves the
  phone page, holds the authoritative state, runs the intrusion backup, and
  receives vibration-sensor readings. Security decisions are enforced here in
  deterministic code — never by the AI.
- **HUD** (`FORTRESS_NEXUS.py`): the laptop screen. Opens the webcam for each
  scan, runs NEXUS, narrates the defense, shows alerts.
- **NEXUS brain** (`nexus_brain.py`): on-device AI. Offline by default; uses a
  local Ollama / Gemini / OpenAI backend only if one is configured.

---

## The layers

| # | Layer | How | Where it runs |
|---|-------|-----|---------------|
| 1 | **Face** | YuNet detect + MiniFASNet anti-spoof + SFace identity | laptop webcam |
| 2 | **Palm** | palmprint (ORB + Competitive Code), hand found by MediaPipe | laptop webcam |
| 3 | **Phone PIN** | 4-digit PIN on the phone | phone |
| 4 | **Card (QR)** | decode + match `fortress_enrolled_cards.json` | laptop webcam |
| 5 | **Memory Ghost** | 6 symbols flash 3s on the laptop; phone shows boxes. Typing them is **always rejected** — only the spoken secret phrase unlocks | laptop + voice |

A **duress / Ghost Protocol** path and a **vibration sensor** (physical tamper)
feed the same intrusion response.

---

## Wiring — vibration sensor (SW-420 → ESP32)

```
   SW-420 module            ESP32
   ┌──────────┐            ┌──────────┐
   │ VCC ─────┼────────────┤ 3V3      │
   │ GND ─────┼────────────┤ GND      │
   │ DO  ─────┼────────────┤ GPIO 27  │  digital trigger (set by the pot)
   │ AO  ─────┼────────────┤ GPIO 34  │  analog level (ADC, input-only)
   └──────────┘            └──────────┘
                                │ Wi-Fi
                                ▼
                 POST http://<laptop-ip>:5001/vibration
                 { "level": 0..1023, "triggered": true|false }
```

Firmware: **`fortress_vibration_esp32.ino`** (set Wi-Fi + laptop IP, flash).
Tune the pot so `DO` only fires on a real knock. The controller decides the
threat threshold (`VIBRATION_THRESHOLD` in `config.py`).

---

## Intrusion response (fail-secure)

Triggered by: 3 failures in a row on one layer, 5 across all layers, the Memory
Ghost symbols typed on the phone, or a vibration threat. On trigger:

1. `protected_data/` is zipped into `fortress_backups/` (checked complete),
2. the originals are moved to the **Recycle Bin** (restorable, nothing deleted),
3. an alert + the backup is **emailed** to the owner (if `email_config.json` is set),
4. the laptop HUD turns **red** (ALERT / HIGH threat) and NEXUS logs it,
5. the phone shows **only** the normal "denied" message — the intruder learns nothing.

Every failure path **locks** (fail-secure), never opens.

---

## Privacy & ethics

- **On-device only.** Face/palm templates and the PIN stay on the laptop; the
  AI runs locally. No biometric data leaves the box in normal operation.
- **Encrypted-at-rest / deletable** (roadmap): enrollment files can be removed
  to revoke a user; store them on an encrypted volume for deployment.
- **Consent:** everyone enrolled is enrolled knowingly. FORTRESS does **not**
  covertly photograph people.
- The intrusion email sends the *owner's own* protected data to the *owner*.

---

## Threat model

**Defends against**
- Credential guessing (PIN brute force → lockout + backup)
- Replay / spoofing of the face (MiniFASNet anti-spoof)
- Showing the wrong person / palm / card (identity + enrollment checks)
- Shoulder-surfing the final symbols (typing them is always rejected)
- Forced entry / tampering (vibration sensor → threat)
- Intruder reaching the data (moved to Recycle Bin + off-box email)

**Out of scope (stated honestly)**
- A determined attacker with physical disassembly and chip-off data extraction
- Nation-state / supply-chain attacks
- A webcam good enough for true vein biometrics (we read palm *lines*, not veins)

---

## Results / metrics  (fill in from your own testing)

| Metric | Target | Measured |
|--------|--------|----------|
| Face accuracy — genuine accept (FRR) | ≥ 95% | ___ / ___ |
| Face — impostor reject (FAR) | ≥ 99% | ___ / ___ |
| Palm — genuine accept | ≥ 90% | ___ / ___ |
| Palm — impostor reject | ≥ 95% | ___ / ___ |
| End-to-end unlock time (all layers) | < 60 s | ___ s |
| Vibration false-alarm rate | < 1 / hour idle | ___ |
| Intrusion lockout — backup fired | 100% on 3 fails | ___ / ___ |

> Method: test each biometric N times with the enrolled user and M times with
> others; record accept/reject. Time the full unlock. Leave the vibration
> sensor idle and count false alarms per hour. Record every intrusion drill.

---

## Repository map

```
config.py                       single source of truth for all settings
nexus_brain.py                  NEXUS's own AI (offline-first, online-optional)
fortress_simulation.py          no-hardware judge mode (python fortress_simulation.py)
FORTRESS_PHONE_i_think_fina.py  phone controller (Flask :5001) + intrusion backup + vibration
FORTRESS_NEXUS.py               laptop HUD (self-contained: face, palm, QR, voice, AI)
FORTRESS_PALM_SCAN.py           standalone palm enrol/verify (python FORTRESS_PALM_SCAN.py)
fortress_enrolled_cards.json    accepted card ids -> owners (edit for your cards)
fortress_vibration_esp32.ino    ESP32 firmware for the vibration sensor
requirements.txt / setup.sh     dependencies and one-command setup
NEXUS_KNOWLEDGE*.txt            NEXUS knowledge base (loaded by the brain)
```

Everything is under Git — commit and push so nothing is lost on a reset.
