"""
FORTRESS — single source of truth for all settings.

Every tunable lives here so there is one place to change the PIN, the
thresholds, the ports, the secret phrase, the file paths, etc. New code
imports from this module; the older standalone scripts are being migrated to
read it too.

    from config import CONFIG
    CONFIG.PIN            # "2580"
    CONFIG.CONTROLLER_URL # "http://127.0.0.1:5001"
"""

import os
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))


@dataclass
class FortressConfig:
    # -- identity / access ----------------------------------------
    PIN: str = "2580"                      # phone PIN (layer 3)
    SECRET_PHRASE_WORDS: tuple = ("pancreas",)   # spoken phrase unlocks the vault
    DEMO_CARD_ID: str = "FRT-V001"
    DEMO_CARD_OWNER: str = "VISHNU VARDHAN"

    # -- network ---------------------------------------------------
    CONTROLLER_HOST: str = "0.0.0.0"       # bind address for the Flask controller
    CONTROLLER_PORT: int = 5001
    CONTROLLER_URL: str = "http://127.0.0.1:5001"   # how the HUD reaches it

    # -- files / folders ------------------------------------------
    PROTECTED_DATA_DIR: str = field(default_factory=lambda: os.path.join(HERE, "protected_data"))
    BACKUP_DIR: str = field(default_factory=lambda: os.path.join(HERE, "fortress_backups"))
    ENROLLED_CARDS_FILE: str = field(default_factory=lambda: os.path.join(HERE, "fortress_enrolled_cards.json"))
    PALM_ENROLLMENT_FILE: str = field(default_factory=lambda: os.path.join(HERE, "fortress_palm_scan_enrollment.npz"))

    # -- intrusion backup -----------------------------------------
    MAX_LAYER_FAILURES: int = 3            # same layer failing in a row
    MAX_TOTAL_FAILURES: int = 5            # across all layers
    BACKUP_COOLDOWN_SECONDS: int = 30
    RECYCLE_ORIGINALS: bool = True

    # -- face verification ----------------------------------------
    FACE_IDENTITY_THRESHOLD: float = 0.363
    FACE_REAL_THRESHOLD: float = 0.45      # MiniFASNet "real" score
    FACE_MISMATCH_SECONDS: int = 8

    # -- palm verification ----------------------------------------
    PALM_MIN_CODE_DISTANCE: float = 0.32
    PALM_MAX_CODE_DISTANCE: float = 0.42
    PALM_SAMPLE_AGREEMENT: float = 0.6     # 3 of 5 enrolled scans
    PALM_REQUIRED_CONSECUTIVE: int = 5
    PALM_MISMATCH_SECONDS: int = 8

    # -- vibration sensor -----------------------------------------
    VIBRATION_THRESHOLD: int = 600
    VIBRATION_SUSTAIN: int = 2
    VIBRATION_COOLDOWN: int = 15

    # -- final sequence (Memory Ghost) ----------------------------
    SEQUENCE_SYMBOLS: str = "?@#&*%$!+=<>~^"
    SEQUENCE_LENGTH: int = 6
    SEQUENCE_FLASH_MS: int = 3000

    # -- AI brain --------------------------------------------------
    USE_ONLINE_AI: bool = True             # offline always on; online if available

    # -- demo / judge mode ----------------------------------------
    SIMULATION_STEP_SECONDS: float = 1.2   # pacing for the no-hardware demo


CONFIG = FortressConfig()
