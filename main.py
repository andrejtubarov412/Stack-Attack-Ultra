"""
Stack Attack Ultra — production-ready version
Optimized for Android / Google Play
Kivy 2.x compatible

Improvements over original:
- Responsive layout (dp/sp, no hard-coded 480×800)
- Main menu + How to Play + Settings + Achievements
- Proper Android back-button handling
- Cleaner state machine for jump / move / push
- Limited particle system + redraw only when needed
- Robust JSON save with versioning
- Volume control, vibration toggle (via plyer if available)
- Bilingual (RU / EN)
- Daily reward, more achievements & skins
- Better first-run tutorial
- Error handling & graceful degradation
"""

from __future__ import annotations

import json
import logging
import math
import os
import random
import struct
import sys
import tempfile
import traceback
from datetime import date, datetime
from functools import wraps
from io import BytesIO
from typing import Any, Callable, Dict, List, Optional, Tuple

from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.window import Window
from kivy.graphics import (
    Color, Ellipse, Line as GLine, PushMatrix, PopMatrix,
    Rectangle, Rotate, RoundedRectangle, Translate, Triangle,
)
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.widget import Widget

# ---------------------------------------------------------------------------
# Logging & safe helpers
# ---------------------------------------------------------------------------
LOG_FILE = "stack_attack_errors.log"

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stderr),
        logging.FileHandler(LOG_FILE, encoding="utf-8", delay=True),
    ],
)
log = logging.getLogger("StackAttack")


def safe_call(default: Any = None, label: str = ""):
    """Decorator: never crash the game; log and return default on error."""
    def decorator(fn: Callable):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except Exception:
                log.exception("Error in %s%s", fn.__qualname__, f" ({label})" if label else "")
                return default
        return wrapper
    return decorator


def safe_exec(fn: Callable, *args, default: Any = None, label: str = "", **kwargs) -> Any:
    """Call fn safely; log traceback and return default on failure."""
    try:
        return fn(*args, **kwargs)
    except Exception:
        log.exception("Error in %s", label or getattr(fn, "__qualname__", repr(fn)))
        return default


# Optional Android helpers
try:
    from plyer import vibrator
    HAS_VIBRATOR = True
except Exception:
    HAS_VIBRATOR = False
    log.debug("plyer.vibrator not available")

# ---------------------------------------------------------------------------
# Constants & configuration
# ---------------------------------------------------------------------------
APP_VERSION = "1.1.0"
SAVE_VERSION = 2
DATA_FILE = "stack_attack_data.json"

GRID_W = 12
GRID_H = 15
CELL = 40  # logical size; scaled at runtime

COLOR_BG_TOP = (0.10, 0.10, 0.18, 1)
COLOR_BG_BOTTOM = (0.04, 0.04, 0.09, 1)
COLOR_UI = (1, 1, 1, 1)
COLOR_GOLD = (1.0, 0.85, 0.15, 1)
COLOR_ACCENT = (0.25, 0.65, 1.0, 1)

# ---------------------------------------------------------------------------
# Localization
# ---------------------------------------------------------------------------
LANG = {
    "ru": {
        "score": "ОЧКИ",
        "best": "РЕКОРД",
        "coins": "МОНЕТЫ",
        "play": "▶  ИГРАТЬ",
        "how_to": "❓  КАК ИГРАТЬ",
        "shop": "🎨  МАГАЗИН",
        "achievements": "🏆  ДОСТИЖЕНИЯ",
        "settings": "⚙  НАСТРОЙКИ",
        "about": "ℹ  О ИГРЕ",
        "exit": "ВЫХОД",
        "pause": "ПАУЗА",
        "resume": "▶  ПРОДОЛЖИТЬ",
        "restart": "🔄  ИГРАТЬ СНОВА",
        "game_over": "ИГРА ОКОНЧЕНА",
        "sound": "Звук",
        "vibration": "Вибрация",
        "language": "Язык",
        "volume": "Громкость",
        "back": "НАЗАД",
        "close": "ЗАКРЫТЬ",
        "buy": "КУПИТЬ",
        "equip": "НАДЕТЬ",
        "equipped": "НАДЕТО",
        "owned": "Куплено",
        "not_enough": "Мало монет",
        "bought": "Куплено!",
        "daily": "Ежедневная награда",
        "claim": "ЗАБРАТЬ",
        "how_title": "КАК ИГРАТЬ",
        "how_text": (
            "• Ящики падают сверху.\n"
            "• Двигайся влево / вправо, прыгай (двойной прыжок).\n"
            "• Толкай ящики, чтобы собирать линии.\n"
            "• Собери полную горизонтальную линию — получи очки.\n"
            "• Собирай бонусы: щит, заморозка, ×2, бомба, магнит.\n"
            "• Не дай ящику упасть на тебя!\n"
            "• Первые 3 секунды — защита."
        ),
        "about_text": (
            f"Stack Attack Ultra v{APP_VERSION}\n\n"
            "Казуальный стекер с прыжками и толканием ящиков.\n"
            "Сделано с ❤️ на Kivy.\n\n"
            "Спасибо, что играете!"
        ),
    },
    "en": {
        "score": "SCORE",
        "best": "BEST",
        "coins": "COINS",
        "play": "▶  PLAY",
        "how_to": "❓  HOW TO PLAY",
        "shop": "🎨  SHOP",
        "achievements": "🏆  ACHIEVEMENTS",
        "settings": "⚙  SETTINGS",
        "about": "ℹ  ABOUT",
        "exit": "EXIT",
        "pause": "PAUSE",
        "resume": "▶  RESUME",
        "restart": "🔄  PLAY AGAIN",
        "game_over": "GAME OVER",
        "sound": "Sound",
        "vibration": "Vibration",
        "language": "Language",
        "volume": "Volume",
        "back": "BACK",
        "close": "CLOSE",
        "buy": "BUY",
        "equip": "EQUIP",
        "equipped": "EQUIPPED",
        "owned": "Owned",
        "not_enough": "Not enough coins",
        "bought": "Bought!",
        "daily": "Daily Reward",
        "claim": "CLAIM",
        "how_title": "HOW TO PLAY",
        "how_text": (
            "• Boxes fall from the top.\n"
            "• Move left/right, jump (double jump).\n"
            "• Push boxes to clear full lines.\n"
            "• Clear a full horizontal line for points.\n"
            "• Collect power-ups: shield, freeze, ×2, bomb, magnet.\n"
            "• Don't let a box land on you!\n"
            "• First 3 seconds you are protected."
        ),
        "about_text": (
            f"Stack Attack Ultra v{APP_VERSION}\n\n"
            "Casual stacker with jumping & box pushing.\n"
            "Made with ❤️ using Kivy.\n\n"
            "Thanks for playing!"
        ),
    },
}


def t(key: str) -> str:
    lang = App.get_running_app().lang if App.get_running_app() else "ru"
    return LANG.get(lang, LANG["ru"]).get(key, key)


# ---------------------------------------------------------------------------
# Sound system (procedural WAV, with temp-file fallback)
# ---------------------------------------------------------------------------
class SoundSystem:
    def __init__(self):
        self.sounds: Dict[str, object] = {}
        self.enabled = True
        self.volume = 0.7
        self._temp_files: List[str] = []
        self._generate_all()

    def _create_wav(self, samples: List[float], vol: float = 0.5):
        if not self.enabled:
            return None
        samples = [max(-1.0, min(1.0, s * vol)) for s in samples]
        samples_int = [int(s * 32767) for s in samples]
        n = len(samples_int)
        try:
            header = struct.pack(
                "<4sI4s4sIHHIIHH4sI",
                b"RIFF", 36 + n * 2, b"WAVE", b"fmt ",
                16, 1, 1, 22050, 44100, 2, 16, b"data", n * 2,
            )
            data = struct.pack(f"<{n}h", *samples_int)
            # Prefer BytesIO; fallback to temp file (more reliable on Android)
            try:
                buf = BytesIO(header + data)
                buf.seek(0)
                sound = SoundLoader.load(buf)
                if sound:
                    sound.volume = self.volume
                    return sound
            except Exception:
                pass
            fd, path = tempfile.mkstemp(suffix=".wav")
            os.close(fd)
            with open(path, "wb") as f:
                f.write(header + data)
            self._temp_files.append(path)
            sound = SoundLoader.load(path)
            if sound:
                sound.volume = self.volume
            return sound
        except Exception:
            return None

    def _tone(self, freq: float, dur: float, wave: str = "square") -> List[float]:
        rate = 22050
        n = int(rate * dur)
        out = []
        for i in range(n):
            t = i / rate
            phase = 2 * math.pi * freq * t
            if wave == "square":
                v = 1.0 if math.sin(phase) >= 0 else -1.0
            elif wave == "sine":
                v = math.sin(phase)
            else:
                v = 2.0 * ((t * freq) % 1.0) - 1.0
            env = max(0.0, 1.0 - (i / n) ** 2)
            out.append(v * env)
        return out

    def _noise(self, dur: float) -> List[float]:
        rate = 22050
        n = int(rate * dur)
        return [
            max(0.0, 1.0 - (i / n) ** 1.5) * random.uniform(-1, 1)
            for i in range(n)
        ]

    def _generate_all(self):
        self.sounds["box_land"] = self._create_wav(
            self._noise(0.06) + self._tone(80, 0.18), 0.75
        )
        s = []
        for f in (523, 659, 784, 1047):
            s.extend(self._tone(f, 0.07))
        self.sounds["line_clear"] = self._create_wav(s, 0.55)
        self.sounds["step"] = self._create_wav(
            self._tone(300, 0.025) + self._noise(0.008), 0.25
        )
        s = []
        for f in (300, 420, 550, 700):
            s.extend(self._tone(f, 0.035, "sine"))
        self.sounds["jump"] = self._create_wav(s, 0.45)
        s = []
        for f in (500, 650, 800, 950):
            s.extend(self._tone(f, 0.03, "sine"))
        self.sounds["double_jump"] = self._create_wav(s, 0.55)
        self.sounds["landing"] = self._create_wav(
            self._noise(0.035) + self._tone(55, 0.09), 0.6
        )
        s = []
        for f in (440, 370, 311, 261):
            s.extend(self._tone(f, 0.18, "saw"))
        self.sounds["game_over"] = self._create_wav(s, 0.65)
        s = []
        for f in (523, 659, 784, 1047, 1319):
            s.extend(self._tone(f, 0.05))
        self.sounds["combo"] = self._create_wav(s, 0.55)
        s = []
        for f in range(400, 1200, 70):
            s.extend(self._tone(f, 0.012, "sine"))
        self.sounds["powerup"] = self._create_wav(s, 0.45)
        self.sounds["warning"] = self._create_wav(
            self._tone(880, 0.07) + [0] * 700 + self._tone(880, 0.07), 0.5
        )
        s = []
        for f in (523, 659, 784, 1047, 1319):
            s.extend(self._tone(f, 0.09, "sine"))
        self.sounds["achievement"] = self._create_wav(s, 0.55)
        self.sounds["click"] = self._create_wav(self._tone(600, 0.04, "sine"), 0.3)

    def play(self, name: str):
        if not self.enabled:
            return
        snd = self.sounds.get(name)
        if not snd:
            return
        try:
            if getattr(snd, "state", None) == "play":
                snd.stop()
            snd.volume = self.volume
            snd.play()
        except Exception:
            pass

    def set_volume(self, v: float):
        self.volume = max(0.0, min(1.0, v))
        for s in self.sounds.values():
            if s:
                try:
                    s.volume = self.volume
                except Exception:
                    pass

    def cleanup(self):
        for p in self._temp_files:
            try:
                os.remove(p)
            except Exception:
                pass
        self._temp_files.clear()


# ---------------------------------------------------------------------------
# Particles (capped)
# ---------------------------------------------------------------------------
class Particle:
    __slots__ = ("x", "y", "vx", "vy", "size", "color", "life", "age", "alive", "rot", "rot_sp")

    def __init__(self, x, y, vx, vy, size, color, life):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.size = size
        self.color = color
        self.life = life
        self.age = 0.0
        self.alive = True
        self.rot = random.uniform(0, 360)
        self.rot_sp = random.uniform(-280, 280)

    def update(self, dt: float):
        self.age += dt
        if self.age >= self.life:
            self.alive = False
            return
        self.vy -= 280 * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.size *= 0.97
        self.rot += self.rot_sp * dt


class ParticleSystem:
    MAX = 120

    def __init__(self):
        self.particles: List[Particle] = []

    def emit(self, x, y, count, colors, speed=140, life=0.7):
        space = self.MAX - len(self.particles)
        count = min(count, max(0, space))
        for _ in range(count):
            ang = random.uniform(0, 2 * math.pi)
            spd = random.uniform(speed * 0.25, speed)
            self.particles.append(
                Particle(
                    x, y,
                    math.cos(ang) * spd, math.sin(ang) * spd,
                    random.uniform(2, 6),
                    random.choice(colors),
                    random.uniform(life * 0.35, life),
                )
            )

    def update(self, dt: float):
        alive = []
        for p in self.particles:
            p.update(dt)
            if p.alive:
                alive.append(p)
        self.particles = alive

    def draw(self, canvas):
        if not self.particles:
            return
        with canvas:
            for p in self.particles:
                a = max(0.0, 1.0 - p.age / p.life)
                Color(*p.color[:3], a)
                PushMatrix()
                Translate(p.x, p.y)
                Rotate(angle=p.rot)
                Rectangle(pos=(-p.size / 2, -p.size / 2), size=(p.size, p.size))
                PopMatrix()


# ---------------------------------------------------------------------------
# Power-ups
# ---------------------------------------------------------------------------
class PowerUp:
    TYPES = {
        "shield": {"color": (0.25, 0.95, 0.35), "glow": (0.45, 1.0, 0.5), "dur": 7},
        "freeze": {"color": (0.2, 0.75, 1.0), "glow": (0.45, 0.9, 1.0), "dur": 5},
        "score_x2": {"color": (1.0, 0.82, 0.05), "glow": (1.0, 0.95, 0.4), "dur": 8},
        "bomb": {"color": (1.0, 0.25, 0.2), "glow": (1.0, 0.5, 0.45), "dur": 0},
        "magnet": {"color": (0.25, 0.55, 1.0), "glow": (0.5, 0.75, 1.0), "dur": 0},
    }

    def __init__(self, x: float, y: float, ptype: str):
        self.x, self.y = x, y
        self.type = ptype
        self.size = 26
        self.alive = True
        self.birth = Clock.get_time()
        self.rotation = 0.0

    def update(self, dt: float, ground_y: float):
        self.y -= 75 * dt
        self.rotation += 100 * dt
        if self.y < ground_y - 40:
            self.alive = False

    def draw(self, canvas, ox=0, oy=0):
        if not self.alive:
            return
        info = self.TYPES.get(self.type, self.TYPES["shield"])
        pulse = 1.0 + math.sin((Clock.get_time() - self.birth) * 5) * 0.18
        sz = self.size * pulse
        with canvas:
            Color(*info["glow"], 0.35)
            PushMatrix()
            Translate(self.x + ox, self.y + oy)
            Rotate(angle=self.rotation)
            RoundedRectangle(pos=(-sz / 2 - 3, -sz / 2 - 3), size=(sz + 6, sz + 6), radius=[12])
            Color(*info["color"], 0.9)
            RoundedRectangle(pos=(-sz / 2, -sz / 2), size=(sz, sz), radius=[9])
            Color(1, 1, 1, 0.65)
            GLine(rounded_rectangle=(-sz / 2, -sz / 2, sz, sz, 9), width=1.5)
            PopMatrix()


# ---------------------------------------------------------------------------
# Achievements & persistence
# ---------------------------------------------------------------------------
class AchievementManager:
    ACHIEVEMENTS = {
        "first_line": {"name_ru": "Новичок", "name_en": "Newbie", "icon": "🌟", "reward": 15},
        "ten_lines": {"name_ru": "Стахановец", "name_en": "Hard Worker", "icon": "💪", "reward": 30},
        "combo_3": {"name_ru": "Комбо!", "name_en": "Combo!", "icon": "🔥", "reward": 20},
        "survivor_1": {"name_ru": "Выживший", "name_en": "Survivor", "icon": "⏱️", "reward": 25},
        "score_1000": {"name_ru": "Тысячник", "name_en": "Thousandaire", "icon": "💎", "reward": 40},
        "score_5000": {"name_ru": "Мастер", "name_en": "Master", "icon": "👑", "reward": 80},
        "jumps_50": {"name_ru": "Попрыгун", "name_en": "Hopper", "icon": "🦘", "reward": 20},
        "jumps_200": {"name_ru": "Кенгуру", "name_en": "Kangaroo", "icon": "🦘", "reward": 50},
        "powerups_10": {"name_ru": "Коллекционер", "name_en": "Collector", "icon": "🎁", "reward": 35},
        "lines_100": {"name_ru": "Строитель", "name_en": "Builder", "icon": "🏗️", "reward": 60},
    }

    def __init__(self):
        self.unlocked: Dict[str, str] = {}
        self.stats = {
            "lines": 0, "jumps": 0, "powerups": 0, "games": 0,
            "high_score": 0, "total_score": 0, "play_time": 0.0,
        }
        self.coins = 0
        self.combo = 0
        self.max_combo = 0
        self.game_lines = 0
        self.last_daily: Optional[str] = None
        self._load()

    def _load(self):
        try:
            if not os.path.exists(DATA_FILE):
                return
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            if not isinstance(d, dict):
                log.warning("Save file corrupted (not a dict), ignoring")
                return
            if d.get("version", 1) >= 1:
                self.unlocked = d.get("achievements", {}) or {}
                stats = d.get("stats", {})
                if isinstance(stats, dict):
                    self.stats.update(stats)
                self.coins = int(d.get("coins", 0) or 0)
                self.last_daily = d.get("last_daily")
        except (json.JSONDecodeError, OSError, TypeError, ValueError) as e:
            log.warning("Failed to load save data: %s", e)
        except Exception:
            log.exception("Unexpected error loading save data")

    def _save(self):
        try:
            payload = {
                "version": SAVE_VERSION,
                "achievements": self.unlocked,
                "stats": self.stats,
                "coins": self.coins,
                "last_daily": self.last_daily,
            }
            tmp = DATA_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=0)
            os.replace(tmp, DATA_FILE)
        except OSError as e:
            log.warning("Failed to save data: %s", e)
        except Exception:
            log.exception("Unexpected error saving data")

    def claim_daily(self) -> int:
        today = date.today().isoformat()
        if self.last_daily == today:
            return 0
        reward = 25 + random.randint(0, 15)
        self.coins += reward
        self.last_daily = today
        self._save()
        return reward

    def reset_game(self):
        self.game_lines = 0
        self.combo = 0
        self.max_combo = 0
        self.stats["games"] += 1
        self._save()

    def on_line_clear(self, count: int, score: int) -> List[dict]:
        self.stats["lines"] += count
        self.game_lines += count
        self.combo += count
        self.max_combo = max(self.max_combo, self.combo)
        self.stats["total_score"] += count * 100
        new = []
        checks = {
            "first_line": self.stats["lines"] >= 1,
            "ten_lines": self.game_lines >= 10,
            "combo_3": self.max_combo >= 3,
            "score_1000": score >= 1000,
            "score_5000": score >= 5000,
            "lines_100": self.stats["lines"] >= 100,
        }
        for aid, ok in checks.items():
            if ok and aid not in self.unlocked:
                self.unlocked[aid] = datetime.now().isoformat()
                self.coins += self.ACHIEVEMENTS[aid]["reward"]
                new.append(self.ACHIEVEMENTS[aid])
        if score > self.stats["high_score"]:
            self.stats["high_score"] = score
        self._save()
        return new

    def on_box_land(self):
        self.combo = 0

    def on_jump(self) -> List[dict]:
        self.stats["jumps"] += 1
        new = []
        for aid, thr in (("jumps_50", 50), ("jumps_200", 200)):
            if self.stats["jumps"] >= thr and aid not in self.unlocked:
                self.unlocked[aid] = datetime.now().isoformat()
                self.coins += self.ACHIEVEMENTS[aid]["reward"]
                new.append(self.ACHIEVEMENTS[aid])
                self._save()
        return new

    def on_powerup(self) -> List[dict]:
        self.stats["powerups"] += 1
        new = []
        if self.stats["powerups"] >= 10 and "powerups_10" not in self.unlocked:
            self.unlocked["powerups_10"] = datetime.now().isoformat()
            self.coins += self.ACHIEVEMENTS["powerups_10"]["reward"]
            new.append(self.ACHIEVEMENTS["powerups_10"])
            self._save()
        return new

    def name(self, aid: str) -> str:
        a = self.ACHIEVEMENTS.get(aid, {})
        lang = App.get_running_app().lang if App.get_running_app() else "ru"
        return a.get(f"name_{lang}", a.get("name_ru", aid))


# ---------------------------------------------------------------------------
# Skin shop
# ---------------------------------------------------------------------------
class SkinShop:
    SKINS = {
        "classic": {
            "name_ru": "Классический", "name_en": "Classic", "price": 0, "icon": "👷",
            "colors": {
                "skin": (0.96, 0.78, 0.62), "helmet": (0.95, 0.75, 0.1),
                "vest": (1.0, 0.45, 0.1), "pants": (0.15, 0.2, 0.4),
                "boots": (0.25, 0.15, 0.05), "gloves": (0.8, 0.75, 0.7),
                "stripe": (1.0, 0.85, 0), "helmet_shine": (1.0, 0.9, 0.3),
            },
        },
        "night": {
            "name_ru": "Ночная смена", "name_en": "Night Shift", "price": 80, "icon": "🌙",
            "colors": {
                "skin": (0.75, 0.65, 0.55), "helmet": (0.12, 0.12, 0.28),
                "vest": (0.18, 0.18, 0.32), "pants": (0.06, 0.06, 0.14),
                "boots": (0.08, 0.08, 0.12), "gloves": (0.3, 0.3, 0.35),
                "stripe": (0.5, 0.5, 0.65), "helmet_shine": (0.35, 0.35, 0.55),
            },
        },
        "gold": {
            "name_ru": "Золотой", "name_en": "Golden", "price": 250, "icon": "🥇",
            "colors": {
                "skin": (0.9, 0.8, 0.3), "helmet": (0.95, 0.85, 0.1),
                "vest": (0.95, 0.9, 0.15), "pants": (0.8, 0.75, 0.1),
                "boots": (0.7, 0.65, 0.1), "gloves": (0.85, 0.8, 0.2),
                "stripe": (1.0, 0.95, 0.3), "helmet_shine": (1.0, 1.0, 0.5),
            },
        },
        "cyber": {
            "name_ru": "Кибер", "name_en": "Cyber", "price": 180, "icon": "🤖",
            "colors": {
                "skin": (0.55, 0.7, 0.85), "helmet": (0.15, 0.8, 0.95),
                "vest": (0.1, 0.4, 0.7), "pants": (0.08, 0.15, 0.3),
                "boots": (0.05, 0.1, 0.2), "gloves": (0.3, 0.7, 0.9),
                "stripe": (0.2, 1.0, 0.9), "helmet_shine": (0.6, 1.0, 1.0),
            },
        },
        "fire": {
            "name_ru": "Огненный", "name_en": "Inferno", "price": 220, "icon": "🔥",
            "colors": {
                "skin": (0.95, 0.7, 0.4), "helmet": (0.95, 0.35, 0.1),
                "vest": (0.9, 0.2, 0.1), "pants": (0.35, 0.1, 0.05),
                "boots": (0.25, 0.08, 0.05), "gloves": (0.9, 0.5, 0.2),
                "stripe": (1.0, 0.7, 0.2), "helmet_shine": (1.0, 0.85, 0.4),
            },
        },
    }

    def __init__(self, ach: AchievementManager):
        self.ach = ach
        self.current = "classic"
        self.purchased = {"classic": True}
        self._load()

    def _load(self):
        try:
            if not os.path.exists(DATA_FILE):
                return
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            shop = d.get("shop", {}) if isinstance(d, dict) else {}
            if isinstance(shop, dict):
                cur = shop.get("current", "classic")
                if cur in self.SKINS:
                    self.current = cur
                purchased = shop.get("purchased", {"classic": True})
                if isinstance(purchased, dict):
                    self.purchased = purchased
                    self.purchased["classic"] = True
        except (json.JSONDecodeError, OSError, TypeError, ValueError) as e:
            log.warning("Failed to load shop data: %s", e)
        except Exception:
            log.exception("Unexpected error loading shop")

    def _save(self):
        try:
            data = {}
            if os.path.exists(DATA_FILE):
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
            if not isinstance(data, dict):
                data = {}
            data["shop"] = {"current": self.current, "purchased": self.purchased}
            data["version"] = SAVE_VERSION
            tmp = DATA_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=0)
            os.replace(tmp, DATA_FILE)
        except OSError as e:
            log.warning("Failed to save shop data: %s", e)
        except Exception:
            log.exception("Unexpected error saving shop")

    def buy(self, sid: str) -> Tuple[bool, str]:
        if sid not in self.SKINS:
            return False, "—"
        if self.purchased.get(sid):
            return False, t("owned")
        price = self.SKINS[sid]["price"]
        if self.ach.coins < price:
            return False, t("not_enough")
        self.ach.coins -= price
        self.purchased[sid] = True
        self.ach._save()
        self._save()
        return True, t("bought")

    def equip(self, sid: str) -> bool:
        if sid not in self.SKINS or not self.purchased.get(sid):
            return False
        self.current = sid
        self._save()
        return True

    def get_colors(self) -> dict:
        return self.SKINS.get(self.current, self.SKINS["classic"])["colors"]

    def name(self, sid: str) -> str:
        s = self.SKINS.get(sid, {})
        lang = App.get_running_app().lang if App.get_running_app() else "ru"
        return s.get(f"name_{lang}", s.get("name_ru", sid))


# ---------------------------------------------------------------------------
# Drawing helpers
# ---------------------------------------------------------------------------
def draw_worker(canvas, px, py, cell, facing, anim, alpha, colors, jumping=False, jprog=0.0):
    w = cell - 6
    h = cell - 4
    if jumping:
        squash = 1 - jprog * 0.28 if jprog < 0.5 else 0.72 + (jprog - 0.5) * 0.56
        stretch = 1 + jprog * 0.35 if jprog < 0.5 else 1.35 - (jprog - 0.5) * 0.7
    else:
        squash = stretch = 1.0

    bx = px - w // 2
    by = py + 1
    walk = math.sin(anim * 10) * 3.5 if anim > 0 else 0

    head_sz = w * 0.46 * stretch
    body_w = w * 0.62 * squash
    body_h = h * 0.32 * stretch
    leg_w = w * 0.20
    leg_h = h * 0.28 * squash
    arm_w = w * 0.15
    arm_h = h * 0.32 * squash

    with canvas:
        # shadow
        Color(0, 0, 0, 0.22 * (1 - jprog) * alpha)
        Ellipse(pos=(px - w * 0.45, by - 3), size=(w * 0.9, h * 0.1))

        # back leg
        back_x = bx + w * 0.18 if facing == 1 else bx + w - leg_w - w * 0.18
        Color(*[c * 0.7 for c in colors["pants"]], alpha)
        Rectangle(pos=(back_x + walk * 0.15, by), size=(leg_w, leg_h))
        Color(*[c * 0.7 for c in colors["boots"]], alpha)
        Rectangle(pos=(back_x - 1 + walk * 0.15, by), size=(leg_w + 2, leg_h * 0.28))

        # back arm
        back_arm_x = bx - arm_w + 2 if facing == 1 else bx + body_w - 2
        back_arm_y = by + leg_h + (walk if facing == 1 else -walk) * 0.25
        if jumping:
            back_arm_y -= jprog * cell * 0.4
        Color(*[c * 0.7 for c in colors["vest"]], alpha * 0.9)
        Rectangle(pos=(back_arm_x, back_arm_y), size=(arm_w, arm_h))

        # body
        Color(*[c * 0.8 for c in colors["vest"]], alpha)
        Rectangle(pos=(bx + (w - body_w) / 2, by + leg_h), size=(body_w, body_h * 0.5))
        Color(*colors["vest"], alpha)
        Rectangle(pos=(bx + (w - body_w) / 2, by + leg_h + body_h * 0.5), size=(body_w, body_h * 0.5))
        Color(*colors["stripe"], alpha * 0.9)
        Rectangle(pos=(bx + (w - body_w) / 2 + 2, by + leg_h + body_h * 0.68), size=(body_w - 4, 2.5))

        # pants
        Color(*colors["pants"], alpha)
        Rectangle(pos=(bx + w * 0.28 + walk * 0.25, by), size=(leg_w, leg_h))
        Rectangle(pos=(bx + w - leg_w - w * 0.28 - walk * 0.25, by), size=(leg_w, leg_h))

        # boots
        Color(*colors["boots"], alpha)
        RoundedRectangle(
            pos=(bx + w * 0.28 - 1 + walk * 0.25, by - 1),
            size=(leg_w + 2, leg_h * 0.32), radius=[2, 2, 1, 1],
        )
        RoundedRectangle(
            pos=(bx + w - leg_w - w * 0.28 - 1 - walk * 0.25, by - 1),
            size=(leg_w + 2, leg_h * 0.32), radius=[2, 2, 1, 1],
        )

        # front arm
        front_arm_x = bx + body_w - arm_w - 2 if facing == 1 else bx + 2
        front_arm_y = by + leg_h - (walk if facing == 1 else -walk) * 0.25
        if jumping:
            front_arm_y -= jprog * cell * 0.55
        Color(*colors["vest"], alpha)
        Rectangle(pos=(front_arm_x, front_arm_y), size=(arm_w, arm_h))
        Color(*colors["gloves"], alpha)
        Rectangle(pos=(front_arm_x - 1, front_arm_y - 2), size=(arm_w + 2, 4))

        # head
        head_x = px - head_sz / 2
        head_y = by + leg_h + body_h
        Color(*colors["skin"], alpha)
        RoundedRectangle(pos=(head_x, head_y), size=(head_sz, head_sz * 1.05), radius=[5, 5, 8, 8])

        # helmet
        Color(*colors["helmet"], alpha)
        helmet_h = head_sz * 0.52
        RoundedRectangle(
            pos=(head_x - 2, head_y + head_sz * 0.62),
            size=(head_sz + 4, helmet_h), radius=[9, 9, 2, 2],
        )

        # visor
        if facing == 1:
            Triangle(points=[
                head_x + head_sz - 1, head_y + head_sz * 0.52,
                head_x + head_sz + head_sz * 0.38, head_y + head_sz * 0.42,
                head_x + head_sz - 1, head_y + head_sz * 0.8,
            ])
        else:
            Triangle(points=[
                head_x + 1, head_y + head_sz * 0.52,
                head_x - head_sz * 0.38, head_y + head_sz * 0.42,
                head_x + 1, head_y + head_sz * 0.8,
            ])

        # shine
        Color(*colors["helmet_shine"], alpha * 0.55)
        Ellipse(pos=(head_x + head_sz * 0.1, head_y + head_sz * 0.75), size=(head_sz * 0.18, head_sz * 0.09))

        # eyes
        eye_y = head_y + head_sz * 0.58
        eye_sz = max(2.5, head_sz * 0.2)
        pupil = max(1.2, eye_sz * 0.5)
        Color(1, 1, 1, alpha)
        lx = head_x + head_sz * 0.14
        rx = head_x + head_sz * 0.52
        RoundedRectangle(pos=(lx, eye_y), size=(eye_sz, eye_sz), radius=[2])
        RoundedRectangle(pos=(rx, eye_y), size=(eye_sz, eye_sz), radius=[2])
        Color(0.05, 0.05, 0.1, alpha)
        po = facing * 1.5
        Ellipse(pos=(lx + 1 + po, eye_y + 1), size=(pupil, pupil))
        Ellipse(pos=(rx + 1 + po, eye_y + 1), size=(pupil, pupil))


def draw_box(canvas, x, y, size, pushable=False):
    s = size - 2
    fc = (0.22, 0.68, 0.32) if pushable else (0.18, 0.48, 0.78)
    tc = (0.38, 0.82, 0.48) if pushable else (0.32, 0.62, 0.92)
    with canvas:
        Color(0, 0, 0, 0.3)
        Ellipse(pos=(x + 2, y - 2.5), size=(s - 4, 4))
        Color(*fc, 1)
        Rectangle(pos=(x, y), size=(s, s))
        Color(*tc, 1)
        Rectangle(pos=(x, y + s - 3.5), size=(s, 3.5))
        Color(*[c * 0.85 for c in fc], 1)
        for i in range(3):
            Rectangle(pos=(x + 3, y + s * (0.22 + i * 0.22)), size=(s - 6, 1.4))
        if pushable:
            ay = y + s // 2
            Color(1, 1, 1, 0.8)
            Triangle(points=[x + 10, ay, x + 18, ay - 6, x + 18, ay + 6])
            Triangle(points=[x + s - 10, ay, x + s - 18, ay - 6, x + s - 18, ay + 6])


# ---------------------------------------------------------------------------
# Touch zone
# ---------------------------------------------------------------------------
class TouchZone(ButtonBehavior, Widget):
    def __init__(self, color=(0.4, 0.4, 0.5, 0.22), **kwargs):
        super().__init__(**kwargs)
        self.base_color = color
        self.bind(pos=self._redraw, size=self._redraw)
        Clock.schedule_once(lambda *_: self._redraw(), 0)

    def _redraw(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*self.base_color)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(16)])

    def on_press(self):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(1, 1, 1, 0.4)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(16)])

    def on_release(self):
        self._redraw()


# ---------------------------------------------------------------------------
# Core game widget
# ---------------------------------------------------------------------------
class GameWidget(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.sound = SoundSystem()
        self.particles = ParticleSystem()
        self.achievements = AchievementManager()
        self.shop = SkinShop(self.achievements)

        self.grid: Dict[Tuple[int, int], bool] = {}
        self.player_col = GRID_W // 2
        self.player_y = 0
        self.player_facing = 1

        self.state = "idle"  # idle | walking | jumping | stunned
        self.jumps_left = 2
        self.is_jumping = False
        self.jump_progress = 0.0
        self.jump_timer = 0.0
        self.is_grounded = True

        self.falling_col = -1
        self.falling_row = -1
        self.falling = False

        self.game_active = False
        self.game_over_flag = False
        self.paused = False
        self.score = 0
        self.high_score = self.achievements.stats["high_score"]

        self.protection = 0.0
        self.spawn_delay = 2.0
        self.spawn_timer = 1.2
        self.fall_timer = 0.0
        self.fall_interval = 0.48

        self.move_dir = 0
        self.move_timer = 0.0
        self.move_first = True
        self.anim = 0.0

        self.last_jump = 0.0
        self.jump_cd = 0.12
        self.last_move = 0.0
        self.move_cd = 0.05

        # Gravity (player falls when airborne)
        self.gravity_timer = 0.0
        self.gravity_interval = 0.09  # seconds per cell of fall
        self.jump_lock_timer = 0.0    # brief lock after jump so gravity doesn't cancel it
        self.push_cooldown = 0.0      # prevent double-push on hold

        self.warning_col = -1
        self.warning_timer = 0.0
        self.powerups: List[PowerUp] = []
        self.effects: Dict[str, float] = {}
        self.shake = 0.0
        self.needs_draw = True

        self.origin_x = 0.0
        self.origin_y = 0.0
        self.cell = float(CELL)

        self._kb = None
        Clock.schedule_once(self._bind_keyboard, 0.1)
        Clock.schedule_interval(self.update, 1 / 60.0)

    def _bind_keyboard(self, *_):
        self._kb = Window.request_keyboard(self._kb_closed, self)
        if self._kb:
            self._kb.bind(on_key_down=self._on_key_down, on_key_up=self._on_key_up)

    def _kb_closed(self):
        if self._kb:
            self._kb.unbind(on_key_down=self._on_key_down, on_key_up=self._on_key_up)
            self._kb = None

    # ----- input -----
    def _on_key_down(self, kb, keycode, text, modifiers):
        try:
            key = keycode[1]
            if key in ("escape", "p", "back"):
                if self.parent and hasattr(self.parent, "toggle_pause"):
                    self.parent.toggle_pause()
                return True
            if not self.game_active or self.paused or self.state == "stunned":
                return False
            now = Clock.get_time()
            if key == "left":
                self.start_move(-1)
            elif key == "right":
                self.start_move(1)
            elif key in ("up", "spacebar", "w"):
                if now - self.last_jump > self.jump_cd:
                    self.do_jump()
                    self.last_jump = now
            return True
        except Exception:
            log.exception("key_down failed")
            return False

    def _on_key_up(self, kb, keycode):
        try:
            if keycode[1] in ("left", "right", "a", "d"):
                self.stop_move()
            return True
        except Exception:
            log.exception("key_up failed")
            return False

    def start_move(self, d: int):
        if not self.game_active or self.state == "stunned":
            return
        self.move_dir = d
        self.player_facing = d
        self.move_timer = 0.0
        self.move_first = True
        now = Clock.get_time()
        if now - self.last_move > self.move_cd:
            self.move_player(d)
            self.last_move = now

    def stop_move(self):
        self.move_dir = 0
        self.anim = max(0.0, self.anim - 0.25)

    def move_left(self):
        self.start_move(-1)

    def move_right(self):
        self.start_move(1)

    def jump(self):
        if self.game_active and not self.paused:
            now = Clock.get_time()
            if now - self.last_jump > self.jump_cd:
                self.do_jump()
                self.last_jump = now

    # ----- grid helpers -----
    def occupied(self, col: int, row: int) -> bool:
        if row < 0 or col < 0 or col >= GRID_W or row >= GRID_H:
            return False
        return self.grid.get((col, row), False)

    def stack_height(self, col: int) -> int:
        for r in range(GRID_H - 1, -1, -1):
            if self.occupied(col, r):
                return r + 1
        return 0

    # ----- jump (double-jump) -----
    def do_jump(self):
        try:
            self._do_jump_inner()
        except Exception:
            log.exception("do_jump failed")

    def _do_jump_inner(self):
        if not self.game_active or self.state == "stunned":
            return
        if self.jumps_left <= 0:
            return
        if self.player_y >= GRID_H - 1:
            return
        # Blocked by a solid cell above
        if self.occupied(self.player_col, self.player_y + 1):
            return

        self.player_y += 1
        self.jumps_left -= 1
        self.is_jumping = True
        self.is_grounded = False
        self.jump_progress = 0.0
        self.jump_timer = 0.0
        self.jump_lock_timer = 0.15  # don't fall during the hop
        self.gravity_timer = 0.0
        self.state = "jumping"

        self.sound.play("double_jump" if self.jumps_left == 0 else "jump")
        self.needs_draw = True

        # Death if jump lands inside falling box
        if (
            self.falling
            and self.protection <= 0
            and self.falling_col == self.player_col
            and self.falling_row == self.player_y
        ):
            self.game_over()
            return

        wx = self.origin_x + self.player_col * self.cell + self.cell / 2
        wy = self.origin_y + (self.player_y - 1) * self.cell + 8
        self.particles.emit(wx, wy, 7, [(0.75, 0.78, 0.9)], 55, 0.28)

        for ach in self.achievements.on_jump():
            self.sound.play("achievement")
            if self.parent and hasattr(self.parent, "show_achievement"):
                self.parent.show_achievement(ach)

    def land(self):
        """Called when player touches ground or a box from above."""
        was_air = not self.is_grounded
        self.jumps_left = 2
        self.is_jumping = False
        self.is_grounded = True
        self.jump_progress = 0.0
        self.gravity_timer = 0.0
        self.state = "idle"
        self.needs_draw = True
        if was_air:
            wx = self.origin_x + self.player_col * self.cell + self.cell / 2
            wy = self.origin_y + self.player_y * self.cell
            self.particles.emit(wx, wy, 5, [(0.65, 0.68, 0.8)], 45, 0.25)
            self.sound.play("landing")
            app = App.get_running_app()
            if HAS_VIBRATOR and app and getattr(app, "vibration", False):
                try:
                    vibrator.vibrate(0.03)
                except Exception:
                    pass

    def _support_below(self, col: int, y: int) -> bool:
        """True if standing on ground or a box at (col, y-1)."""
        if y <= 0:
            return True
        return self.occupied(col, y - 1)

    # ----- push / move -----
    def _top_box_row(self, col: int) -> int:
        """Row of the topmost box in column, or -1 if empty."""
        th = self.stack_height(col)
        return th - 1 if th > 0 else -1

    def _pushable_row(self, col: int) -> int:
        """
        Only the TOP box of the adjacent stack is pushable when the player
        is in contact with it:
          - same platform height (player_y == top + 1)
          - side-bump from one level below (player_y == top)
            → allows pushing incomplete 2nd/3rd row boxes while standing lower
          - floor beside a floor box (player_y == 0, top == 0)
        """
        if not self.is_grounded:
            return -1
        top = self._top_box_row(col)
        if top < 0:
            return -1
        # Same height platform OR side contact with the top box
        if self.player_y == top + 1 or self.player_y == top:
            return top
        return -1

    def can_push(self, col: int, dx: int) -> bool:
        """True if the single top box in `col` can slide by `dx`."""
        if self.push_cooldown > 0:
            return False
        br = self._pushable_row(col)
        if br < 0:
            return False
        if self.falling and self.falling_col == col and self.falling_row == br:
            return False
        dest = col + dx
        if dest < 0 or dest >= GRID_W:
            return False
        if self.occupied(dest, br):
            return False
        return True

    def settle_column(self, col: int) -> bool:
        """
        Make all boxes in a column fall down until they rest on the floor
        or on another box. Returns True if anything moved.
        """
        if col < 0 or col >= GRID_W:
            return False
        rows = sorted(r for r in range(GRID_H) if self.grid.get((col, r)))
        if not rows:
            return False
        # Already tightly stacked from 0?
        if rows == list(range(len(rows))):
            return False
        for r in rows:
            self.grid.pop((col, r), None)
        for i, _ in enumerate(rows):
            self.grid[(col, i)] = True
        return True

    def fall_box(self, col: int, row: int) -> int:
        """
        Drop a single box at (col, row) as far down as possible.
        Returns the new row.
        """
        if not self.occupied(col, row):
            return row
        new_row = row
        while new_row > 0 and not self.occupied(col, new_row - 1):
            new_row -= 1
        if new_row != row:
            del self.grid[(col, row)]
            self.grid[(col, new_row)] = True
            # Landing particles
            wx = self.origin_x + col * self.cell + self.cell / 2
            wy = self.origin_y + new_row * self.cell + self.cell / 2
            self.particles.emit(wx, wy, 6, [(0.55, 0.5, 0.4)], 55, 0.3)
            self.sound.play("box_land")
            self.shake = max(self.shake, 0.08)
        return new_row

    def try_push(self, col: int, dx: int) -> bool:
        """Push exactly ONE top box; it falls if nothing is under it."""
        if not self.can_push(col, dx):
            return False
        br = self._pushable_row(col)
        dest = col + dx
        del self.grid[(col, br)]
        self.grid[(dest, br)] = True
        self.push_cooldown = 0.20
        self.sound.play("step")
        self.state = "walking"
        self.needs_draw = True

        # Gravity: box falls in destination column if no support below
        landed_row = self.fall_box(dest, br)
        # Source column may also need settling if we ever push non-top
        # (currently only top is pushed, so source is fine — but safe)
        self.settle_column(col)

        wx = self.origin_x + dest * self.cell + self.cell / 2
        wy = self.origin_y + landed_row * self.cell + self.cell / 2
        self.particles.emit(wx, wy, 4, [(0.5, 0.7, 0.9)], 40, 0.2)

        # If floor under the player vanished / changed after settle, start falling
        if self.is_grounded and not self._support_below(self.player_col, self.player_y):
            self.is_grounded = False
            self.gravity_timer = 0.0
            if self.jumps_left > 1:
                self.jumps_left = 1

        return True

    def move_player(self, dx: int):
        """
        Priority: push one top box → climb +1 → walk / fall off edge.
        Failed push never blocks climb or walk.
        """
        try:
            self._move_player_inner(dx)
        except Exception:
            log.exception("move_player failed")

    def _move_player_inner(self, dx: int):
        if self.state == "stunned":
            return
        target = self.player_col + dx
        if target < 0 or target >= GRID_W:
            return

        th = self.stack_height(target)

        # --- AIRBORNE ---
        if not self.is_grounded:
            if self.occupied(target, self.player_y):
                return
            self.player_col = target
            self.anim = 1.0
            self.state = "walking"
            self.sound.play("step")
            self.needs_draw = True
            if self._support_below(self.player_col, self.player_y):
                if self.player_y > th:
                    self.player_y = th
                self.land()
            return

        # --- GROUNDED ---

        # 1) Push exactly one top box if level with adjacent stack
        if self.try_push(target, dx):
            return

        # 2) Climb +1
        if th == self.player_y + 1 and not self.occupied(target, th):
            self.player_col = target
            self.player_y = th
            self.anim = 1.0
            self.state = "walking"
            self.sound.play("step")
            self.needs_draw = True
            self.land()
            return

        # 3) Walk onto same or lower height (or off an edge)
        if th <= self.player_y and not self.occupied(target, self.player_y):
            self.player_col = target
            self.anim = 1.0
            self.state = "walking"
            self.sound.play("step")
            self.needs_draw = True
            if th < self.player_y:
                self.is_grounded = False
                self.gravity_timer = 0.0
                self.jumps_left = min(self.jumps_left, 1)
            else:
                self.player_y = th
                self.land()
            return

        # Blocked
        return

    # ----- game flow -----
    def start_game(self):
        try:
            self._start_game_inner()
        except Exception:
            log.exception("start_game failed")
            self.game_active = False

    def _start_game_inner(self):
        self.grid.clear()
        self.player_col = GRID_W // 2
        self.player_y = 0
        self.player_facing = 1
        self.score = 0
        self.game_active = True
        self.game_over_flag = False
        self.paused = False
        self.spawn_delay = 2.0
        self.spawn_timer = 1.2
        self.falling = False
        self.fall_interval = 0.48
        self.fall_timer = 0.0
        self.protection = 3.0
        self.move_dir = 0
        self.anim = 0.0
        self.warning_col = -1
        self.warning_timer = 0.0
        self.powerups.clear()
        self.effects.clear()
        self.shake = 0.0
        self.jumps_left = 2
        self.is_jumping = False
        self.is_grounded = True
        self.jump_progress = 0.0
        self.jump_timer = 0.0
        self.jump_lock_timer = 0.0
        self.gravity_timer = 0.0
        self.push_cooldown = 0.0
        self.state = "idle"
        self.last_jump = 0.0
        self.last_move = 0.0
        self.needs_draw = True
        self.achievements.reset_game()
        self.canvas.ask_update()

    def apply_gravity(self, dt: float):
        """Pull player down one cell at a time when airborne."""
        if self.is_grounded:
            return
        if self.jump_lock_timer > 0:
            self.jump_lock_timer -= dt
            return

        self.gravity_timer += dt
        if self.gravity_timer < self.gravity_interval:
            return
        self.gravity_timer = 0.0

        # Already on floor
        if self.player_y <= 0:
            self.player_y = 0
            self.land()
            return

        # Solid under feet → land
        if self.occupied(self.player_col, self.player_y - 1):
            self.land()
            return

        # Fall one cell
        self.player_y -= 1
        self.needs_draw = True

        # Check landing after the step
        if self.player_y <= 0:
            self.player_y = 0
            self.land()
        elif self.occupied(self.player_col, self.player_y - 1):
            self.land()

        # Collision with falling box while falling
        if (
            self.falling
            and self.protection <= 0
            and self.falling_col == self.player_col
            and self.falling_row == self.player_y
        ):
            self.game_over()

    def update(self, dt: float):
        if not self.game_active or self.paused:
            return
        try:
            self._update_inner(dt)
        except Exception:
            log.exception("GameWidget.update failed")
            self.needs_draw = True

    def _update_inner(self, dt: float):
        if self.protection > 0:
            self.protection -= dt
        if self.shake > 0:
            self.shake = max(0.0, self.shake - dt)
        if self.push_cooldown > 0:
            self.push_cooldown = max(0.0, self.push_cooldown - dt)

        # Jump animation
        if self.is_jumping:
            self.jump_timer += dt
            self.jump_progress = min(1.0, self.jump_timer / 0.28)
            self.needs_draw = True
            if self.jump_progress >= 1.0:
                self.is_jumping = False
                if self.state == "jumping":
                    self.state = "idle"

        # Gravity — free fall when not on a box / ground
        self.apply_gravity(dt)

        # Continuous move (works in air and on ground)
        if self.move_dir != 0 and self.state != "stunned":
            self.move_timer += dt
            delay = 0.12 if self.move_first else 0.06
            if self.move_timer >= delay:
                self.move_first = False
                self.move_timer = 0.0
                self.move_player(self.move_dir)

        if self.move_dir == 0:
            self.anim = max(0.0, self.anim - dt * 3.5)

        if self.warning_timer > 0:
            self.warning_timer -= dt
            if self.warning_timer <= 0:
                self.warning_col = -1
                self.needs_draw = True

        # Spawn warning + box
        self.spawn_timer += dt
        if (
            self.spawn_timer >= self.spawn_delay - 0.75
            and self.warning_col < 0
            and not self.falling
        ):
            free = [c for c in range(GRID_W) if not self.occupied(c, GRID_H - 1)]
            if free:
                self.warning_col = random.choice(free)
                self.warning_timer = 0.75
                self.sound.play("warning")
                self.needs_draw = True

        if self.spawn_timer >= self.spawn_delay and not self.falling:
            self.spawn_timer = 0.0
            self.spawn_box()
            self.warning_col = -1
            self.needs_draw = True

        # Falling box
        if self.falling:
            self.fall_timer += dt
            interval = self.fall_interval
            if "freeze" in self.effects:
                interval *= 2.4
            if self.fall_timer >= interval:
                self.fall_timer = 0.0
                self.move_falling()
                self.needs_draw = True

        # Power-ups
        for pu in self.powerups[:]:
            pu.update(dt, self.origin_y)
            if not pu.alive:
                self.powerups.remove(pu)
                self.needs_draw = True
                continue
            px = self.origin_x + self.player_col * self.cell + self.cell / 2
            py = self.origin_y + self.player_y * self.cell + self.cell / 2
            if abs(pu.x - px) < 22 and abs(pu.y - py) < 22:
                self.collect_powerup(pu)
                self.powerups.remove(pu)
                self.needs_draw = True

        # Effects decay (freeze only multiplies interval while active — no restore needed)
        for k in list(self.effects):
            self.effects[k] -= dt
            if self.effects[k] <= 0:
                del self.effects[k]

        self.particles.update(dt)
        if self.particles.particles:
            self.needs_draw = True

        if self.needs_draw:
            self.canvas.ask_update()
            self.needs_draw = False

    def spawn_box(self):
        free = [c for c in range(GRID_W) if not self.occupied(c, GRID_H - 1)]
        if not free:
            self.game_over()
            return
        # Avoid spawning directly on player when near top
        if self.player_y >= GRID_H - 2 and self.player_col in free:
            free.remove(self.player_col)
            if not free:
                self.game_over()
                return
        col = random.choice(free)
        self.falling_col = col
        self.falling_row = GRID_H - 1
        self.falling = True
        self.fall_timer = 0.0

    def move_falling(self):
        if not self.falling:
            return
        col, row = self.falling_col, self.falling_row

        if row > 0 and not self.occupied(col, row - 1):
            nr = row - 1
            if self.protection <= 0 and col == self.player_col and nr == self.player_y:
                self.game_over()
                return
            self.falling_row = nr
        else:
            # Land
            if self.protection <= 0 and col == self.player_col and row == self.player_y:
                self.game_over()
                return
            if self.occupied(col, row):
                for r in range(row + 1, GRID_H):
                    if not self.occupied(col, r):
                        self.grid[(col, r)] = True
                        break
            else:
                self.grid[(col, row)] = True

            wx = self.origin_x + col * self.cell + self.cell / 2
            wy = self.origin_y + row * self.cell + self.cell / 2
            self.particles.emit(wx, wy, 9, [(0.55, 0.58, 0.7)], 70, 0.35)
            self.shake = 0.12
            self.sound.play("box_land")
            if HAS_VIBRATOR and App.get_running_app().vibration:
                try:
                    vibrator.vibrate(0.04)
                except Exception:
                    pass
            self.falling = False
            self.clear_lines()
            self.achievements.on_box_land()

    def clear_lines(self):
        cleared = [r for r in range(GRID_H) if all(self.occupied(c, r) for c in range(GRID_W))]
        if not cleared:
            return

        for r in cleared:
            for c in range(GRID_W):
                wx = self.origin_x + c * self.cell + self.cell / 2
                wy = self.origin_y + r * self.cell + self.cell / 2
                self.particles.emit(
                    wx, wy, 5,
                    [(0.2, 0.55, 0.95), (0.95, 0.8, 0.15), (0.2, 0.9, 0.35)],
                    160, 0.8,
                )
                self.grid.pop((c, r), None)

        mult = 2 if "score_x2" in self.effects else 1
        pts = (len(cleared) * 100 + max(0, len(cleared) - 1) * 50) * mult
        self.score += pts

        if len(cleared) >= 3:
            wx = self.origin_x + GRID_W / 2 * self.cell
            wy = self.origin_y + cleared[0] * self.cell + self.cell / 2
            self.particles.emit(wx, wy, 28, [(1, 0.3, 0), (1, 0.65, 0), (1, 1, 0.2)], 280, 1.3)
            self.sound.play("combo")
            self.shake = 0.28
        else:
            self.sound.play("line_clear")

        if len(cleared) >= 2 and random.random() < 0.38:
            wx = self.origin_x + GRID_W / 2 * self.cell
            wy = self.origin_y + cleared[0] * self.cell + self.cell / 2 + 50
            ptype = random.choice(list(PowerUp.TYPES.keys()))
            self.powerups.append(PowerUp(wx, wy, ptype))

        self.compact()
        # Difficulty ramp
        if self.score > 400:
            self.fall_interval = max(0.14, self.fall_interval - 0.004)
        self.spawn_delay = max(0.48, self.spawn_delay - 0.012)

        # If floor under player vanished — start falling (don't teleport)
        if not self._support_below(self.player_col, self.player_y):
            self.is_grounded = False
            self.gravity_timer = 0.0
            if self.jumps_left > 1:
                self.jumps_left = 1

        if self.score > self.high_score:
            self.high_score = self.score

        for ach in self.achievements.on_line_clear(len(cleared), self.score):
            self.sound.play("achievement")
            if self.parent and hasattr(self.parent, "show_achievement"):
                self.parent.show_achievement(ach)

    def compact(self):
        new = {}
        for c in range(GRID_W):
            rows = sorted(r for r in range(GRID_H) if self.grid.get((c, r)))
            for i, r in enumerate(rows):
                new[(c, i)] = True
        self.grid = new

    def collect_powerup(self, pu: PowerUp):
        self.sound.play("powerup")
        self.particles.emit(pu.x, pu.y, 16, [(1, 0.85, 0), (1, 1, 0.45)], 110, 0.6)
        for ach in self.achievements.on_powerup():
            self.sound.play("achievement")
            if self.parent and hasattr(self.parent, "show_achievement"):
                self.parent.show_achievement(ach)

        if pu.type == "shield":
            self.protection = 7.0
        elif pu.type == "freeze":
            self.effects["freeze"] = 5.0
        elif pu.type == "score_x2":
            self.effects["score_x2"] = 8.0
        elif pu.type == "bomb":
            for r in range(GRID_H):
                self.grid.pop((self.player_col, r), None)
            self.compact()
            self.shake = 0.35
        elif pu.type == "magnet":
            self.player_y = max(0, self.player_y - 3)
            for c in range(max(0, self.player_col - 2), min(GRID_W, self.player_col + 3)):
                for r in range(max(0, self.player_y - 2), self.player_y + 1):
                    self.grid.pop((c, r), None)
            self.compact()
            if self._support_below(self.player_col, self.player_y):
                self.land()
            else:
                self.is_grounded = False
                self.gravity_timer = 0.0

    def game_over(self):
        try:
            if self.game_over_flag:
                return
            self.game_over_flag = True
            self.game_active = False
            self.sound.play("game_over")
            self.shake = 0.55
            self.falling = False
            if self.score > self.high_score:
                self.high_score = self.score
                self.achievements.stats["high_score"] = self.score
                self.achievements._save()
            self.needs_draw = True
            Clock.schedule_once(
                lambda *_: safe_exec(
                    getattr(self.parent, "show_game_over", lambda: None)
                ),
                0.45,
            )
        except Exception:
            log.exception("game_over failed")
            self.game_active = False
            self.game_over_flag = True

    def restart(self):
        if self.parent:
            self.parent.hide_game_over()
        self.start_game()

    # ----- layout helpers -----
    def recompute_layout(self):
        """Call when size changes to keep grid centered and scaled."""
        margin_x = dp(12)
        margin_bottom = dp(130)  # space for touch controls
        margin_top = dp(70)
        avail_w = self.width - 2 * margin_x
        avail_h = self.height - margin_bottom - margin_top
        cell_w = avail_w / GRID_W
        cell_h = avail_h / GRID_H
        self.cell = min(cell_w, cell_h, dp(48))
        self.origin_x = (self.width - GRID_W * self.cell) / 2
        self.origin_y = margin_bottom + (avail_h - GRID_H * self.cell) / 2
        self.needs_draw = True

    def on_size(self, *args):
        self.recompute_layout()

    def on_pos(self, *args):
        self.recompute_layout()

    # ----- drawing -----
    def draw(self):
        try:
            self._draw_inner()
        except Exception:
            log.exception("GameWidget.draw failed")

    def _draw_warehouse_bg(self):
        """Industrial warehouse backdrop: walls, shelves, beams, windows, crates."""
        w, h = self.width, self.height
        # --- walls (concrete gradient) ---
        Color(0.18, 0.17, 0.16, 1)
        Rectangle(pos=(0, 0), size=(w, h))
        Color(0.22, 0.21, 0.19, 1)
        Rectangle(pos=(0, h * 0.55), size=(w, h * 0.45))
        # vertical wall panels
        for i in range(0, int(w) + 1, max(40, int(w / 8))):
            Color(0.15, 0.14, 0.13, 0.35)
            Rectangle(pos=(i, 0), size=(3, h))

        # --- ceiling beams ---
        beam_y = h * 0.92
        Color(0.35, 0.28, 0.18, 1)
        Rectangle(pos=(0, beam_y), size=(w, h * 0.04))
        Color(0.28, 0.22, 0.14, 1)
        Rectangle(pos=(0, beam_y - 6), size=(w, 6))
        # hanging lamps
        for lx in (w * 0.2, w * 0.5, w * 0.8):
            Color(0.25, 0.25, 0.22, 1)
            Rectangle(pos=(lx - 2, beam_y - 28), size=(4, 28))
            Color(0.95, 0.85, 0.4, 0.15)
            Ellipse(pos=(lx - 30, beam_y - 90), size=(60, 70))
            Color(0.9, 0.8, 0.35, 0.7)
            Ellipse(pos=(lx - 10, beam_y - 36), size=(20, 12))

        # --- left shelving unit ---
        shelf_x = max(4, self.origin_x - dp(70))
        shelf_w = min(dp(55), self.origin_x - 8)
        if shelf_w > 20:
            Color(0.3, 0.32, 0.35, 1)
            Rectangle(pos=(shelf_x, self.origin_y * 0.3), size=(shelf_w, h * 0.55))
            for i in range(5):
                sy_ = self.origin_y * 0.3 + i * (h * 0.55 / 5)
                Color(0.4, 0.38, 0.32, 1)
                Rectangle(pos=(shelf_x - 2, sy_), size=(shelf_w + 4, 5))
                # boxes on shelves
                Color(0.45, 0.32, 0.18, 0.85)
                bw = shelf_w * 0.35
                Rectangle(pos=(shelf_x + 4, sy_ + 6), size=(bw, bw * 0.9))
                Color(0.35, 0.45, 0.55, 0.8)
                Rectangle(pos=(shelf_x + shelf_w * 0.5, sy_ + 6), size=(bw, bw * 0.85))

        # --- right shelving unit ---
        grid_right = self.origin_x + GRID_W * self.cell
        shelf_x2 = grid_right + dp(12)
        shelf_w2 = min(dp(55), w - shelf_x2 - 8)
        if shelf_w2 > 20:
            Color(0.3, 0.32, 0.35, 1)
            Rectangle(pos=(shelf_x2, self.origin_y * 0.3), size=(shelf_w2, h * 0.55))
            for i in range(5):
                sy_ = self.origin_y * 0.3 + i * (h * 0.55 / 5)
                Color(0.4, 0.38, 0.32, 1)
                Rectangle(pos=(shelf_x2 - 2, sy_), size=(shelf_w2 + 4, 5))
                Color(0.5, 0.28, 0.15, 0.85)
                bw = shelf_w2 * 0.35
                Rectangle(pos=(shelf_x2 + 4, sy_ + 6), size=(bw, bw * 0.9))
                Color(0.3, 0.5, 0.35, 0.8)
                Rectangle(pos=(shelf_x2 + shelf_w2 * 0.5, sy_ + 6), size=(bw, bw * 0.85))

        # --- far background crates (decorative silhouettes) ---
        Color(0.12, 0.11, 0.1, 0.6)
        for cx, cy, cs in (
            (w * 0.08, h * 0.12, 28), (w * 0.15, h * 0.12, 22),
            (w * 0.85, h * 0.1, 30), (w * 0.92, h * 0.1, 24),
            (w * 0.05, h * 0.12 + 28, 20), (w * 0.88, h * 0.1 + 30, 22),
        ):
            Rectangle(pos=(cx, cy), size=(cs, cs))

        # --- windows with light ---
        for wx_ in (w * 0.12, w * 0.78):
            Color(0.25, 0.4, 0.55, 0.35)
            Rectangle(pos=(wx_, h * 0.62), size=(w * 0.1, h * 0.22))
            Color(0.5, 0.7, 0.9, 0.12)
            Rectangle(pos=(wx_, h * 0.62), size=(w * 0.1, h * 0.22))
            # cross bars
            Color(0.2, 0.2, 0.18, 0.5)
            Rectangle(pos=(wx_ + w * 0.045, h * 0.62), size=(3, h * 0.22))
            Rectangle(pos=(wx_, h * 0.72), size=(w * 0.1, 3))

        # --- concrete floor strip ---
        Color(0.2, 0.19, 0.17, 1)
        Rectangle(pos=(0, 0), size=(w, self.origin_y * 0.85))
        # floor lines
        Color(0.28, 0.26, 0.22, 0.4)
        for i in range(0, int(w), 36):
            Rectangle(pos=(i, 0), size=(1.5, self.origin_y * 0.85))
        # yellow safety line near play area
        Color(0.85, 0.7, 0.1, 0.55)
        Rectangle(pos=(0, self.origin_y - 18), size=(w, 3))
        Color(0.85, 0.7, 0.1, 0.25)
        Rectangle(pos=(0, self.origin_y - 22), size=(w, 2))

        # --- forklift silhouette (far left, tiny) ---
        Color(0.15, 0.15, 0.14, 0.7)
        fx, fy = w * 0.02, h * 0.08
        Rectangle(pos=(fx + 18, fy + 8), size=(28, 18))  # body
        Rectangle(pos=(fx + 8, fy + 12), size=(12, 6))   # forks
        Ellipse(pos=(fx + 20, fy), size=(10, 10))
        Ellipse(pos=(fx + 38, fy), size=(10, 10))

        # --- sign on wall ---
        Color(0.55, 0.2, 0.15, 0.7)
        Rectangle(pos=(w * 0.38, h * 0.78), size=(w * 0.24, h * 0.06))
        Color(0.9, 0.85, 0.3, 0.5)
        Rectangle(pos=(w * 0.38, h * 0.78), size=(w * 0.24, 2))

    def _draw_inner(self):
        self.canvas.clear()
        if not self.game_active and not self.game_over_flag:
            return

        sx = random.uniform(-3.5, 3.5) * self.shake if self.shake > 0 else 0
        sy = random.uniform(-3.5, 3.5) * self.shake if self.shake > 0 else 0

        with self.canvas:
            self._draw_warehouse_bg()

            # play-area frame (metal rails)
            gx = self.origin_x - 6 + sx
            gy = self.origin_y - 12 + sy
            gw = GRID_W * self.cell + 12
            gh = GRID_H * self.cell + 16
            Color(0.35, 0.35, 0.38, 0.9)
            Rectangle(pos=(gx - 3, gy - 3), size=(gw + 6, gh + 6))
            Color(0.08, 0.09, 0.12, 0.85)
            Rectangle(pos=(gx, gy), size=(gw, gh))
            # corner bolts
            Color(0.5, 0.48, 0.4, 1)
            for bx, by in ((gx - 1, gy - 1), (gx + gw - 5, gy - 1),
                           (gx - 1, gy + gh - 5), (gx + gw - 5, gy + gh - 5)):
                Ellipse(pos=(bx, by), size=(6, 6))

            # wooden pallet floor under grid
            Color(0.32, 0.26, 0.16, 1)
            Rectangle(
                pos=(self.origin_x - 4 + sx, self.origin_y - 12 + sy),
                size=(GRID_W * self.cell + 8, 14),
            )
            Color(0.38, 0.3, 0.18, 1)
            for i in range(GRID_W):
                Rectangle(
                    pos=(self.origin_x + i * self.cell + sx, self.origin_y - 12 + sy),
                    size=(2, 14),
                )

            for (c, r) in list(self.grid.keys()):
                x = self.origin_x + c * self.cell + sx
                y = self.origin_y + r * self.cell + sy
                push_l = self.game_active and self.can_push(c, -1) and self.player_col == c + 1
                push_r = self.game_active and self.can_push(c, 1) and self.player_col == c - 1
                draw_box(self.canvas, x, y, self.cell, push_l or push_r)

            if self.falling:
                x = self.origin_x + self.falling_col * self.cell + sx
                y = self.origin_y + self.falling_row * self.cell + sy
                draw_box(self.canvas, x, y, self.cell, False)

            if self.warning_col >= 0 and self.warning_timer > 0:
                a = 0.28 + math.sin(Clock.get_time() * 11) * 0.28
                Color(1, 0.18, 0.15, a)
                wx = self.origin_x + self.warning_col * self.cell + sx
                wy = self.origin_y + (GRID_H - 1) * self.cell + sy
                GLine(rectangle=(wx, wy, self.cell - 2, self.cell - 2), width=2.5)

            alpha = 1.0
            if self.protection > 0 and self.game_active:
                alpha = 1.0 if int(self.protection * 8) % 2 == 0 else 0.35

            colors = self.shop.get_colors()
            px = self.origin_x + self.player_col * self.cell + self.cell / 2 + sx
            py = self.origin_y + self.player_y * self.cell + sy
            draw_worker(
                self.canvas, px, py, self.cell, self.player_facing,
                self.anim, alpha, colors, self.is_jumping, self.jump_progress,
            )

            for pu in list(self.powerups):
                pu.draw(self.canvas, sx, sy)

        self.particles.draw(self.canvas)


# ---------------------------------------------------------------------------
# UI helpers
# ---------------------------------------------------------------------------
def make_btn(text: str, bg=(0.2, 0.55, 0.9, 1), font_size="18sp", **kw) -> Button:
    btn = Button(
        text=text,
        font_size=font_size,
        background_normal="",
        background_color=bg,
        bold=True,
        **kw,
    )
    return btn


# ---------------------------------------------------------------------------
# Root layout with screens
# ---------------------------------------------------------------------------
class GameRoot(FloatLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.gw = GameWidget()
        self.add_widget(self.gw)

        self.current_screen = "menu"  # menu | game | pause | gameover

        # --- HUD (in-game) ---
        self.hud = FloatLayout(opacity=0)
        self.add_widget(self.hud)

        with self.hud.canvas.before:
            Color(0, 0, 0, 0.55)
            self.hud_bar = Rectangle(pos=(0, 0), size=(10, 10))

        self.score_lbl = Label(
            text="SCORE: 0", pos_hint={"x": 0.02, "top": 0.985},
            size_hint=(0.32, 0.05), color=COLOR_UI, font_size=sp(16),
            halign="left", bold=True,
        )
        self.hud.add_widget(self.score_lbl)

        self.best_lbl = Label(
            text="BEST: 0", pos_hint={"right": 0.98, "top": 0.985},
            size_hint=(0.32, 0.05), color=COLOR_GOLD, font_size=sp(16),
            halign="right", bold=True,
        )
        self.hud.add_widget(self.best_lbl)

        self.coins_lbl = Label(
            text="💰 0", pos_hint={"center_x": 0.5, "top": 0.985},
            size_hint=(0.22, 0.05), color=(1, 0.9, 0.35, 1), font_size=sp(14),
            halign="center", bold=True,
        )
        self.hud.add_widget(self.coins_lbl)

        self.jumps_lbl = Label(
            text="🦘🦘", pos_hint={"center_x": 0.5, "top": 0.935},
            size_hint=(0.22, 0.04), color=(0.55, 0.85, 1, 1), font_size=sp(13),
            halign="center",
        )
        self.hud.add_widget(self.jumps_lbl)

        self.btn_pause = Button(
            text="⏸", pos_hint={"right": 0.98, "top": 0.985},
            size_hint=(0.08, 0.055), font_size=sp(22),
            background_color=(0, 0, 0, 0), background_normal="",
        )
        self.btn_pause.bind(on_press=lambda *_: self.toggle_pause())
        self.hud.add_widget(self.btn_pause)

        # Touch zones
        zh = 0.20
        self.z_left = TouchZone((0.2, 0.45, 0.85, 0.22), pos_hint={"x": 0, "y": 0}, size_hint=(0.32, zh))
        self.z_left.bind(on_press=lambda *_: self.gw.move_left(), on_release=lambda *_: self.gw.stop_move())
        self.hud.add_widget(self.z_left)
        self.hud.add_widget(Label(
            text="◄", pos_hint={"x": 0, "y": 0}, size_hint=(0.32, zh),
            color=(1, 1, 1, 0.55), font_size=sp(42),
        ))

        self.z_jump = TouchZone((0.2, 0.75, 0.3, 0.22), pos_hint={"x": 0.33, "y": 0}, size_hint=(0.34, zh))
        self.z_jump.bind(on_press=lambda *_: self.gw.jump())
        self.hud.add_widget(self.z_jump)
        self.hud.add_widget(Label(
            text="▲▲\nJUMP", pos_hint={"x": 0.33, "y": 0}, size_hint=(0.34, zh),
            color=(1, 1, 1, 0.55), font_size=sp(22),
        ))

        self.z_right = TouchZone((0.85, 0.4, 0.25, 0.22), pos_hint={"x": 0.67, "y": 0}, size_hint=(0.33, zh))
        self.z_right.bind(on_press=lambda *_: self.gw.move_right(), on_release=lambda *_: self.gw.stop_move())
        self.hud.add_widget(self.z_right)
        self.hud.add_widget(Label(
            text="►", pos_hint={"x": 0.67, "y": 0}, size_hint=(0.33, zh),
            color=(1, 1, 1, 0.55), font_size=sp(42),
        ))

        # Achievement toast
        self.ach_lbl = Label(
            text="", pos_hint={"center_x": 0.5, "top": 0.42},
            size_hint=(0.9, 0.07), color=(1, 0.85, 0, 0), font_size=sp(18),
            bold=True, halign="center",
        )
        self.hud.add_widget(self.ach_lbl)

        # --- Main menu ---
        self.menu = FloatLayout()
        self.add_widget(self.menu)
        with self.menu.canvas.before:
            Color(0.14, 0.13, 0.12, 1)
            self.menu_bg = Rectangle(size=Window.size)
            Color(0.2, 0.18, 0.15, 1)
            self.menu_bg_top = Rectangle(pos=(0, 0), size=(10, 10))
            Color(0.35, 0.28, 0.15, 0.5)
            self.menu_beam = Rectangle(pos=(0, 0), size=(10, 10))
            Color(0.85, 0.7, 0.1, 0.4)
            self.menu_line = Rectangle(pos=(0, 0), size=(10, 10))

        self.menu.add_widget(Label(
            text="STACK ATTACK", pos_hint={"center_x": 0.5, "top": 0.90},
            size_hint=(0.9, 0.1), color=COLOR_GOLD, font_size=sp(36), bold=True,
        ))
        self.menu.add_widget(Label(
            text="ULTRA", pos_hint={"center_x": 0.5, "top": 0.82},
            size_hint=(0.9, 0.05), color=(0.6, 0.8, 1, 1), font_size=sp(22), bold=True,
        ))
        self.menu.add_widget(Label(
            text="🏭  WAREHOUSE SHIFT", pos_hint={"center_x": 0.5, "top": 0.76},
            size_hint=(0.9, 0.04), color=(0.7, 0.65, 0.5, 1), font_size=sp(13),
        ))

        self.menu_score = Label(
            text="", pos_hint={"center_x": 0.5, "top": 0.72},
            size_hint=(0.8, 0.06), color=COLOR_UI, font_size=sp(15),
        )
        self.menu.add_widget(self.menu_score)

        btn_specs = [
            ("play", (0.2, 0.7, 0.35, 1), 0.58),
            ("how_to", (0.25, 0.45, 0.75, 1), 0.48),
            ("shop", (0.45, 0.3, 0.7, 1), 0.38),
            ("achievements", (0.7, 0.5, 0.2, 1), 0.28),
            ("settings", (0.4, 0.4, 0.45, 1), 0.18),
        ]
        for key, color, y in btn_specs:
            b = make_btn(t(key), bg=color, size_hint=(0.72, 0.08),
                         pos_hint={"center_x": 0.5, "center_y": y}, font_size=sp(18))
            b.bind(on_press=lambda btn, k=key: self._menu_action(k))
            self.menu.add_widget(b)

        # Daily reward button (shown if available)
        self.daily_btn = make_btn(
            "🎁 " + t("daily"), bg=(0.85, 0.55, 0.1, 1),
            size_hint=(0.55, 0.065), pos_hint={"center_x": 0.5, "y": 0.06},
            font_size=sp(15),
        )
        self.daily_btn.bind(on_press=lambda *_: self._claim_daily())
        self.menu.add_widget(self.daily_btn)

        # --- Pause overlay ---
        self.pause_lay = FloatLayout(opacity=0)
        with self.pause_lay.canvas.before:
            Color(0, 0, 0, 0.78)
            Rectangle(size=(9999, 9999))
        self.pause_lay.add_widget(Label(
            text=t("pause"), pos_hint={"center_x": 0.5, "center_y": 0.62},
            size_hint=(0.7, 0.1), color=COLOR_UI, font_size=sp(36), bold=True,
        ))
        br = make_btn(t("resume"), bg=(0.2, 0.7, 0.3, 1), size_hint=(0.6, 0.09),
                      pos_hint={"center_x": 0.5, "center_y": 0.45}, font_size=sp(18))
        br.bind(on_press=lambda *_: self.toggle_pause())
        self.pause_lay.add_widget(br)
        bm = make_btn(t("back"), bg=(0.5, 0.5, 0.55, 1), size_hint=(0.5, 0.08),
                      pos_hint={"center_x": 0.5, "center_y": 0.32}, font_size=sp(16))
        bm.bind(on_press=lambda *_: self._back_to_menu())
        self.pause_lay.add_widget(bm)
        self.add_widget(self.pause_lay)

        # --- Game Over ---
        self.go_lay = FloatLayout(opacity=0)
        with self.go_lay.canvas.before:
            Color(0, 0, 0, 0.88)
            Rectangle(size=(9999, 9999))
        self.go_lay.add_widget(Label(
            text=t("game_over"), pos_hint={"center_x": 0.5, "top": 0.78},
            size_hint=(0.85, 0.1), color=(0.95, 0.3, 0.25, 1), font_size=sp(38), bold=True,
        ))
        self.final_lbl = Label(
            text="", pos_hint={"center_x": 0.5, "top": 0.64},
            size_hint=(0.85, 0.14), color=COLOR_UI, font_size=sp(22),
            halign="center",
        )
        self.go_lay.add_widget(self.final_lbl)
        self.btn_restart = make_btn(
            t("restart"), bg=(0.2, 0.7, 0.3, 1), size_hint=(0.7, 0.095),
            pos_hint={"center_x": 0.5, "center_y": 0.42}, font_size=sp(18),
        )
        self.btn_restart.bind(on_press=lambda *_: self.gw.restart())
        self.go_lay.add_widget(self.btn_restart)
        self.btn_shop_go = make_btn(
            t("shop"), bg=(0.35, 0.3, 0.65, 1), size_hint=(0.55, 0.08),
            pos_hint={"center_x": 0.5, "center_y": 0.30}, font_size=sp(15),
        )
        self.btn_shop_go.bind(on_press=lambda *_: self.show_shop())
        self.go_lay.add_widget(self.btn_shop_go)
        bm2 = make_btn(t("back"), bg=(0.45, 0.45, 0.5, 1), size_hint=(0.45, 0.07),
                       pos_hint={"center_x": 0.5, "center_y": 0.18}, font_size=sp(14))
        bm2.bind(on_press=lambda *_: self._back_to_menu())
        self.go_lay.add_widget(bm2)
        self.add_widget(self.go_lay)

        # Android back button
        Window.bind(on_keyboard=self._on_android_back)

        Clock.schedule_interval(self._update_ui, 1 / 30.0)
        self._refresh_menu_labels()
        self._check_daily()

    # ----- UI update -----
    def _update_ui(self, dt):
        gw = self.gw
        self.score_lbl.text = f"{t('score')}: {gw.score}"
        self.best_lbl.text = f"{t('best')}: {gw.high_score}"
        self.coins_lbl.text = f"💰 {gw.achievements.coins}"
        self.jumps_lbl.text = "🦘" * gw.jumps_left + "✖" * (2 - gw.jumps_left)
        self.final_lbl.text = (
            f"{t('score')}: {gw.score}\n"
            f"{t('best')}: {gw.high_score}\n"
            f"💰 {gw.achievements.coins}"
        )
        # Keep HUD bar sized
        self.hud_bar.pos = (0, self.height - dp(62))
        self.hud_bar.size = (self.width, dp(62))
        self.menu_bg.size = self.size
        self.menu_bg_top.pos = (0, self.height * 0.55)
        self.menu_bg_top.size = (self.width, self.height * 0.45)
        self.menu_beam.pos = (0, self.height * 0.9)
        self.menu_beam.size = (self.width, self.height * 0.035)
        self.menu_line.pos = (0, self.height * 0.12)
        self.menu_line.size = (self.width, 3)
        if self.current_screen == "game":
            gw.draw()

    def _refresh_menu_labels(self):
        hs = self.gw.achievements.stats.get("high_score", 0)
        coins = self.gw.achievements.coins
        self.menu_score.text = f"{t('best')}: {hs}   •   💰 {coins}"

    def _check_daily(self):
        today = date.today().isoformat()
        if self.gw.achievements.last_daily == today:
            self.daily_btn.opacity = 0
            self.daily_btn.disabled = True
        else:
            self.daily_btn.opacity = 1
            self.daily_btn.disabled = False

    def _claim_daily(self):
        reward = self.gw.achievements.claim_daily()
        if reward > 0:
            self.gw.sound.play("achievement")
            self.show_toast(f"🎁 +{reward} 💰")
            self._check_daily()
            self._refresh_menu_labels()

    def show_toast(self, text: str, duration=2.2):
        self.ach_lbl.text = text
        self.ach_lbl.color = (1, 0.85, 0, 1)
        Clock.schedule_once(lambda *_: setattr(self.ach_lbl, "color", (1, 0.85, 0, 0)), duration)

    def show_achievement(self, ach: dict):
        lang = App.get_running_app().lang
        name = ach.get(f"name_{lang}", ach.get("name_ru", ""))
        self.show_toast(f"{ach.get('icon', '🏆')} {name}!")

    # ----- Navigation -----
    def _menu_action(self, key: str):
        self.gw.sound.play("click")
        if key == "play":
            self.start_game_from_menu()
        elif key == "how_to":
            self._show_info(t("how_title"), t("how_text"))
        elif key == "shop":
            self.show_shop()
        elif key == "achievements":
            self.show_achievements()
        elif key == "settings":
            self.show_settings()
        elif key == "about":
            self._show_info(t("about"), t("about_text"))

    def start_game_from_menu(self):
        self.menu.opacity = 0
        self.hud.opacity = 1
        self.go_lay.opacity = 0
        self.pause_lay.opacity = 0
        self.current_screen = "game"
        self.gw.start_game()

    def _back_to_menu(self):
        self.gw.game_active = False
        self.gw.paused = False
        self.menu.opacity = 1
        self.hud.opacity = 0
        self.go_lay.opacity = 0
        self.pause_lay.opacity = 0
        self.current_screen = "menu"
        self._refresh_menu_labels()
        self._check_daily()

    def toggle_pause(self):
        if self.gw.game_over_flag or self.current_screen != "game":
            return
        self.gw.paused = not self.gw.paused
        self.pause_lay.opacity = 1 if self.gw.paused else 0

    def show_game_over(self):
        self.go_lay.opacity = 1
        self.current_screen = "gameover"

    def hide_game_over(self):
        self.go_lay.opacity = 0
        self.pause_lay.opacity = 0
        self.current_screen = "game"

    def _on_android_back(self, window, key, *args):
        if key == 27:  # Escape / Android back
            if self.current_screen == "game":
                if self.gw.paused:
                    self._back_to_menu()
                else:
                    self.toggle_pause()
                return True
            if self.current_screen == "gameover":
                self._back_to_menu()
                return True
            # On menu — let system handle (exit)
        return False

    # ----- Popups -----
    def _show_info(self, title: str, body: str):
        content = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        content.add_widget(Label(
            text=title, size_hint=(1, 0.15), font_size=sp(20), bold=True, color=COLOR_GOLD,
        ))
        scroll = ScrollView(size_hint=(1, 0.7))
        lbl = Label(
            text=body, size_hint_y=None, font_size=sp(15), color=COLOR_UI,
            text_size=(Window.width * 0.75, None), halign="left", valign="top",
        )
        lbl.bind(texture_size=lambda i, v: setattr(lbl, "height", v[1]))
        scroll.add_widget(lbl)
        content.add_widget(scroll)
        close = make_btn(t("close"), bg=(0.45, 0.45, 0.5, 1), size_hint=(1, 0.12), font_size=sp(16))
        content.add_widget(close)
        pop = Popup(
            title="", content=content, size_hint=(0.9, 0.7),
            auto_dismiss=False, background="", background_color=(0.08, 0.08, 0.14, 0.97),
        )
        close.bind(on_press=pop.dismiss)
        pop.open()

    def show_shop(self):
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(6))
        content.add_widget(Label(
            text=f"🎨  {t('shop')}  |  💰 {self.gw.achievements.coins}",
            size_hint=(1, 0.1), font_size=sp(18), bold=True, color=COLOR_GOLD,
        ))
        scroll = ScrollView(size_hint=(1, 0.78))
        grid = GridLayout(cols=1, spacing=dp(6), size_hint_y=None, padding=dp(4))
        grid.bind(minimum_height=grid.setter("height"))

        for sid, info in self.gw.shop.SKINS.items():
            row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(58), spacing=dp(8))
            left = BoxLayout(orientation="vertical", size_hint=(0.55, 1))
            left.add_widget(Label(
                text=f"{info['icon']}  {self.gw.shop.name(sid)}",
                font_size=sp(14), bold=True, halign="left", color=COLOR_UI,
            ))
            if sid == self.gw.shop.current:
                st, sc = t("equipped"), (0.2, 0.75, 0.25, 1)
            elif self.gw.shop.purchased.get(sid):
                st, sc = t("owned"), (0.5, 0.55, 0.7, 1)
            else:
                st, sc = f"💰 {info['price']}", (0.95, 0.8, 0.2, 1)
            left.add_widget(Label(text=st, font_size=sp(11), color=sc, halign="left"))
            row.add_widget(left)

            if sid == self.gw.shop.current:
                btn = make_btn(t("equipped"), bg=(0.15, 0.45, 0.15, 1), size_hint=(0.4, 1), font_size=sp(12))
            elif self.gw.shop.purchased.get(sid):
                btn = make_btn(t("equip"), bg=(0.25, 0.45, 0.75, 1), size_hint=(0.4, 1), font_size=sp(12))
                btn.bind(on_press=lambda b, s=sid: self._equip_skin(s))
            else:
                btn = make_btn(f"💰 {info['price']}", bg=(0.7, 0.6, 0.12, 1), size_hint=(0.4, 1), font_size=sp(12))
                btn.bind(on_press=lambda b, s=sid: self._buy_skin(s))
            row.add_widget(btn)
            grid.add_widget(row)

        scroll.add_widget(grid)
        content.add_widget(scroll)
        close = make_btn(t("close"), bg=(0.45, 0.45, 0.5, 1), size_hint=(1, 0.1), font_size=sp(15))
        content.add_widget(close)
        pop = Popup(
            title="", content=content, size_hint=(0.92, 0.78),
            auto_dismiss=False, background="", background_color=(0.08, 0.08, 0.14, 0.97),
        )
        close.bind(on_press=pop.dismiss)
        self._shop_popup = pop
        pop.open()

    def _buy_skin(self, sid: str):
        ok, msg = self.gw.shop.buy(sid)
        self.gw.sound.play("powerup" if ok else "warning")
        self.show_toast(msg)
        if ok:
            self.gw.shop.equip(sid)
        if hasattr(self, "_shop_popup"):
            self._shop_popup.dismiss()
            self.show_shop()
        self._refresh_menu_labels()

    def _equip_skin(self, sid: str):
        self.gw.shop.equip(sid)
        self.gw.sound.play("click")
        self.show_toast(f"✅ {self.gw.shop.name(sid)}")
        if hasattr(self, "_shop_popup"):
            self._shop_popup.dismiss()
            self.show_shop()

    def show_achievements(self):
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(6))
        content.add_widget(Label(
            text=f"🏆  {t('achievements')}",
            size_hint=(1, 0.1), font_size=sp(18), bold=True, color=COLOR_GOLD,
        ))
        scroll = ScrollView(size_hint=(1, 0.78))
        grid = GridLayout(cols=1, spacing=dp(5), size_hint_y=None, padding=dp(4))
        grid.bind(minimum_height=grid.setter("height"))

        for aid, info in self.gw.achievements.ACHIEVEMENTS.items():
            unlocked = aid in self.gw.achievements.unlocked
            row = BoxLayout(size_hint_y=None, height=dp(48), padding=dp(6))
            icon = info["icon"] if unlocked else "🔒"
            name = self.gw.achievements.name(aid)
            color = (0.3, 0.9, 0.4, 1) if unlocked else (0.5, 0.5, 0.55, 1)
            reward = f"+{info['reward']}💰" if unlocked else f"{info['reward']}💰"
            row.add_widget(Label(
                text=f"{icon}  {name}   {reward}",
                font_size=sp(14), color=color, bold=unlocked, halign="left",
            ))
            grid.add_widget(row)

        scroll.add_widget(grid)
        content.add_widget(scroll)
        close = make_btn(t("close"), bg=(0.45, 0.45, 0.5, 1), size_hint=(1, 0.1), font_size=sp(15))
        content.add_widget(close)
        pop = Popup(
            title="", content=content, size_hint=(0.9, 0.75),
            auto_dismiss=False, background="", background_color=(0.08, 0.08, 0.14, 0.97),
        )
        close.bind(on_press=pop.dismiss)
        pop.open()

    def show_settings(self):
        app = App.get_running_app()
        content = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))
        content.add_widget(Label(
            text=t("settings"), size_hint=(1, 0.12), font_size=sp(20), bold=True, color=COLOR_GOLD,
        ))

        # Sound toggle
        row1 = BoxLayout(size_hint=(1, 0.12), spacing=dp(8))
        row1.add_widget(Label(text=t("sound"), size_hint=(0.5, 1), font_size=sp(15), color=COLOR_UI))
        snd_btn = make_btn(
            "🔊" if self.gw.sound.enabled else "🔇",
            bg=(0.25, 0.55, 0.35, 1) if self.gw.sound.enabled else (0.4, 0.4, 0.4, 1),
            size_hint=(0.45, 1), font_size=sp(18),
        )

        def toggle_snd(*_):
            self.gw.sound.enabled = not self.gw.sound.enabled
            snd_btn.text = "🔊" if self.gw.sound.enabled else "🔇"
            snd_btn.background_color = (0.25, 0.55, 0.35, 1) if self.gw.sound.enabled else (0.4, 0.4, 0.4, 1)
            app.sound_enabled = self.gw.sound.enabled
            app.save_settings()

        snd_btn.bind(on_press=toggle_snd)
        row1.add_widget(snd_btn)
        content.add_widget(row1)

        # Volume
        row2 = BoxLayout(size_hint=(1, 0.12), spacing=dp(8))
        row2.add_widget(Label(text=t("volume"), size_hint=(0.35, 1), font_size=sp(15), color=COLOR_UI))
        slider = Slider(min=0, max=1, value=self.gw.sound.volume, size_hint=(0.65, 1))

        def on_vol(inst, val):
            self.gw.sound.set_volume(val)
            app.volume = val
            app.save_settings()

        slider.bind(value=on_vol)
        row2.add_widget(slider)
        content.add_widget(row2)

        # Vibration
        row3 = BoxLayout(size_hint=(1, 0.12), spacing=dp(8))
        row3.add_widget(Label(text=t("vibration"), size_hint=(0.5, 1), font_size=sp(15), color=COLOR_UI))
        vib_btn = make_btn(
            "ON" if app.vibration else "OFF",
            bg=(0.25, 0.55, 0.35, 1) if app.vibration else (0.4, 0.4, 0.4, 1),
            size_hint=(0.45, 1), font_size=sp(15),
        )

        def toggle_vib(*_):
            app.vibration = not app.vibration
            vib_btn.text = "ON" if app.vibration else "OFF"
            vib_btn.background_color = (0.25, 0.55, 0.35, 1) if app.vibration else (0.4, 0.4, 0.4, 1)
            app.save_settings()

        vib_btn.bind(on_press=toggle_vib)
        row3.add_widget(vib_btn)
        content.add_widget(row3)

        # Language
        row4 = BoxLayout(size_hint=(1, 0.12), spacing=dp(8))
        row4.add_widget(Label(text=t("language"), size_hint=(0.5, 1), font_size=sp(15), color=COLOR_UI))
        lang_btn = make_btn(
            "RU" if app.lang == "ru" else "EN",
            bg=(0.3, 0.45, 0.7, 1), size_hint=(0.45, 1), font_size=sp(15),
        )

        def toggle_lang(*_):
            app.lang = "en" if app.lang == "ru" else "ru"
            lang_btn.text = "RU" if app.lang == "ru" else "EN"
            app.save_settings()
            # Refresh visible texts
            self._refresh_menu_labels()
            self.show_toast("Language / Язык changed")

        lang_btn.bind(on_press=toggle_lang)
        row4.add_widget(lang_btn)
        content.add_widget(row4)

        content.add_widget(Widget(size_hint=(1, 0.2)))  # spacer

        close = make_btn(t("close"), bg=(0.45, 0.45, 0.5, 1), size_hint=(1, 0.12), font_size=sp(16))
        content.add_widget(close)
        pop = Popup(
            title="", content=content, size_hint=(0.88, 0.65),
            auto_dismiss=False, background="", background_color=(0.08, 0.08, 0.14, 0.97),
        )
        close.bind(on_press=pop.dismiss)
        pop.open()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
class StackAttackApp(App):
    lang = StringProperty("ru")
    sound_enabled = BooleanProperty(True)
    vibration = BooleanProperty(True)
    volume = NumericProperty(0.7)

    def build(self):
        try:
            self.title = "Stack Attack Ultra"
            self.load_settings()
            Window.clearcolor = (0.04, 0.04, 0.09, 1)
            try:
                if Window.minimum_width <= 0:
                    Window.minimum_width = 320
                if Window.minimum_height <= 0:
                    Window.minimum_height = 520
                Window.minimum_width = max(320, Window.minimum_width)
                Window.minimum_height = max(520, Window.minimum_height)
            except Exception:
                log.debug("Could not set window minimum size")
            root = GameRoot()
            try:
                root.gw.sound.enabled = self.sound_enabled
                root.gw.sound.set_volume(self.volume)
            except Exception:
                log.warning("Could not apply sound settings")
            return root
        except Exception:
            log.exception("App.build failed")
            # Minimal fallback UI so the process does not die silently
            return Label(text="Stack Attack Ultra\nFailed to start.\nSee stack_attack_errors.log",
                         halign="center", valign="middle")

    def load_settings(self):
        try:
            if not os.path.exists(DATA_FILE):
                return
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            s = d.get("settings", {}) if isinstance(d, dict) else {}
            if not isinstance(s, dict):
                return
            lang = s.get("lang", "ru")
            if lang in ("ru", "en"):
                self.lang = lang
            self.sound_enabled = bool(s.get("sound", True))
            self.vibration = bool(s.get("vibration", True))
            try:
                self.volume = max(0.0, min(1.0, float(s.get("volume", 0.7))))
            except (TypeError, ValueError):
                self.volume = 0.7
        except (json.JSONDecodeError, OSError) as e:
            log.warning("Failed to load settings: %s", e)
        except Exception:
            log.exception("Unexpected error loading settings")

    def save_settings(self):
        try:
            data = {}
            if os.path.exists(DATA_FILE):
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
            if not isinstance(data, dict):
                data = {}
            data["settings"] = {
                "lang": self.lang,
                "sound": self.sound_enabled,
                "vibration": self.vibration,
                "volume": self.volume,
            }
            data["version"] = SAVE_VERSION
            tmp = DATA_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=0)
            os.replace(tmp, DATA_FILE)
        except OSError as e:
            log.warning("Failed to save settings: %s", e)
        except Exception:
            log.exception("Unexpected error saving settings")

    def on_stop(self):
        try:
            if self.root and hasattr(self.root, "gw"):
                self.root.gw.sound.cleanup()
        except Exception:
            log.exception("Sound cleanup failed")
        try:
            self.save_settings()
        except Exception:
            log.exception("save_settings on stop failed")


if __name__ == "__main__":
    try:
        StackAttackApp().run()
    except KeyboardInterrupt:
        pass
    except Exception:
        log.exception("Fatal error — application crashed")
        sys.stderr.write(
            "\nStack Attack Ultra crashed. Details written to %s\n" % LOG_FILE
        )
        sys.exit(1)
