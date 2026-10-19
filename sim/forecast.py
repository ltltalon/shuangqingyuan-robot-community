"""需求预测：近期衰减观测 + 历史时段曲线（跨天 EWMA）。

预测（单/小时） = (1-w) × 近期估计 + w × 历史同时段曲线
  近期估计：到达计数的指数衰减（半衰期可调），等价于 EWMA 速率；
  历史曲线：每天把各 30 分钟时段的观测并入 EWMA 曲线（跨天学习）。

前瞻：默认预测 15 分钟后（LOOKAHEAD）的需求，用于提前布点。

真实版升级方向：时段序列模型（Prophet/ARIMA/LSTM）、时空图模型。
"""
from __future__ import annotations

import math

from . import config as C
from .world import BUILDINGS, GATES

SLOTS = 48                  # 30 分钟一个时段
LN2 = math.log(2.0)


class Forecaster:
    def __init__(self, params):
        self.p = params
        self.w_profile = params.profile_weight
        self.half_life = params.half_life_min * 60.0
        self.last_t = C.T0
        self.cur_day = C.START_DAY
        self.lam = {b["id"]: 0.0 for b in BUILDINGS}       # 楼栋近期计数（衰减）
        self.glam = {g["id"]: 0.0 for g in GATES}          # 大门近期计数（衰减）
        self.profile = {b["id"]: [None] * SLOTS for b in BUILDINGS}
        self.gprofile = {g["id"]: [None] * SLOTS for g in GATES}
        self.day_obs = {b["id"]: [0] * SLOTS for b in BUILDINGS}
        self.gday_obs = {g["id"]: [0] * SLOTS for g in GATES}
        self.history_days = 0

    # ---- 观测 ----
    def observe(self, t: float, events: list[dict]):
        self._advance_time(t)
        slot = self._slot(t)
        for e in events:
            b, g = e["building"], e["gate"]
            self.lam[b] += 1.0
            self.glam[g] += 1.0
            self.day_obs[b][slot] += 1
            self.gday_obs[g][slot] += 1

    def _advance_time(self, t: float):
        if t <= self.last_t:
            return
        self._decay(t)
        day = int(t // 86400) + 1
        if day != self.cur_day:
            self._commit_day()
            self.cur_day = day

    def _decay(self, t: float):
        dt = t - self.last_t
        if dt > 0:
            f = 0.5 ** (dt / self.half_life)
            for b in self.lam:
                self.lam[b] *= f
            for g in self.glam:
                self.glam[g] *= f
            self.last_t = t

    def _commit_day(self):
        changed = False
        for b in self.profile:
            for s in range(SLOTS):
                v = self.day_obs[b][s]
                if v > 0:
                    old = self.profile[b][s]
                    self.profile[b][s] = float(v) if old is None else 0.5 * old + 0.5 * v
                    changed = True
                self.day_obs[b][s] = 0
        for g in self.gprofile:
            for s in range(SLOTS):
                v = self.gday_obs[g][s]
                if v > 0:
                    old = self.gprofile[g][s]
                    self.gprofile[g][s] = float(v) if old is None else 0.5 * old + 0.5 * v
                self.gday_obs[g][s] = 0
        if changed:
            self.history_days += 1

    # ---- 预测 ----
    def _slot(self, t: float) -> int:
        return int((t % 86400) // 1800)

    def _ahead_slots(self, t: float) -> list[int]:
        s0 = self._slot(t)
        s1 = self._slot(t + C.LOOKAHEAD)
        return [s0] if s0 == s1 else [s0, s1]

    def _recent_rate(self, lam: float) -> float:
        """指数衰减计数的稳态速率估计（单/小时）。"""
        return lam * LN2 / self.half_life * 3600.0

    def _profile_rate(self, curve: dict, key, slots: list[int]):
        vals = [curve[key][s] for s in slots if curve[key][s] is not None]
        if not vals:
            return None
        return sum(vals) / len(vals) * (3600.0 / 1800.0)   # 每时段单量 → 每小时

    def building_rates(self, t: float) -> dict[int, float]:
        self._advance_time(t)
        slots = self._ahead_slots(t)
        out = {}
        for b in self.lam:
            recent = self._recent_rate(self.lam[b])
            prof = self._profile_rate(self.profile, b, slots)
            rate = recent if prof is None else (1 - self.w_profile) * recent + self.w_profile * prof
            out[b] = rate + 0.3          # 小先验，冷启动不出现零份额
        return out

    def gate_rates(self, t: float) -> dict[str, float]:
        self._advance_time(t)
        slots = self._ahead_slots(t)
        out = {}
        for g in self.glam:
            recent = self._recent_rate(self.glam[g])
            prof = self._profile_rate(self.gprofile, g, slots)
            rate = recent if prof is None else (1 - self.w_profile) * recent + self.w_profile * prof
            out[g] = rate + 0.3
        return out

    # ---- 展示 ----
    def heat(self, t: float) -> dict[int, float]:
        rates = self.building_rates(t)
        mx = max(rates.values()) or 1.0
        return {b: rates[b] / mx for b in rates}

    def observed_rate(self, t: float) -> dict[int, float]:
        """近期观测速率（单/小时），用于热力图“实际”模式与对照。"""
        self._advance_time(t)
        return {b: self._recent_rate(self.lam[b]) for b in self.lam}

    def gate_share(self, t: float) -> dict[str, float]:
        rates = self.gate_rates(t)
        tot = sum(rates.values()) or 1.0
        return {g: rates[g] / tot for g in rates}
