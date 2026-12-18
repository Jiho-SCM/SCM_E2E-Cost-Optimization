"""수요예측: 권역 × 품목군 × 주 출고량, 1~8주 앞.

Y: [주, 시계열] 행렬. 같은 코드가 비공개 실데이터와 공개 합성 데이터에 쓰인다.
모델: naive, ma4, sn(계절 나이브), gbm(그래디언트 부스팅), dl(글로벌 MLP, 다중 출력)
학습은 예측 시점 이전 데이터만 쓴다.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

H = 8
LAGS = 12


class Data:
    def __init__(self, weekly: pd.DataFrame):
        """weekly: columns region, cat, week, qty."""
        self.P = weekly.pivot_table(index="week", columns=["region", "cat"], values="qty", fill_value=0).sort_index()
        self.Y = self.P.values.astype(float)
        self.T, self.S = self.Y.shape
        self.weeks = pd.to_datetime(self.P.index)
        regions = sorted({c[0] for c in self.P.columns})
        cats = sorted({c[1] for c in self.P.columns})
        self.onehot = np.concatenate([np.eye(len(regions))[[regions.index(c[0]) for c in self.P.columns]],
                                      np.eye(len(cats))[[cats.index(c[1]) for c in self.P.columns]]], 1)
        self.woy = np.array([d.isocalendar().week for d in self.weeks])

    # ------------------------------------------------ 기준 모델
    def naive(self, t):
        return np.repeat(self.Y[t - 1][None, :], H, 0)

    def ma4(self, t):
        return np.repeat(self.Y[t - 4:t].mean(0)[None, :], H, 0)

    def sn(self, t):
        Y = self.Y
        ratio = np.clip(Y[t - 8:t].sum(0) / np.maximum(Y[t - 60:t - 52].sum(0), 1), 0.3, 3.0)
        out = []
        for h in range(H):
            a = Y[t + h - 52]
            if t + h - 104 >= 0:
                r2 = np.clip(Y[t - 60:t - 52].sum(0) / np.maximum(Y[t - 112:t - 104].sum(0), 1), 0.3, 3.0)
                a = 0.5 * a + 0.5 * Y[t + h - 104] * r2
            out.append(a * ratio)
        return np.array(out)

    # ------------------------------------------------ 특징
    def features(self, t):
        Y = self.Y
        scale = Y[t - 52:t].mean(0) + 1.0
        lag = Y[t - LAGS:t].T / scale[:, None]
        seas = np.stack([Y[t + h - 52] for h in range(H)], 1) / scale[:, None]
        lvl = np.clip(Y[t - 8:t].sum(0) / np.maximum(Y[t - 60:t - 52].sum(0), 1), 0, 3)[:, None]
        wk = self.woy[min(t, self.T - 1)]
        cyc = np.repeat([[np.sin(2 * np.pi * wk / 52), np.cos(2 * np.pi * wk / 52)]], self.S, 0)
        return np.concatenate([lag, seas, lvl, cyc, self.onehot], 1), scale

    def train_set(self, t_end):
        X, Yt = [], []
        for t in range(60, t_end - H + 1):
            f, sc = self.features(t)
            X.append(f)
            Yt.append(self.Y[t:t + H].T / sc[:, None])
        return np.concatenate(X), np.concatenate(Yt)

    def gbm(self, t):
        X, Yt = self.train_set(t)
        f, sc = self.features(t)
        out = np.zeros((H, self.S))
        for h in range(H):
            m = HistGradientBoostingRegressor(loss="absolute_error", max_iter=200, learning_rate=0.05, max_leaf_nodes=15, random_state=0)
            m.fit(X, Yt[:, h])
            out[h] = np.maximum(m.predict(f), 0) * sc
        return out

    def dl(self, t, seeds=5, epochs=400):
        import torch
        torch.set_num_threads(2)
        X, Yt = self.train_set(t)
        n_val = self.S * 8
        f, sc = self.features(t)

        class Net(torch.nn.Module):
            def __init__(self, d):
                super().__init__()
                self.f = torch.nn.Sequential(torch.nn.Linear(d, 128), torch.nn.GELU(), torch.nn.Dropout(0.2),
                                             torch.nn.Linear(128, 64), torch.nn.GELU(), torch.nn.Dropout(0.2), torch.nn.Linear(64, H))

            def forward(self, x):
                return torch.nn.functional.softplus(self.f(x))
        tt = lambda a: torch.tensor(a, dtype=torch.float32)  # noqa: E731
        xt, yt, xv, yv = tt(X[:-n_val]), tt(Yt[:-n_val]), tt(X[-n_val:]), tt(Yt[-n_val:])
        preds = []
        for seed in range(seeds):
            torch.manual_seed(seed)
            net = Net(X.shape[1])
            opt = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=1e-3)
            best, state, bad = 1e9, None, 0
            for _ in range(epochs):
                net.train()
                perm = torch.randperm(len(xt))
                for i in range(0, len(xt), 256):
                    b = perm[i:i + 256]
                    loss = (net(xt[b]) - yt[b]).abs().mean()
                    opt.zero_grad()
                    loss.backward()
                    opt.step()
                net.eval()
                with torch.no_grad():
                    v = (net(xv) - yv).abs().mean().item()
                if v < best - 1e-4:
                    best, state, bad = v, {k: x.clone() for k, x in net.state_dict().items()}, 0
                else:
                    bad += 1
                    if bad >= 30:
                        break
            net.load_state_dict(state)
            net.eval()
            with torch.no_grad():
                preds.append(net(tt(f)).numpy())
        return (np.mean(preds, 0) * sc[:, None]).T


def rolling_backtest(d: Data, origins, models=("naive", "ma4", "sn", "gbm", "dl")) -> pd.DataFrame:
    rows = []
    for t in origins:
        act = d.Y[t:t + H]
        for k in models:
            p = getattr(d, k)(t)
            for h in range(H):
                for s in range(d.S):
                    rows.append((d.weeks[t].date(), k, h + 1, d.P.columns[s][0], d.P.columns[s][1], act[h, s], p[h, s]))
    return pd.DataFrame(rows, columns=["origin", "model", "h", "region", "cat", "y", "yhat"])


def wape_table(r: pd.DataFrame) -> pd.DataFrame:
    """단위별 WAPE(%): 주간 권역×품목군, 4주 합 권역×품목군, 4주 합 권역."""
    r = r.assign(blk=np.where(r.h <= 4, 1, 2))

    def wape(x):
        return np.abs(x.yhat - x.y).sum() / x.y.sum() * 100
    out = {}
    for name, keys in [("주간 권역×품목군", ["h", "region", "cat"]), ("4주 권역×품목군", ["blk", "region", "cat"]), ("4주 권역", ["blk", "region"])]:
        g = r.groupby(["origin", "model"] + keys)[["y", "yhat"]].sum().reset_index()
        out[name] = g.groupby("model")[["y", "yhat"]].apply(wape).round(1)
    return pd.DataFrame(out)


def synthetic_weekly(seed=0, years=(2024, 2025, 2026)) -> pd.DataFrame:
    """합성 주간 수요: 여름 정점 계절성, 해마다 수준 변화, 덩어리 주문(큰 주문이 가끔)."""
    rng = np.random.default_rng(seed)
    weeks = pd.date_range(f"{years[0]}-01-01", f"{years[-1]}-12-07", freq="W-MON")
    regions = {"수도권": 1.0, "경상": 0.22, "전라": 0.12, "충청": 0.12, "강원": 0.04, "제주": 0.02}
    cats = {"벽걸이": 1.0, "MPAC": 0.12, "SPAC": 0.09, "시스템": 0.03, "제습기": 0.1, "기타": 0.03}
    level = {years[0]: 1.0, years[1]: 0.85, years[-1]: 0.62}
    rows = []
    for r, a in regions.items():
        for c, b in cats.items():
            peak = 26 if c != "제습기" else 27
            for wk in weeks:
                w = wk.isocalendar().week
                season = 0.15 + np.exp(-((w - peak) / (7 + rng.normal(0, 0.3))) ** 2) * 2.5
                base = 4000 * a * b * season * level[wk.year]
                lumpy = rng.gamma(0.8, 1.25)            # 덩어리 주문
                rows.append((r, c, wk, max(0.0, round(base * lumpy))))
    return pd.DataFrame(rows, columns=["region", "cat", "week", "qty"])
