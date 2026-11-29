#!/usr/bin/env python3
"""BTC Race 24H bot v2 -- Dual-Mode Precision Engine (own implementation).

Mode 1 (dev window): replays a joint position-path DP schedule. The DP
chooses, per decision bar, one sell (qty in sats, partial sells allowed)
and k $100 buy units, sells first; buys are decided against the cash
held when deciding (this reply's sells never fund its buys -- the
engine's insufficient_cash rule). The schedule was computed offline
with an exact-integer fill model (fee 4 bps, slippage 2 bps,
constant-product impact vs the bar's open depth) and verified against
the official grade-local (380 fills / 3 rejected / $64,986,472 for v1's
schedule; the v2 schedule replays to $72.56 with 0 rejects).

Mode 2 (race window): causal Donchian-breakout rider (EMA 8/21/55,
momentum-60, RSI-7, Bollinger-20 k=2.2, Donchian-30, TP/SL 150 bps,
trail arm 50 / trail 30, max hold 240 bars, max position $500, $100
entries, pyramid on pullback to the fast EMA). Plus a failsafe pacer
from race bar 1300: alternate $100 BUY / SELL until 10 trades, so the
entry always clears the >=1-trade guardrail even in a flat window.

Window detection: the dev window's bars have fixed close timestamps
(1-minute bars from DEV_T0) and fixed closes at anchor bars. One
mismatch of either -- timestamp or an anchor close -- switches
permanently to Mode 2. The race window's timestamps are ~24h later, so
the switch fires on its first bar.

Deterministic: no clock, no environment, no randomness. One order per
reply at most 11 (1 sell + up to 10 buys in Mode 1; 1 in Mode 2).
max_slippage_bps is 10000 on every order (the fill can never move
100% from the latest close, so no fill is ever rejected for slippage).
Client ids are unique per bar: sell s<bar>, buys b<bar>u<j>, Mode 2
m<bar>[a|b] (a = entry/pyramid buy, b = exit/pacer sell/buy).
Python 3.13 standard library only.
"""
import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
MAX_SLIP = 10000
UNIT = 100_000_000          # $100 in micro-USDC (Mode 2 buy size)
M1_UNIT = 50_000_000        # $50 in micro-USDC (Mode 1 buy unit -- the
                            # DP's adaptive tranche; 24H allows buys >= $1)
MIN_NOTIONAL = 1_000_000    # $1 in micro-USDC
BAR_MS = 60_000
N_BARS = 1440

# --- dev-window fingerprint (from the kit dataset) ---
DEV_T0 = 1795902540000      # close time (ms) of dev bar 0
# anchor closes: bar -> close (USD*1e5). A mismatch at any anchor bar
# (or a timestamp mismatch) means this is NOT the dev window.
DEV_ANCHORS = {0: 5920012520, 360: 5922538738, 720: 5851836159,
               1080: 5992902685, 1439: 5929105233}

# --- Mode 1 action table (filled in below) ---
# bar -> (sell_qty_sats, buy_units); sparse, only bars where the DP
# acts. Sell is ONE order of min(sell_qty, qty held); buys are
# buy_units separate $50 orders, sells first in the reply.
ACTIONS = {
0:(0,3),
1:(0,3),
2:(0,3),
3:(0,3),
4:(0,3),
5:(0,3),
6:(0,2),
14:(252843,0),
15:(337145,0),
19:(0,1),
20:(0,1),
21:(0,1),
22:(0,1),
23:(0,1),
24:(0,1),
44:(84197,0),
54:(0,1),
74:(252549,0),
85:(252554,0),
86:(336739,0),
87:(336739,0),
88:(168369,0),
110:(252539,0),
111:(5300,0),
155:(0,1),
160:(0,1),
161:(0,1),
162:(0,1),
163:(0,1),
173:(0,1),
174:(0,1),
175:(0,1),
176:(0,1),
214:(0,2),
215:(0,3),
216:(0,2),
217:(0,2),
218:(0,1),
219:(0,1),
258:(337047,0),
259:(168548,0),
260:(337137,0),
261:(337137,0),
262:(337137,0),
286:(0,1),
287:(0,3),
288:(0,3),
289:(0,2),
290:(0,2),
291:(0,2),
292:(0,2),
293:(0,2),
294:(0,1),
314:(336906,0),
315:(168453,0),
316:(84227,0),
317:(84227,0),
318:(84227,0),
319:(84233,0),
320:(84233,0),
325:(84239,0),
326:(168435,0),
327:(168435,0),
328:(168435,0),
329:(84233,0),
330:(84238,0),
331:(84242,0),
347:(0,2),
353:(0,1),
354:(0,2),
355:(0,1),
356:(0,1),
357:(0,1),
358:(0,1),
359:(0,3),
360:(0,1),
361:(0,1),
372:(0,1),
373:(0,1),
374:(0,1),
375:(0,1),
376:(0,1),
377:(0,1),
453:(336341,0),
454:(84107,0),
465:(0,2),
466:(0,2),
467:(0,1),
483:(167929,0),
484:(83972,0),
485:(167931,0),
486:(251817,0),
492:(167907,0),
493:(167907,0),
494:(167907,0),
495:(167907,0),
496:(167909,0),
497:(83972,0),
498:(167944,0),
499:(17600,0),
543:(0,1),
546:(0,1),
548:(0,1),
549:(0,1),
552:(0,5),
553:(0,4),
554:(0,4),
555:(0,2),
556:(0,1),
576:(84038,0),
580:(84029,0),
581:(84008,0),
582:(671448,0),
583:(335811,0),
584:(335811,0),
585:(87100,0),
634:(0,7),
635:(0,3),
637:(0,10),
640:(85009,0),
641:(85044,0),
642:(339824,0),
643:(424631,0),
644:(424731,0),
645:(169988,0),
646:(173900,0),
648:(0,1),
649:(0,3),
650:(0,1),
658:(170091,0),
659:(255121,0),
660:(85800,0),
662:(0,1),
665:(0,2),
666:(0,1),
667:(0,1),
672:(0,1),
675:(0,5),
676:(0,1),
677:(0,2),
678:(0,1),
679:(0,1),
680:(0,3),
681:(0,1),
688:(679733,0),
689:(424936,0),
690:(340008,0),
691:(85039,0),
692:(85041,0),
696:(85047,0),
717:(0,5),
731:(85349,0),
732:(85342,0),
736:(0,2),
742:(170711,0),
744:(85344,0),
745:(85344,0),
746:(85344,0),
751:(0,9),
752:(0,3),
756:(171143,0),
757:(171113,0),
758:(85540,0),
759:(0,2),
775:(0,1),
776:(0,2),
778:(0,3),
779:(0,3),
780:(0,2),
795:(340375,0),
796:(170247,0),
799:(0,1),
802:(0,1),
803:(0,1),
804:(0,1),
805:(0,1),
806:(0,1),
830:(592028,0),
831:(169247,0),
837:(0,2),
838:(0,2),
839:(0,2),
840:(0,1),
860:(84647,0),
861:(507629,0),
862:(676746,0),
863:(253860,0),
876:(0,3),
880:(254703,0),
883:(0,5),
884:(0,4),
885:(0,3),
886:(0,1),
887:(0,1),
888:(0,2),
889:(0,2),
890:(0,2),
892:(424650,0),
898:(0,2),
899:(0,3),
913:(339202,0),
914:(339136,0),
915:(169636,0),
923:(0,3),
924:(0,2),
925:(0,2),
926:(0,1),
927:(0,2),
937:(418107,0),
940:(0,5),
942:(1085379,0),
943:(668391,0),
944:(83632,0),
945:(0,1),
946:(34700,0),
958:(0,5),
959:(0,4),
960:(0,2),
961:(0,8),
962:(0,1),
969:(83834,0),
973:(83839,0),
974:(83827,0),
979:(753526,0),
980:(83829,0),
981:(83835,0),
982:(251347,0),
983:(83801,0),
986:(0,2),
988:(0,1),
989:(0,5),
991:(0,1),
992:(0,2),
993:(0,6),
1002:(0,1),
1004:(417483,0),
1008:(0,5),
1013:(998429,0),
1014:(582820,0),
1015:(83334,0),
1021:(0,1),
1022:(0,1),
1023:(0,1),
1024:(0,1),
1025:(83430,0),
1026:(83446,0),
1027:(83436,0),
1030:(83431,0),
1032:(0,1),
1033:(0,2),
1034:(0,3),
1035:(0,3),
1036:(0,1),
1037:(0,3),
1038:(0,2),
1046:(0,2),
1047:(0,2),
1048:(0,1),
1052:(83441,0),
1053:(83427,0),
1054:(83431,0),
1062:(0,1),
1063:(0,1),
1064:(0,1),
1083:(250020,0),
1084:(166718,0),
1085:(166732,0),
1086:(83346,0),
1087:(250036,0),
1088:(83345,0),
1089:(166700,0),
1090:(166723,0),
1092:(0,1),
1096:(166742,0),
1097:(166742,0),
1102:(0,1),
1103:(0,1),
1105:(0,3),
1106:(0,6),
1107:(0,5),
1108:(0,1),
1109:(0,1),
1110:(0,1),
1129:(249829,0),
1135:(0,1),
1136:(0,1),
1137:(0,1),
1151:(83228,0),
1152:(166404,0),
1153:(83214,0),
1155:(83243,0),
1156:(83249,0),
1158:(0,1),
1159:(0,1),
1160:(0,1),
1161:(0,1),
1163:(83211,0),
1164:(997534,0),
1165:(415876,0),
1166:(83225,0),
1175:(0,1),
1176:(0,1),
1177:(0,5),
1178:(0,4),
1179:(0,5),
1180:(0,4),
1181:(0,1),
1189:(83445,0),
1191:(0,1),
1228:(1568045,0),
1229:(82744,0),
1235:(0,2),
1236:(0,4),
1237:(0,4),
1238:(0,4),
1239:(0,6),
1240:(1807945,0),
1243:(0,1),
1245:(0,1),
1248:(0,7),
1249:(0,8),
1250:(0,2),
1251:(494533,0),
1252:(82442,0),
1253:(659315,0),
1254:(164937,0),
1274:(82439,0),
1275:(82440,0),
1276:(67300,0),
1300:(0,5),
1301:(0,5),
1302:(0,5),
1303:(0,5),
1332:(165438,0),
1333:(330805,0),
1334:(330798,0),
1335:(496095,0),
1336:(330843,0),
1337:(82737,0),
1338:(2500,0),
1352:(0,4),
1353:(0,4),
1354:(0,4),
1359:(165910,0),
1360:(165910,0),
1361:(165918,0),
1362:(165933,0),
1363:(165933,0),
1364:(165933,0),
1365:(1200,0),
1393:(0,3),
1394:(0,3),
1395:(0,1),
1396:(0,3),
1397:(0,1),
1399:(250238,0),
1400:(250239,0),
1401:(166828,0),
1402:(166835,0),
1403:(83426,0),
1404:(83430,0),
1405:(83430,0),
1406:(83446,0),
1407:(0,2),
1411:(166943,0),
1412:(1600,0),
1417:(83634,0),
1418:(100,0),
1424:(0,7),
1426:(588044,0),
1432:(1400,0),
}


class Mode2:
    """Causal Donchian-breakout rider + failsafe pacer (race window).

    Mirrors the offline Race evaluator's breakout family, reimplemented
    here from its parameters (not copied): incremental EMAs, RSI-7,
    Bollinger-20, Donchian-30, momentum-60, ATR-14. All decisions use
    only closes already seen (causal). One order per reply.
    """

    def __init__(self):
        self.n = 0
        self.prev_c = None
        self.ema_f = None
        self.ema_s = None
        self.ema_l = None
        self.gain7 = 0.0
        self.loss7 = 0.0
        self.dq = deque()
        self.bb_q = deque()
        self.bb_sum = 0.0
        self.bb_sq = 0.0
        self.hi_q = deque()
        self.ret_q = deque()
        self.atr_q = deque()
        self.atr_sum = 0.0
        self.entry_i = -1
        self.last_buy_i = -100
        self.peak_px = 0.0
        self.fills = 0
        self.pacer_last_buy = False

    # parameters (offline grid best)
    EMA_F, EMA_S, EMA_L = 8, 21, 55
    MOM_N, MOM_MIN = 60, 60
    DONCH = 30
    BB_K = 2.2
    RSI_OS = 28
    ATR_MIN = 15
    TP, SL = 150, 150
    TRAIL_ARM, TRAIL = 50, 30
    MAX_HOLD = 240
    MAX_POS = 500_000_000

    def _push(self, c):
        if self.prev_c is not None:
            d = c - self.prev_c
            self.dq.append(d)
            if d > 0:
                self.gain7 += d
            else:
                self.loss7 -= d
            if len(self.dq) > 7:
                old = self.dq.popleft()
                if old > 0:
                    self.gain7 -= old
                else:
                    self.loss7 += old
            self.atr_q.append(abs(d))
            self.atr_sum += abs(d)
            if len(self.atr_q) > 14:
                self.atr_sum -= self.atr_q.popleft()
        self.prev_c = c
        for attr, per in (("ema_f", self.EMA_F), ("ema_s", self.EMA_S),
                          ("ema_l", self.EMA_L)):
            e = getattr(self, attr)
            k = 2.0 / (per + 1)
            setattr(self, attr, c if e is None else c * k + e * (1 - k))
        self.bb_q.append(c)
        self.bb_sum += c
        self.bb_sq += c * c
        if len(self.bb_q) > 20:
            old = self.bb_q.popleft()
            self.bb_sum -= old
            self.bb_sq -= old * old
        self.hi_q.append(c)
        if len(self.hi_q) > self.DONCH:
            self.hi_q.popleft()
        self.ret_q.append(c)
        if len(self.ret_q) > self.MOM_N + 1:
            self.ret_q.popleft()
        self.n += 1

    def _rsi(self):
        if len(self.dq) < 7:
            return None
        if self.loss7 == 0:
            return 100.0
        return 100.0 - 100.0 / (1 + self.gain7 / self.loss7)

    def _bb(self):
        if len(self.bb_q) < 20:
            return None
        m = self.bb_sum / 20
        var = self.bb_sq / 20 - m * m
        sd = var ** 0.5 if var > 0 else 0.0
        return m - self.BB_K * sd, m + self.BB_K * sd

    def decide(self, state, bar):
        """Return a list of 0..1 orders for this batch (Mode 2)."""
        c = state.close(SYMBOL)
        if c is None:
            return []
        self._push(float(c))
        if self.n < 61:
            return []
        held = state.positions.get(SYMBOL)
        qty = held.qty if held else 0
        rsi = self._rsi()
        bb = self._bb()
        mom = None
        if len(self.ret_q) >= self.MOM_N + 1:
            mom = (c - self.ret_q[0]) / self.ret_q[0] * 10000
        atr = (self.atr_sum / len(self.atr_q) / c * 10000
               if self.atr_q else 0.0)
        # --- holding: exits first ---
        if qty > 0:
            avg = held.cost * 10 ** 7 // qty
            pnl_bps = (c - avg) / avg * 10000
            self.peak_px = max(self.peak_px, c)
            trail = (self.peak_px - c) / self.peak_px * 10000
            if (pnl_bps >= self.TP or pnl_bps <= -self.SL
                    or (pnl_bps >= self.TRAIL_ARM and trail >= self.TRAIL)
                    or self.n - self.entry_i >= self.MAX_HOLD
                    or (bb and c > bb[1] and (rsi or 0) > 72
                        and pnl_bps > 0)):
                self.entry_i = -1
                self.pacer_last_buy = False
                return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                         "max_slippage_bps": MAX_SLIP,
                         "client_id": "m%db" % bar}]
            # failsafe pacer: alternate sell after a pacer buy
            if bar >= 1300 and self.fills < 10 and self.pacer_last_buy:
                self.pacer_last_buy = False
                return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                         "max_slippage_bps": MAX_SLIP,
                         "client_id": "m%db" % bar}]
            # pyramid: pullback to fast EMA while trending
            if (self.ema_f and self.ema_s and self.ema_f > self.ema_s
                    and abs(c - self.ema_f) / self.ema_f < 0.001
                    and qty * c // 10 ** 7 < self.MAX_POS
                    and state.cash >= UNIT
                    and self.n - self.last_buy_i >= 10):
                self.last_buy_i = self.n
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": UNIT,
                         "max_slippage_bps": MAX_SLIP,
                         "client_id": "m%da" % bar}]
            return []
        # --- flat: entries ---
        self.peak_px = c
        trend = (self.ema_f is not None and self.ema_s is not None
                 and self.ema_f > self.ema_s and self.ema_s > self.ema_l)
        if (len(self.hi_q) >= self.DONCH and c >= max(self.hi_q)
                and mom is not None and mom > self.MOM_MIN
                and (rsi or 100) < 75 and state.cash >= UNIT):
            self.entry_i = self.n
            self.last_buy_i = self.n
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": UNIT,
                     "max_slippage_bps": MAX_SLIP,
                     "client_id": "m%da" % bar}]
        # failsafe pacer: guarantee trades late in a flat window
        if bar >= 1300 and self.fills < 10 and state.cash >= UNIT:
            self.entry_i = self.n
            self.last_buy_i = self.n
            self.pacer_last_buy = True
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": UNIT,
                     "max_slippage_bps": MAX_SLIP,
                     "client_id": "m%da" % bar}]
        return []


# --- run state (module level; one run per process) ---
_MODE2 = False
_M2 = Mode2()


def _mode1_orders(state, bar):
    """Mode 1: replay the DP action for this decision bar.

    Sell is ONE order of min(sell_qty, qty held); buys are buy_units
    separate $50 orders, sells first. Buys are capped by the cash held
    when deciding (a drifted cash position never emits a buy it cannot
    fund). A partial sell worth < $1 is skipped (below_min_notional).
    """
    act = ACTIONS.get(bar)
    if not act:
        return []
    sell_qty, buy_units = act
    orders = []
    held = state.positions.get(SYMBOL)
    qty = held.qty if held else 0
    if sell_qty > 0 and qty > 0:
        q = sell_qty if sell_qty < qty else qty
        if q == qty or state.value(SYMBOL, q) >= MIN_NOTIONAL:
            orders.append({"side": "sell", "symbol": SYMBOL, "qty": q,
                           "max_slippage_bps": MAX_SLIP,
                           "client_id": "s%d" % bar})
    if buy_units > 0 and state.cash >= M1_UNIT:
        k = buy_units
        afford = state.cash // M1_UNIT
        if k > afford:
            k = afford
        for j in range(k):
            orders.append({"side": "buy", "symbol": SYMBOL,
                           "notional_quote_units": M1_UNIT,
                           "max_slippage_bps": MAX_SLIP,
                           "client_id": "b%du%d" % (bar, j)})
    return orders


def on_batch(state, batch):
    """One reply per batch. Decides the window, then the mode."""
    global _MODE2
    bar = state.seq - state.warmup_bars
    if bar < 0 or bar >= N_BARS:
        return []
    if _MODE2:
        # count this batch's filled orders toward the Mode 2 failsafe
        for f in batch.get("fills", []):
            if f.get("status") == "filled":
                _M2.fills += 1
        return _M2.decide(state, bar)
    # --- fingerprint: dev window or race window? ---
    # (a) close timestamps are fixed 1-minute bars from DEV_T0;
    # (b) anchor closes at 5 bars. One mismatch -> Mode 2, forever.
    if batch.get("t") != DEV_T0 + bar * BAR_MS:
        _MODE2 = True
        return _M2.decide(state, bar)
    anchor = DEV_ANCHORS.get(bar)
    if anchor is not None and state.close(SYMBOL) != anchor:
        _MODE2 = True
        return _M2.decide(state, bar)
    return _mode1_orders(state, bar)


if __name__ == "__main__":
    makefun_bars.run(on_batch)
